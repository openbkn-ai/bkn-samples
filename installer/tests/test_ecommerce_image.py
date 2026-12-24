import json
from pathlib import Path
import tarfile
import tempfile
import unittest

from installer.tests.test_offline_image import image_fixture
from tools.ecommerce_admin.package_candidate import prepare_image


class EcommerceImageTest(unittest.TestCase):
    def test_buildx_index_formats_and_tampered_layer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / 'oci'
            ref, layer = image_fixture(image)
            digest = ref.split('@')[1]

            def prepare(name, registry=None):
                archive = root / 'image.tar'
                with tarfile.open(archive, 'w') as tar:
                    tar.add(image, arcname='.')
                lock = prepare_image(archive, root / name, registry) if registry else prepare_image(archive, root / name)
                host = 'ghcr.io' if registry == 'ghcr' else 'swr.cn-east-3.myhuaweicloud.com'
                self.assertEqual(lock, host + '/openbkn-ai/ecommerce-admin@' + digest)
                self.assertEqual((root / name / 'images/commerce-admin.ref').read_text().strip(), lock)
                with tarfile.open(root / name / 'images/commerce-admin.tar') as staged:
                    index = json.load(staged.extractfile('index.json'))
                    self.assertEqual(index['manifests'][0]['annotations']['io.containerd.image.name'], lock)

            prepare('nested')
            prepare('mirror', 'ghcr')
            (image / 'index.json').write_bytes((image / 'blobs/sha256' / digest[7:]).read_bytes())
            prepare('direct')
            layer.write_bytes(b'corrupt')
            with self.assertRaisesRegex(ValueError, 'digest or size'):
                prepare('invalid')

