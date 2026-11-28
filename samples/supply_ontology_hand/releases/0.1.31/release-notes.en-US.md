# 0.1.31: The supply chain control tower app comes with the sample

Based on 0.1.30. The existing business data, objects, relations, functions and the 齐套排产 app are unchanged.

**Control tower app**: a new Workshop app, 供应链决策智能控制塔, with 8 pages for the risk overview, the supply-demand chain, order delivery countdowns and delay ripple simulation, and 4 chat assistants. The pages draw with 6 custom components; their packages are in `workshop/components/` and are uploaded into the app on installation. The app needs the enterprise edition (Workshop); on a platform without Workshop the sample installs without it.

**Date change orders and 5 actions**:

- A new object, 交期变更单 (date change order), backed by a dataset the sample creates; it starts empty. It has one relation to purchase orders (bill number + material) and one to sales orders.
- Two actions, 申请采购改期 and 变更订单承诺交期, submit a new date and a reason. In the sample a request is approved on submission: one date change order is written with the original, requested and approved dates and the reason, and the purchase or sales order is not changed. The control tower's order countdown recalculates with the approved date.
- Three actions, 发送销售订单告警邮件, 发送采购订单告警邮件 and 发送库存告警邮件, put an alert together as recipients, subject and body, and only record it in the run result; no mail is sent.
- The 5 actions run two new native functions, 交期变更 and 告警通知, and need no external service.

**Object metrics**: 21 new object metrics (sales orders, purchase orders, stock, production plans), shown by the control tower's metric cards. Installing creates and publishes them in dependency order; the platform gives each metric a new ID, and the installer binds the app's metrics to this installation's by metric code. Object metrics need the professional edition or above; a platform without them skips this step. Because the app shows metrics, the version needs a sample service supporting `sample.workshop-metrics`; a service without it rejects the version before downloading.

**Database indexes**: loading the database creates 29 indexes on the BOM, demand forecasts, stock, materials, work orders, planned orders, purchase orders, purchase requests, products, sales orders and suppliers, so the control tower's and the functions' joins run faster. Tables and data are unchanged.

Existing installations keep their version; changing versions follows the standard uninstall/install flow, which removes sample-owned data and resources. No in-place migration is provided.
