# 0.1.31: Date change and alert actions, and object metrics

Based on 0.1.30. The existing business data, objects, relations, functions and the 齐套排产 app are unchanged.

**Date change orders and 5 actions**:

- A new object, 交期变更单 (date change order), backed by a dataset the sample creates; it starts empty. It has one relation to purchase orders (bill number + material) and one to sales orders.
- Two actions, 申请采购改期 and 变更订单承诺交期, submit a new date and a reason. In the sample a request is approved on submission: one date change order is written with the original, requested and approved dates and the reason, and the purchase or sales order is not changed.
- Three actions, 发送销售订单告警邮件, 发送采购订单告警邮件 and 发送库存告警邮件, put an alert together as recipients, subject and body, and only record it in the run result; no mail is sent.
- The 5 actions run two new native functions, 交期变更 and 告警通知, and need no external service.

**Object metrics**: 21 new object metrics (sales orders, purchase orders, stock, production plans); installing creates and publishes them in dependency order. Object metrics need the professional edition or above; a platform without them skips this step. When a Workshop app the sample brings shows these metrics, the installer binds them to this installation's metrics by metric code.

**Database indexes**: loading the database creates 29 indexes on the BOM, demand forecasts, stock, materials, work orders, planned orders, purchase orders, purchase requests, products, sales orders and suppliers, so joins run faster. Tables and data are unchanged.

Existing installations keep their version; changing versions follows the standard uninstall/install flow, which removes sample-owned data and resources. No in-place migration is provided.
