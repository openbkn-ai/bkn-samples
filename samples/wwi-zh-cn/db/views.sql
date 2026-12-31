-- Business date 2026-12-29. Demand counts as current when ordered within the 90 days before it,
-- on 2026-10-01 or later; earlier unpicked orders are the backlog.

CREATE OR REPLACE SQL SECURITY INVOKER VIEW `stock_item_supply` AS
SELECT s.*,
       h.quantity_on_hand, h.reorder_level, h.target_stock_level, h.bin_location, h.last_cost_price,
       CAST(COALESCE(d.open_all, 0) AS SIGNED) AS open_demand_qty,
       CAST(COALESCE(d.open_90, 0) AS SIGNED) AS effective_demand_qty,
       CAST(COALESCE(d.open_all, 0) - COALESCE(d.open_90, 0) AS SIGNED) AS stale_demand_qty,
       CAST(COALESCE(d.orders_90, 0) AS SIGNED) AS effective_order_count,
       CAST(CEIL(GREATEST(COALESCE(d.open_90, 0) - h.quantity_on_hand, 0) / s.quantity_per_outer) AS SIGNED) AS suggested_outers,
       CASE WHEN COALESCE(d.open_90, 0) > h.quantity_on_hand THEN '缺货'
            WHEN h.quantity_on_hand < h.reorder_level THEN '低于再订货点'
            ELSE '正常' END AS supply_status
FROM stock_items s
JOIN stock_item_holdings h ON h.stock_item_id = s.stock_item_id
LEFT JOIN (
  SELECT l.stock_item_id,
         SUM(l.quantity - l.picked_quantity) AS open_all,
         SUM(IF(o.order_date >= '2026-10-01', l.quantity - l.picked_quantity, 0)) AS open_90,
         COUNT(DISTINCT IF(o.order_date >= '2026-10-01', l.order_id, NULL)) AS orders_90
  FROM order_lines l
  JOIN orders o ON o.order_id = l.order_id
  WHERE l.line_status = '未拣完'
  GROUP BY l.stock_item_id
) d ON d.stock_item_id = s.stock_item_id;

CREATE OR REPLACE SQL SECURITY INVOKER VIEW `customer_backlog` AS
SELECT CONCAT(l.stock_item_id, '-', o.customer_id) AS backlog_key,
       l.stock_item_id, s.stock_item_name, o.customer_id, c.customer_name,
       CAST(COUNT(*) AS SIGNED) AS backlog_lines,
       CAST(SUM(l.quantity - l.picked_quantity) AS SIGNED) AS backlog_qty,
       MIN(o.order_date) AS first_order_date,
       MAX(o.order_date) AS last_order_date
FROM order_lines l
JOIN orders o ON o.order_id = l.order_id
JOIN stock_items s ON s.stock_item_id = l.stock_item_id
JOIN customers c ON c.customer_id = o.customer_id
WHERE l.line_status = '未拣完' AND o.order_date < '2026-10-01'
GROUP BY l.stock_item_id, s.stock_item_name, o.customer_id, c.customer_name;
