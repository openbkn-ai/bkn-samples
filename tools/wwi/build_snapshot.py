"""Rebuild the WWI sample's data files from a plain-text PostgreSQL dump of the date-shifted source.

The source is Microsoft's Wide World Importers sample database (MIT License) with every date moved
3,864 days forward, so that its last business day is 2026-12-29; no other value is changed. The dump
is not kept in the repository. Only the columns the knowledge network maps are taken.

    python tools/wwi/build_snapshot.py <dump.sql.gz> [--out samples/wwi-zh-cn]

Writes data/*.jsonl.gz, data/datasets/*.jsonl.gz, db/tables.sql and dataset.lock. The same dump always gives the same bytes.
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
SHIFT_DAYS = 3864
# A Workshop page reads at most 5,000 rows of a source, so purchase orders start here.
PURCHASES_SINCE = "2025-07-01"
# Object types whose rows live elsewhere: datasets the actions write, and a view.
DATASETS = ("purchase_order", "purchase_order_line", "backlog_confirmation")
VIEWS = {"stock_item_supply": "stock_items", "customer_backlog": None}
STATUS = {"orders": "order_status", "order_lines": "line_status"}
ESCAPES = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", "b": "\b", "f": "\f", "v": "\v"}
# Confirmations are written for the demonstration: the backlog counts are the source's, the replies are made up.
# item, customer, lines, quantity, still needed (None: no reply yet), created, due, replied, remark
CONFIRMATIONS = [
    (193, 83, 3, 672, 0, "2026-12-21", "2026-12-28", "2026-12-23", "客户已改用其他规格"),
    (193, 123, 3, 624, 120, "2026-12-21", "2026-12-28", "2026-12-24", "只保留一季度用量"),
    (86, 143, 4, 420, 0, "2026-12-22", "2026-12-29", "2026-12-24", "款式已停售"),
    (98, 176, 4, 360, 0, "2026-12-22", "2026-12-29", "2026-12-25", "订单重复，客户同意取消"),
    (78, 592, 4, 396, 36, "2026-12-22", "2026-12-29", "2026-12-25", "只补三箱"),
    (77, 413, 3, 348, 0, "2026-12-23", "2026-12-30", "2026-12-25", "款式已停售"),
    (184, 475, 2, 500, 500, "2026-12-23", "2026-12-30", "2026-12-28", "仓库搬迁仍要用"),
    (204, 906, 4, 370, 0, "2026-12-23", "2026-12-30", "2026-12-28", "已从别处采购"),
    (193, 409, 3, 648, None, "2026-12-24", "2026-12-31", None, ""),
    (86, 553, 4, 420, None, "2026-12-24", "2026-12-31", None, ""),
    (98, 898, 4, 336, None, "2026-12-24", "2026-12-31", None, ""),
    (77, 64, 5, 444, None, "2026-12-25", "2027-01-04", None, ""),
    (184, 102, 2, 450, None, "2026-12-25", "2027-01-04", None, ""),
    (204, 407, 4, 350, None, "2026-12-25", "2027-01-04", None, ""),
]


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
                    # The archive tables a comment points to are not part of the sample.
                    comments[(found[1], found[2])] = re.sub(r"过去的读数[^。]*_archive[^。]*。", "", found[3].replace("''", "'"))
            elif line.startswith("ALTER TABLE ONLY "):
                table = line.split()[3].split(".")[-1]
            elif "PRIMARY KEY (" in line:
                keys[table] = re.search(r"PRIMARY KEY \((\w+)\)", line)[1]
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


def mapped(sample: Path) -> dict[str, list[str]]:
    """``{table: [column]}`` the network's object types read, in their order."""
    tables = {}
    for path in sorted((sample / "kn/object_types").glob("*.bkn")):
        if path.stem in DATASETS:
            continue
        text = path.read_text(encoding="utf-8")
        table = re.search(r"^\| resource \| \S+ \| (\w+) \|$", text, re.M)[1]
        if table == "customer_backlog":
            continue
        fields = re.findall(r"^\| \w+ \| [^|]* \| \w+ \| [^|]* \| (\w+) \|$", text, re.M)
        tables.setdefault(VIEWS.get(table, table), []).extend(fields)
    return tables


