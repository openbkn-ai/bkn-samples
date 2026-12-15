"""Load and check the small locked fixture in this sample's MariaDB database."""
import csv
import hashlib
import json
import os
import sys
from pathlib import Path
from decimal import Decimal


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = "team-planning"


def require(condition, message):
    if not condition:
        raise ValueError(message)


schema=json.loads((ROOT/'db/schema.json').read_text())
def fixture():
    lock = json.loads((ROOT / "dataset.lock").read_text())
    require(set(lock["files"]) == {t+'.csv' for t in schema}, "invalid data inventory")
    rows = {}
    for name, digest in lock["files"].items():
        path = ROOT / "data" / name
        require("sha256:" + hashlib.sha256(path.read_bytes()).hexdigest() == digest, "data digest mismatch")
        with path.open() as source:
            rows[name] = list(csv.DictReader(source))
    return rows, hashlib.sha256((ROOT / "dataset.lock").read_bytes()).hexdigest()


def connection():
    import pymysql

    require(os.environ["MYSQL_DATABASE"] == "team_planning", "unexpected database")
    require(os.environ.get("BKN_SAMPLE_ID", SAMPLE) == SAMPLE, "unexpected sample")
    options = dict(user=os.environ["MYSQL_USER"], password=os.environ.get("MYSQL_PASSWORD", ""),
                   database="team_planning", charset="utf8mb4")
    if os.environ.get("MYSQL_UNIX_SOCKET"):
        options["unix_socket"] = os.environ["MYSQL_UNIX_SOCKET"]
    else:
        options.update(host=os.environ["MYSQL_HOST"], port=int(os.environ.get("MYSQL_PORT", "3306")))
    return pymysql.connect(**options)


def verify(conn, digest):
    with conn.cursor() as q:
        q.execute("SELECT sample_version,status,data_digest FROM bkn_sample_meta WHERE sample_id=%s", (SAMPLE,))
        require(q.fetchone() == (os.environ["BKN_SAMPLE_VERSION"], "ready", digest), "database identity is not ready")
        for table,items in fixture()[0].items():
            q.execute("SELECT COUNT(*) FROM "+table[:-4])
            require(q.fetchone()[0]==len(items),"count differs "+table)
        q.execute("SELECT SUM(risky) FROM tp_task")
        require(q.fetchone()[0]==8,"risk count differs")
    print(json.dumps({"ok":True,"tables":len(schema)}))


def main():
    rows, digest = fixture()
    with connection() as conn:
        if sys.argv[1] == "init":
            with conn.cursor() as q:
                q.execute("SHOW TABLES")
                existing = q.fetchall()
                if not existing:
                    q.execute("CREATE TABLE bkn_sample_meta (sample_id VARCHAR(32) PRIMARY KEY, sample_version VARCHAR(32), status VARCHAR(16), data_digest VARCHAR(64))")
                    for name,columns in schema.items():
                        definition=",".join(k+" "+v for k,v in columns.items())
                        q.execute("CREATE TABLE "+name+" ("+definition+", PRIMARY KEY ("+next(iter(columns))+"))")
                        q.executemany("INSERT INTO "+name+" VALUES ("+",".join(["%s"]*len(columns))+")", [tuple(row[k] for k in columns) for row in rows[name+".csv"]])
                    q.execute("INSERT INTO bkn_sample_meta VALUES (%s,%s,'ready',%s)", (SAMPLE, os.environ["BKN_SAMPLE_VERSION"], digest))
                    conn.commit()
                # An existing database is only read and verified, never cleared or overwritten.
        elif sys.argv[1] != "verify":
            raise ValueError("expected init or verify")
        verify(conn, digest)


if __name__ == "__main__":
    main()
