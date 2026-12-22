"""The product selects the commerce repository. The sample can pin its digest."""
from pathlib import Path
import os
import json
import re
import time

CAPABILITY = 'sample.commerce-admin.v1'
SAMPLE = 'ecommerce-ops-zh-cn'
DATABASE = 'ecommerce_ops_zh_cn'
NAME = 'bkn-commerce-admin'
PASSWORD_KEY = 'commerce-admin-password'


def service_namespace():
    return os.environ.get('BKN_COMMERCE_NAMESPACE')


def configured_provider(kubectl, state_dir):
    namespace = service_namespace()
    return ProductService(kubectl, namespace, state_dir) if namespace else None


def business_url(sample):
    if sample != SAMPLE:
        return None
    origin = os.environ.get('BKN_COMMERCE_UI_ORIGIN', '')
    if re.fullmatch(r"https://[a-z0-9][a-z0-9.-]*(?::[0-9]{1,5})?", origin):
        return origin
    if origin == '/ecommerce-admin/':
        return origin
    return None


def service_contract(document):
    spec = document['spec']
    services = spec['services']
    if (document['metadata']['name'] != SAMPLE or spec['database']['name'] != DATABASE
            or not isinstance(services, list) or len(services) != 1 or not isinstance(services[0], dict)):
        raise ValueError('unsupported product service declaration')
    service = services[0].copy()
    image = service.pop('image', {})
    if service != dict(name='commerce-admin', provider='product', apiVersion='v1', required=True, databaseRef='sample'):
        raise ValueError('unsupported product service declaration')
    if 'image' not in services[0]:
        return None  # Older packages use the product's pinned image.
    if (not isinstance(image, dict) or set(image) != {'repository', 'digest'}
            or image['repository'] != 'ecommerce-admin' or not isinstance(image['digest'], str)
            or not re.fullmatch(r'sha256:[0-9a-f]{64}', image['digest'])):
        raise ValueError('invalid commerce image declaration')
    return image['digest']


