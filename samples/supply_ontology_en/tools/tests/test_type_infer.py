from load_sample_data import infer_column_type


def test_infer_int():
    assert infer_column_type(["1", "2", "3"]) in ("INTEGER", "BIGINT")


def test_infer_float():
    assert infer_column_type(["1.5", "2.0", ""]) == "FLOAT"


def test_infer_date():
    assert infer_column_type(["2026-01-01", "2026-02-03"]) in ("DATE", "TIMESTAMP", "TEXT")


def test_infer_text_fallback():
    assert infer_column_type(["A", "B1", 'English']) == "TEXT"


def test_mysql_type_map():
    from load_sample_data import sql_type_for

    assert "BIGINT" in sql_type_for("BIGINT", "mysql").upper() or "INT" in sql_type_for("BIGINT", "mysql").upper()
    assert sql_type_for("TEXT", "mysql") in ("TEXT", "LONGTEXT")


def test_quote_ident_by_engine():
    from load_sample_data import quote_ident

    assert quote_ident("my_table", "postgres") == '"my_table"'
    assert quote_ident("my_table", "sqlite") == '"my_table"'
    assert quote_ident("my_table", "mysql") == "`my_table`"


def test_sql_type_for_all_engines():
    from load_sample_data import sql_type_for

    assert sql_type_for("BIGINT", "postgres") == "BIGINT"
    assert sql_type_for("BIGINT", "sqlite") == "INTEGER"
    assert sql_type_for("FLOAT", "postgres") == "DOUBLE PRECISION"
    assert sql_type_for("TIMESTAMP", "mysql") == "DATETIME"


def test_explicit_schema_keeps_numeric_looking_identifiers_as_varchar():
    from load_sample_data import column_schema

    assert column_schema("customer_entity", "contact_phone", ["13800138000"], "mysql") == (
        "contact_phone", "VARCHAR(32)"
    )
    assert column_schema("erp_material", "material_code", ["10001"], "mysql") == (
        "material_code", "VARCHAR(64)"
    )


def test_explicit_schema_uses_decimal_for_prices_and_quantities():
    from load_sample_data import column_schema

    assert column_schema("erp_material", "material_standard_price", ["0"], "mysql") == (
        "material_standard_price", "DECIMAL(18,6)"
    )
    assert column_schema("erp_purchase_order", "qty", ["0"], "mysql") == (
        "qty", "DECIMAL(18,6)"
    )


def test_sample_action_and_relation_keys_keep_the_model_string_type():
    from load_sample_data import column_schema

    columns = {
        "erp_real_time_inventory": ("id",),
        "erp_production_work_order": ("entry_id",),
        "erp_purchase_request": ("entry_id",),
        "erp_purchase_order": ("entry_id", "srcbillentryid"),
    }
    for engine in ("mysql", "postgres", "sqlite"):
        for table, names in columns.items():
            for name in names:
                assert column_schema(table, name, ["0001", "42"], engine) == (name, "VARCHAR(64)")


def test_secondary_identifiers_and_inventory_purchase_quantity_use_business_types():
    from load_sample_data import column_schema

    identifiers = {
        "erp_material_bom": ("alt_group_no",),
        "erp_production_work_order": ("id",),
        "erp_purchase_order": ("id", "srcbillid"),
        "erp_purchase_request": ("id", "srcbillid", "srcbillentryid"),
        "sales_order": ("customer_id",),
    }
    for table, columns in identifiers.items():
        for column in columns:
            assert column_schema(table, column, ["0001", "2"], "mysql") == (column, "VARCHAR(64)")
    assert column_schema("erp_real_time_inventory", "purchase_qty", ["", "1.250000"], "mysql") == (
        "purchase_qty", "DECIMAL(18,6)"
    )
