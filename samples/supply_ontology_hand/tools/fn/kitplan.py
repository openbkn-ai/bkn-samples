"""Kit status values and the date helper shared by the kit check (fn.kitrules) and the plan writer."""

from __future__ import annotations

from typing import Any

KIT_COVERED = "齐套"
KIT_SHORT = "缺料"
# Short at the start only by materials whose purchase request, placed now, arrives in time.
KIT_PENDING = "待齐套（需申购）"


def day(value: Any) -> str:
    """Date part of a date or datetime value (``2027-03-01``, ``2027-03-01 08:00:00``, ISO with zone)."""
    text = str(value or "").strip()
    if len(text) < 10 or text[4] != "-" or text[7] != "-":
        raise ValueError(f"不是有效日期：{value!r}")
    return text[:10]


def booking_receipt(row: dict[str, Any], *, replay: bool = False) -> str:
    """Describe the recorded reservation, including its material check at execution time."""
    status = row.get("kit_status")
    if status == "齐套（待下单）":  # Bookings written by earlier versions
        status = KIT_PENDING
    next_step = {
        KIT_PENDING: "请尽快发起采购申请，开工前复核到货和齐套情况。",
        KIT_SHORT: "请核对缺口和到货日期，必要时调整排期。",
        KIT_COVERED: "请在开工前复核实际可用量。",
    }.get(status, "请重新核对物料齐套情况。")
    result = "已执行，未重复创建" if replay else "已写入生产安排台账"
    material = f" · 关键物料 {row['key_material']}" if row.get("key_material") else ""
    return (
        f"{result} {row['plan_id']}。{row['line_code']} · {day(row['planned_start'])} 至 {day(row['planned_finish'])}"
        f" · {row['plan_status']} · 物料状态：{status or '待核对'}{material}。"
        f"{next_step}本次仅登记排产，未下达生产指令。"
    )


__all__ = ["KIT_COVERED", "KIT_PENDING", "KIT_SHORT", "booking_receipt", "day"]
