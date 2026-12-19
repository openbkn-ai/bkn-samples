-- Run in a disposable MariaDB sample database. No DDL or persistent changes.
START TRANSACTION;
INSERT INTO erp_material(material_code,material_name,materialattr,product_fixedleadtime,purchase_fixedleadtime) VALUES ('QA26-A','演练终端','自制',3,0),('QA26-B','演练自制件','自制',1,0),('QA26-C','演练线束','外购',1,20);
INSERT INTO erp_material_bom(bom_material_code,material_code,parent_material_code,seq_no,bom_level,standard_usage,alt_priority) VALUES ('QA26-A','QA26-A','',1,0,1,0),('QA26-A','QA26-B','QA26-A',2,1,1,0),('QA26-A','QA26-C','QA26-B',3,2,1,0);
INSERT INTO erp_real_time_inventory(id,material_code,available_inventory_qty,stock_status) VALUES ('QA261219A','QA26-C',141,'可用');
INSERT INTO erp_mds_forecast (id,billno,material_number,material_name,startdate,qty,closestatus_title) VALUES ('QA261219A','YCD-QA261219A','QA26-A','车载终端日检验证','2027-01-15',1000,'正常');
INSERT INTO erp_mrp_plan_order (billno,materialplanid_number,materialattr_title,rootdemandbillno,closestatus_title,dropstatus_title) VALUES ('MRP-QA261219A','QA26-C','外购','YCD-QA261219A','正常','未投放');
SELECT COALESCE(GROUP_CONCAT(CONCAT(stage,':',missing,':',pending)), 'clear') INTO @actual
FROM JSON_TABLE(sh_material_alerts('2026-12-19'), '$[*]' COLUMNS(
  fid VARCHAR(64) PATH '$.fid', stage VARCHAR(12) PATH '$.stage', missing INT PATH '$.gap',
  pending INT PATH '$.pending', need_date DATE PATH '$.need'
)) j WHERE fid='QA261219A' AND need_date='2027-01-10';
DELIMITER //
IF @actual <> 'mrp:859:0' THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='arrival check 1 expected mrp:859:0'; END IF//
DELIMITER ;

UPDATE erp_mrp_plan_order SET dropstatus_title='已投放' WHERE billno='MRP-QA261219A';
SELECT COALESCE(GROUP_CONCAT(CONCAT(stage,':',missing,':',pending)), 'clear') INTO @actual
FROM JSON_TABLE(sh_material_alerts('2026-12-19'), '$[*]' COLUMNS(
  fid VARCHAR(64) PATH '$.fid', stage VARCHAR(12) PATH '$.stage', missing INT PATH '$.gap',
  pending INT PATH '$.pending', need_date DATE PATH '$.need'
)) j WHERE fid='QA261219A' AND need_date='2027-01-10';
DELIMITER //
IF @actual <> 'pr:859:0' THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='arrival check 2 expected pr:859:0'; END IF//
DELIMITER ;

INSERT INTO erp_purchase_request (id,entry_id,billno,srcbillnumber,material_number,rowclosestatus_title,rowterminatestatus_title,qty) VALUES ('QA261219A','QA261219A','PR-QA261219A','MRP-QA261219A','QA26-C','正常','正常',859);
SELECT COALESCE(GROUP_CONCAT(CONCAT(stage,':',missing,':',pending)), 'clear') INTO @actual
FROM JSON_TABLE(sh_material_alerts('2026-12-19'), '$[*]' COLUMNS(
  fid VARCHAR(64) PATH '$.fid', stage VARCHAR(12) PATH '$.stage', missing INT PATH '$.gap',
  pending INT PATH '$.pending', need_date DATE PATH '$.need'
)) j WHERE fid='QA261219A' AND need_date='2027-01-10';
DELIMITER //
IF @actual <> 'order:859:0' THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='arrival check 3 expected order:859:0'; END IF//
DELIMITER ;

INSERT INTO erp_purchase_order (id,entry_id,billno,srcbillnumber,srcbillentryid,material_number,qty,actqty,rowclosestatus_title,rowterminatestatus_title,deliverdate) VALUES ('QA261219A','QA261219A','PO-QA261219A','PR-QA261219A','QA261219A','QA26-C',859,0,'正常','正常','2026-12-20');
SELECT COALESCE(GROUP_CONCAT(CONCAT(stage,':',missing,':',pending)), 'clear') INTO @actual
FROM JSON_TABLE(sh_material_alerts('2026-12-17'), '$[*]' COLUMNS(
  fid VARCHAR(64) PATH '$.fid', stage VARCHAR(12) PATH '$.stage', missing INT PATH '$.gap',
  pending INT PATH '$.pending', need_date DATE PATH '$.need'
)) j WHERE fid='QA261219A' AND need_date='2027-01-10';
DELIMITER //
IF @actual <> 'clear' THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='arrival check 4 expected clear'; END IF//
DELIMITER ;
SELECT COALESCE(GROUP_CONCAT(CONCAT(stage,':',missing,':',pending)), 'clear') INTO @actual
FROM JSON_TABLE(sh_material_alerts('2026-12-18'), '$[*]' COLUMNS(
  fid VARCHAR(64) PATH '$.fid', stage VARCHAR(12) PATH '$.stage', missing INT PATH '$.gap',
  pending INT PATH '$.pending', need_date DATE PATH '$.need'
)) j WHERE fid='QA261219A' AND need_date='2027-01-10';
DELIMITER //
IF @actual <> 'po:0:859' THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='arrival check 5 expected po:0:859'; END IF//
DELIMITER ;
SELECT COALESCE(GROUP_CONCAT(CONCAT(stage,':',missing,':',pending)), 'clear') INTO @actual
FROM JSON_TABLE(sh_material_alerts('2026-12-21'), '$[*]' COLUMNS(
  fid VARCHAR(64) PATH '$.fid', stage VARCHAR(12) PATH '$.stage', missing INT PATH '$.gap',
  pending INT PATH '$.pending', need_date DATE PATH '$.need'
)) j WHERE fid='QA261219A' AND need_date='2027-01-10';
DELIMITER //
IF @actual <> 'po:859:0' THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='arrival check 6 expected po:859:0'; END IF//
DELIMITER ;

UPDATE erp_purchase_order SET actqty=859 WHERE billno='PO-QA261219A';
UPDATE erp_real_time_inventory SET available_inventory_qty=1000 WHERE id='QA261219A' AND material_code='QA26-C';
SELECT COALESCE(GROUP_CONCAT(CONCAT(stage,':',missing,':',pending)), 'clear') INTO @actual
FROM JSON_TABLE(sh_material_alerts('2026-12-21'), '$[*]' COLUMNS(
  fid VARCHAR(64) PATH '$.fid', stage VARCHAR(12) PATH '$.stage', missing INT PATH '$.gap',
  pending INT PATH '$.pending', need_date DATE PATH '$.need'
)) j WHERE fid='QA261219A' AND need_date='2027-01-10';
DELIMITER //
IF @actual <> 'clear' THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='arrival check 7 expected clear'; END IF//
DELIMITER ;
ROLLBACK;
