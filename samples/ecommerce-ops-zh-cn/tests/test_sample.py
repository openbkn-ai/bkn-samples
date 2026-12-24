"""Checks for portability and lossless restoration, independent of a live platform."""
import datetime
import decimal
import importlib.util
import json
import os
import re
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def module(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / file)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


DB = module('ecommerce_database', 'db/database.py')
PLATFORM = module('ecommerce_platform', 'platform/network.py')


class SampleTests(unittest.TestCase):
    def test_edition_install_and_first_scan(self):
        from contextlib import ExitStack, redirect_stdout
        from io import StringIO
        bindings = PLATFORM.load(ROOT / 'tools/assets/bindings.json')
        tables = [{'name': b['table'], 'id': b['table']} for b in bindings.values()]
        for edition in ('community', 'professional', 'enterprise'):
            with self.subTest(edition=edition), tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
                source, output, receipt = [Path(tmp) / n for n in ('input', 'output', 'receipt')]
                payload = dict(sample=PLATFORM.SAMPLE, edition=edition, version='0.2.0',
                               knowledgeNetwork={'id': PLATFORM.KN}, database={'name': DB.DATABASE, 'user': 'bkn_test'},
                               catalog={'id': 'test'}, services={'commerce-admin': {'actions': 'http://demo'}})
                stack.enter_context(patch.dict(os.environ, BKN_SAMPLE_INPUT=str(source),
                                    BKN_SAMPLE_OUTPUT=str(output), BKN_SAMPLE_RECEIPT=str(receipt)))
                stack.enter_context(redirect_stdout(StringIO()))
                mocks = {name: stack.enter_context(patch.object(PLATFORM, name)) for name in
                         ('api', 'cli', 'register_tools', 'register_skills', 'bind_capabilities',
                          'install_model', 'install_groups', 'scan_events', 'verify')}
                mocks['cli'].side_effect = [tables, []]
                mocks['verify'].return_value = {}
                def run(mode):
                    PLATFORM.persist(source, payload)
                    with patch('sys.argv', ['network.py', mode]):
                        PLATFORM.main()
                run('install')
                self.assertEqual(mocks['install_model'].call_args.args[-1], edition == 'community')
                for step in ('register_tools', 'register_skills', 'bind_capabilities'):
                    self.assertEqual(mocks[step].called, edition != 'community')
                self.assertEqual(PLATFORM.load(output)['resources']['postWorkshopCheck'], edition == 'enterprise')
                run('verify')
                self.assertEqual(mocks['scan_events'].called, edition == 'professional')
                if edition == 'enterprise':
                    payload['workshopPublished'] = True
                    run('verify')
                    mocks['scan_events'].assert_called_once()

    def test_community_native_model(self):
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'kn'
            shutil.copytree(ROOT / 'kn', dest)
            PLATFORM.community_model(dest)
            self.assertEqual({p.stem for p in (dest / 'object_types').glob('*.bkn')},
                             set(PLATFORM.load(ROOT / 'model-contract.json')['bindings']))
            self.assertEqual(len(list((dest / 'relation_types').glob('*.bkn'))), 58)
            for omitted in ('action_types', 'object_metrics', 'concept_groups/ecommerce_exceptions.bkn'):
                self.assertFalse((dest / omitted).exists())
                self.assertNotIn(omitted, (dest / 'network.bkn').read_text(encoding='utf8'))

    def test_collaboration_uses_only_installed_gateway_and_tables(self):
        endpoint = 'http://sample-gateway:8080'
        with self.assertRaises(ValueError):
            PLATFORM.action_endpoint({})
        payload = {'services': {'commerce-admin': {'actions': endpoint}}}
        state = self.capability_state()
        state.value['map']['ecommerce_collaboration_gateway'] = PLATFORM.action_endpoint(payload)
        functions = state.render(PLATFORM.load(ROOT / 'tools/assets/functions.json'))
        workflow, = [f for f in functions if f['name'] == 'aftersales_collaboration_workflow']
        code = workflow['function_input']['code']
        self.assertIn(endpoint + '/api/after-sales', code)
        self.assertNotIn('dataset', code.lower())
        contract = PLATFORM.load(ROOT / 'model-contract.json')
        actions = PLATFORM.load(ROOT / 'tools/assets/actions.json')
        ids = {a['id'] for a in actions if a['id'].startswith('as_')}
        self.assertEqual(len(ids), 7)
        self.assertNotIn('as_sync_collaboration_records', ids)
        spec = PLATFORM.yaml.safe_load((ROOT / 'workshop/apps/morning.app.yaml').read_text(encoding='utf8'))
        desk = next(cell for page in spec['pages'] for cell in page['regions']['cells']
                    if cell['type'] == 'x-ecom.handlingDesk')
        config = json.loads(desk['config']['definition'])
        self.assertEqual({a['id'] for a in config['actions']}, ids)
        for key, table in [('summaryType', 'after_sales_case_progress'),
                           ('recordType', 'after_sales_handling_records')]:
            self.assertEqual(contract['bindings'][config[key]]['table'], table)

    def test_native_logic_properties(self):
        objects = PLATFORM.load(ROOT / 'tools/assets/object-semantics.json')
        props = [(oid, lp) for oid, obj in objects.items() for lp in obj.get('logic_properties') or []]
        self.assertEqual(len(props), 5)
        for oid, prop in props:
            with self.subTest(oid=oid, name=prop['name']):
                source = prop['data_source']
                self.assertEqual((prop['type'], source['type']), ('cypher', 'cypher'))
                self.assertEqual(set(source), {'type', 'statement'})
                self.assertTrue(all(p['type'] == 'integer' for p in prop['parameters']))
                text = (ROOT / 'kn/object_types' / (oid + '.bkn')).read_text(encoding='utf8')
                self.assertIn(source['statement'], text)
                self.assertEqual(set(re.findall(r'[$]([a-z_]+)', source['statement'])),
                                 {p['name'] for p in prop['parameters']})

    def test_recognition_conditions(self):
        paths = list((ROOT / 'kn/action_types').glob('*.bkn'))
        groups = []
        for path in paths:
            text = path.read_text(encoding='utf8')
            self.assertNotIn('sub_conditions:', text)
            if 'sub_conds:' in text:
                trigger = text.split('### Trigger Condition')[1].split('```yaml')[1].split('```')[0]
                terms = PLATFORM.yaml.safe_load(trigger)['sub_conds']
                self.assertGreaterEqual(len(terms), 2)
                self.assertTrue(all(term['field'] for term in terms))
                groups.append(path)
        self.assertEqual(len(groups), 4)

    def test_event_detectors_use_exported_classes(self):
        functions = PLATFORM.load(ROOT / 'tools/assets/functions.json')
        names = {'ecommerce_business_event_candidates', 'ecommerce_record_business_event_check'}
        detectors = [x for x in functions if x['name'] in names]
        self.assertEqual(len(detectors), 2)
        for detector in detectors:
            code = detector['function_input']['code']
            compile(code, detector['name'], 'exec')
            self.assertIn("model['object_types']", code)
            self.assertIn("obj=self.objects[self.code]", code)
            self.assertNotIn("'/object-types/'+self.code", code)

    def test_wait_for_schedule_without_replaying_action(self):
        event = {'code': 'abc', 'recognition': 'recognize'}
        schedule = {'id': 'sched', 'action_type_id': 'recognize'}
        replies = [[], [], [schedule], {'execution_id': 'exec'}, [{'event_type': 'abc', 'time': 1, 'status': 'ok'}]]
        with patch.object(PLATFORM, 'api', side_effect=replies) as api, patch.object(PLATFORM.time, 'sleep') as pause:
            PLATFORM.run_recognition(event)
            pause.assert_called_once_with(2)
            self.assertEqual(sum(c.args[0] == 'POST' for c in api.call_args_list), 1)
        with patch.object(PLATFORM, 'api', side_effect=[[], [schedule, schedule]]) as api:
            with self.assertRaisesRegex(ValueError, 'single recognition schedule'):
                PLATFORM.run_recognition(event)
            self.assertFalse(any(c.args[0] == 'POST' for c in api.call_args_list))

    def test_refresh_contract(self):
        schema, _ = DB.fixture()
        manifest = PLATFORM.load(ROOT / 'sample.yaml')
        self.assertEqual(DB.DATABASE, 'ecommerce_ops_cn')
        self.assertEqual(manifest['spec']['database']['name'], DB.DATABASE)
        self.assertEqual(manifest['spec']['knowledgeNetwork']['id'], PLATFORM.KN)
        self.assertEqual(manifest['spec']['database']['expectedTables'], len(schema['tables']) + len(list(DB.ordered_views(schema))))
        self.assertEqual(len(list(DB.ordered_views(schema))), 15)
        for name in ('after_sales_escalations', 'after_sales_handling_records'):
            self.assertEqual(schema['tables'][name]['rows'], 0)
        for name, spec in schema['tables'].items():
            with DB.gzip.open(ROOT / 'data' / spec['file']) as stream:
                raw = stream.read()
            self.assertEqual(DB.hashlib.sha256(raw).hexdigest(), spec['logical_sha256'], name)
            self.assertEqual(raw.count(b'\n'), spec['rows'], name)

    def test_snapshot_text_identifiers_sort_by_bytes(self):
        from unittest.mock import Mock
        schema, _ = DB.fixture()
        spec = schema['tables']['simulation_metadata']
        with DB.gzip.open(ROOT / 'data' / spec['file']) as stream:
            rows = [json.loads(line) for line in stream]
        self.assertNotEqual(rows, sorted(rows, key=lambda row: row[0].casefold()))
        cursor = Mock()
        cursor.fetchmany.side_effect = [sorted(rows, key=lambda row: row[0].encode()), []]
        DB.verify_table(cursor, 'simulation_metadata', spec)
        self.assertIn('ORDER BY BINARY '+DB.quote('meta_key'), cursor.execute.call_args.args[0])

    def test_ready_database_accepts_changed_business_data(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import MagicMock
        schema, digest = DB.fixture()
        env = dict(BKN_SAMPLE_ID=DB.SAMPLE, BKN_SAMPLE_VERSION='0.2.0', MYSQL_DATABASE=DB.DATABASE,
                   MYSQL_USER='u', MYSQL_PASSWORD='p', MYSQL_HOST='h', MYSQL_PORT='3306')
        for mode in ('init', 'verify'):
            with self.subTest(mode=mode), patch.dict(os.environ, env), redirect_stdout(StringIO()):
                driver = MagicMock()
                cursor = driver.connect.return_value.__enter__.return_value.cursor.return_value.__enter__.return_value
                cursor.fetchall.return_value = [('bkn_sample_meta',)]
                cursor.fetchone.side_effect = [('0.2.0', 'ready', digest)] + [(0,)] * 4
                with patch.dict('sys.modules', pymysql=driver), patch('sys.argv', ['database.py', mode]), \
                     patch.object(DB, 'verify_table') as compare:
                    DB.main()
                compare.assert_not_called()
                statements = [c.args[0] for c in cursor.execute.call_args_list]
                for table in schema['tables']:
                    self.assertTrue(any(s.endswith(' FROM ' + DB.quote(table) + ' LIMIT 0') for s in statements), table)

    def test_business_baseline_is_compared_once(self):
        contract = {'counts': dict.fromkeys(('objects', 'relations', 'actions', 'value_types'), 0),
                    'bindings': {}, 'event_codes': []}
        baseline = [{'name': 'orders', 'query': 'q', 'expected': {'n': 1}}]
        files = {'model-contract.json': contract, 'object-semantics.json': {}, 'business-baseline.json': baseline}
        with tempfile.TemporaryDirectory() as tmp, \
             patch.dict(os.environ, BKN_SAMPLE_RECEIPT=str(Path(tmp) / 'receipt.json')), \
             patch.object(PLATFORM, 'verify_execution'):
            def run(count):
                state = PLATFORM.State()
                def api(method, path, body=None):
                    return {'entries': [{'n': count}]} if method == 'POST' else {'tags': [], 'object_types': []}
                real = PLATFORM.load
                with patch.object(PLATFORM, 'api', side_effect=api), patch.object(
                        PLATFORM, 'load', side_effect=lambda p: files[Path(p).name] if Path(p).name in files else real(p)):
                    PLATFORM.verify(state, set())
            with self.assertRaisesRegex(ValueError, 'business result differs'):
                run(2)
            run(1)
            run(2)

    def test_sensitive_columns_are_not_modelled(self):
        hidden = {'user': {'password_hash'}, 'supplier': {'bank_name', 'bank_account', 'tax_id'}}
        assets = {name: PLATFORM.load(ROOT / 'tools/assets' / (name + '.json'))
                  for name in ('bindings', 'object-semantics', 'indices', 'bootstrap')}
        contract = PLATFORM.load(ROOT / 'model-contract.json')['bindings']
        bootstrap = {o['id']: o for o in assets['bootstrap']['object_types']}
        for oid, columns in hidden.items():
            text = (ROOT / 'kn/object_types' / (oid + '.bkn')).read_text(encoding='utf8')
            declared = [set(contract[oid]['fields']), set(assets['bindings'][oid]['fields']),
                        {p['name'] for p in assets['object-semantics'][oid]['data_properties']},
                        {p['name'] for p in bootstrap[oid]['data_properties']},
                        {p['name'] for p in assets['indices'][oid]['schema_definition']},
                        set(re.findall(r'^[|] (\w+) [|]', text, re.M))]
            for names in declared:
                self.assertFalse(names & columns)

    def test_inventory_workflow_accepts_declared_detail_limit(self):
        from types import ModuleType
        from unittest.mock import MagicMock
        functions = PLATFORM.load(ROOT / 'tools/assets/functions.json')
        source, = [f['function_input'] for f in functions if f['name'] == 'ecommerce_inventory_fulfillment_workflow']
        declared, = [i for i in source['inputs'] if i['name'] == 'detail_limit']
        self.assertIn('0到1000', declared['description'])
        sdk = ModuleType('bkn_osdk'); sdk.kn = MagicMock()
        sdk.kn.request.return_value = {'object_types': []}
        scope = {}
        with patch.dict('sys.modules', bkn_osdk=sdk):
            exec(source['code'], scope)
        self.assertEqual(scope['Biz']({'kn_id': PLATFORM.KN, 'detail_limit': 1000}).limit, 1000)
        for value in (-1, 1001):
            with self.assertRaisesRegex(ValueError, 'from 0 to 1000'):
                scope['Biz']({'kn_id': PLATFORM.KN, 'detail_limit': value})

    def test_morning_queries_use_business_conditions(self):
        app = PLATFORM.yaml.safe_load((ROOT / 'workshop/apps/morning.app.yaml').read_text(encoding='utf8'))
        config = app['pages'][0]['regions']['cells'][0]['config']
        story = json.loads(config['definition'])
        requests = {q['id']: json.loads(q['request']) for q in story['queries']}
        self.assertTrue(all(r['kind'] == 'cypher' for r in requests.values()))
        metrics = {q['id']: q for q in config['metricQueries']}
        self.assertEqual({key: q['period'] for key, q in metrics.items()},
                         {'baseNet': 'previous', 'curNet': 'current', 'curReceipts': 'current', 'curRefunds': 'current'})
        self.assertEqual(metrics['baseNet']['metric'], metrics['curNet']['metric'])
        self.assertNotIn('$ids', str(requests))
        self.assertNotIn('demoAfterSales', str(app))
        self.assertIn('approved_amount >= 10000', requests['highCases']['statement'])
        self.assertIn('refund_amount < c.approved_amount', requests['shortCases']['statement'])
        for q in story['queries']:
            r = requests[q['id']]
            if '$fr' in r.get('statement', ''):
                self.assertIn(q['period'], ['previous', 'current'])
        for section in story['stages']:
            for card in section['cards']:
                self.assertIn(card['query'], requests.keys() | metrics.keys())

    def test_morning_brief(self):
        schema, _ = DB.fixture()
        def rows(table):
            spec = schema['tables'][table]
            fields = [c['Field'] for c in spec['columns']]
            with DB.gzip.open(ROOT / 'data' / spec['file']) as stream:
                for line in stream:
                    yield dict(zip(fields, map(DB.decode, json.loads(line)), strict=True))
        orders = [o for o in rows('orders') if o['created_at'].date() >= datetime.date(2026, 12, 7)]
        self.assertEqual(len(orders), 600)
        self.assertEqual(sum(o['actual_amount'] for o in orders), 1254000)
        payments = [p for p in rows('payments') if p['created_at'].date() >= datetime.date(2026, 12, 7)]
        self.assertEqual(sum(p['payment_amount'] for p in payments if p['paid_at']), 1146000)
        self.assertEqual(sum(p['refund_amount'] for p in payments if p['refund_at']), 36000)
        cases = [c for c in rows('after_sales_cases') if c['synthetic_batch'] == 'DEMO_ECOM_20261214']
        self.assertEqual(len(cases), 120)
        self.assertEqual(sum(c['approved_amount'] - c['refund_amount'] for c in cases if c['status'] == 'completed'), 3000)

    def capability_state(self):
        tokens = set()
        for d in PLATFORM.load(ROOT / 'tools/assets/functions.json'):
            tokens.update((d['token'], d['box_token']))
        tokens.update(s['token'] for s in PLATFORM.load(ROOT / 'tools/assets/skills.json'))
        state = object.__new__(PLATFORM.State)
        state.value = {'map': {t: 'installed_' + t for t in tokens}}
        return state

    def test_mounts_without_source_environment_knowledge_base(self):
        self.assertEqual(PLATFORM.load(ROOT / 'tools/assets/external-mounts.json'), [])
        state = self.capability_state()
        with patch.object(PLATFORM, 'api', return_value={}) as request, patch.object(state, 'phase') as phase:
            PLATFORM.bind_capabilities(state)
        args = request.call_args.args
        self.assertEqual(args[:2], ('POST', PLATFORM.BASE + '/capabilities'))
        mounts = args[2]['capabilities']
        self.assertEqual(len(mounts), 53)
        self.assertEqual(sum(m['capability_type'] == 'function' for m in mounts), 50)
        self.assertEqual(sum(m['capability_type'] == 'skill' for m in mounts), 3)
        self.assertNotIn('knowledge_base', {m['capability_type'] for m in mounts})
        phase.assert_called_once_with('mounts')

    def test_capability_verification_rejects_same_count_wrong_identity(self):
        state = self.capability_state()
        actual = PLATFORM.capability_mounts(state)
        PLATFORM.verify_capabilities(state, actual)
        actual[0] = {**actual[0], 'capability_id': 'wrong-tool'}
        with self.assertRaisesRegex(ValueError, 'capability identities differ'):
            PLATFORM.verify_capabilities(state, actual)
        actual = PLATFORM.capability_mounts(state)
        actual[0] = {**actual[0], 'box_id': 'wrong-toolbox'}
        with self.assertRaisesRegex(ValueError, 'capability identities differ'):
            PLATFORM.verify_capabilities(state, actual)

    def test_lossless_typed_values(self):
        values = [None, '', 0, False, decimal.Decimal('123.4500'), datetime.datetime(2026, 11, 20, 0, 0),
                  datetime.date(2026, 11, 20), datetime.timedelta(seconds=3601), b'\x00\xff']
        decoded = [DB.decode(v) for v in json.loads(json.dumps(values, default=DB.encode))]
        self.assertEqual(values, decoded)
        self.assertEqual(str(decoded[4]), '123.4500')

    def test_receipt_retains_bindings_between_hook_invocations(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {'BKN_SAMPLE_RECEIPT': str(Path(temp) / 'receipt.json')}):
            state = PLATFORM.State(); state.remember('toolboxes', 'ecommerce_box_a', 'new-box')
            state.phase('tools')
            restored = PLATFORM.State()
            self.assertEqual(restored.value['map']['ecommerce_box_a'], 'new-box')
            self.assertIn('tools', restored.value['phases'])
            self.assertEqual(restored.owned['toolboxes'], ['new-box'])

    def test_render_cross_tool_references_without_source_mutation(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {'BKN_SAMPLE_RECEIPT': str(Path(temp) / 'receipt.json')}):
            state = PLATFORM.State(); state.value['map'] = {'ecommerce_tool_a': 'fresh-id'}
            source = {'code': "TOOLS={'x':'ecommerce_tool_a'}", 'list': ['ecommerce_tool_a']}
            result = state.render(source)
            self.assertEqual(result['list'], ['fresh-id'])
            self.assertIn('fresh-id', result['code'])
            self.assertIn('ecommerce_tool_a', source['code'])

    def test_all_function_sources_compile_and_are_scoped_to_sample(self):
        functions = PLATFORM.load(ROOT / 'tools/assets/functions.json')
        self.assertEqual(len(functions), 50)
        self.assertEqual(sum(d['metadata_type'] == 'function' for d in functions), 40)
        for d in functions:
            f = d.get('function_input', {})
            if f.get('script_type') == 'python':
                compile(f['code'], d['name'], 'exec')
            elif f.get('script_type') == 'cypher':
                self.assertEqual(f['kn_id'], PLATFORM.KN)
            self.assertNotIn('ecommerce_ops_bkn_zh_standard_20261119', f.get('code', ''))

    def test_metrics_have_complete_version_dependencies(self):
        records = [PLATFORM.load(p) for p in (ROOT / 'kn/object_metrics').glob('*.json')]
        definitions = [r['definition'] for r in records]
        keys = {(d['id'], d['version']) for d in definitions}
        self.assertEqual(len({d['id'] for d in definitions}), 67)
        def visit(v):
            if isinstance(v, dict):
                if 'metric_id' in v and 'version' in v:
                    self.assertIn((v['metric_id'], v['version']), keys)
                for child in v.values(): visit(child)
            elif isinstance(v, list):
                for child in v: visit(child)
        for d in definitions: visit(d)

    def test_native_event_classes_have_managed_subject_relations(self):
        events = PLATFORM.load(ROOT / 'tools/assets/events.json')
        self.assertEqual(len(events), 11)
        for event in events:
            self.assertIn('kinds:', (ROOT / 'kn/object_types' / (event['code'] + '.bkn')).read_text(encoding='utf8'))
            self.assertFalse((ROOT / 'kn/relation_types' / (event['code'] + '_subject.bkn')).exists())
        policies = {e['code']: e['rule'] for e in events}
        self.assertEqual(policies['payment_failure_unrecovered']['thresholds']['quiet_wait_minutes'], 15)
        self.assertEqual(policies['logistics_tracking_stalled']['thresholds']['stagnation_hours'], 48)
        self.assertEqual(policies['return_received_processing_wait']['thresholds']['processing_wait_hours'], 24)

    def test_resource_fields_exist_in_frozen_real_tables(self):
        schema, digest = DB.fixture()
        self.assertTrue(digest)
        for oid, binding in PLATFORM.load(ROOT / 'tools/assets/bindings.json').items():
            columns = {c['Field'] for c in schema['tables'][binding['table']]['columns']}
            mapped = {v['name'] if isinstance(v, dict) else v for v in binding['fields'].values()}
            self.assertTrue(mapped <= columns, oid)

    def test_only_declared_skills_are_packaged(self):
        skills = PLATFORM.load(ROOT / 'tools/assets/skills.json')
        self.assertEqual(len(skills), 3)
        self.assertEqual({p.name for p in (ROOT / 'skills').iterdir()}, {s['name'] for s in skills})
        for s in skills:
            self.assertIn('name: ' + s['name'], (ROOT / s['directory'] / 'SKILL.md').read_text(encoding='utf-8'))

    def test_toolbox_retry_only_creates_missing_boxes(self):
        boxes = PLATFORM.load(ROOT / 'tools/assets/toolboxes.json')
        load = PLATFORM.load
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, BKN_SAMPLE_RECEIPT=str(Path(temp) / 'receipt.json')), \
             patch.object(PLATFORM, 'load', side_effect=lambda path: [] if path.name == 'functions.json' else load(path)), \
             patch.object(PLATFORM, 'api') as api, patch.object(PLATFORM, 'cli'):
            api.side_effect = [{'box_id': 'one'}, {'box_id': 'two'}, RuntimeError('interrupted')]
            with self.assertRaisesRegex(RuntimeError, 'interrupted'):
                PLATFORM.register_tools(PLATFORM.State(), 'bkn_first')
            interrupted_name = api.call_args.args[2]['box_name']
            api.reset_mock()
            api.side_effect = [{'box_id': str(i)} for i in range(2, len(boxes))]
            PLATFORM.register_tools(PLATFORM.State(), 'bkn_first')
            self.assertEqual(api.call_count, len(boxes) - 2)
            self.assertEqual(api.call_args_list[0].args[2]['box_name'], interrupted_name)
            self.assertEqual(PLATFORM.State().owned['toolboxes'][:2], ['one', 'two'])

    def test_toolbox_names_follow_platform_contract(self):
        for box in PLATFORM.load(ROOT / 'tools/assets/toolboxes.json'):
            self.assertRegex(box['name'], r'^[A-Za-z0-9_]+$')
            name = PLATFORM.toolbox_name(box['name'], 'bkn_first')
            self.assertEqual(name, PLATFORM.toolbox_name(box['name'], 'bkn_first'))
            self.assertNotEqual(name, PLATFORM.toolbox_name(box['name'], 'bkn_second'))
            self.assertRegex(name, r'^[A-Za-z0-9_]+$')
            self.assertLessEqual(len(name), 50)
        bootstrap = PLATFORM.load(ROOT / 'tools/assets/bootstrap.json')
        self.assertEqual(bootstrap['branch'], 'main')

    def test_impact_contracts_do_not_duplicate_legacy_affect_projection(self):
        for file in (ROOT / 'kn/action_types').glob('*.bkn'):
            text = file.read_text(encoding='utf-8')
            self.assertFalse('### Impact Contracts' in text and '### Affect Object' in text, file.name)

    def test_parameter_defaults_preserve_effective_binding(self):
        original = [{'name': 'status', 'type': 'string', 'source': 'body', 'value_from': 'input'}]
        imported = [{**original[0], 'operation': '', 'value': '', 'if_system_gen': False, 'comment': ''}]
        self.assertEqual(PLATFORM.parameter_semantics(original), PLATFORM.parameter_semantics(imported))
        imported[0]['source'] = 'path'
        self.assertNotEqual(PLATFORM.parameter_semantics(original), PLATFORM.parameter_semantics(imported))

    def test_event_install_adds_only_missing_members_with_entries_envelope(self):
        groups = PLATFORM.load(ROOT / 'tools/assets/groups.json')
        events = PLATFORM.load(ROOT / 'tools/assets/events.json')
        current = [{'id': g['id'], 'object_type_ids': [i for i in g.get('object_type_ids') or [] if i not in {e['code'] for e in events}]} for g in groups]
        calls = []
        def request(method, path, body=None):
            if method == 'GET':
                return {'concept_groups': current}
            calls.append((method, path, body)); return {}
        class FakeState:
            render = staticmethod(lambda value: value)
            phase = staticmethod(lambda name: None)
        with patch.object(PLATFORM, 'api', side_effect=request):
            PLATFORM.install_groups(FakeState(), False)
        memberships = [body for method, path, body in calls if path.endswith('strict_mode=true')]
        self.assertEqual(len(memberships), 1)
        self.assertEqual({i['id'] for i in memberships[0]['entries']}, {e['code'] for e in events})

    def test_http_success_with_unknown_event_check_is_rejected(self):
        native = next(e for e in PLATFORM.load(ROOT / 'tools/assets/events.json') if e.get('rule_tool'))
        responses = [[], [{'action_type_id': native['recognition'], 'id': 's1'}],
                     {'execution_id': 'run1'}, [{'event_type': native['code'], 'time': 2, 'status': 'unknown'}]]
        with patch.object(PLATFORM, 'api', side_effect=responses):
            with self.assertRaisesRegex(ValueError, 'native event check incomplete'):
                PLATFORM.run_recognition(native)


    def test_index_restore_keeps_fresh_physical_schema_and_new_columns(self):
        current = [{'name': 'id', 'type': 'integer', 'original_type': 'BIGINT', 'filterable': False},
                   {'name': 'new_column', 'type': 'string', 'filterable': True}]
        source = [{'name': 'id', 'type': 'old', 'original_type': 'bigint(20)', 'filterable': True,
                   'features': [{'feature_type': 'vector', 'config': {'dimension': 1024, 'model_name': 'local'}}]}]
        result = PLATFORM.merge_index_schema(current, source)
        self.assertEqual(result[0]['type'], 'integer')
        self.assertEqual(result[0]['original_type'], 'BIGINT')
        self.assertTrue(result[0]['filterable'])
        self.assertEqual(result[1], current[1])
        self.assertNotIn('dimension', result[0]['features'][0]['config'])
        self.assertFalse(current[0]['filterable'])

    def test_embedding_references_are_names_and_install_time_tokens(self):
        configs = PLATFORM.load(ROOT / 'tools/assets/indices.json')
        count = 0
        for config in configs.values():
            default = config['index_config'].get('default_embedding_model')
            self.assertFalse(default and default.isdigit())
            for prop in config['schema_definition']:
                for feature in prop.get('features') or []:
                    if feature['feature_type'] == 'vector':
                        token = feature['config']['embedding_model']
                        self.assertIn(token, config['embedding_models'])
                        self.assertFalse(token.isdigit()); count += 1
        self.assertGreater(count, 0)

    def test_skill_runtime_dependencies_and_read_only_templates(self):
        for skill in PLATFORM.load(ROOT / 'tools/assets/skills.json'):
            directory = ROOT / skill['directory']
            deps = PLATFORM.load(directory / 'references/dependencies.json')
            self.assertTrue(deps['read_only'])
            for query in PLATFORM.load(directory / 'queries/queries.json'):
                self.assertTrue(query['cypher'].startswith('MATCH '))
                self.assertEqual(set(re.findall(r'\$([A-Za-z_][A-Za-z0-9_]*)', query['cypher'])), set(query['parameters']))
                self.assertNotRegex(query['cypher'], r'(?i)\b(CREATE|MERGE|DELETE|SET|REMOVE|DROP|ALTER)\b')
            self.assertFalse((directory / 'scripts/check_contract.py').exists())

    def test_embedding_binding_uses_configured_target_default_without_changing_it(self):
        class FakeState:
            value = {'map': {}}
            save = staticmethod(lambda: None)
        models = [{'model_id': 'new-id', 'model_name': 'target-default'}]
        calls = []
        def request(method, path, body=None):
            calls.append(method)
            return {'model_name': 'target-default'} if '/get_default?' in path else {'data': models}
        with patch.dict(os.environ, {'BKN_SAMPLE_EMBEDDING': '', 'EMBEDDING_MODEL_NAME': ''}), patch.object(PLATFORM, 'api', side_effect=request):
            state = FakeState(); PLATFORM.bind_embedding_models(state)
        self.assertEqual(set(state.value['map'].values()), {'new-id'})
        self.assertTrue(calls and all(method == 'GET' for method in calls))

    def test_logic_binding_requiredness_is_part_of_business_semantics(self):
        original = [{'name': 'forecast', 'parameters': [{'name': 'quantity', 'value_from': 'input', 'required': True}]}]
        imported = [{'name': 'forecast', 'parameters': [{'name': 'quantity', 'value_from': 'input', 'required': True, 'comment': '', 'if_system_generate': False}],
                     'index_features': [{'available': False}], 'condition_operations': []}]
        self.assertEqual(PLATFORM.property_semantics(original), PLATFORM.property_semantics(imported))
        imported[0]['parameters'][0]['required'] = False
        self.assertNotEqual(PLATFORM.property_semantics(original), PLATFORM.property_semantics(imported))


if __name__ == '__main__':
    unittest.main()
