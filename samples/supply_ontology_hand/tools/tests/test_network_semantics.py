"""The network and property descriptions agents read agree with the data, the functions and the Skills."""
import csv
import json
import re
from pathlib import Path

from fn import DEFAULT_BUSINESS_DATE

PACKAGE = Path(__file__).resolve().parents[2]
KN = json.loads((PACKAGE / "kn" / f"{PACKAGE.name}.json").read_text(encoding="utf-8"))


def rows(name):
    with (PACKAGE / "data" / f"{name}.csv").open(newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def test_network_states_the_business_date_of_the_data_functions_and_skills():
    # Purchase orders are created up to and including the business date, never after it.
    assert max(row["createtime"][:10] for row in rows("erp_purchase_order")) == DEFAULT_BUSINESS_DATE
    for skill in ("pmc-supply-planning", "procurement-follow-up"):
        assert f"业务日期 {DEFAULT_BUSINESS_DATE}" in (PACKAGE / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
    assert f"业务日期为 {DEFAULT_BUSINESS_DATE}" in KN["comment"]
    assert set(re.findall(r"\d{4}-\d{2}-\d{2}", KN["comment"])) == {DEFAULT_BUSINESS_DATE}


def test_bom_alternate_method_is_not_read_as_an_alternate_part():
    """替代方式 is filled on every row of an alternate group, its main part included; 替代件 and 优先级 tell the alternates."""
    bom = next(item for item in KN["object_types"] if item["id"].endswith("_bom"))
    comment = next(p["comment"] for p in bom["data_properties"] if p["name"] == "alt_method")
    assert "主料" in comment and "alt_part" in comment and "alt_priority" in comment
    bom_rows = rows("erp_material_bom")
    assert any(row["alt_method"] and row["alt_priority"] == "0" and not row["alt_part"] for row in bom_rows)
    assert all((row["alt_part"] == "√") == (int(row["alt_priority"]) > 0) for row in bom_rows)
