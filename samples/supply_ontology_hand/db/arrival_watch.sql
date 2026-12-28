CREATE OR REPLACE FUNCTION sh_material_alerts(as_day DATE) RETURNS LONGTEXT
READS SQL DATA SQL SECURITY INVOKER
BEGIN
  DECLARE saved_sort_length BIGINT UNSIGNED DEFAULT @@session.max_sort_length;
  DECLARE done INT DEFAULT 0;
  DECLARE bill,prev_bill,fid,item,prev_item,kind VARCHAR(100);
  DECLARE node,parent_path VARCHAR(512);
  DECLARE due_day,need_day,late_date,overdue,near_date DATE;
  DECLARE in_use,near_qty DECIMAL(30,9);
  DECLARE has_mrp,unreleased,has_pr,has_po INT;
  DECLARE stage_name,why VARCHAR(120);
  DECLARE ratio_value,demand,used_qty,stock,po_qty,shortage DECIMAL(30,9);
  DECLARE depth,lead_days,prior_order,is_parent INT;
  DECLARE make_map MEDIUMBLOB;
  DECLARE result LONGTEXT DEFAULT '[';
  DECLARE positions CURSOR FOR
    WITH RECURSIVE
    open_rows AS (
      SELECT f.id AS ref,f.billno AS doc,f.material_number AS product,DATE(f.startdate) AS due,f.qty AS units,0 AS prior_flag
      FROM erp_mds_forecast f WHERE f.closestatus_title<>'已关闭' AND f.qty>0
       AND NOT EXISTS (SELECT 1 FROM erp_production_work_order w WHERE w.sourcebillnumber=f.billno
                       AND w.material_number=f.material_number AND w.taskstatus_title IN ('开工','部分完工'))
    ), batches AS (
      SELECT * FROM open_rows
      UNION ALL
      SELECT CONCAT('sales-',f.product),f.doc,f.product,DATE('1900-01-01'),SUM(s.signing_quantity-s.shipping_quantity),1
        FROM (SELECT DISTINCT doc,product FROM open_rows) f JOIN sales_order s ON s.product_code=f.product
       WHERE s.signing_quantity>s.shipping_quantity GROUP BY f.doc,f.product
    ), parts AS (
      SELECT bom_material_code,bom_level,parent_material_code,material_code,standard_usage,alt_priority,alt_part, ROW_NUMBER() OVER (PARTITION BY bom_material_code,bom_level,parent_material_code ORDER BY seq_no) AS ordinal,
             COUNT(*) OVER (PARTITION BY bom_material_code,bom_level,parent_material_code) AS copies
        FROM erp_material_bom b
    ), edges AS (
      SELECT b.bom_material_code AS root,b.bom_level AS lvl,b.parent_material_code AS parent,
             b.material_code AS child,SUM(b.standard_usage) AS ratio
        FROM parts b JOIN (SELECT bom_material_code,bom_level,material_code,COUNT(*) AS n
                         FROM erp_material_bom GROUP BY 1,2,3) p
          ON p.bom_material_code=b.bom_material_code AND p.bom_level=b.bom_level-1 AND p.material_code=b.parent_material_code
       WHERE b.ordinal*p.n<=b.copies AND COALESCE(b.alt_priority,0)=0 AND COALESCE(b.alt_part,'')<>'√'
       GROUP BY 1,2,3,4
    ), tree AS (
      -- The parent route is a prefix. Carry its character count instead of a second 512-character path.
      SELECT doc,ref,product,due,prior_flag,0 AS lvl,product AS code,CAST(units AS DECIMAL(30,9)) AS factor,
             CAST(ref AS CHAR(512)) AS route,0 AS parent_len,due AS need
        FROM batches
      UNION ALL
      SELECT t.doc,t.ref,t.product,t.due,t.prior_flag,t.lvl+1,e.child,e.ratio,
             CONCAT(t.route,'/',e.child),CHAR_LENGTH(t.route),
             DATE_SUB(t.need,INTERVAL (m.product_fixedleadtime+IF(t.lvl=0,1,0)) DAY)
        FROM tree t JOIN edges e ON e.root=t.product AND e.parent=t.code AND e.lvl=t.lvl+1
        JOIN erp_material m ON m.material_code=t.code
       WHERE (t.lvl=0 OR m.materialattr IN ('自制','委外') OR t.prior_flag=1)
         AND m.product_fixedleadtime BETWEEN 1 AND 365
    ), ordered AS (
      SELECT t.*,MAX(t.lvl) OVER (PARTITION BY t.code) AS last_level
      FROM tree t
    )
    SELECT t.doc,t.ref,t.due,t.prior_flag,t.code,t.lvl,t.factor,t.route,LEFT(t.route,t.parent_len),t.need,
           m.materialattr,m.purchase_fixedleadtime,
           EXISTS(SELECT 1 FROM erp_material_bom b WHERE b.bom_material_code=t.product
             AND b.parent_material_code=t.code AND b.bom_level=t.lvl+1 AND COALESCE(b.alt_priority,0)=0) AS parent_item
      FROM ordered t JOIN erp_material m ON m.material_code=t.code
     ORDER BY t.doc,t.last_level,t.code,t.prior_flag DESC,t.need,t.ref,t.route;
  DECLARE CONTINUE HANDLER FOR NOT FOUND SET done=1;
  DECLARE EXIT HANDLER FOR SQLEXCEPTION
  BEGIN
    SET SESSION max_sort_length=saved_sort_length;
    DO RELEASE_LOCK('sh_material_alerts_daily');
    RESIGNAL;
  END;
  -- An interactive recheck can overlap the daily check on a small demo server.
  IF COALESCE(GET_LOCK('sh_material_alerts_daily',20),0)<>1 THEN
    SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Material check is busy; retry without clearing risks';
  END IF;
  -- Allow packed sort keys for the entire 512-character utf8mb4 route.
  SET SESSION max_sort_length=GREATEST(saved_sort_length,2048);
  OPEN positions;
  SET SESSION max_sort_length=saved_sort_length;
  scan_rows: LOOP
    FETCH positions INTO bill,fid,due_day,prior_order,item,depth,ratio_value,node,parent_path,need_day,kind,lead_days,is_parent;
    IF done THEN LEAVE scan_rows; END IF;
    IF NOT (bill <=> prev_bill) THEN
      SET make_map=COLUMN_CREATE('init',0),prev_bill=bill,prev_item=NULL;
    END IF;
    IF depth=0 THEN SET demand=ratio_value;
    ELSE
      SET demand=ratio_value*COLUMN_GET(make_map,parent_path AS DECIMAL(30,9));
      IF demand IS NULL THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Check BOM ordering or parent lead time'; END IF;
    END IF;
    SET shortage=demand,in_use=0,near_date=NULL,late_date=NULL,overdue=NULL;
    IF demand>0 AND (depth>0 OR prior_order=1) THEN
      IF NOT (item <=> prev_item) THEN
        SELECT GREATEST(0,COALESCE(SUM(available_inventory_qty),0)) INTO stock
          FROM erp_real_time_inventory WHERE material_code=item AND stock_status='可用';
        SET used_qty=0,prev_item=item;
      END IF;
      SET po_qty=0,late_date=NULL,overdue=NULL,near_date=NULL,near_qty=0;
      IF stock-used_qty<demand AND prior_order=0 THEN
        SELECT COALESCE(SUM(IF(DATE(deliverdate) BETWEEN as_day AND need_day,qty-COALESCE(actqty,0),0)),0),
               MIN(IF(DATE(deliverdate)>need_day,DATE(deliverdate),NULL)),
               MAX(IF(DATE(deliverdate)<as_day,DATE(deliverdate),NULL)),
               MIN(IF(DATE(deliverdate) BETWEEN as_day AND LEAST(need_day,as_day+INTERVAL 2 DAY),DATE(deliverdate),NULL)),
               COALESCE(SUM(IF(DATE(deliverdate) BETWEEN as_day AND LEAST(need_day,as_day+INTERVAL 2 DAY),qty-COALESCE(actqty,0),0)),0)
          INTO po_qty,late_date,overdue,near_date,near_qty
          FROM erp_purchase_order WHERE material_number=item AND rowclosestatus_title='正常'
           AND rowterminatestatus_title='正常' AND qty>COALESCE(actqty,0);
      END IF;
      SET shortage=GREATEST(0,demand-GREATEST(0,stock+po_qty-used_qty));
      SET in_use=LEAST(GREATEST(0,demand-GREATEST(0,stock-used_qty)),GREATEST(0,near_qty-GREATEST(0,used_qty-stock)));
      SET used_qty=used_qty+demand-shortage;
    END IF;
    IF depth=0 OR (is_parent AND (kind IN ('自制','委外') OR prior_order=1)) THEN
      SET make_map=COLUMN_ADD(make_map,node,shortage AS DECIMAL(30,9));
    ELSEIF prior_order=0 AND kind IN ('外购','委外') AND (in_use>0 OR shortage>0) THEN
      -- Only evidence from this bill and material can establish a PR or PO link.
      SELECT COUNT(m.billno),COALESCE(MAX(m.closestatus_title='正常' AND m.dropstatus_title IN ('未投放','部分投放')),0),
             COUNT(r.entry_id),COUNT(o.entry_id)
        INTO has_mrp,unreleased,has_pr,has_po
        FROM erp_mrp_plan_order m
        LEFT JOIN erp_purchase_request r ON r.srcbillnumber=m.billno AND r.material_number=item
          AND r.rowterminatestatus_title='正常'
        LEFT JOIN erp_purchase_order o ON o.srcbillnumber=r.billno AND o.srcbillentryid=r.entry_id
          AND o.material_number=item AND o.rowterminatestatus_title='正常'
        WHERE m.rootdemandbillno=bill AND m.materialplanid_number=item AND m.materialattr_title='外购';
      SET stage_name=CASE WHEN shortage=0 THEN 'po'
            WHEN unreleased THEN 'mrp'
            WHEN has_mrp>0 AND has_pr=0 THEN 'pr'
            WHEN has_pr>0 AND has_po=0 THEN 'order'
            ELSE 'po' END;
      IF stage_name='po' AND in_use=0 AND late_date IS NULL AND overdue IS NULL AND lead_days IS NOT NULL
         AND DATEDIFF(need_day,as_day)>GREATEST(0,lead_days) THEN ITERATE scan_rows; END IF;
      SET why=CASE WHEN stage_name='mrp' THEN '外购计划待投放'
           WHEN stage_name='pr' THEN '未查到关联采购申请'
           WHEN stage_name='order' THEN '采购申请未查到有效订单'
           WHEN shortage=0 THEN CONCAT('临近承诺日 ',near_date,'，待收货')
           WHEN need_day<as_day THEN '已过用料日'
           WHEN overdue IS NOT NULL THEN CONCAT('同料逾期未收齐 ',overdue)
           WHEN late_date IS NOT NULL THEN CONCAT('同料晚到 ',late_date)
           WHEN has_mrp=0 THEN '未匹配计划，核查补购'
           WHEN lead_days IS NULL THEN '采购周期待核实'
           WHEN po_qty>0 THEN '按期到货量不足' ELSE '采购供给待核实' END;
      SET result=CONCAT(result,IF(result='[','',','),JSON_OBJECT('fid',fid,'code',item,'need',need_day,
        'gap',shortage,'pending',in_use,'due',due_day,'days_left',DATEDIFF(need_day,as_day),
        'stage',stage_name,'reason',why));
    END IF;
  END LOOP;
  CLOSE positions;
  DO RELEASE_LOCK('sh_material_alerts_daily');
  RETURN CONCAT(result,']');
END
