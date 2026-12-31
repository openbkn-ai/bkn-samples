-- Figures the network and the app read ready-made. The data never changes after loading, so they are tables.
-- Business date 2026-12-29: later purchase orders are left out, and products no longer sold are not short.

CREATE TABLE `product_supply` (
  PRIMARY KEY (`product_id`), KEY `product_subcategory_id` (`product_subcategory_id`), KEY `product_model_id` (`product_model_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci AS
SELECT p.*,
       COALESCE(c.name, '零件') AS category_name,
       COALESCE(s.name, '未分小类') AS subcategory_name,
       CAST(COALESCE(i.stock, 0) AS SIGNED) AS stock_qty,
       CASE WHEN p.sell_end_date <= '2026-12-29' THEN '已停售'
            WHEN COALESCE(i.stock, 0) < p.reorder_point THEN '低于再订货点'
            WHEN COALESCE(i.stock, 0) < p.safety_stock_level THEN '低于安全库存'
            ELSE '正常' END AS supply_status,
       CAST(IF(p.sell_end_date <= '2026-12-29', 0, GREATEST(p.safety_stock_level - COALESCE(i.stock, 0), 0)) AS SIGNED) AS shortage_qty,
       CAST(COALESCE(o.qty, 0) AS SIGNED) AS sales_qty_ytd,
       CAST(COALESCE(o.amount, 0) AS DECIMAL(18,2)) AS sales_amount_ytd,
       CAST(COALESCE(w.orders, 0) AS SIGNED) AS work_order_count_ytd,
       CAST(COALESCE(w.late, 0) AS SIGNED) AS late_work_order_count_ytd,
       CAST(100 * w.late / w.orders AS DECIMAL(6,2)) AS late_rate_ytd
FROM product p
LEFT JOIN product_subcategory s ON s.product_subcategory_id = p.product_subcategory_id
LEFT JOIN product_category c ON c.product_category_id = s.product_category_id
LEFT JOIN (SELECT product_id, SUM(quantity) AS stock FROM product_inventory GROUP BY product_id) i ON i.product_id = p.product_id
LEFT JOIN (SELECT d.product_id, SUM(d.order_qty) AS qty, SUM(d.line_total) AS amount
           FROM sales_order_detail d JOIN sales_order_header h ON h.sales_order_id = d.sales_order_id
           WHERE h.order_date >= '2026-01-01' GROUP BY d.product_id) o ON o.product_id = p.product_id
LEFT JOIN (SELECT product_id, COUNT(*) AS orders, SUM(late_days > 0) AS late
           FROM work_order WHERE due_date >= '2026-01-01' GROUP BY product_id) w ON w.product_id = p.product_id;

CREATE TABLE `vendor_quality` (
  PRIMARY KEY (`business_entity_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci AS
SELECT v.*,
       CAST(COALESCE(q.orders, 0) AS SIGNED) AS purchase_order_count_ytd,
       CAST(COALESCE(q.amount, 0) AS DECIMAL(18,2)) AS purchase_amount_ytd,
       CAST(COALESCE(q.received, 0) AS SIGNED) AS received_qty_ytd,
       CAST(COALESCE(q.rejected, 0) AS SIGNED) AS rejected_qty_ytd,
       CAST(100 * q.rejected / NULLIF(q.received, 0) AS DECIMAL(6,2)) AS reject_rate_ytd,
       CAST(100 * q.rejected_before / NULLIF(q.received_before, 0) AS DECIMAL(6,2)) AS reject_rate_before,
       q.last_order AS last_order_date,
       CASE WHEN COALESCE(q.received, 0) = 0 THEN '今年无收货'
            WHEN 100 * q.rejected / q.received >= 5 THEN '拒收率偏高'
            ELSE '正常' END AS quality_status
FROM vendor v
LEFT JOIN (SELECT h.vendor_id, MAX(h.order_date) AS last_order,
                  COUNT(DISTINCT IF(h.order_date >= '2026-01-01', h.purchase_order_id, NULL)) AS orders,
                  SUM(IF(h.order_date >= '2026-01-01', d.line_total, 0)) AS amount,
                  SUM(IF(h.order_date >= '2026-01-01', d.received_qty, 0)) AS received,
                  SUM(IF(h.order_date >= '2026-01-01', d.rejected_qty, 0)) AS rejected,
                  SUM(IF(h.order_date < '2026-01-01', d.received_qty, 0)) AS received_before,
                  SUM(IF(h.order_date < '2026-01-01', d.rejected_qty, 0)) AS rejected_before
           FROM purchase_order_header h JOIN purchase_order_detail d ON d.purchase_order_id = h.purchase_order_id
           WHERE h.order_date <= '2026-12-29' GROUP BY h.vendor_id) q ON q.vendor_id = v.business_entity_id;

CREATE TABLE `monthly_sales` (
  PRIMARY KEY (`sales_key`), KEY `territory_id` (`territory_id`), KEY `product_category_id` (`product_category_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci AS
SELECT CONCAT(h.month_no, '-', IF(h.online_order_flag = '是', 'web', 'store'), '-', h.territory_id, '-', s.product_category_id) AS sales_key,
       CAST(CONCAT(LEFT(h.month_no, 4), '-', RIGHT(h.month_no, 2), '-01') AS DATE) AS month_start,
       IF(h.online_order_flag = '是', '网上', '门店') AS channel,
       h.territory_id, t.name AS territory_name, s.product_category_id, c.name AS category_name,
       CAST(COUNT(*) AS SIGNED) AS order_line_count,
       CAST(SUM(d.order_qty) AS SIGNED) AS order_qty,
       CAST(SUM(d.line_total) AS DECIMAL(18,2)) AS sales_amount
FROM sales_order_detail d
JOIN (SELECT sales_order_id, online_order_flag, territory_id,
             CAST(YEAR(order_date) * 100 + MONTH(order_date) AS CHAR(6)) AS month_no FROM sales_order_header) h
  ON h.sales_order_id = d.sales_order_id
JOIN product p ON p.product_id = d.product_id
JOIN product_subcategory s ON s.product_subcategory_id = p.product_subcategory_id
JOIN product_category c ON c.product_category_id = s.product_category_id
JOIN sales_territory t ON t.territory_id = h.territory_id
GROUP BY h.month_no, h.online_order_flag, h.territory_id, t.name, s.product_category_id, c.name;

CREATE TABLE `monthly_production` (
  PRIMARY KEY (`production_key`), KEY `product_subcategory_id` (`product_subcategory_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci AS
SELECT CONCAT(w.month_no, '-', COALESCE(p.product_subcategory_id, 0)) AS production_key,
       CAST(CONCAT(LEFT(w.month_no, 4), '-', RIGHT(w.month_no, 2), '-01') AS DATE) AS month_start,
       p.product_subcategory_id, COALESCE(s.name, '未分小类') AS subcategory_name,
       CAST(COUNT(*) AS SIGNED) AS work_order_count,
       CAST(SUM(w.late_days > 0) AS SIGNED) AS late_count,
       CAST(SUM(w.late_days) AS SIGNED) AS late_days_total,
       CAST(SUM(w.order_qty) AS SIGNED) AS order_qty,
       CAST(SUM(w.scrapped_qty) AS SIGNED) AS scrapped_qty
FROM (SELECT product_id, late_days, order_qty, scrapped_qty,
             CAST(YEAR(due_date) * 100 + MONTH(due_date) AS CHAR(6)) AS month_no FROM work_order) w
JOIN product p ON p.product_id = w.product_id
LEFT JOIN product_subcategory s ON s.product_subcategory_id = p.product_subcategory_id
GROUP BY w.month_no, p.product_subcategory_id, s.name;

CREATE TABLE `annual_summary` (
  PRIMARY KEY (`year`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci AS
SELECT s.year, CAST(CONCAT(s.year, '-01-01') AS DATE) AS year_start,
       s.sales_amount, s.store_sales, s.online_sales,
       CAST(100 * (s.to_october - b.to_october) / b.to_october AS DECIMAL(8,1)) AS comparable_growth,
       w.work_order_count, w.late_count,
       CAST(100 * w.late_count / w.work_order_count AS DECIMAL(6,1)) AS late_rate,
       CAST(w.late_days / NULLIF(w.late_count, 0) AS DECIMAL(6,1)) AS average_late_days,
       CAST(100 * w.scrapped / w.planned AS DECIMAL(6,2)) AS scrap_rate,
       p.purchase_amount, p.received_qty, p.rejected_qty,
       CAST(100 * p.rejected_qty / NULLIF(p.received_qty, 0) AS DECIMAL(6,1)) AS reject_rate
FROM (SELECT CAST(YEAR(month_start) AS SIGNED) AS year, SUM(sales_amount) AS sales_amount,
             SUM(IF(channel = '门店', sales_amount, 0)) AS store_sales, SUM(IF(channel = '网上', sales_amount, 0)) AS online_sales,
             SUM(IF(MONTH(month_start) <= 10, sales_amount, 0)) AS to_october
      FROM monthly_sales GROUP BY YEAR(month_start)) s
LEFT JOIN (SELECT YEAR(month_start) + 1 AS year, SUM(IF(MONTH(month_start) <= 10, sales_amount, 0)) AS to_october
           FROM monthly_sales WHERE month_start >= '2024-01-01' GROUP BY YEAR(month_start)) b ON b.year = s.year
LEFT JOIN (SELECT YEAR(month_start) AS year, CAST(SUM(work_order_count) AS SIGNED) AS work_order_count, CAST(SUM(late_count) AS SIGNED) AS late_count,
                  SUM(late_days_total) AS late_days, SUM(order_qty) AS planned, SUM(scrapped_qty) AS scrapped
           FROM monthly_production GROUP BY YEAR(month_start)) w ON w.year = s.year
LEFT JOIN (SELECT YEAR(h.order_date) AS year, CAST(SUM(d.line_total) AS DECIMAL(18,2)) AS purchase_amount,
                  CAST(SUM(d.received_qty) AS SIGNED) AS received_qty, CAST(SUM(d.rejected_qty) AS SIGNED) AS rejected_qty
           FROM purchase_order_header h JOIN purchase_order_detail d ON d.purchase_order_id = h.purchase_order_id
           WHERE h.order_date <= '2026-12-29' GROUP BY YEAR(h.order_date)) p ON p.year = s.year;