class ProductService:
    def __init__(self, kubectl, namespace, state_dir):
        self.kubectl = kubectl
        self.namespace = namespace
        self.state_dir = state_dir

    def call(self, *args, data=None):
        from installer.deploy_database import DeployError
        result = self.kubectl(['-n', self.namespace, *args], stdin=data)
        if result.returncode:
            raise DeployError('service_not_ready', 'Cannot access the product commerce workload.')
        return json.loads(result.stdout) if result.stdout.strip() else {}

    def workload(self):
        return self.call('get', 'statefulset', NAME, '-o', 'json')

    def preflight(self, directory, document):
        from installer.deploy_database import DeployError
        try:
            digest = service_contract(document)
        except (KeyError, ValueError, TypeError) as exc:
            raise DeployError('runtime_upgrade_required', 'Unsupported product service declaration.') from exc
        obj = self.workload()
        container = obj['spec']['template']['spec']['containers'][0]
        uid = obj['metadata']['uid']
        annotations = obj['metadata'].get('annotations', {})
        image = container['image']
        if (annotations.get('openbkn.ai/product-api') != CAPABILITY
                or container.get('name') != 'commerce-admin'
                or not re.fullmatch(r'[\w./:-]+@sha256:[0-9a-f]{64}', image)
                or container.get('imagePullPolicy') not in ('Never', 'IfNotPresent')):
            raise DeployError('service_conflict', 'Missing or incompatible product commerce workload.')
        if digest:
            repository = image.split('@', 1)[0]
            if not repository.endswith('/ecommerce-admin'):
                raise DeployError('service_conflict', 'Unexpected product commerce image repository.')
            image = f'{repository}@{digest}'

        root = Path(os.environ['BKN_SAMPLE_DB_PASSWORD_FILE'])
        ref = next((env.get('valueFrom', {}).get('secretKeyRef', {}) for env in container.get('env', [])
                    if env.get('name') == 'ECOM_DB_PASSWORD'), {})
        if ref != {'name': os.environ.get('BKN_COMMERCE_DATABASE_SECRET'), 'key': PASSWORD_KEY}:
            raise DeployError('service_conflict', 'Expected the shared sample database Secret.')
        try:
            password = root.with_name(PASSWORD_KEY).read_text(encoding='utf-8')
            if not password.strip() or password == root.read_text(encoding='utf-8'):
                raise ValueError()
        except (OSError, ValueError) as exc:
            raise DeployError('service_not_ready', 'Expected a separate commerce-admin-password in the sample database Secret.') from exc

        def activate(previous, remember):
            from installer import shared_database
            from installer.control_plane import ControlError
            from installer.studio_api import _read_state
            record = _read_state(self.state_dir, SAMPLE)
            database = record['databaseRuntime']
            shared_database.validate_owner(record)
            receipt = {'namespace': self.namespace, 'uid': uid, 'ownership': database['ownership'], 'image': image}
            if previous and (previous.get('namespace') != self.namespace or previous.get('ownership') != database['ownership']):
                raise ControlError('service_conflict', 'Product service ownership changed during retry.')
            remember(receipt)
            from installer import diagnostics
            diagnostics.remember_secrets([password])
            user = 'ec_' + database['ownership'][:24]
            with shared_database.manager(database) as cursor:
                cursor.execute("CREATE USER IF NOT EXISTS %s@'%%' IDENTIFIED BY %s", (user, password))
                cursor.execute(r"GRANT SELECT,INSERT,UPDATE,DELETE ON " + shared_database.identifier(DATABASE).replace(
                    '_', r'\_') + ".* TO %s@'%%'", (user,))

            try:
                self.scale(uid, 1, user, image, container['image'])
            except DeployError as exc:
                raise ControlError(exc.code, exc.message) from exc
            return {'commerce-admin': {'actions': f'http://{NAME}.{self.namespace}.svc.cluster.local:8000'}}

        return activate

    def scale(self, uid, count, user='', image=None, current_image=None):
        from installer.deploy_database import DeployError
        patch = [{'op': 'test', 'path': '/metadata/uid', 'value': uid},
                 {'op': 'add', 'path': '/spec/template/metadata/annotations/openbkn.ai~1database-user',
                  'value': user},
                 {'op': 'replace', 'path': '/spec/replicas', 'value': count}]
        if image and image != current_image:
            patch.insert(-1, {'op': 'replace', 'path': '/spec/template/spec/containers/0/image', 'value': image})
        self.call('patch', 'statefulset', NAME, '--type=json', '-p', json.dumps(patch), '-o', 'json')
        for _ in range(90):
            obj = self.workload()
            status = obj.get('status', {})
            if (obj['metadata']['uid'] != uid or obj['spec']['replicas'] != count
                    or (image and obj['spec']['template']['spec']['containers'][0]['image'] != image)):
                raise DeployError('service_conflict', 'Commerce workload changed.')
            if count and (not status.get('updateRevision') or status.get('currentRevision') != status['updateRevision']):
                time.sleep(2)
                continue
            if (status.get('observedGeneration', 0) >= obj['metadata']['generation']
                    and status.get('replicas', 0) == status.get('readyReplicas', 0) == count):
                if count or not self.call('get', 'pod', NAME + '-0', '--ignore-not-found', '-o', 'json'):
                    return
            time.sleep(2)
        raise DeployError('service_not_ready', 'Check the commerce image, registry access and sample database Secret.')

    def stop(self, record):
        from installer import shared_database
        from installer.deploy_database import DeployError
        receipt = record['managedServices']
        database = record['databaseRuntime']
        instance = database['ownership']
        if record['sample'] != SAMPLE or receipt['ownership'] != instance or database['name'] != DATABASE:
            raise DeployError('ownership_conflict', 'Invalid commerce ownership receipt.')
        self.scale(receipt['uid'], 0)
        with shared_database.manager(database) as cursor:
            cursor.execute("DROP USER IF EXISTS %s@'%%'", ('ec_' + instance[:24],))