def packed(rows) -> tuple[bytes, int]:
    buffer, count = io.BytesIO(), 0
    with gzip.GzipFile(filename="", mode="wb", fileobj=buffer, compresslevel=9, mtime=0) as target:
        for row in rows:
            target.write((json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode())
            count += 1
    return buffer.getvalue(), count


def column_type(kind: str, values) -> str:
    kind = kind.lower()
    if kind == "boolean":
        return "VARCHAR(1)"
    if kind.startswith(("character varying", "text")):
        longest = max((len(v) for v in values if v is not None), default=0)
        return f"VARCHAR({next(n for n in (20, 60, 120, 250, 500, 1000, 2000, 4000) if n >= longest)})"
    if kind.startswith("timestamp"):
        return "DATETIME" if all(v is None or "." not in v for v in values) else "DATETIME(6)"
    return {"integer": "INT", "bigint": "BIGINT", "smallint": "INT", "date": "DATE"}.get(kind) or kind.replace("numeric", "DECIMAL")


def purchases(rows):
    items = {r["stock_item_id"]: r for r in rows["stock_items"]}
    suppliers = {r["supplier_id"]: r for r in rows["suppliers"]}
    number = lambda key: f"PO{int(key):05d}"
    kept = {r["purchase_order_id"]: r for r in rows["purchase_orders"] if r["order_date"] >= PURCHASES_SINCE}
    status = lambda finalized: "已完成" if finalized == "t" else "待到货"
    lines, totals = [], {key: [0, 0.0] for key in kept}
    for row in sorted(rows["purchase_order_lines"], key=lambda r: int(r["purchase_order_line_id"])):
        order = row["purchase_order_id"]
        if order not in kept:
            continue
        totals[order][0] += 1
        price = float(row["expected_unit_price_per_outer"])
        amount = round(int(row["ordered_outers"]) * price, 2)
        totals[order][1] = round(totals[order][1] + amount, 2)
        lines.append({"line_no": f"{number(order)}-{totals[order][0]}", "po_no": number(order), "stock_item_id": int(row["stock_item_id"]),
                      "ordered_outers": int(row["ordered_outers"]), "received_outers": int(row["received_outers"]),
                      "unit_price_per_outer": price, "line_amount": amount, "line_status": status(row["is_order_line_finalized"]),
                      "change_reason": "", "package_type_id": int(items[row["stock_item_id"]]["outer_package_id"])})
    orders = []
    for key, row in sorted(kept.items(), key=lambda pair: int(pair[0])):
        supplier = suppliers[row["supplier_id"]]
        orders.append({"po_no": number(key), "supplier_id": int(row["supplier_id"]), "order_date": row["order_date"],
                       "expected_delivery_date": row["expected_delivery_date"], "po_status": status(row["is_order_finalized"]),
                       "supplier_reference": row["supplier_reference"] or "", "line_count": totals[key][0], "total_amount": totals[key][1],
                       "remark": "", "updated_at": "", "purchase_order_id": int(key),
                       "delivery_method_id": int(supplier["delivery_method_id"]),
                       "contact_person_id": int(supplier["primary_contact_person_id"])})
    return orders, lines


def confirmations():
    for index, (item, customer, lines, quantity, needed, created, due, replied, remark) in enumerate(CONFIRMATIONS, 1):
        reply = "尚未答复" if needed is None else "不再需要" if needed == 0 else "全部仍需要" if needed == quantity else "部分需要"
        yield {"confirm_no": f"BC{index:04d}", "stock_item_id": item, "customer_id": customer, "backlog_lines": lines,
               "backlog_qty": quantity, "confirm_status": "待答复" if needed is None else "已答复", "customer_reply": reply,
               "confirmed_qty": needed or 0, "created_date": created, "due_date": due, "reply_date": replied,
               "remark": remark, "updated_at": ""}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("dump", type=Path)
    parser.add_argument("--out", type=Path, default=ROOT / "samples/wwi-zh-cn")
    args = parser.parse_args()
    columns, comments, keys, rows = read_dump(args.dump)
    lock = {"source": "Microsoft Wide World Importers (MIT License)", "businessDate": BUSINESS_DATE, "dateShiftDays": SHIFT_DAYS,
            "tables": {}, "datasets": {}}
    ddl = []

    def write(name: str, records) -> dict:
        data, count = packed(records)
        path = args.out / "data" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return {"file": name, "rows": count, "sha256": hashlib.sha256(data).hexdigest()}

    tables = mapped(args.out)
    for table in sorted(tables):
        key, known = keys[table], columns[table]
        # Views add fields of their own; the status columns are computed by the table.
        names = [n for n in known if n in set(tables[table]) | {key} and n != STATUS.get(table)]
        ordered = sorted(rows[table], key=lambda r: int(r[key]))
        flags = {n for n in names if known[n][0] == "boolean"}
        lines = []
        for name in names:
            kind, required = known[name]
            comment = comments.get((table, name), "") + ("（是、否）" if name in flags else "")
            lines.append(f"  `{name}` {column_type(kind, [r[name] for r in ordered])}{' NOT NULL' if required else ''}"
                         f" COMMENT '{comment.replace(chr(39), chr(39) * 2)}'")
        indexes = [n for n in names if n.endswith("_id") and n != key]
        if table in STATUS:
            label = "订单状态" if table == "orders" else "订单行状态"
            lines.append(f"  `{STATUS[table]}` VARCHAR(20) AS (IF(`picking_completed_when` IS NULL,'未拣完','已拣完')) STORED"
                         f" COMMENT '{label}：未拣完、已拣完'")
            indexes.append(STATUS[table])
        lines.append(f"  PRIMARY KEY (`{key}`)")
        lines += [f"  KEY `{n}` (`{n}`)" for n in indexes]
        ddl.append(f"CREATE TABLE `{table}` (\n" + ",\n".join(lines) + "\n) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci"
                   f" COMMENT='{comments.get((table, None), '').replace(chr(39), chr(39) * 2)}';\n")
        flag = {"t": "是", "f": "否", None: None}
        lock["tables"][table] = {**write(f"{table}.jsonl.gz", ([flag[r[n]] if n in flags else r[n] for n in names] for r in ordered)),
                                 "columns": names}
    orders, order_lines = purchases(rows)
    for name, records in (("purchase_order", orders), ("purchase_order_line", order_lines), ("backlog_confirmation", confirmations())):
        lock["datasets"][name] = write(f"datasets/{name}.jsonl.gz", records)
    (args.out / "db/tables.sql").write_text("\n".join(ddl), encoding="utf-8")
    (args.out / "dataset.lock").write_text(json.dumps(lock, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"tables": len(lock["tables"]), "rows": sum(t["rows"] for t in lock["tables"].values()),
                      "datasets": {k: v["rows"] for k, v in lock["datasets"].items()}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
