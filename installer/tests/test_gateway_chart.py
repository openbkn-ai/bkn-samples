"""Render the Chart's existing-Ingress gateway defaults and operator overrides."""
import shutil
import subprocess
import unittest
from pathlib import Path
import yaml
ROOT = Path(__file__).resolve().parents[2]
CHART = ROOT / 'deploy/charts/bkn-sample-studio'
GATEWAY = 'http://ingress-nginx-controller.ingress-nginx.svc.cluster.local'
@unittest.skipUnless(shutil.which('helm'), 'Helm is required for rendered Chart checks')
class GatewayChartTest(unittest.TestCase):
    def render(self, *args):
        result = subprocess.run(['helm','template','test',str(CHART),'-n','customer',*args],capture_output=True,text=True)
        self.assertEqual(result.returncode,0,result.stderr)
        docs = [d for d in yaml.safe_load_all(result.stdout) if d]
        pod = next(d for d in docs if d['kind']=='Deployment')['spec']['template']['spec']
        return docs,pod
    def test_optional_commerce_does_not_block_studio(self):
        for enabled in ('false', 'true'):
            docs, pod = self.render('--set', 'commerceAdmin.enabled=' + enabled)
            self.assertFalse(any(d['metadata']['name'] == 'bkn-commerce-admin' for d in docs))
            secret = next(d for d in docs if d['kind'] == 'Secret' and d['metadata']['name']=='bkn-sample-database')
            self.assertEqual('commerce-admin-password' in secret['data'], enabled == 'true')
            self.assertEqual('/ecommerce-admin/' in str(pod), enabled == 'true')
            self.assertEqual('BKN_COMMERCE_DATABASE_SECRET' in str(pod), enabled == 'true')

    def test_independent_commerce_release_uses_shared_database(self):
        rendered = subprocess.check_output(['helm','template','commerce',str(CHART.parent/'bkn-commerce-admin'),
                                            '-n','customer','--set','sampleDatabase.existingSecret=shared'])
        docs = list(yaml.safe_load_all(rendered))
        self.assertEqual({d['kind'] for d in docs}, {'StatefulSet','Service','Role','RoleBinding','ConfigMap','Ingress'})
        ingress = next(d for d in docs if d['kind']=='Ingress')
        route = ingress['spec']['rules'][0]['http']['paths'][0]
        self.assertEqual(route['path'], '/ecommerce-admin')
        self.assertEqual(route['backend']['service']['name'], 'bkn-commerce-admin')
        self.assertFalse(any(key.endswith('-source-range') for key in ingress['metadata']['annotations']))
        annotations = ingress['metadata']['annotations']
        prefix = 'nginx.ingress.kubernetes.io/'
        self.assertEqual(annotations[prefix+'force-ssl-redirect'], 'true')
        self.assertEqual(annotations[prefix+'auth-method'], 'GET')
        self.assertEqual(annotations[prefix+'auth-url'], 'http://bkn-safe.customer.svc.cluster.local:3000/api/safe/v1/me')
        self.assertEqual(annotations[prefix+'auth-signin'], 'https://$host/studio/')
        headers = next(d for d in docs if d['kind']=='ConfigMap')
        self.assertEqual(annotations[prefix+'auth-proxy-set-headers'], 'customer/' + headers['metadata']['name'])
        self.assertEqual(headers['data'], {'Authorization': 'Bearer $cookie_bkn_access_token'})
        app = next(d for d in docs if d['kind']=='StatefulSet')
        container = app['spec']['template']['spec']['containers'][0]
        self.assertIn('/ecommerce-admin@sha256:',container['image'])
        env = {e['name']:e for e in container['env']}
        self.assertEqual(env['ECOM_DB_HOST']['value'],'bkn-sample-database.customer.svc.cluster.local')
        self.assertEqual(env['ECOM_DB_PASSWORD']['valueFrom']['secretKeyRef'],
                         {'name':'shared','key':'commerce-admin-password'})
        self.assertEqual(app['spec']['replicas'], 0)

    def test_disabled_commerce_ingress_keeps_only_internal_access(self):
        rendered = subprocess.check_output(['helm', 'template', 'commerce', str(CHART.parent/'bkn-commerce-admin'),
                                            '--set', 'sampleDatabase.existingSecret=shared', '--set', 'ingress.enabled=false'])
        kinds = {d['kind'] for d in yaml.safe_load_all(rendered) if d}
        self.assertIn('Service', kinds)
        self.assertFalse(kinds.intersection({'Ingress', 'ConfigMap'}))

    def test_default_reuses_existing_ingress_without_new_proxy_resources(self):
        docs,pod=self.render()
        self.assertEqual([c['name'] for c in pod['containers']],['studio'])
        env={e['name']:e.get('value','') for e in pod['containers'][0]['env']}
        self.assertEqual(env['BKN_BASE_URL'],GATEWAY)
        self.assertEqual(env['BKN_BACKEND_URL'],'')
        self.assertFalse(any(d['kind']=='ConfigMap' for d in docs))
        self.assertEqual([d['metadata']['name'] for d in docs if d['kind']=='Service'],['bkn-sample-database','bkn-sample-studio'])
    def test_operator_gateway_and_health_addresses_remain_independent(self):
        _,pod=self.render('--set','baseURL=http://custom-internal.example','--set','backendURL=http://backend.example')
        env={e['name']:e.get('value','') for e in pod['containers'][0]['env']}
        self.assertEqual(env['BKN_BASE_URL'],'http://custom-internal.example')
        self.assertEqual(env['BKN_BACKEND_URL'],'http://backend.example')
    def test_gateway_change_preserves_executor_without_legacy_data_image(self):
        _,pod=self.render('--set','image.tag=0.2.1','--set','dataImage.reference=registry.example/data@sha256:'+'b'*64)
        studio=pod['containers'][0]
        env={e['name']:e.get('value','') for e in studio['env']}
        self.assertTrue(studio['image'].endswith(':0.2.1'))
        self.assertEqual(env['BKN_SAMPLE_EXECUTOR_IMAGE_REF'],studio['image'])
        self.assertNotIn('BKN_SAMPLE_DATA_IMAGE_REF',env)
        self.assertNotIn('BKN_SAMPLE_DATA_IMAGE_TAG',env)

    def test_hook_privilege_and_service_credentials_are_protected(self):
        docs, pod = self.render()
        self.assertFalse(pod['automountServiceAccountToken'])
        studio = pod['containers'][0]
        self.assertFalse(studio['securityContext']['allowPrivilegeEscalation'])
        volumes = {v['name']: v for v in pod['volumes']}
        self.assertEqual(volumes['database-credentials']['secret']['defaultMode'], 0o400)
        self.assertEqual(volumes['kube-api-access']['projected']['defaultMode'], 0o400)
