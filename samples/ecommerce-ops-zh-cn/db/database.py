"""Load and verify the frozen typed snapshot using the installer's scoped account."""
import base64
import datetime as dt
import decimal
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = 'ecommerce-ops-zh-cn'
DATABASE = 'ecommerce_ops_cn'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def decode(value):
    if not isinstance(value, dict):
        return value
    require(len(value) == 1, 'invalid typed value')
    kind, value = next(iter(value.items()))
    casts = {'$decimal': decimal.Decimal, '$date': dt.date.fromisoformat,
             '$datetime': dt.datetime.fromisoformat, '$time': dt.time.fromisoformat,
             '$bytes': base64.b64decode, '$timedelta': lambda x: dt.timedelta(seconds=float(x))}
    require(kind in casts, 'unknown typed value')
    return casts[kind](value)


def encode(value):
    if isinstance(value, decimal.Decimal):
        return {'$decimal': str(value)}
    if isinstance(value, (dt.datetime, dt.date, dt.time)):
        return {'$' + type(value).__name__: value.isoformat()}
    if isinstance(value, dt.timedelta):
        return {'$timedelta': str(value.total_seconds())}
    if isinstance(value, bytes):
        return {'$bytes': base64.b64encode(value).decode()}
    raise TypeError(type(value).__name__)


def quote(name):
    require(bool(re.fullmatch(r'[A-Za-z0-9_]+', name)), 'invalid SQL identifier')
    return '`' + name + '`'


def fixture():
    schema = json.loads((ROOT / 'db/schema.json').read_text(encoding='utf-8'))
    lock = json.loads((ROOT / 'dataset.lock').read_text(encoding='utf-8'))
    require(set(lock['files']) == {t['file'] for t in schema['tables'].values()}, 'snapshot inventory differs')
    for spec in schema['tables'].values():
        path = ROOT / 'data' / spec['file']
        require('sha256:' + hashlib.sha256(path.read_bytes()).hexdigest() == lock['files'][path.name], 'snapshot file digest differs')
    return schema, hashlib.sha256((ROOT / 'dataset.lock').read_bytes()).hexdigest()


def verify_table(cursor, table, spec):
    fields = [c['Field'] for c in spec['columns']]
    order = spec['primary_keys'] or fields
    # Snapshot text keys are byte-ordered. MariaDB's default unicode_ci
    # interleaves uppercase batch IDs with lowercase metadata keys.
    types = {c['Field']: c['Type'].lower() for c in spec['columns']}
    ordering = [('BINARY ' if 'char' in types[field] else '') + quote(field) for field in order]
    cursor.execute('SELECT ' + ','.join(map(quote, fields)) + ' FROM ' + quote(table) + ' ORDER BY ' + ','.join(ordering))
    digest = hashlib.sha256()
    count = 0
    while True:
        rows = cursor.fetchmany(1000)
        if not rows:
            break
        for row in rows:
            digest.update((json.dumps(row, ensure_ascii=False, separators=(',', ':'), default=encode) + '\n').encode())
            count += 1
    require(count == spec['rows'], 'row count differs: ' + table)
    require(digest.hexdigest() == spec['logical_sha256'], 'business data differs: ' + table)


def ordered_views(schema):
    pending = dict(schema['views'])
    while pending:
        before = len(pending)
        for name, spec in list(pending.items()):
            ddl = spec['ddl']
            require('DEFINER=' not in ddl.upper() and 'SQL SECURITY INVOKER' in ddl.upper(),
                    'unsafe view: ' + name)
            if any(quote(other) in ddl for other in pending if other != name):
                continue
            yield name, ddl
            del pending[name]
        require(len(pending) < before, 'cyclic view dependencies')


def verify_progress(q):
    # After the first load, these tables are mutable. Check their invariants
    # instead of requiring the original zero-record fixture on every retry.
    q.execute("""SELECT COUNT(*) FROM after_sales_cases c
        LEFT JOIN after_sales_case_progress p ON p.case_id=c.case_id
        LEFT JOIN after_sales_handling_records r ON r.record_id=p.latest_record_id AND r.case_id=c.case_id
        LEFT JOIN after_sales_escalations t ON t.escalation_id=p.task_id AND t.case_id=c.case_id
        WHERE p.case_id IS NULL
           OR p.record_count<>(SELECT COUNT(*) FROM after_sales_handling_records h WHERE h.case_id=c.case_id)
           OR (p.record_count>0 AND r.record_id IS NULL)
           OR (p.task_id IS NOT NULL AND (t.escalation_id IS NULL OR t.status<>p.task_status
               OR p.task_version IS NULL OR t.version<>p.task_version))
           OR (p.task_id IS NULL AND p.task_status<>'no_task')""")
    require(q.fetchone()[0] == 0, 'after-sales progress differs from business records')
    for table in ('after_sales_case_progress', 'after_sales_handling_records', 'after_sales_escalations'):
        q.execute('SELECT COUNT(*) FROM ' + quote(table) +
                  ' x LEFT JOIN after_sales_cases c ON x.case_id=c.case_id WHERE c.case_id IS NULL')
        require(q.fetchone()[0] == 0, 'orphan rows: ' + table)


