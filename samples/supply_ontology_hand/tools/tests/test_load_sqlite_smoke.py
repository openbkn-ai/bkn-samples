from pathlib import Path
import yaml
from sqlalchemy import create_engine, text
from load_sample_data import load_all

PACK = Path(__file__).resolve().parents[2]
SAMPLE = PACK / "data"
MAP = PACK / "tools" / "mapping" / "object_table_map.yaml"

def test_load_three_tables_sqlite(tmp_path):
    mapping = yaml.safe_load(MAP.read_text(encoding="utf-8"))
    mapping["load_order"] = ["erp_material", "hd_product_view", "customer_entity"]
    engine = create_engine(f"sqlite:///{tmp_path/'t.db'}")
    cfg = {
        "database": {"engine": "sqlite"},
        "load": {"sample_dir": str(SAMPLE), "mode": "recreate", "on_error": "stop"},
    }
    report = load_all(engine, cfg, mapping)
    assert report["erp_material"] > 0
    assert report["hd_product_view"] > 0
    with engine.connect() as conn:
        n = conn.execute(text("select count(*) from hd_product_view")).scalar()
        assert n == report["hd_product_view"]


def test_load_uses_business_schema_for_identifiers_and_prices(tmp_path):
    mapping = yaml.safe_load(MAP.read_text(encoding="utf-8"))
    mapping["load_order"] = ["erp_material", "customer_entity"]
    engine = create_engine(f"sqlite:///{tmp_path/'typed.db'}")
    cfg = {
        "database": {"engine": "sqlite"},
        "load": {"sample_dir": str(SAMPLE), "mode": "recreate", "on_error": "stop"},
    }

    load_all(engine, cfg, mapping)

    with engine.connect() as conn:
        material = {row[1]: row[2] for row in conn.execute(text("pragma table_info(erp_material)"))}
        customer = {row[1]: row[2] for row in conn.execute(text("pragma table_info(customer_entity)"))}
    assert material["material_code"] == "VARCHAR(64)"
    assert material["material_standard_price"] == "DECIMAL(18,6)"
    assert customer["contact_phone"] == "VARCHAR(32)"


def test_indexes_name_loaded_columns_that_mariadb_can_index(tmp_path):
    import importlib.util
    import re
    loader = importlib.util.spec_from_file_location("load_supply", PACK / "db" / "load_supply.py")
    module = importlib.util.module_from_spec(loader)
    loader.loader.exec_module(module)
    statements = module.index_statements()
    assert len(statements) == 29 and all(s.startswith("CREATE INDEX IF NOT EXISTS idx_perf_") for s in statements)
    tables = sorted({re.search(r" ON (\w+) ", s).group(1) for s in statements})
    mapping = yaml.safe_load(MAP.read_text(encoding="utf-8"))
    mapping["load_order"] = tables
    engine = create_engine(f"sqlite:///{tmp_path/'indexed.db'}")
    cfg = {"database": {"engine": "sqlite"}, "load": {"sample_dir": str(SAMPLE), "mode": "recreate", "on_error": "stop"}}
    load_all(engine, cfg, mapping)
    with engine.begin() as conn:
        for statement in statements:
            conn.execute(text(statement))
    import csv
    from load_sample_data import column_schema
    for statement in statements:
        table, columns = re.search(r" ON (\w+) \(([^)]*)\)", statement).groups()
        with (SAMPLE / f"{table}.csv").open(encoding="utf-8") as handle:
            rows = list(csv.DictReader(handle))
        for column in (c.strip() for c in columns.split(",")):
            # A TEXT column needs a prefix length in MariaDB; every indexed column gets a bounded type there.
            assert column_schema(table, column, [r[column] for r in rows], "mysql")[1] != "TEXT", (table, column)
