"""Keep the sample read model in the business transaction, including rollback."""
from sqlalchemy import event, select, text
from app.service import digest


def attach_progress(db):
    cases = db.table('after_sales_cases')
    records = db.metadata.tables['after_sales_handling_records']
    tasks = db.metadata.tables['after_sales_escalations']

    @event.listens_for(db.engine, 'after_execute')
    def maintain(conn, statement, multiparams, params, options, result):
        table = getattr(statement, 'table', None)
        if not getattr(statement, 'is_dml', False):
            return
        if table is records and statement.is_insert:
            # Every successful registration and review ends with this insert.
            record_id = result.inserted_primary_key[0]
            case_id = conn.scalar(select(records.c.case_id).where(records.c.record_id == record_id))
            task = conn.execute(select(tasks).where(tasks.c.case_id == case_id).order_by(
                tasks.c.active_case_id.desc(), tasks.c.created_at.desc(),
                tasks.c.escalation_id.desc()).limit(1)).mappings().first() or {}
            values = {k: task.get(k) for k in ('assignee_id', 'due_at', 'next_assignee_id',
                                               'next_due_at', 'proposed_handling')}
            values.update(case_id=case_id, task_id=task.get('escalation_id'),
                          task_status=task.get('status', 'no_task'), task_version=task.get('version'),
                          record_id=record_id)
            changed = conn.execute(text("""
                UPDATE after_sales_case_progress SET record_count=record_count+1,
                    latest_record_id=:record_id, task_id=:task_id, task_status=:task_status,
                    task_version=:task_version, assignee_id=:assignee_id, due_at=:due_at,
                    next_assignee_id=:next_assignee_id, next_due_at=:next_due_at,
                    proposed_handling=:proposed_handling WHERE case_id=:case_id
            """), values)
            if changed.rowcount != 1:
                raise RuntimeError('Missing sample case progress')
        elif table is cases:
            # Generic admin writes can also edit a case. Reconcile this small
            # sample on case writes only, never on reads or unrelated changes.
            versions = dict(conn.execute(text(
                'SELECT case_id, case_version FROM after_sales_case_progress')).all())
            for row in conn.execute(select(cases)).mappings():
                key = row['case_id']
                version = digest(row)
                old = versions.pop(key, None)
                if old == version:
                    continue
                sql = ('UPDATE after_sales_case_progress SET case_version=:v WHERE case_id=:k'
                       if old else 'INSERT INTO after_sales_case_progress (case_id,case_version) VALUES (:k,:v)')
                conn.execute(text(sql), {'k': key, 'v': version})
            for key in versions:
                conn.execute(text('DELETE FROM after_sales_case_progress WHERE case_id=:k'), {'k': key})
