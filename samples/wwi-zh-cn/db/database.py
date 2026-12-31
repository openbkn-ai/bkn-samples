"""Load and verify the WWI snapshot with the installer's scoped database account."""

import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = "wwi-zh-cn"
VIEWS = ("stock_item_supply", "customer_backlog")
BATCH = 2000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def snapshot():
    """``(tables, digest)`` of the packaged data, after checking every file against the lock."""
    raw = (ROOT / "dataset.lock").read_bytes()
    lock = json.loads(raw)
    for spec in [*lock["tables"].values(), *lock["datasets"].values()]:
        data = (ROOT / "data" / spec["file"]).read_bytes()
        require(hashlib.sha256(data).hexdigest() == spec["sha256"], "snapshot file differs: " + spec["file"])
    return lock["tables"], hashlib.sha256(raw).hexdigest()


def definitions(name):
    """``{table or view: statement}`` from one of the SQL files next to this script."""
    text = re.sub(r"^--.*\n", "", (ROOT / "db" / name).read_text(encoding="utf-8"), flags=re.M)
    statements = [part.strip() for part in re.split(r";\n", text) if part.strip()]
    return {re.search(r"(?:TABLE|VIEW) `(\w+)`", statement)[1]: statement for statement in statements}


def connect():
    import pymysql
    options = dict(user=os.environ["MYSQL_USER"], password=os.environ["MYSQL_PASSWORD"],
                   database=os.environ["MYSQL_DATABASE"], charset="utf8mb4",
                   connect_timeout=15, read_timeout=180, write_timeout=180)
    if os.environ.get("MYSQL_UNIX_SOCKET"):
        options["unix_socket"] = os.environ["MYSQL_UNIX_SOCKET"]
    else:
        options.update(host=os.environ["MYSQL_HOST"], port=int(os.environ["MYSQL_PORT"]))
    return pymysql.connect(**options)


def count(cursor, table):
    cursor.execute(f"SELECT COUNT(*) FROM `{table}`")
    return cursor.fetchone()[0]


def load_table(connection, cursor, table, spec):
    statement = (f"INSERT INTO `{table}` (" + ",".join(f"`{name}`" for name in spec["columns"]) + ") VALUES ("
                 + ",".join(["%s"] * len(spec["columns"])) + ")")
    batch = []
    with gzip.open(ROOT / "data" / spec["file"], "rt", encoding="utf-8") as source:
        for line in source:
            batch.append(json.loads(line))
            if len(batch) == BATCH:
                cursor.executemany(statement, batch)
                batch.clear()
        if batch:
            cursor.executemany(statement, batch)
    connection.commit()


def verify(cursor, tables):
    for table, spec in tables.items():
        require(count(cursor, table) == spec["rows"], "row count differs: " + table)
        cursor.execute("SELECT " + ",".join(f"`{name}`" for name in spec["columns"]) + f" FROM `{table}` LIMIT 0")
    # The two views feed the purchasing pages; an empty one means their status columns are broken.
    cursor.execute("SELECT COUNT(*), SUM(supply_status = '缺货'), SUM(suggested_outers) FROM stock_item_supply")
    items, short, outers = cursor.fetchone()
    require(items == tables["stock_items"]["rows"] and short > 0 and outers > 0, "stock_item_supply is incomplete")
    require(count(cursor, "customer_backlog") > 0, "customer_backlog is empty")
    return {"shortItems": int(short), "suggestedOuters": int(outers)}


def main():
    mode = sys.argv[1]
    require(mode in ("init", "verify"), "expected init or verify")
    require(os.environ.get("BKN_SAMPLE_ID") == SAMPLE, "sample identity differs")
    version = os.environ["BKN_SAMPLE_VERSION"]
    tables, digest = snapshot()
    with connect() as connection, connection.cursor() as cursor:
        cursor.execute("SHOW TABLES")
        existing = {row[0] for row in cursor.fetchall()}
        if mode == "init" and not existing:
            cursor.execute("CREATE TABLE bkn_sample_meta (sample_id VARCHAR(64) PRIMARY KEY, sample_version VARCHAR(32),"
                           " status VARCHAR(16), data_digest VARCHAR(64))")
            cursor.execute("INSERT INTO bkn_sample_meta VALUES (%s, %s, 'loading', %s)", (SAMPLE, version, digest))
            connection.commit()
            existing = {"bkn_sample_meta"}
        require("bkn_sample_meta" in existing, "database is not owned by this sample")
        cursor.execute("SELECT sample_version, status, data_digest FROM bkn_sample_meta WHERE sample_id = %s", (SAMPLE,))
        owner = cursor.fetchone()
        require(owner is not None and owner[0] == version and owner[2] == digest, "database is not owned by this package")
        if mode == "init" and owner[1] != "ready":
            require(existing <= set(tables) | set(VIEWS) | {"bkn_sample_meta"}, "unexpected tables in the sample database")
            created = definitions("tables.sql")
            for table, spec in tables.items():
                if table in existing:
                    if count(cursor, table) == spec["rows"]:
                        continue
                    # A table this package was still loading when it was interrupted.
                    cursor.execute(f"DROP TABLE `{table}`")
                cursor.execute(created[table])
                load_table(connection, cursor, table, spec)
            for statement in definitions("views.sql").values():
                cursor.execute(statement)
            figures = verify(cursor, tables)
            cursor.execute("UPDATE bkn_sample_meta SET status = 'ready' WHERE sample_id = %s", (SAMPLE,))
            connection.commit()
        else:
            require(owner[1] == "ready", "snapshot loading is incomplete")
            figures = verify(cursor, tables)
    print(json.dumps({"ok": True, "tables": len(tables), "views": len(VIEWS),
                      "records": sum(spec["rows"] for spec in tables.values()), "dataDigest": digest, **figures}))


if __name__ == "__main__":
    main()