def main():
    import pymysql
    mode = sys.argv[1]
    require(mode in ('init', 'verify'), 'expected init or verify')
    require(os.environ.get('BKN_SAMPLE_ID') == SAMPLE and os.environ['MYSQL_DATABASE'] == DATABASE, 'database ownership differs')
    schema, digest = fixture()
    options = dict(user=os.environ['MYSQL_USER'], password=os.environ['MYSQL_PASSWORD'], database=DATABASE,
                   charset='utf8mb4', connect_timeout=15, read_timeout=180, write_timeout=180)
    if os.environ.get('MYSQL_UNIX_SOCKET'):
        options['unix_socket'] = os.environ['MYSQL_UNIX_SOCKET']
    else:
        options.update(host=os.environ['MYSQL_HOST'], port=int(os.environ['MYSQL_PORT']))
    with pymysql.connect(**options) as connection, connection.cursor() as q:
        session = schema['session']; offset = session['utc_offset_seconds']
        sign = '+' if offset >= 0 else '-'; hours, remainder = divmod(abs(offset), 3600)
        q.execute('SET SESSION time_zone=%s', (f'{sign}{hours:02}:{remainder // 60:02}',))
        q.execute('SET SESSION sql_mode=%s', (session['sql_mode'],))
        q.execute('SHOW TABLES')
        existing = {r[0] for r in q.fetchall()}
        if mode == 'init' and not existing:
            q.execute('CREATE TABLE bkn_sample_meta (sample_id VARCHAR(64) PRIMARY KEY,sample_version VARCHAR(32),status VARCHAR(16),data_digest VARCHAR(64))')
            q.execute('INSERT INTO bkn_sample_meta VALUES (%s,%s,%s,%s)', (SAMPLE, os.environ['BKN_SAMPLE_VERSION'], 'loading', digest))
            connection.commit()
        q.execute('SELECT sample_version,status,data_digest FROM bkn_sample_meta WHERE sample_id=%s', (SAMPLE,))
        meta = q.fetchone()
        require(meta is not None and meta[0] == os.environ['BKN_SAMPLE_VERSION'] and meta[2] == digest, 'database is not owned by this package')
        require(mode == 'init' or meta[1] == 'ready', 'snapshot loading incomplete')
        q.execute('SET FOREIGN_KEY_CHECKS=0')
        if mode == 'init' and meta[1] != 'ready':
            q.execute('SHOW TABLES'); existing = {r[0] for r in q.fetchall()}
            require(existing <= set(schema['tables']) | set(schema['views']) | {'bkn_sample_meta'}, 'unexpected tables in owned database')
            for table, spec in schema['tables'].items():
                if table in existing:
                    try:
                        verify_table(q, table, spec)
                        continue
                    except ValueError:
                        # Only a package-owned interrupted load is replaced.
                        q.execute('DELETE FROM ' + quote(table))
                else:
                    q.execute(spec['ddl'])
                columns = [c['Field'] for c in spec['columns'] if 'GENERATED' not in c['Extra'].upper()]
                indices = [i for i, c in enumerate(spec['columns']) if c['Field'] in columns]
                stmt = 'INSERT INTO ' + quote(table) + ' (' + ','.join(map(quote, columns)) + ') VALUES (' + ','.join(['%s'] * len(columns)) + ')'
                batch = []
                with gzip.open(ROOT / 'data' / spec['file'], 'rt', encoding='utf-8') as source:
                    for line in source:
                        row = json.loads(line)
                        batch.append(tuple(decode(row[i]) for i in indices))
                        if len(batch) == 500:
                            q.executemany(stmt, batch); batch.clear()
                    if batch:
                        q.executemany(stmt, batch)
                connection.commit()
                verify_table(q, table, spec)
            for name, ddl in ordered_views(schema):
                if name not in existing:
                    q.execute(ddl)
                q.execute('SELECT * FROM ' + quote(name) + ' LIMIT 0')
            q.execute("UPDATE bkn_sample_meta SET status='ready' WHERE sample_id=%s", (SAMPLE,)); connection.commit()
        for name in schema['views']:
            q.execute('SELECT * FROM ' + quote(name) + ' LIMIT 0')
        for table, spec in schema['tables'].items():
            if meta[1] == 'ready':
                # The commerce service and actions may have changed any business
                # table since the first load, so only its structure is checked.
                q.execute('SELECT ' + ','.join(quote(c['Field']) for c in spec['columns']) + ' FROM ' + quote(table) + ' LIMIT 0')
            else:
                verify_table(q, table, spec)
        verify_progress(q)
        q.execute('SET FOREIGN_KEY_CHECKS=1')
    print(json.dumps({'ok': True, 'tables': len(schema['tables']), 'records': sum(t['rows'] for t in schema['tables'].values()), 'data_digest': digest}))


if __name__ == '__main__':
    main()
