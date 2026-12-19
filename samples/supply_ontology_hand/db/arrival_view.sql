CREATE OR REPLACE SQL SECURITY INVOKER VIEW sh_arrival_watch AS
-- MariaDB checks global privileges on JSON_TABLE aliases in CREATE VIEW.
-- Materialize one BOM calculation, then expand its array in blocks of 100.
WITH RECURSIVE
snapshot AS (
 SELECT sh_material_alerts(DATE(UTC_TIMESTAMP()+INTERVAL 8 HOUR)) AS payload LIMIT 1
), batches(first_idx, n, payload) AS (
 SELECT 0, JSON_LENGTH(payload), payload FROM snapshot
 UNION ALL SELECT first_idx+100, n, payload FROM batches WHERE first_idx+100<n
), offsets(idx) AS (
 SELECT 0 UNION ALL SELECT idx+1 FROM offsets WHERE idx<99
), elements AS (
 SELECT JSON_EXTRACT(payload,CONCAT('$[',first_idx+idx,']')) AS item
 FROM batches JOIN offsets ON first_idx+idx<n
 LIMIT 18446744073709551615
), alerts AS (
 SELECT JSON_VALUE(item,'$.fid') AS fid, JSON_VALUE(item,'$.code') AS code,
        JSON_VALUE(item,'$.need') AS need_date, JSON_VALUE(item,'$.stage') AS stage,
        CAST(JSON_VALUE(item,'$.pending') AS DECIMAL(30,9)) AS pending,
        CAST(JSON_VALUE(item,'$.gap') AS DECIMAL(30,9)) AS gap_qty,
        JSON_VALUE(item,'$.reason') AS reason, CAST(JSON_VALUE(item,'$.days_left') AS SIGNED) AS days_left
 FROM elements
), positioned AS (
 SELECT j.*, f.billno AS bill, f.material_number AS product,
        ROW_NUMBER() OVER (PARTITION BY j.fid,j.stage ORDER BY j.need_date,j.code) AS priority,
        COUNT(*) OVER (PARTITION BY j.fid,j.stage) AS gaps
 FROM alerts j JOIN erp_mds_forecast f ON BINARY f.id=BINARY j.fid
)
SELECT CONCAT(fid,':',stage) AS alert_id,stage,fid,bill,product,code,need_date,CAST(gap_qty AS CHAR(40)) AS gap_qty,gaps,days_left,reason,
 CONCAT(bill,' / ',product,' / ',code,IF(gap_qty>0,' 缺 ',' 待收 '),TRIM(TRAILING '.' FROM TRIM(TRAILING '0' FROM CAST(IF(gap_qty>0,gap_qty,pending) AS CHAR))),
 '，',need_date,' 用料，',reason,'，共 ',gaps,' 项') AS finding
FROM positioned WHERE priority=1