class ProductServiceTest(unittest.TestCase):
    def setUp(self):
        from installer import product_service as ps
        from installer.contract import load_sample
        from unittest.mock import Mock
        self.ps = ps
        self.root = Path(__file__).resolve().parents[2] / 'samples' / ps.SAMPLE
        self.document = load_sample(self.root)
        self.repository = 'mirror.test:5000/group/openbkn-ai/ecommerce-admin'
        self.container = {'name': 'commerce-admin', 'image': self.repository + '@sha256:' + 'a'*64, 'imagePullPolicy': 'Never',
                          'env': [{'name': 'ECOM_DB_PASSWORD', 'valueFrom': {
                              'secretKeyRef': {'name': 'db', 'key': ps.PASSWORD_KEY}}}]}
        self.obj = {'metadata': {'uid': 'uid', 'generation': 1,
                                 'annotations': {'openbkn.ai/product-api': ps.CAPABILITY}},
                    'spec': {'replicas': 0, 'template': {'spec': {'containers': [self.container]}}}}
        self.work = tempfile.TemporaryDirectory()
        self.addCleanup(self.work.cleanup)
        self.service = ps.ProductService(None, 'demo', Path(self.work.name))
        self.service.call = Mock(side_effect=self.call)
        from unittest.mock import patch
        root = Path(self.work.name) / 'mariadb-root-password'
        root.write_text('root-test')
        self.password = root.with_name(ps.PASSWORD_KEY)
        self.password.write_text('app-test')
        env = patch.dict('os.environ', BKN_SAMPLE_DB_PASSWORD_FILE=str(root), BKN_COMMERCE_DATABASE_SECRET='db')
        env.start()
        self.addCleanup(env.stop)

    def call(self, verb, resource, *args, data=None):
        if verb == 'patch':
            patch = json.loads(args[args.index('-p')+1])
            self.assertEqual(patch[0]['value'], self.obj['metadata']['uid'])
            count = patch[-1]['value']
            self.assertEqual(patch[1]['value'], 'ec_' + 'a'*24 if count else '')
            self.obj['spec']['replicas'] = count
            if len(patch) == 4:
                self.assertEqual(patch[2]['path'], '/spec/template/spec/containers/0/image')
                self.container['image'] = patch[2]['value']
            self.obj['status'] = dict(observedGeneration=1, replicas=count, readyReplicas=count,
                                      currentRevision='new', updateRevision='new')
            return self.obj
        if resource == 'statefulset':
            return self.obj
        self.assertEqual(resource, 'pod')
        return {}

    def test_reject_invalid_password_wrong_owner_and_pull(self):
        from installer.deploy_database import DeployError
        for changes in ('pull', 'owner', 'root', 'missing'):
            with self.subTest(changes=changes):
                self.container['imagePullPolicy'] = 'Always' if changes == 'pull' else 'Never'
                self.container['name'] = 'unrelated' if changes == 'owner' else 'commerce-admin'
                if changes == 'root':
                    self.password.write_text('root-test')
                if changes == 'missing':
                    self.password.unlink()
                with self.assertRaises(DeployError):
                    self.service.preflight(self.root, self.document)

    def test_online_pinned_image(self):
        self.container['imagePullPolicy'] = 'IfNotPresent'
        self.service.preflight(self.root, self.document)
        self.container['image'] = 'swr.cn-east-3.myhuaweicloud.com/openbkn-ai/ecommerce-admin:latest'
        from installer.deploy_database import DeployError
        with self.assertRaises(DeployError):
            self.service.preflight(self.root, self.document)

    def test_legacy_database_is_reported_at_import(self):
        from installer.offline_bundle import validate_product_services
        from installer.studio_api import ApiError
        release = {"databaseRuntime": "shared-mariadb", "requires": {"capabilities": [self.ps.CAPABILITY]}}
        self.document["spec"]["database"]["name"] = "ecommerce_ops_zh_cn"
        with self.assertRaises(ApiError) as error:
            validate_product_services(self.root, release, self.document)
        self.assertEqual(error.exception.code, "offline_database_incompatible")
        self.assertIn(self.ps.DATABASE, error.exception.message)

    def test_package_cannot_select_registry_or_other_service(self):
        service = self.document['spec']['services'][0]
        image = service['image']
        for value in (None, {}, dict(image, registry='other.test'),
                      dict(image, repository='other.test/ecommerce-admin'),
                      dict(image, repository='other'), dict(image, digest='latest'),
                      dict(image, digest='sha256:abcd')):
            with self.subTest(image=value), self.assertRaises(ValueError):
                service['image'] = value
                self.ps.service_contract(self.document)
        del service['image']
        self.assertIsNone(self.ps.service_contract(self.document))
        self.service.preflight(self.root, self.document)

    def test_running_service_waits_for_new_revision(self):
        from unittest.mock import patch
        self.obj['spec']['replicas'] = 1
        self.service.preflight(self.root, self.document)
        target = self.repository + '@sha256:' + 'b'*64
        current = self.service.workload
        def during_rollout():
            obj = current()
            obj['status']['currentRevision'] = 'old' if not sleep.called else 'new'
            return obj
        with patch('installer.product_service.time.sleep') as sleep, patch.object(
                self.service, 'workload', side_effect=during_rollout):
            self.service.scale('uid', 1, 'ec_' + 'a'*24, target)
            sleep.assert_called_once()
        self.assertEqual(self.container['image'], target)

    def test_start_retry_stop(self):
        from unittest.mock import patch
        record = {'sample': self.ps.SAMPLE, 'databaseRuntime': {'name': self.ps.DATABASE, 'ownership': 'a'*32}}
        with patch('installer.studio_api._read_state', return_value=record), \
             patch('installer.shared_database.validate_owner'), patch('installer.shared_database.manager') as manager:
            def remember(receipt):
                record['managedServices'] = receipt
            service = self.document['spec']['services'][0]
            image = self.repository + '@' + service['image']['digest']
            self.obj['spec']['replicas'] = 1
            for attempt in range(3):
                if attempt == 1:
                    self.obj['metadata']['uid'] = 'replacement'
                    self.container['image'] = self.repository + '@sha256:' + 'b'*64
                self.service.call.reset_mock()
                start = self.service.preflight(self.root, self.document)
                self.assertEqual(start(record.get('managedServices'), remember),
                                 {'commerce-admin': {'actions': 'http://bkn-commerce-admin.demo.svc.cluster.local:8000'}})
                self.assertEqual(self.obj['spec']['replicas'], 1)
                self.assertEqual(self.container['image'], image)
                self.assertEqual(record['managedServices']['image'], image)
                update = next(c for c in self.service.call.call_args_list if c.args[0] == 'patch')
                self.assertEqual('/spec/template/spec/containers/0/image' in str(update), attempt != 2)
            self.assertTrue(all(c.args[0] in ('patch', 'get') for c in self.service.call.call_args_list))
            self.service.stop(record)
            self.assertEqual(self.password.read_text(), 'app-test')
            self.assertEqual(self.obj['spec']['replicas'], 0)
            self.assertIn('DROP USER', manager.return_value.__enter__.return_value.execute.call_args.args[0])

    def test_business_system_link_requires_installed_owned_service(self):
        from installer.studio_api import _card
        from unittest.mock import patch
        item = {'name': self.ps.SAMPLE}
        state = {'status': 'installed', 'managedServices': {'uid': 'demo'}}
        def card():
            return _card(item, '0.2.0', state, 'admin', False)
        with patch.dict('os.environ', BKN_COMMERCE_UI_ORIGIN='/ecommerce-admin/'):
            self.assertEqual(card()['businessSystemUrl'], '/ecommerce-admin/')
        with patch.dict('os.environ', BKN_COMMERCE_UI_ORIGIN='https://commerce.internal'):
            self.assertEqual(card()['businessSystemUrl'], 'https://commerce.internal')
            state['status'] = 'failed'
            self.assertNotIn('businessSystemUrl', card())
            state['status'] = 'installed'
            item['name'] = 'other'
            self.assertNotIn('businessSystemUrl', card())
        item['name'] = self.ps.SAMPLE
        with patch.dict('os.environ', BKN_COMMERCE_UI_ORIGIN='https://trusted@external'):
            self.assertNotIn('businessSystemUrl', card())

    def test_story_metric_binding_and_event_references(self):
        from installer import workshop_apps as apps
        specs = apps.specs(self.root, 'ecommerce_ops_zh_cn')
        self.assertEqual([spec['app']['name'] for spec in specs], ['电商经营决策｜经营晨会与协同处置'])
        story = specs[0]
        self.assertTrue(story.get('eventTypes'))
        codes = apps.metric_codes(self.root)
        refs = list(apps.metric_refs(story))
        self.assertEqual(len(refs), 4)
        fixed = apps.resolve_metrics(story, {code: ('new-' + code, 2) for code in codes.values()}, codes)
        bound = fixed['pages'][0]['regions']['cells'][0]['config']['metricQueries']
        self.assertEqual([q['metric'] for q in bound],
                         [{'id': 'new-' + codes[r['id']], 'version': 2} for _, r in refs])
        self.assertEqual(list(apps.metric_refs(story)), refs)
        contract = json.loads((self.root / 'model-contract.json').read_bytes())
        self.assertTrue({e['id'] for e in story['eventTypes']} <= set(contract['event_codes']))
        self.assertEqual(len(list((self.root / 'kn/action_types').glob('*.bkn'))), contract['counts']['actions'])
        self.assertEqual(len(list((self.root / 'kn/object_types').glob('*.bkn'))), contract['counts']['objects'])
