"""Run with the ecommerce-admin virtualenv, from a sibling checkout."""
import gzip
import json
import sys
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT.parent / 'ecommerce-admin'))
from sqlalchemy import text, select
from fastapi.testclient import TestClient
from app.config import load_settings
from app.demo import initialize_demo
from app.migrations import migrate
from app.main import create_app
from app import after_sales_schemas as schemas
from progress import attach_progress


def check(tmp):
    cfg = tmp / 'test.toml'
    cfg.write_text('[auth]\nenabled=false\n[database]\ndriver="sqlite"\npath="test.db"')
    settings = load_settings(cfg, env={})
    initialize_demo(settings)
    migrate(settings)
    app = create_app(replace(settings, sample_mode=True))
    service = app.state.after_sales
    db = service.s.db
    attach_progress(db)
    sample = ROOT / 'samples/ecommerce-ops-zh-cn'
    schema = json.loads((sample / 'db/schema.json').read_bytes())
    sys.path.insert(0, str(sample / 'db'))
    from database import decode
    from app.service import digest

    def seed(table):
        spec = schema['tables'][table]
        with gzip.open(sample / 'data' / spec['file']) as data:
            for line in data:
                yield dict(zip([c['Field'] for c in spec['columns']], map(decode, json.loads(line)), strict=True))

    assert {r['case_id']: r['case_version'] for r in seed('after_sales_case_progress')} == {
        r['case_id']: digest(r) for r in seed('after_sales_cases')}
    ddl = schema['tables']['after_sales_case_progress']['ddl'].split(' ENGINE=')[0]
    with db.transaction() as conn:
        conn.execute(text(ddl))
        conn.execute(text('UPDATE orders SET actual_amount=12000 WHERE order_id=2'))
        conn.execute(text('UPDATE payments SET payment_amount=12000 WHERE order_id=2'))
    with TestClient(app) as client:
        created = client.post('/api/resources/after_sales_cases', json={'data': {
            'order_id': 2, 'business_type': 'return_refund', 'requested_amount': '12000',
            'requested_at': datetime.now(timezone.utc).isoformat(), 'reason': 'P0 demo'}})
        assert created.status_code == 201, created.text
        row = created.json()
        case_id = int(row['case_id'])
        path = f'/api/sample/after-sales/{case_id}/'
        result = client.post(path + 'receive', json={'expected_version': row['_version']})
        assert result.json()['status'] == 'received'

    def progress():
        with db.engine.connect() as conn:
            return conn.execute(text('SELECT * FROM after_sales_case_progress WHERE case_id=:id'), {'id': case_id}).mappings().one()

    routes = {'followups': ('followup', schemas.Followup),
              'finance-reviews': ('finance_review', schemas.FinanceReview),
              'refund-reconciliations': ('refund_reconciliation', schemas.Reconciliation),
              'escalations': ('escalation', schemas.Escalation)}

    def local_call(path, body=None, submission_id=None):
        if path.startswith('/handling-records/'):
            return service.result(path.split('/')[-1])
        if path == f'/{case_id}/handling-records?page_size=100':
            return service.history(case_id, 1, 100, None)
        if path.startswith('/escalations/'):
            return service.review(path.split('/')[2], schemas.SupervisorReview(**body), submission_id or uuid4().hex)
        kind, model = routes[path.split('/')[-1]]
        return service.register(case_id, kind, model(**body), submission_id or uuid4().hex)

    functions = json.loads((sample / 'tools/assets/functions.json').read_bytes())
    scope = {}
    exec(next(f['function_input']['code'] for f in functions if f['name'] == 'aftersales_collaboration_workflow'), scope)
    scope['call'] = local_call
    due = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()
    original = progress()['case_version']
    for count, op in enumerate(['followup', 'finance', 'reconcile', 'escalate', 'return', 'evidence', 'approve'], 1):
        p = progress()
        event = {k: 'test' for k in scope['FIELDS'][op]}
        event.update(operation=op, submission_id=uuid4().hex, case_id=case_id, expected_case_version=original,
                     expected_task_id=p['task_id'], expected_task_version=str(p['task_version']),
                     due_at=due, next_due_at=due, conclusion='need_evidence' if op == 'finance' else 'pending_evidence')
        response = scope['handler'](event)
        p = progress()
        assert response['readback_verified'] and p['latest_record_id'] == response['record_id']
        assert p['record_count'] == count and p['case_version'] == original
        if op == 'return':
            try:
                scope['handler'](event)
            except ValueError:
                assert progress()['record_count'] == count
            else:
                raise AssertionError('stale task accepted')
    assert p['task_status'] == 'reviewed' and p['task_version'] == 4
    with db.engine.begin() as conn:
        conn.execute(text("""CREATE TRIGGER fail_progress BEFORE UPDATE ON after_sales_case_progress
                             BEGIN SELECT RAISE(ABORT, 'injected failure'); END"""))
    from sqlalchemy.exc import IntegrityError
    try:
        scope['handler'](dict(operation='followup', case_id=case_id, expected_case_version=original,
                              verification_result='ok', opinion='rollback', next_step='check'))
    except IntegrityError as exc:
        assert 'injected failure' in str(exc)
    else:
        raise AssertionError('expected progress failure')
    assert progress() == p
    with db.engine.connect() as conn:
        assert len(conn.execute(select(service.records)).all()) == 7
    with db.transaction() as conn:
        conn.execute(text('DROP TRIGGER fail_progress'))
    with TestClient(app) as client:
        result = client.post(path + 'refund', json={'expected_version': original})
        assert result.json()['status'] == 'completed'
        latest = client.get('/api/resources/after_sales_cases/' + row['_key']).json()['record']
        assert progress()['case_version'] == latest['_version'] != original
        assert progress()['record_count'] == 7
        assert latest['status'] == 'completed' and float(latest['refund_amount']) == 12000
        with db.engine.connect() as conn:
            assert conn.scalar(text('SELECT refund_at FROM payments WHERE order_id=2')) is None
    db.engine.dispose()


if __name__ == '__main__':
    with TemporaryDirectory() as folder:
        check(Path(folder))
    print('Seven actions, stale-version rejection and transaction rollback verified')
