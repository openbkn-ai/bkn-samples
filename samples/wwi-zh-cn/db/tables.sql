CREATE TABLE `buying_groups` (
  `buying_group_id` INT NOT NULL COMMENT '采购集团编号',
  `buying_group_name` VARCHAR(20) NOT NULL COMMENT '采购集团名称',
  PRIMARY KEY (`buying_group_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='采购集团。客户所属的联合采购集团。';

CREATE TABLE `cities` (
  `city_id` INT NOT NULL COMMENT '城市编号',
  `city_name` VARCHAR(60) NOT NULL COMMENT '城市名称',
  `state_province_id` INT NOT NULL COMMENT '州省编号',
  `location` VARCHAR(60) COMMENT '坐标。WKT 格式：POINT (经度 纬度)',
  `latest_recorded_population` BIGINT COMMENT '最近登记人口',
  PRIMARY KEY (`city_id`),
  KEY `state_province_id` (`state_province_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='城市。城市，客户、供应商的送货和邮寄地址都指到这里。';

CREATE TABLE `cold_room_temperatures` (
  `cold_room_temperature_id` BIGINT NOT NULL COMMENT '冷库读数编号',
  `cold_room_sensor_number` INT NOT NULL COMMENT '冷库传感器号',
  `recorded_when` DATETIME NOT NULL COMMENT '记录时间',
  `temperature` DECIMAL(10,2) NOT NULL COMMENT '温度',
  PRIMARY KEY (`cold_room_temperature_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='冷库当前温度。冷库每个传感器最近一次的温度，只有 4 行。';

CREATE TABLE `colors` (
  `color_id` INT NOT NULL COMMENT '颜色编号',
  `color_name` VARCHAR(20) NOT NULL COMMENT '颜色名称',
  PRIMARY KEY (`color_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='颜色。商品颜色。';

CREATE TABLE `countries` (
  `country_id` INT NOT NULL COMMENT '国家编号',
  `country_name` VARCHAR(60) NOT NULL COMMENT '国家名称',
  `formal_name` VARCHAR(60) NOT NULL COMMENT '正式全称',
  `iso_alpha3_code` VARCHAR(20) COMMENT 'ISO 三位字母代码',
  `iso_numeric_code` INT COMMENT 'ISO 数字代码',
  `country_type` VARCHAR(20) COMMENT '国家类型',
  `latest_recorded_population` BIGINT COMMENT '最近登记人口',
  `continent` VARCHAR(60) NOT NULL COMMENT '大洲',
  `region` VARCHAR(20) NOT NULL COMMENT '地区',
  `subregion` VARCHAR(60) NOT NULL COMMENT '次地区',
  PRIMARY KEY (`country_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='国家。国家或地区。';

CREATE TABLE `customer_categories` (
  `customer_category_id` INT NOT NULL COMMENT '客户类别编号',
  `customer_category_name` VARCHAR(20) NOT NULL COMMENT '客户类别名称',
  PRIMARY KEY (`customer_category_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='客户类别。客户的分类。';

CREATE TABLE `customer_transactions` (
  `customer_transaction_id` INT NOT NULL COMMENT '客户往来编号',
  `customer_id` INT NOT NULL COMMENT '客户编号',
  `transaction_type_id` INT NOT NULL COMMENT '交易类型编号',
  `invoice_id` INT COMMENT '发票编号',
  `payment_method_id` INT COMMENT '付款方式编号',
  `transaction_date` DATE NOT NULL COMMENT '交易日期',
  `amount_excluding_tax` DECIMAL(18,2) NOT NULL COMMENT '不含税金额。美元',
  `tax_amount` DECIMAL(18,2) NOT NULL COMMENT '税额。美元',
  `transaction_amount` DECIMAL(18,2) NOT NULL COMMENT '交易金额。美元，含税；付款和收款为负数',
  `outstanding_balance` DECIMAL(18,2) NOT NULL COMMENT '未结余额。美元，还没有结清的部分',
  `finalization_date` DATE COMMENT '结清日期。为空表示还没有结清',
  `is_finalized` VARCHAR(1) COMMENT '是否结清（是、否）',
  PRIMARY KEY (`customer_transaction_id`),
  KEY `customer_id` (`customer_id`),
  KEY `transaction_type_id` (`transaction_type_id`),
  KEY `invoice_id` (`invoice_id`),
  KEY `payment_method_id` (`payment_method_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='客户往来。和客户之间的账款流水：开出的发票和收到的款项。outstanding_balance 是还没结清的金额。';

CREATE TABLE `customers` (
  `customer_id` INT NOT NULL COMMENT '客户编号',
  `customer_name` VARCHAR(60) NOT NULL COMMENT '客户名称',
  `bill_to_customer_id` INT NOT NULL COMMENT '付款客户编号。由谁付款，分店通常由总店付',
  `customer_category_id` INT NOT NULL COMMENT '客户类别编号',
  `buying_group_id` INT COMMENT '采购集团编号',
  `primary_contact_person_id` INT NOT NULL COMMENT '主要联系人编号',
  `alternate_contact_person_id` INT COMMENT '备用联系人编号',
  `delivery_method_id` INT NOT NULL COMMENT '送货方式编号',
  `delivery_city_id` INT NOT NULL COMMENT '送货城市编号',
  `postal_city_id` INT NOT NULL COMMENT '邮寄城市编号',
  `credit_limit` DECIMAL(18,2) COMMENT '信用额度。美元，为空表示不限额',
  `account_opened_date` DATE NOT NULL COMMENT '开户日期',
  `standard_discount_percentage` DECIMAL(18,3) NOT NULL COMMENT '标准折扣。百分数',
  `is_statement_sent` VARCHAR(1) NOT NULL COMMENT '是否寄对账单（是、否）',
  `is_on_credit_hold` VARCHAR(1) NOT NULL COMMENT '是否冻结信用。真表示暂停给这个客户送货（是、否）',
  `payment_days` INT NOT NULL COMMENT '账期天数。收到发票后多少天内付款',
  `phone_number` VARCHAR(20) NOT NULL COMMENT '电话',
  `fax_number` VARCHAR(20) NOT NULL COMMENT '传真',
  `delivery_run` VARCHAR(20) COMMENT '送货线路',
  `run_position` VARCHAR(20) COMMENT '线路中的顺序',
  `website_url` VARCHAR(60) NOT NULL COMMENT '网址',
  `delivery_address_line1` VARCHAR(20) NOT NULL COMMENT '送货地址一',
  `delivery_address_line2` VARCHAR(60) COMMENT '送货地址二',
  `delivery_postal_code` VARCHAR(20) NOT NULL COMMENT '送货邮编',
  `delivery_location` VARCHAR(60) COMMENT '送货坐标。WKT 格式：POINT (经度 纬度)',
  `postal_address_line1` VARCHAR(20) NOT NULL COMMENT '邮寄地址一',
  `postal_address_line2` VARCHAR(60) COMMENT '邮寄地址二',
  `postal_postal_code` VARCHAR(20) NOT NULL COMMENT '邮寄邮编',
  PRIMARY KEY (`customer_id`),
  KEY `bill_to_customer_id` (`bill_to_customer_id`),
  KEY `customer_category_id` (`customer_category_id`),
  KEY `buying_group_id` (`buying_group_id`),
  KEY `primary_contact_person_id` (`primary_contact_person_id`),
  KEY `alternate_contact_person_id` (`alternate_contact_person_id`),
  KEY `delivery_method_id` (`delivery_method_id`),
  KEY `delivery_city_id` (`delivery_city_id`),
  KEY `postal_city_id` (`postal_city_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='客户。购买商品的企业客户。分店的付款客户通常是总店。';

CREATE TABLE `delivery_methods` (
  `delivery_method_id` INT NOT NULL COMMENT '送货方式编号',
  `delivery_method_name` VARCHAR(60) NOT NULL COMMENT '送货方式名称',
  PRIMARY KEY (`delivery_method_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='送货方式。货物的运送方式。';

CREATE TABLE `invoice_lines` (
  `invoice_line_id` INT NOT NULL COMMENT '发票行编号',
  `invoice_id` INT NOT NULL COMMENT '发票编号',
  `stock_item_id` INT NOT NULL COMMENT '商品编号',
  `description` VARCHAR(120) NOT NULL COMMENT '行描述。通常就是商品名称',
  `package_type_id` INT NOT NULL COMMENT '包装类型编号',
  `quantity` INT NOT NULL COMMENT '数量。单位见包装类型',
  `unit_price` DECIMAL(18,2) COMMENT '单价。美元，不含税',
  `tax_rate` DECIMAL(18,3) NOT NULL COMMENT '税率。百分数',
  `tax_amount` DECIMAL(18,2) NOT NULL COMMENT '税额。美元',
  `line_profit` DECIMAL(18,2) NOT NULL COMMENT '毛利。美元，按当时成本价计算',
  `extended_price` DECIMAL(18,2) NOT NULL COMMENT '含税金额。美元，数量 × 单价 + 税额',
  PRIMARY KEY (`invoice_line_id`),
  KEY `invoice_id` (`invoice_id`),
  KEY `stock_item_id` (`stock_item_id`),
  KEY `package_type_id` (`package_type_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='销售发票行。发票里的一行商品，含税额、含税金额和毛利。';

CREATE TABLE `invoices` (
  `invoice_id` INT NOT NULL COMMENT '发票编号',
  `customer_id` INT NOT NULL COMMENT '客户编号',
  `bill_to_customer_id` INT NOT NULL COMMENT '付款客户编号。由谁付款，分店通常由总店付',
  `order_id` INT COMMENT '订单编号',
  `delivery_method_id` INT NOT NULL COMMENT '送货方式编号',
  `contact_person_id` INT NOT NULL COMMENT '联系人编号',
  `accounts_person_id` INT NOT NULL COMMENT '客户财务联系人编号',
  `salesperson_person_id` INT NOT NULL COMMENT '销售员编号',
  `packed_by_person_id` INT NOT NULL COMMENT '打包人编号',
  `invoice_date` DATE NOT NULL COMMENT '开票日期',
  `customer_purchase_order_number` VARCHAR(20) COMMENT '客户采购单号',
  `is_credit_note` VARCHAR(1) NOT NULL COMMENT '是否贷项凭证。真表示冲减，不是正常发票（是、否）',
  `credit_note_reason` VARCHAR(20) COMMENT '冲减原因',
  `comments` VARCHAR(20) COMMENT '备注',
  `delivery_instructions` VARCHAR(60) COMMENT '送货说明',
  `internal_comments` VARCHAR(20) COMMENT '内部备注',
  `total_dry_items` INT NOT NULL COMMENT '常温件数',
  `total_chiller_items` INT NOT NULL COMMENT '冷藏件数',
  `delivery_run` VARCHAR(20) COMMENT '送货线路',
  `run_position` VARCHAR(20) COMMENT '线路中的顺序',
  `returned_delivery_data` VARCHAR(500) COMMENT '送货记录。JSON，含每次送货的时间、司机和结果',
  `confirmed_delivery_time` DATETIME COMMENT '确认送达时间。为空表示还没有送达',
  `confirmed_received_by` VARCHAR(60) COMMENT '签收人',
  PRIMARY KEY (`invoice_id`),
  KEY `customer_id` (`customer_id`),
  KEY `bill_to_customer_id` (`bill_to_customer_id`),
  KEY `order_id` (`order_id`),
  KEY `delivery_method_id` (`delivery_method_id`),
  KEY `contact_person_id` (`contact_person_id`),
  KEY `accounts_person_id` (`accounts_person_id`),
  KEY `salesperson_person_id` (`salesperson_person_id`),
  KEY `packed_by_person_id` (`packed_by_person_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='销售发票。发货时开出的发票，也记录送货结果。confirmed_delivery_time 为空表示还没有送达。';

CREATE TABLE `order_lines` (
  `order_line_id` INT NOT NULL COMMENT '订单行编号',
  `order_id` INT NOT NULL COMMENT '订单编号',
  `stock_item_id` INT NOT NULL COMMENT '商品编号',
  `description` VARCHAR(120) NOT NULL COMMENT '行描述。通常就是商品名称',
  `package_type_id` INT NOT NULL COMMENT '包装类型编号',
  `quantity` INT NOT NULL COMMENT '数量。单位见包装类型',
  `unit_price` DECIMAL(18,2) COMMENT '单价。美元，不含税',
  `tax_rate` DECIMAL(18,3) NOT NULL COMMENT '税率。百分数',
  `picked_quantity` INT NOT NULL COMMENT '已拣数量',
  `picking_completed_when` DATETIME COMMENT '拣货完成时间。为空表示还没有拣完',
  `line_status` VARCHAR(20) AS (IF(`picking_completed_when` IS NULL,'未拣完','已拣完')) STORED COMMENT '订单行状态：未拣完、已拣完',
  PRIMARY KEY (`order_line_id`),
  KEY `order_id` (`order_id`),
  KEY `stock_item_id` (`stock_item_id`),
  KEY `package_type_id` (`package_type_id`),
  KEY `line_status` (`line_status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='销售订单行。销售订单里的一行商品。picking_completed_when 为空表示这一行还没有拣完。';

CREATE TABLE `orders` (
  `order_id` INT NOT NULL COMMENT '订单编号',
  `customer_id` INT NOT NULL COMMENT '客户编号',
  `salesperson_person_id` INT NOT NULL COMMENT '销售员编号',
  `picked_by_person_id` INT COMMENT '拣货人编号',
  `contact_person_id` INT NOT NULL COMMENT '联系人编号',
  `backorder_order_id` INT COMMENT '补发订单编号。这张订单缺货时，指向后来补发的那张订单',
  `order_date` DATE NOT NULL COMMENT '下单日期',
  `expected_delivery_date` DATE NOT NULL COMMENT '承诺送货日期',
  `customer_purchase_order_number` VARCHAR(20) COMMENT '客户采购单号',
  `is_undersupply_backordered` VARCHAR(1) NOT NULL COMMENT '缺货是否补发（是、否）',
  `comments` VARCHAR(20) COMMENT '备注',
  `delivery_instructions` VARCHAR(20) COMMENT '送货说明',
  `internal_comments` VARCHAR(20) COMMENT '内部备注',
  `picking_completed_when` DATETIME COMMENT '拣货完成时间。为空表示还没有拣完',
  `order_status` VARCHAR(20) AS (IF(`picking_completed_when` IS NULL,'未拣完','已拣完')) STORED COMMENT '订单状态：未拣完、已拣完',
  PRIMARY KEY (`order_id`),
  KEY `customer_id` (`customer_id`),
  KEY `salesperson_person_id` (`salesperson_person_id`),
  KEY `picked_by_person_id` (`picked_by_person_id`),
  KEY `contact_person_id` (`contact_person_id`),
  KEY `backorder_order_id` (`backorder_order_id`),
  KEY `order_status` (`order_status`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='销售订单。客户下的订单。picking_completed_when 为空表示还没有拣完货。';

CREATE TABLE `package_types` (
  `package_type_id` INT NOT NULL COMMENT '包装类型编号',
  `package_type_name` VARCHAR(20) NOT NULL COMMENT '包装类型名称',
  PRIMARY KEY (`package_type_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='包装类型。包装单位，例如件、箱、包。';

CREATE TABLE `payment_methods` (
  `payment_method_id` INT NOT NULL COMMENT '付款方式编号',
  `payment_method_name` VARCHAR(20) NOT NULL COMMENT '付款方式名称',
  PRIMARY KEY (`payment_method_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='付款方式。收付款所用的方式。';

CREATE TABLE `people` (
  `person_id` INT NOT NULL COMMENT '人员编号',
  `full_name` VARCHAR(60) NOT NULL COMMENT '姓名',
  `preferred_name` VARCHAR(20) NOT NULL COMMENT '常用名',
  `search_name` VARCHAR(60) COMMENT '检索用姓名。常用名加姓名',
  `is_permitted_to_logon` VARCHAR(1) NOT NULL COMMENT '是否允许登录（是、否）',
  `logon_name` VARCHAR(60) COMMENT '登录名',
  `is_external_logon_provider` VARCHAR(1) NOT NULL COMMENT '是否外部登录（是、否）',
  `is_system_user` VARCHAR(1) NOT NULL COMMENT '是否系统用户（是、否）',
  `is_employee` VARCHAR(1) NOT NULL COMMENT '是否员工（是、否）',
  `is_salesperson` VARCHAR(1) NOT NULL COMMENT '是否销售员（是、否）',
  `user_preferences` VARCHAR(250) COMMENT '用户偏好。JSON',
  `phone_number` VARCHAR(20) COMMENT '电话',
  `fax_number` VARCHAR(20) COMMENT '传真',
  `email_address` VARCHAR(60) COMMENT '邮箱',
  `custom_fields` VARCHAR(250) COMMENT '自定义字段。JSON，员工有入职日期、职位、负责的销售区域和提成比例',
  `other_languages` VARCHAR(60) COMMENT '会说的其他语言。JSON 数组',
  PRIMARY KEY (`person_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='人员。所有人员放在一起：本公司员工（is_employee 为真），以及客户和供应商的联系人。销售员是 is_salesperson 为真的员工。';

CREATE TABLE `special_deals` (
  `special_deal_id` INT NOT NULL COMMENT '促销编号',
  `stock_item_id` INT COMMENT '商品编号',
  `customer_id` INT COMMENT '客户编号',
  `buying_group_id` INT COMMENT '采购集团编号',
  `customer_category_id` INT COMMENT '客户类别编号',
  `stock_group_id` INT COMMENT '商品组编号',
  `deal_description` VARCHAR(60) NOT NULL COMMENT '促销说明',
  `start_date` DATE NOT NULL COMMENT '开始日期',
  `end_date` DATE NOT NULL COMMENT '结束日期',
  `discount_amount` DECIMAL(18,2) COMMENT '每件减价。美元',
  `discount_percentage` DECIMAL(18,3) COMMENT '折扣。百分数',
  `unit_price` DECIMAL(18,2) COMMENT '促销单价。美元，代替原价',
  PRIMARY KEY (`special_deal_id`),
  KEY `stock_item_id` (`stock_item_id`),
  KEY `customer_id` (`customer_id`),
  KEY `buying_group_id` (`buying_group_id`),
  KEY `customer_category_id` (`customer_category_id`),
  KEY `stock_group_id` (`stock_group_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='促销。限时促销，可以针对商品组、采购集团、客户类别或单个客户。';

CREATE TABLE `state_provinces` (
  `state_province_id` INT NOT NULL COMMENT '州省编号',
  `state_province_code` VARCHAR(20) NOT NULL COMMENT '州省代码',
  `state_province_name` VARCHAR(60) NOT NULL COMMENT '州省名称',
  `country_id` INT NOT NULL COMMENT '国家编号',
  `sales_territory` VARCHAR(20) NOT NULL COMMENT '销售区域',
  `latest_recorded_population` BIGINT COMMENT '最近登记人口',
  PRIMARY KEY (`state_province_id`),
  KEY `country_id` (`country_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='州省。州或省，带销售区域。';

CREATE TABLE `stock_groups` (
  `stock_group_id` INT NOT NULL COMMENT '商品组编号',
  `stock_group_name` VARCHAR(20) NOT NULL COMMENT '商品组名称',
  PRIMARY KEY (`stock_group_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='商品组。商品的分组，一个商品可以属于多个组。';

CREATE TABLE `stock_item_holdings` (
  `stock_item_id` INT NOT NULL COMMENT '商品编号',
  `quantity_on_hand` INT NOT NULL COMMENT '现有库存。单位：件',
  `bin_location` VARCHAR(20) NOT NULL COMMENT '库位',
  `last_stocktake_quantity` INT NOT NULL COMMENT '上次盘点数量。单位：件',
  `last_cost_price` DECIMAL(18,2) NOT NULL COMMENT '最近成本价。美元，每件',
  `reorder_level` INT NOT NULL COMMENT '再订货点。单位：件，低于它就该补货',
  `target_stock_level` INT NOT NULL COMMENT '目标库存。单位：件',
  PRIMARY KEY (`stock_item_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='商品库存。每个商品的现有库存和补货参数，和商品一一对应。';

CREATE TABLE `stock_item_stock_groups` (
  `stock_item_stock_group_id` INT NOT NULL COMMENT '关系编号',
  `stock_item_id` INT NOT NULL COMMENT '商品编号',
  `stock_group_id` INT NOT NULL COMMENT '商品组编号',
  PRIMARY KEY (`stock_item_stock_group_id`),
  KEY `stock_item_id` (`stock_item_id`),
  KEY `stock_group_id` (`stock_group_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='商品分组关系。记录哪个商品属于哪个商品组。查某组的商品时从这里经过。';

CREATE TABLE `stock_item_transactions` (
  `stock_item_transaction_id` INT NOT NULL COMMENT '库存流水编号',
  `stock_item_id` INT NOT NULL COMMENT '商品编号',
  `transaction_type_id` INT NOT NULL COMMENT '交易类型编号',
  `customer_id` INT COMMENT '客户编号',
  `invoice_id` INT COMMENT '发票编号',
  `supplier_id` INT COMMENT '供应商编号',
  `purchase_order_id` INT COMMENT '采购订单编号',
  `transaction_occurred_when` DATETIME NOT NULL COMMENT '发生时间',
  `quantity` DECIMAL(18,3) NOT NULL COMMENT '变动数量。正数入库，负数出库',
  PRIMARY KEY (`stock_item_transaction_id`),
  KEY `stock_item_id` (`stock_item_id`),
  KEY `transaction_type_id` (`transaction_type_id`),
  KEY `customer_id` (`customer_id`),
  KEY `invoice_id` (`invoice_id`),
  KEY `supplier_id` (`supplier_id`),
  KEY `purchase_order_id` (`purchase_order_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='库存流水。每一次库存变动。数量为正是入库，为负是出库。';

CREATE TABLE `stock_items` (
  `stock_item_id` INT NOT NULL COMMENT '商品编号',
  `stock_item_name` VARCHAR(120) NOT NULL COMMENT '商品名称',
  `supplier_id` INT NOT NULL COMMENT '供应商编号',
  `color_id` INT COMMENT '颜色编号',
  `unit_package_id` INT NOT NULL COMMENT '单件包装编号',
  `outer_package_id` INT NOT NULL COMMENT '外包装编号',
  `brand` VARCHAR(20) COMMENT '品牌',
  `size` VARCHAR(20) COMMENT '规格',
  `lead_time_days` INT NOT NULL COMMENT '采购提前期天数',
  `quantity_per_outer` INT NOT NULL COMMENT '每箱件数',
  `is_chiller_stock` VARCHAR(1) NOT NULL COMMENT '是否冷藏商品（是、否）',
  `barcode` VARCHAR(20) COMMENT '条码',
  `tax_rate` DECIMAL(18,3) NOT NULL COMMENT '税率。百分数',
  `unit_price` DECIMAL(18,2) NOT NULL COMMENT '单价。美元，不含税',
  `recommended_retail_price` DECIMAL(18,2) COMMENT '建议零售价。美元',
  `typical_weight_per_unit` DECIMAL(18,3) NOT NULL COMMENT '单件重量',
  `marketing_comments` VARCHAR(120) COMMENT '宣传语',
  `internal_comments` VARCHAR(20) COMMENT '内部备注',
  `custom_fields` VARCHAR(120) COMMENT '自定义字段。JSON，有产地和标签',
  `tags` VARCHAR(60) COMMENT '标签。JSON 数组',
  `search_details` VARCHAR(120) COMMENT '检索用文字。商品名称加宣传语',
  PRIMARY KEY (`stock_item_id`),
  KEY `supplier_id` (`supplier_id`),
  KEY `color_id` (`color_id`),
  KEY `unit_package_id` (`unit_package_id`),
  KEY `outer_package_id` (`outer_package_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='商品。可销售的商品，每个商品有一家常用供应商。现有库存在“商品库存”里。';

CREATE TABLE `supplier_categories` (
  `supplier_category_id` INT NOT NULL COMMENT '供应商类别编号',
  `supplier_category_name` VARCHAR(60) NOT NULL COMMENT '供应商类别名称',
  PRIMARY KEY (`supplier_category_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='供应商类别。供应商的分类。';

CREATE TABLE `supplier_transactions` (
  `supplier_transaction_id` INT NOT NULL COMMENT '供应商往来编号',
  `supplier_id` INT NOT NULL COMMENT '供应商编号',
  `transaction_type_id` INT NOT NULL COMMENT '交易类型编号',
  `purchase_order_id` INT COMMENT '采购订单编号',
  `payment_method_id` INT COMMENT '付款方式编号',
  `supplier_invoice_number` VARCHAR(20) COMMENT '供应商发票号',
  `transaction_date` DATE NOT NULL COMMENT '交易日期',
  `amount_excluding_tax` DECIMAL(18,2) NOT NULL COMMENT '不含税金额。美元',
  `tax_amount` DECIMAL(18,2) NOT NULL COMMENT '税额。美元',
  `transaction_amount` DECIMAL(18,2) NOT NULL COMMENT '交易金额。美元，含税；付款和收款为负数',
  `outstanding_balance` DECIMAL(18,2) NOT NULL COMMENT '未结余额。美元，还没有结清的部分',
  `finalization_date` DATE COMMENT '结清日期。为空表示还没有结清',
  `is_finalized` VARCHAR(1) COMMENT '是否结清（是、否）',
  PRIMARY KEY (`supplier_transaction_id`),
  KEY `supplier_id` (`supplier_id`),
  KEY `transaction_type_id` (`transaction_type_id`),
  KEY `purchase_order_id` (`purchase_order_id`),
  KEY `payment_method_id` (`payment_method_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='供应商往来。和供应商之间的账款流水：收到的发票和付出的款项。outstanding_balance 是还没结清的金额。';

CREATE TABLE `suppliers` (
  `supplier_id` INT NOT NULL COMMENT '供应商编号',
  `supplier_name` VARCHAR(60) NOT NULL COMMENT '供应商名称',
  `supplier_category_id` INT NOT NULL COMMENT '供应商类别编号',
  `primary_contact_person_id` INT NOT NULL COMMENT '主要联系人编号',
  `alternate_contact_person_id` INT NOT NULL COMMENT '备用联系人编号',
  `delivery_method_id` INT COMMENT '送货方式编号',
  `delivery_city_id` INT NOT NULL COMMENT '送货城市编号',
  `postal_city_id` INT NOT NULL COMMENT '邮寄城市编号',
  `supplier_reference` VARCHAR(20) COMMENT '供应商参考号。本公司在供应商那里的账号',
  `bank_account_name` VARCHAR(60) COMMENT '银行账户名',
  `bank_account_branch` VARCHAR(60) COMMENT '开户行',
  `bank_account_code` VARCHAR(20) COMMENT '开户行代码',
  `bank_account_number` VARCHAR(20) COMMENT '银行账号',
  `bank_international_code` VARCHAR(20) COMMENT '银行国际代码',
  `payment_days` INT NOT NULL COMMENT '账期天数。收到发票后多少天内付款',
  `internal_comments` VARCHAR(60) COMMENT '内部备注',
  `phone_number` VARCHAR(20) NOT NULL COMMENT '电话',
  `fax_number` VARCHAR(20) NOT NULL COMMENT '传真',
  `website_url` VARCHAR(60) NOT NULL COMMENT '网址',
  `delivery_address_line1` VARCHAR(20) NOT NULL COMMENT '送货地址一',
  `delivery_address_line2` VARCHAR(60) COMMENT '送货地址二',
  `delivery_postal_code` VARCHAR(20) NOT NULL COMMENT '送货邮编',
  `delivery_location` VARCHAR(60) COMMENT '送货坐标。WKT 格式：POINT (经度 纬度)',
  `postal_address_line1` VARCHAR(20) NOT NULL COMMENT '邮寄地址一',
  `postal_address_line2` VARCHAR(20) COMMENT '邮寄地址二',
  `postal_postal_code` VARCHAR(20) NOT NULL COMMENT '邮寄邮编',
  PRIMARY KEY (`supplier_id`),
  KEY `supplier_category_id` (`supplier_category_id`),
  KEY `primary_contact_person_id` (`primary_contact_person_id`),
  KEY `alternate_contact_person_id` (`alternate_contact_person_id`),
  KEY `delivery_method_id` (`delivery_method_id`),
  KEY `delivery_city_id` (`delivery_city_id`),
  KEY `postal_city_id` (`postal_city_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='供应商。供货的公司。';

CREATE TABLE `system_parameters` (
  `system_parameter_id` INT NOT NULL COMMENT '参数编号',
  `delivery_address_line1` VARCHAR(20) NOT NULL COMMENT '送货地址一',
  `delivery_address_line2` VARCHAR(60) COMMENT '送货地址二',
  `delivery_city_id` INT NOT NULL COMMENT '送货城市编号',
  `delivery_postal_code` VARCHAR(20) NOT NULL COMMENT '送货邮编',
  `delivery_location` VARCHAR(60) NOT NULL COMMENT '送货坐标。WKT 格式：POINT (经度 纬度)',
  `postal_address_line1` VARCHAR(20) NOT NULL COMMENT '邮寄地址一',
  `postal_address_line2` VARCHAR(20) COMMENT '邮寄地址二',
  `postal_city_id` INT NOT NULL COMMENT '邮寄城市编号',
  `postal_postal_code` VARCHAR(20) NOT NULL COMMENT '邮寄邮编',
  `application_settings` VARCHAR(4000) NOT NULL COMMENT '应用设置。JSON',
  PRIMARY KEY (`system_parameter_id`),
  KEY `delivery_city_id` (`delivery_city_id`),
  KEY `postal_city_id` (`postal_city_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='公司参数。本公司自己的地址和系统设置，只有一行。';

CREATE TABLE `transaction_types` (
  `transaction_type_id` INT NOT NULL COMMENT '交易类型编号',
  `transaction_type_name` VARCHAR(60) NOT NULL COMMENT '交易类型名称',
  PRIMARY KEY (`transaction_type_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='交易类型。客户往来、供应商往来和库存变动共用的类型，例如开票、收款、进货、出货。';

CREATE TABLE `vehicle_temperatures` (
  `vehicle_temperature_id` BIGINT NOT NULL COMMENT '车辆读数编号',
  `vehicle_registration` VARCHAR(20) NOT NULL COMMENT '车牌号',
  `chiller_sensor_number` INT NOT NULL COMMENT '冷藏传感器号',
  `recorded_when` DATETIME NOT NULL COMMENT '记录时间',
  `temperature` DECIMAL(10,2) NOT NULL COMMENT '温度',
  `full_sensor_data` VARCHAR(250) COMMENT '传感器原始数据。JSON，含经纬度',
  `is_compressed` VARCHAR(1) NOT NULL COMMENT '是否压缩存储（是、否）',
  PRIMARY KEY (`vehicle_temperature_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='送货车温度。送货车冷藏箱的温度读数。';
