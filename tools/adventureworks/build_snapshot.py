"""Rebuild the AdventureWorks sample's data files from a plain-text PostgreSQL dump of the date-shifted source.

The source is Microsoft's AdventureWorks sample database (MIT License) with every business date moved 546 days
forward, so that its last business day is 2026-12-29; no other value is changed. The dump is not kept in the
repository. https://github.com/sh00tg0a1/adventureworks-date-shifted publishes 58 of the tables as CSV files.

    python tools/adventureworks/build_snapshot.py <dump.sql.gz> [--out samples/adventureworks-zh-cn]

Writes data/*.jsonl.gz, db/tables.sql and dataset.lock. The same dump always gives the same bytes.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BUSINESS_DATE = "2026-12-29"
SHIFT_DAYS = 546
# Payment card data stays out of the package, although Microsoft made the numbers up.
OMITTED_TABLES = {"password"}  # sign-in password hashes
OMITTED = {("credit_card", "card_number"), ("sales_order_header", "credit_card_approval_code")}
# The dump leaves out generated columns. These tables have a date in their key; the text key replaces it.
RECORD_KEYS = {
    "employee_department_history": ("business_entity_id", "start_date", "department_id", "shift_id"),
    "employee_pay_history": ("business_entity_id", "rate_change_date"),
    "product_cost_history": ("product_id", "start_date"),
    "product_list_price_history": ("product_id", "start_date"),
    "sales_person_quota_history": ("business_entity_id", "quota_date"),
    "sales_territory_history": ("business_entity_id", "start_date", "territory_id"),
}
# {table: {column: (expression, type, comment)}} computed by the database from the row itself.
COMPUTED = {"work_order": {
    "late_days": ("GREATEST(DATEDIFF(`end_date`,`due_date`),0)", "INT", "逾期天数。完工日期晚于到期日期的天数，按期为 0"),
    "delivery_status": ("IF(`end_date`>`due_date`,'逾期完工','按期完工')", "VARCHAR(20)", "交付状态：按期完工、逾期完工"),
}}
# Table notes that would no longer be true of the packaged data.
NOTES = {"product": ("finished_goods_flag 为真的", "“是否可销售”为“是”的"),
         "credit_card": ("卡号是微软编的示例号码。", "只有卡种和到期时间，不含卡号。")}
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", "b": "\b", "f": "\f", "v": "\v"}
FLAGS = {"t": "是", "f": "否", None: None}


def unescape(value: str):
    if value == "\\N":
        return None
    return re.sub(r"\\(.)", lambda m: ESCAPES.get(m[1], m[1]), value) if "\\" in value else value


def read_dump(path: Path):
    """``(columns, comments, keys, rows)``: the dump's tables by bare name."""
    columns, comments, keys, rows = {}, {}, {}, {}
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8", newline="\n") as source:
        table = None
        for line in source:
            if line.startswith("CREATE TABLE "):
                table = line.split()[2].split(".")[-1]
                columns[table] = {}
                for body in source:
                    if body.startswith(");"):
                        break
                    found = re.match(r"    (\w+) (.+?)(?: GENERATED.*| NOT NULL)?,?$", body.rstrip("\n"))
                    if found:
                        columns[table][found[1]] = (found[2], "NOT NULL" in body)
            elif line.startswith("COMMENT ON "):
                found = re.match(r"COMMENT ON (?:TABLE|COLUMN) \w+\.(\w+)(?:\.(\w+))? IS '(.*)';$", line.rstrip("\n"))
                if found:
                    comments[(found[1], found[2])] = found[3].replace("''", "'")
            elif line.startswith("ALTER TABLE ONLY "):
                table = line.split()[3].split(".")[-1]
            elif "PRIMARY KEY (" in line:
                keys[table] = re.search(r"PRIMARY KEY \((.+?)\)", line)[1].split(", ")
            elif line.startswith("COPY "):
                found = re.match(r"COPY \w+\.(\w+) \((.*?)\) FROM stdin;", line)
                if not found:
                    continue
                names, loaded = found[2].split(", "), []
                for body in source:
                    if body == "\\.\n":
                        break
                    loaded.append(dict(zip(names, map(unescape, body.rstrip("\n").split("\t")))))
                rows[found[1]] = loaded
    return columns, comments, keys, rows


