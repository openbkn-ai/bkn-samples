# 0.1.34: Business date, alternate method wording and the open purchase order count

Based on 0.1.33. Business data, objects, relations, actions, functions, Skills and apps are unchanged; only the network description, one property description and two object metric definitions change.

- **Business date**: the network description now gives the business date as 2027-02-25, matching the data, the Skills and the functions' default. It said 2026-08-25, which put "today" and "overdue" six months off. The data snapshot date is removed as well: it did not match the data, which runs up to the business date.
- **Alternate method**: the description of the BOM's 替代方式 (alt_method) now says it is set for a whole alternate group, on the main part's row as well as the alternates', so it does not tell which rows are alternates. An alternate has 替代件 (alt_part) set to "√" and 优先级 (alt_priority) above 0; a row with priority 0 and no alt_part mark is the main part. Filtering alternates by this field used to drop the main parts too.
- **未完结采购订单数** (po_open_count) follows the Skill's in-transit rule: purchase order lines whose close and termination statuses are both 正常 and that are not fully received. The termination status condition is new. On the sample data the result goes from 535 lines (352 orders) to 517 lines (337 orders); the metric counts order lines. Two new analysis dimensions, material code and expected delivery date, let it be counted by material and filtered to overdue lines. The base metric 采购订单数 (po_count) exposes the same two dimensions; its values are unchanged.

The control tower's metric cards still count by purchase date; the 未完结采购订单 card follows the new rule and no longer counts terminated lines.

Existing installations keep their version; changing versions follows the standard uninstall/install flow, which removes sample-owned data and resources. No in-place migration is provided.