def packed(rows) -> tuple[bytes, int]:
    buffer, count = io.BytesIO(), 0
    with gzip.GzipFile(filename="", mode="wb", fileobj=buffer, compresslevel=9, mtime=0) as target:
        for row in rows:
            target.write((json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
            count += 1
    return buffer.getvalue(), count


def column_type(kind: str, values) -> str:
    if kind == "boolean":
        return "VARCHAR(1)"
    if kind in ("character varying", "text"):
        longest = max((len(v) for v in values if v is not None), default=0)
        size = next((n for n in (20, 60, 120, 250, 500, 1000, 2000, 4000) if n >= longest), None)
        return f"VARCHAR({size})" if size else "MEDIUMTEXT"
    if kind == "numeric":
        whole = max((len(v.lstrip("-").split(".")[0]) for v in values if v is not None), default=1)
        places = max((len(v.partition(".")[2]) for v in values if v is not None), default=0)
        return f"DECIMAL({whole + places + 2},{places})"
    known = {"integer": "INT", "date": "DATE", "time without time zone": "TIME", "timestamp without time zone": "DATETIME"}
    return known.get(kind) or kind.replace("numeric", "DECIMAL")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dump", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "samples/adventureworks-zh-cn")
    args = parser.parse_args()
    columns, comments, keys, rows = read_dump(args.dump)
    lock = {"source": "Microsoft AdventureWorks (MIT License)", "businessDate": BUSINESS_DATE, "dateShiftDays": SHIFT_DAYS,
            "tables": {}}
    ddl = []
    quoted = lambda text: "'" + text.replace("'", "''") + "'"
    for table in sorted(set(rows) - OMITTED_TABLES):
        records = rows[table]
        if table in RECORD_KEYS:
            for row in records:
                row["record_key"] = "-".join(row[part].replace("-", "") for part in RECORD_KEYS[table])
        known = {name: spec for name, spec in columns[table].items() if (table, name) not in OMITTED}
        numeric = lambda name: known[name][0] == "integer"
        records.sort(key=lambda row: [int(row[name]) if numeric(name) else row[name] for name in keys[table]])
        names, lines = list(known), []
        flags = {name for name in names if known[name][0] == "boolean"}
        for name in names:
            kind, required = known[name]
            comment = comments.get((table, name), "")
            if name in flags:
                comment = comment.replace("真", "是").replace("假", "否") + "（是、否）"
            required = required or name in keys[table]
            lines.append(f"  `{name}` {column_type(kind, [r[name] for r in records])}{' NOT NULL' if required else ''}"
                         f" COMMENT {quoted(comment)}")
        for name, (expression, kind, comment) in COMPUTED.get(table, {}).items():
            lines.append(f"  `{name}` {kind} AS ({expression}) STORED COMMENT {quoted(comment)}")
        lines.append("  PRIMARY KEY (" + ",".join(f"`{name}`" for name in keys[table]) + ")")
        lines += [f"  KEY `{name}` (`{name}`)" for name in names if name.endswith("_id") and name != keys[table][0]]
        ddl.append(f"CREATE TABLE `{table}` (\n" + ",\n".join(lines) + "\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4"
                   f" COLLATE=utf8mb4_unicode_ci COMMENT={quoted(comments.get((table, None), '').replace(*NOTES.get(table, ('', ''))))};\n")
        data, count = packed([FLAGS[r[n]] if n in flags else r[n] for n in names] for r in records)
        path = args.out / "data" / f"{table}.jsonl.gz"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        lock["tables"][table] = {"file": path.name, "rows": count, "sha256": hashlib.sha256(data).hexdigest(), "columns": names}
    (args.out / "db").mkdir(parents=True, exist_ok=True)
    (args.out / "db/tables.sql").write_text("\n".join(ddl), encoding="utf-8")
    (args.out / "dataset.lock").write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"tables": len(lock["tables"]), "rows": sum(t["rows"] for t in lock["tables"].values())}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
