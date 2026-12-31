CREATE TABLE `address` (
  `address_id` INT NOT NULL COMMENT '地址编号',
  `address_line1` VARCHAR(60) NOT NULL COMMENT '地址一',
  `address_line2` VARCHAR(60) COMMENT '地址二',
  `city` VARCHAR(60) NOT NULL COMMENT '城市',
  `state_province_id` INT NOT NULL COMMENT '州省编号',
  `postal_code` VARCHAR(20) NOT NULL COMMENT '邮编',
  `spatial_location` VARCHAR(60) COMMENT '坐标。WKT 格式：POINT (经度 纬度)',
  PRIMARY KEY (`address_id`),
  KEY `state_province_id` (`state_province_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='地址。街道地址，客户、门店、供应商和员工共用。';

CREATE TABLE `address_type` (
  `address_type_id` INT NOT NULL COMMENT '地址类型编号',
  `name` VARCHAR(20) NOT NULL COMMENT '名称',
  PRIMARY KEY (`address_type_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='地址类型。例如账单地址、送货地址、总部。';

CREATE TABLE `bill_of_materials` (
  `bill_of_materials_id` INT NOT NULL COMMENT '物料清单编号',
  `product_assembly_id` INT COMMENT '上级组件编号。为空表示这是最终产品',
  `component_id` INT NOT NULL COMMENT '零件编号',
  `start_date` DATE NOT NULL COMMENT '开始日期',
  `end_date` DATE COMMENT '结束日期。为空表示现在仍有效',
  `unit_measure_code` VARCHAR(20) NOT NULL COMMENT '计量单位代码',
  `bom_level` INT NOT NULL COMMENT '层级。从最终产品往下数，0 是最上层',
  `per_assembly_qty` DECIMAL(8,2) NOT NULL COMMENT '单套用量',
  PRIMARY KEY (`bill_of_materials_id`),
  KEY `product_assembly_id` (`product_assembly_id`),
  KEY `component_id` (`component_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='物料清单。一个组件由哪些零件组成、各用多少。end_date 为空的是现行版本。';

CREATE TABLE `business_entity` (
  `business_entity_id` INT NOT NULL COMMENT '主体编号。人员、员工、销售员、门店、供应商共用一套编号',
  PRIMARY KEY (`business_entity_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='往来主体。人员、门店和供应商共用的编号。地址和联系人都挂在它上面。';

CREATE TABLE `business_entity_address` (
  `business_entity_id` INT NOT NULL COMMENT '主体编号。人员、员工、销售员、门店、供应商共用一套编号',
  `address_id` INT NOT NULL COMMENT '地址编号',
  `address_type_id` INT NOT NULL COMMENT '地址类型编号',
  PRIMARY KEY (`business_entity_id`,`address_id`,`address_type_id`),
  KEY `address_id` (`address_id`),
  KEY `address_type_id` (`address_type_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='主体地址关系。记录某个主体的某类地址是哪一个。';

CREATE TABLE `business_entity_contact` (
  `business_entity_id` INT NOT NULL COMMENT '主体编号。人员、员工、销售员、门店、供应商共用一套编号',
  `person_id` INT NOT NULL COMMENT '联系人编号',
  `contact_type_id` INT NOT NULL COMMENT '联系人角色编号',
  PRIMARY KEY (`business_entity_id`,`person_id`,`contact_type_id`),
  KEY `person_id` (`person_id`),
  KEY `contact_type_id` (`contact_type_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='主体联系人关系。记录门店或供应商的联系人是谁、担任什么角色。';

CREATE TABLE `contact_type` (
  `contact_type_id` INT NOT NULL COMMENT '联系人角色编号',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  PRIMARY KEY (`contact_type_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='联系人角色。例如采购经理、店主。';

CREATE TABLE `country_region` (
  `country_region_code` VARCHAR(20) NOT NULL COMMENT '国家地区代码',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  PRIMARY KEY (`country_region_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='国家地区。国家或地区，用代码作编号。';

CREATE TABLE `country_region_currency` (
  `country_region_code` VARCHAR(20) NOT NULL COMMENT '国家地区代码',
  `currency_code` VARCHAR(20) NOT NULL COMMENT '货币代码',
  PRIMARY KEY (`country_region_code`,`currency_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='国家货币关系。记录某个国家使用哪种货币。';

CREATE TABLE `credit_card` (
  `credit_card_id` INT NOT NULL COMMENT '信用卡编号',
  `card_type` VARCHAR(20) COMMENT '卡种',
  `exp_month` INT COMMENT '到期月份',
  `exp_year` INT COMMENT '到期年份。后移 22 年',
  PRIMARY KEY (`credit_card_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='信用卡。客户付款用的信用卡。只有卡种和到期时间，不含卡号。';

CREATE TABLE `culture` (
  `culture_id` VARCHAR(20) NOT NULL COMMENT '语言代码',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  PRIMARY KEY (`culture_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='语言。产品说明所用的语言。';

CREATE TABLE `currency` (
  `currency_code` VARCHAR(20) NOT NULL COMMENT '货币代码',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  PRIMARY KEY (`currency_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='货币。货币，用三位代码作编号。';

CREATE TABLE `currency_rate` (
  `currency_rate_id` INT NOT NULL COMMENT '汇率编号',
  `currency_rate_date` DATE NOT NULL COMMENT '汇率日期',
  `from_currency_code` VARCHAR(20) NOT NULL COMMENT '原货币代码',
  `to_currency_code` VARCHAR(20) NOT NULL COMMENT '目标货币代码',
  `average_rate` DECIMAL(19,4) NOT NULL COMMENT '当日平均汇率',
  `end_of_day_rate` DECIMAL(19,4) NOT NULL COMMENT '当日收盘汇率',
  PRIMARY KEY (`currency_rate_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='汇率。每天的汇率。';

CREATE TABLE `customer` (
  `customer_id` INT NOT NULL COMMENT '客户编号',
  `person_id` INT COMMENT '个人编号。零售客户本人，或门店客户的联系人',
  `store_id` INT COMMENT '门店编号',
  `territory_id` INT COMMENT '销售区域编号',
  `account_number` VARCHAR(20) COMMENT '账号',
  PRIMARY KEY (`customer_id`),
  KEY `person_id` (`person_id`),
  KEY `store_id` (`store_id`),
  KEY `territory_id` (`territory_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='客户。下单的客户。store_id 有值是门店客户，只有 person_id 有值是个人零售客户。';

CREATE TABLE `department` (
  `department_id` INT NOT NULL COMMENT '部门编号',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  `group_name` VARCHAR(60) NOT NULL COMMENT '部门大类',
  PRIMARY KEY (`department_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='部门。公司部门，归在几个部门大类下。';

CREATE TABLE `document` (
  `document_node` VARCHAR(20) NOT NULL COMMENT '文档路径。例如 /2/1/，上一级是 /2/',
  `parent_node` VARCHAR(20) COMMENT '上级路径。最顶层为空',
  `document_level` INT COMMENT '层级',
  `title` VARCHAR(60) COMMENT '标题',
  `owner` INT COMMENT '负责人编号',
  `folder_flag` VARCHAR(1) COMMENT '是否文件夹（是、否）',
  `file_name` VARCHAR(60) COMMENT '文件名',
  `file_extension` VARCHAR(20) COMMENT '文件扩展名',
  `revision` VARCHAR(20) COMMENT '修订号',
  `change_number` INT COMMENT '变更次数',
  `status` INT COMMENT '状态。1 待批准，2 已批准，3 已作废',
  `document_summary` VARCHAR(500) COMMENT '摘要',
  `document_text` VARCHAR(4000) COMMENT '正文。从 Word 文件里取出的文字',
  PRIMARY KEY (`document_node`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='技术文档。产品的维修、装配和保养文档，按文件夹分层。';

CREATE TABLE `email_address` (
  `business_entity_id` INT NOT NULL COMMENT '人员编号',
  `email_address_id` INT NOT NULL COMMENT '邮箱编号',
  `email_address` VARCHAR(60) COMMENT '邮箱',
  PRIMARY KEY (`business_entity_id`,`email_address_id`),
  KEY `email_address_id` (`email_address_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='邮箱。人员的邮箱。';

CREATE TABLE `employee` (
  `business_entity_id` INT NOT NULL COMMENT '员工编号。和“人员”的编号相同',
  `login_id` VARCHAR(60) NOT NULL COMMENT '登录名',
  `organization_level` INT COMMENT '组织层级。1 是最高一级，总经理为空',
  `job_title` VARCHAR(60) NOT NULL COMMENT '职位',
  `birth_date` DATE NOT NULL COMMENT '出生日期。没有平移',
  `marital_status` VARCHAR(20) NOT NULL COMMENT '婚姻状况。M 已婚，S 未婚',
  `gender` VARCHAR(20) NOT NULL COMMENT '性别。M 男，F 女',
  `hire_date` DATE NOT NULL COMMENT '入职日期',
  `salaried_flag` VARCHAR(1) NOT NULL COMMENT '是否月薪制。是为固定薪资，否为按小时计薪（是、否）',
  `vacation_hours` INT NOT NULL COMMENT '剩余年假小时',
  `sick_leave_hours` INT NOT NULL COMMENT '剩余病假小时',
  `current_flag` VARCHAR(1) NOT NULL COMMENT '是否在职（是、否）',
  `national_id_number` VARCHAR(20) COMMENT '身份证件号。微软编的示例号码',
  `organization_node` VARCHAR(20) COMMENT '组织路径。例如 /1/1/，总经理为 /',
  `manager_id` INT COMMENT '上级员工编号。由组织路径算出；总经理为空',
  PRIMARY KEY (`business_entity_id`),
  KEY `login_id` (`login_id`),
  KEY `manager_id` (`manager_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='员工。公司员工。姓名在“人员”里，两边编号相同。';

CREATE TABLE `employee_department_history` (
  `business_entity_id` INT NOT NULL COMMENT '员工编号',
  `department_id` INT NOT NULL COMMENT '部门编号',
  `shift_id` INT NOT NULL COMMENT '班次编号',
  `start_date` DATE NOT NULL COMMENT '开始日期',
  `end_date` DATE COMMENT '结束日期。为空表示现在仍有效',
  `record_key` VARCHAR(20) COMMENT '记录编号。由本表主键各列拼成，日期写成 8 位数字，每条记录唯一',
  PRIMARY KEY (`business_entity_id`,`start_date`,`department_id`,`shift_id`),
  KEY `department_id` (`department_id`),
  KEY `shift_id` (`shift_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='员工任职记录。员工在各部门、各班次的任职经历。end_date 为空的是当前任职。';

CREATE TABLE `employee_pay_history` (
  `business_entity_id` INT NOT NULL COMMENT '员工编号',
  `rate_change_date` DATE NOT NULL COMMENT '调薪日期',
  `rate` DECIMAL(19,4) NOT NULL COMMENT '时薪。美元',
  `pay_frequency` INT NOT NULL COMMENT '发薪频率。1 每月，2 每两周',
  `record_key` VARCHAR(20) COMMENT '记录编号。由本表主键各列拼成，日期写成 8 位数字，每条记录唯一',
  PRIMARY KEY (`business_entity_id`,`rate_change_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='员工调薪记录。员工每次调薪后的时薪。日期最近的一条是当前时薪。';

CREATE TABLE `illustration` (
  `illustration_id` INT NOT NULL COMMENT '装配图编号',
  `diagram` MEDIUMTEXT COMMENT '图形代码。XAML 格式，每条约 2 万到 4 万字符，不要成批读取',
  PRIMARY KEY (`illustration_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='装配图。产品型号的装配图，共 5 张。';

CREATE TABLE `job_candidate` (
  `job_candidate_id` INT NOT NULL COMMENT '应聘者编号',
  `employee_id` INT COMMENT '员工编号。已录用时有值',
  `candidate_name` VARCHAR(20) COMMENT '姓名',
  `email` VARCHAR(60) COMMENT '邮箱',
  `country_region` VARCHAR(20) COMMENT '所在国家',
  `city` VARCHAR(20) COMMENT '所在城市',
  `latest_job_title` VARCHAR(60) COMMENT '最近职位',
  `latest_employer` VARCHAR(60) COMMENT '最近雇主',
  `degrees` VARCHAR(120) COMMENT '学历',
  `resume` VARCHAR(4000) COMMENT '简历全文。里面的日期没有平移',
  PRIMARY KEY (`job_candidate_id`),
  KEY `employee_id` (`employee_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='应聘者。投递简历的人。employee_id 有值表示已经录用。';

CREATE TABLE `location` (
  `location_id` INT NOT NULL COMMENT '地点编号',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  `cost_rate` DECIMAL(19,4) NOT NULL COMMENT '每小时成本。美元',
  `availability` DECIMAL(8,2) NOT NULL COMMENT '工时容量。小时',
  PRIMARY KEY (`location_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='库位与工作中心。存放库存或加工产品的地点。';

CREATE TABLE `person` (
  `business_entity_id` INT NOT NULL COMMENT '人员编号',
  `person_type` VARCHAR(20) NOT NULL COMMENT '人员身份。SC 门店联系人，IN 个人零售客户，SP 销售员，EM 其他员工，VC 供应商联系人，GC 一般联系人',
  `name_style` VARCHAR(1) NOT NULL COMMENT '姓名顺序。否为名在前，是为姓在前（是、否）',
  `title` VARCHAR(20) COMMENT '称谓',
  `first_name` VARCHAR(60) NOT NULL COMMENT '名',
  `middle_name` VARCHAR(20) COMMENT '中间名',
  `last_name` VARCHAR(60) NOT NULL COMMENT '姓',
  `suffix` VARCHAR(20) COMMENT '后缀',
  `email_promotion` INT NOT NULL COMMENT '促销邮件意愿。0 不接收，1 接收本公司的，2 也接收合作伙伴的',
  `total_purchase_ytd` DECIMAL(19,4) COMMENT '今年累计购买额。美元，原库记录的数，不会随订单变化',
  `date_first_purchase` DATE COMMENT '首次购买日期。只有个人零售客户有值，等于第一张订单的下单日期',
  `birth_date` DATE COMMENT '出生日期。只有个人零售客户有值，没有平移',
  `gender` VARCHAR(20) COMMENT '性别。M 男，F 女',
  `marital_status` VARCHAR(20) COMMENT '婚姻状况。M 已婚，S 单身',
  `yearly_income` VARCHAR(20) COMMENT '年收入区间。美元，例如 50001-75000',
  `education` VARCHAR(20) COMMENT '学历',
  `occupation` VARCHAR(20) COMMENT '职业',
  `total_children` INT COMMENT '子女数',
  `number_children_at_home` INT COMMENT '在家子女数',
  `home_owner_flag` VARCHAR(1) COMMENT '是否有房（是、否）',
  `number_cars_owned` INT COMMENT '汽车数',
  `commute_distance` VARCHAR(20) COMMENT '通勤距离。例如 1-2 Miles',
  `additional_contact_info` VARCHAR(1000) COMMENT '补充联系信息。只有 10 人有值',
  PRIMARY KEY (`business_entity_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='人员。所有人员：员工、零售客户、门店和供应商的联系人。person_type 区分身份。';

CREATE TABLE `person_credit_card` (
  `business_entity_id` INT NOT NULL COMMENT '人员编号',
  `credit_card_id` INT NOT NULL COMMENT '信用卡编号',
  PRIMARY KEY (`business_entity_id`,`credit_card_id`),
  KEY `credit_card_id` (`credit_card_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='人员信用卡关系。记录某个人用哪张信用卡。';

CREATE TABLE `person_phone` (
  `business_entity_id` INT NOT NULL COMMENT '人员编号',
  `phone_number` VARCHAR(20) NOT NULL COMMENT '电话号码',
  `phone_number_type_id` INT NOT NULL COMMENT '电话类型编号',
  PRIMARY KEY (`business_entity_id`,`phone_number`,`phone_number_type_id`),
  KEY `phone_number_type_id` (`phone_number_type_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='人员电话。人员的电话，一个人可以有多个。';

CREATE TABLE `phone_number_type` (
  `phone_number_type_id` INT NOT NULL COMMENT '电话类型编号',
  `name` VARCHAR(20) NOT NULL COMMENT '名称',
  PRIMARY KEY (`phone_number_type_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='电话类型。手机、住宅、办公。';

CREATE TABLE `product` (
  `product_id` INT NOT NULL COMMENT '产品编号',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  `product_number` VARCHAR(20) NOT NULL COMMENT '产品料号',
  `make_flag` VARCHAR(1) NOT NULL COMMENT '是否自制。是为自制，否为外购（是、否）',
  `finished_goods_flag` VARCHAR(1) NOT NULL COMMENT '是否可销售（是、否）',
  `color` VARCHAR(20) COMMENT '颜色',
  `safety_stock_level` INT NOT NULL COMMENT '安全库存',
  `reorder_point` INT NOT NULL COMMENT '再订货点',
  `standard_cost` DECIMAL(19,4) NOT NULL COMMENT '标准成本。美元',
  `list_price` DECIMAL(19,4) NOT NULL COMMENT '标价。美元',
  `size` VARCHAR(20) COMMENT '尺寸',
  `size_unit_measure_code` VARCHAR(20) COMMENT '尺寸单位代码',
  `weight_unit_measure_code` VARCHAR(20) COMMENT '重量单位代码',
  `weight` DECIMAL(8,2) COMMENT '重量',
  `days_to_manufacture` INT NOT NULL COMMENT '生产天数',
  `product_line` VARCHAR(20) COMMENT '产品线。R 公路，M 山地，T 旅行，S 标准',
  `class` VARCHAR(20) COMMENT '档次。H 高，M 中，L 低',
  `style` VARCHAR(20) COMMENT '款式。W 女式，M 男式，U 通用',
  `product_subcategory_id` INT COMMENT '产品小类编号',
  `product_model_id` INT COMMENT '产品型号编号',
  `sell_start_date` DATE NOT NULL COMMENT '开始销售日期',
  `sell_end_date` DATE COMMENT '停止销售日期',
  `discontinued_date` DATE COMMENT '停产日期',
  PRIMARY KEY (`product_id`),
  KEY `product_subcategory_id` (`product_subcategory_id`),
  KEY `product_model_id` (`product_model_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品。自制或外购的产品和零件。“是否可销售”为“是”的才对外销售。';

CREATE TABLE `product_category` (
  `product_category_id` INT NOT NULL COMMENT '产品大类编号',
  `name` VARCHAR(20) NOT NULL COMMENT '名称',
  PRIMARY KEY (`product_category_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品大类。自行车、部件、服装、配件四类。';

CREATE TABLE `product_cost_history` (
  `product_id` INT NOT NULL COMMENT '产品编号',
  `start_date` DATE NOT NULL COMMENT '开始日期',
  `end_date` DATE COMMENT '结束日期。为空表示现在仍有效',
  `standard_cost` DECIMAL(19,4) NOT NULL COMMENT '标准成本。美元',
  `record_key` VARCHAR(20) COMMENT '记录编号。由本表主键各列拼成，日期写成 8 位数字，每条记录唯一',
  PRIMARY KEY (`product_id`,`start_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品成本历史。产品标准成本的变化。end_date 为空的是现行成本。';

CREATE TABLE `product_description` (
  `product_description_id` INT NOT NULL COMMENT '产品说明编号',
  `description` VARCHAR(500) NOT NULL COMMENT '说明',
  PRIMARY KEY (`product_description_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品说明。产品说明文字，各语言各一条。';

CREATE TABLE `product_document` (
  `product_id` INT NOT NULL COMMENT '产品编号',
  `document_node` VARCHAR(20) NOT NULL COMMENT '文档路径',
  PRIMARY KEY (`product_id`,`document_node`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品文档关系。记录某个产品用哪份技术文档。';

CREATE TABLE `product_inventory` (
  `product_id` INT NOT NULL COMMENT '产品编号',
  `location_id` INT NOT NULL COMMENT '地点编号',
  `shelf` VARCHAR(20) NOT NULL COMMENT '货架',
  `bin` INT NOT NULL COMMENT '货位',
  `quantity` INT NOT NULL COMMENT '数量',
  PRIMARY KEY (`product_id`,`location_id`),
  KEY `location_id` (`location_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品库存。产品在各地点的现有数量。某产品的总库存要把各地点加起来。';

CREATE TABLE `product_list_price_history` (
  `product_id` INT NOT NULL COMMENT '产品编号',
  `start_date` DATE NOT NULL COMMENT '开始日期',
  `end_date` DATE COMMENT '结束日期。为空表示现在仍有效',
  `list_price` DECIMAL(19,4) NOT NULL COMMENT '标价。美元',
  `record_key` VARCHAR(20) COMMENT '记录编号。由本表主键各列拼成，日期写成 8 位数字，每条记录唯一',
  PRIMARY KEY (`product_id`,`start_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品标价历史。产品标价的变化。end_date 为空的是现行标价。';

CREATE TABLE `product_model` (
  `product_model_id` INT NOT NULL COMMENT '产品型号编号',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  `catalog_description` VARCHAR(2000) COMMENT '产品目录文字。只有 6 个型号有值',
  `instructions` VARCHAR(4000) COMMENT '制造说明。按工作中心分步骤，只有 9 个型号有值',
  PRIMARY KEY (`product_model_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品型号。同一型号下有不同颜色和尺寸的产品。';

CREATE TABLE `product_model_illustration` (
  `product_model_id` INT NOT NULL COMMENT '产品型号编号',
  `illustration_id` INT NOT NULL COMMENT '装配图编号',
  PRIMARY KEY (`product_model_id`,`illustration_id`),
  KEY `illustration_id` (`illustration_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='型号装配图关系。记录某个型号用哪张装配图。';

CREATE TABLE `product_model_product_description_culture` (
  `product_model_id` INT NOT NULL COMMENT '产品型号编号',
  `product_description_id` INT NOT NULL COMMENT '产品说明编号',
  `culture_id` VARCHAR(20) NOT NULL COMMENT '语言代码',
  PRIMARY KEY (`product_model_id`,`product_description_id`,`culture_id`),
  KEY `product_description_id` (`product_description_id`),
  KEY `culture_id` (`culture_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='型号说明关系。记录某型号的某种语言用哪条说明。';

CREATE TABLE `product_photo` (
  `product_photo_id` INT NOT NULL COMMENT '图片编号',
  `thumbnail_photo_file_name` VARCHAR(60) COMMENT '缩略图文件名',
  `large_photo_file_name` VARCHAR(60) COMMENT '大图文件名。no_image_available 表示没有图片',
  PRIMARY KEY (`product_photo_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品图片。产品图片的文件名，不含图片本身。';

CREATE TABLE `product_product_photo` (
  `product_id` INT NOT NULL COMMENT '产品编号',
  `product_photo_id` INT NOT NULL COMMENT '图片编号',
  `is_primary` VARCHAR(1) COMMENT '是否主图（是、否）',
  PRIMARY KEY (`product_id`,`product_photo_id`),
  KEY `product_photo_id` (`product_photo_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品图片关系。记录某个产品用哪张图片。';

CREATE TABLE `product_review` (
  `product_review_id` INT NOT NULL COMMENT '评价编号',
  `product_id` INT NOT NULL COMMENT '产品编号',
  `reviewer_name` VARCHAR(20) NOT NULL COMMENT '评价人',
  `review_date` DATE NOT NULL COMMENT '评价日期',
  `email_address` VARCHAR(60) NOT NULL COMMENT '邮箱',
  `rating` INT NOT NULL COMMENT '评分。1 到 5 分，5 分最高',
  `comments` VARCHAR(4000) COMMENT '评论',
  PRIMARY KEY (`product_review_id`),
  KEY `product_id` (`product_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品评价。客户对产品的评分和评论。';

CREATE TABLE `product_subcategory` (
  `product_subcategory_id` INT NOT NULL COMMENT '产品小类编号',
  `product_category_id` INT NOT NULL COMMENT '产品大类编号',
  `name` VARCHAR(20) NOT NULL COMMENT '名称',
  PRIMARY KEY (`product_subcategory_id`),
  KEY `product_category_id` (`product_category_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品小类。产品大类下面的细分。';

CREATE TABLE `product_vendor` (
  `product_id` INT NOT NULL COMMENT '产品编号',
  `business_entity_id` INT NOT NULL COMMENT '供应商编号',
  `average_lead_time` INT NOT NULL COMMENT '平均提前期。天',
  `standard_price` DECIMAL(19,4) NOT NULL COMMENT '常规进价。美元',
  `last_receipt_cost` DECIMAL(19,4) COMMENT '最近进价。美元',
  `last_receipt_date` DATE COMMENT '最近收货日期',
  `min_order_qty` INT NOT NULL COMMENT '最小订购量',
  `max_order_qty` INT NOT NULL COMMENT '最大订购量',
  `on_order_qty` INT COMMENT '在途数量',
  `unit_measure_code` VARCHAR(20) NOT NULL COMMENT '计量单位代码',
  PRIMARY KEY (`product_id`,`business_entity_id`),
  KEY `business_entity_id` (`business_entity_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='供应商供货条件。某供应商供应某产品的价格、提前期和订购量限制。';

CREATE TABLE `purchase_order_detail` (
  `purchase_order_id` INT NOT NULL COMMENT '采购订单编号',
  `purchase_order_detail_id` INT NOT NULL COMMENT '采购订单行编号',
  `due_date` DATE NOT NULL COMMENT '要求到货日期',
  `order_qty` INT NOT NULL COMMENT '订购数量',
  `product_id` INT NOT NULL COMMENT '产品编号',
  `unit_price` DECIMAL(19,4) NOT NULL COMMENT '单价。美元',
  `line_total` DECIMAL(12,4) COMMENT '行金额。美元，不含税和运费',
  `received_qty` DECIMAL(8,2) NOT NULL COMMENT '收货数量',
  `rejected_qty` DECIMAL(8,2) NOT NULL COMMENT '拒收数量',
  `stocked_qty` DECIMAL(8,2) COMMENT '入库数量',
  PRIMARY KEY (`purchase_order_id`,`purchase_order_detail_id`),
  KEY `purchase_order_detail_id` (`purchase_order_detail_id`),
  KEY `product_id` (`product_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='采购订单行。采购订单里的一行产品，含收货、拒收和入库数量。';

CREATE TABLE `purchase_order_header` (
  `purchase_order_id` INT NOT NULL COMMENT '采购订单编号',
  `revision_number` INT NOT NULL COMMENT '修订次数',
  `status` INT NOT NULL COMMENT '状态。1 待处理，2 已批准，3 已拒绝，4 已完成',
  `employee_id` INT NOT NULL COMMENT '制单员工编号',
  `vendor_id` INT NOT NULL COMMENT '供应商编号',
  `ship_method_id` INT NOT NULL COMMENT '运输方式编号',
  `order_date` DATE NOT NULL COMMENT '下单日期',
  `ship_date` DATE COMMENT '发货日期',
  `sub_total` DECIMAL(19,4) NOT NULL COMMENT '小计。美元，各行金额之和',
  `tax_amt` DECIMAL(19,4) NOT NULL COMMENT '税额。美元',
  `freight` DECIMAL(19,4) NOT NULL COMMENT '运费。美元',
  `total_due` DECIMAL(13,4) NOT NULL COMMENT '应付总额。美元，小计 + 税额 + 运费',
  PRIMARY KEY (`purchase_order_id`),
  KEY `employee_id` (`employee_id`),
  KEY `vendor_id` (`vendor_id`),
  KEY `ship_method_id` (`ship_method_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='采购订单。向供应商下的采购订单。有 449 张的下单日期晚于业务日期 2026-12-29，这是原始数据的特点，统计到“今天”为止时要按日期排除。';

CREATE TABLE `sales_order_detail` (
  `sales_order_id` INT NOT NULL COMMENT '销售订单编号',
  `sales_order_detail_id` INT NOT NULL COMMENT '销售订单行编号',
  `carrier_tracking_number` VARCHAR(20) COMMENT '物流单号',
  `order_qty` INT NOT NULL COMMENT '订购数量',
  `product_id` INT NOT NULL COMMENT '产品编号',
  `special_offer_id` INT NOT NULL COMMENT '促销编号',
  `unit_price` DECIMAL(19,4) NOT NULL COMMENT '单价。美元',
  `unit_price_discount` DECIMAL(19,4) NOT NULL COMMENT '单价折扣。小数，0.1 表示减一成',
  `line_total` DECIMAL(13,6) COMMENT '行金额。美元，不含税和运费',
  PRIMARY KEY (`sales_order_id`,`sales_order_detail_id`),
  KEY `sales_order_detail_id` (`sales_order_detail_id`),
  KEY `product_id` (`product_id`),
  KEY `special_offer_id` (`special_offer_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='销售订单行。销售订单里的一行产品。';

CREATE TABLE `sales_order_header` (
  `sales_order_id` INT NOT NULL COMMENT '销售订单编号',
  `revision_number` INT NOT NULL COMMENT '修订次数',
  `order_date` DATE NOT NULL COMMENT '下单日期',
  `due_date` DATE NOT NULL COMMENT '承诺交期',
  `ship_date` DATE COMMENT '发货日期',
  `status` INT NOT NULL COMMENT '状态。1 处理中，2 已批准，3 缺货待补，4 已拒绝，5 已发货，6 已取消。本数据全部为 5',
  `online_order_flag` VARCHAR(1) NOT NULL COMMENT '是否网上下单。是为客户自己在网上下单，否为销售员下单（是、否）',
  `sales_order_number` VARCHAR(20) COMMENT '销售订单号',
  `purchase_order_number` VARCHAR(20) COMMENT '客户采购单号',
  `account_number` VARCHAR(20) COMMENT '账号',
  `customer_id` INT NOT NULL COMMENT '客户编号',
  `sales_person_id` INT COMMENT '销售员编号',
  `territory_id` INT COMMENT '销售区域编号',
  `bill_to_address_id` INT NOT NULL COMMENT '账单地址编号',
  `ship_to_address_id` INT NOT NULL COMMENT '送货地址编号',
  `ship_method_id` INT NOT NULL COMMENT '运输方式编号',
  `currency_rate_id` INT COMMENT '汇率编号。有值表示这张订单用到外币汇率',
  `sub_total` DECIMAL(19,4) NOT NULL COMMENT '小计。美元，各行金额之和',
  `tax_amt` DECIMAL(19,4) NOT NULL COMMENT '税额。美元',
  `freight` DECIMAL(19,4) NOT NULL COMMENT '运费。美元',
  `total_due` DECIMAL(12,4) COMMENT '应收总额。美元，小计 + 税额 + 运费',
  `comment` VARCHAR(20) COMMENT '备注',
  `credit_card_id` INT COMMENT '信用卡编号。为空表示没有用信用卡',
  PRIMARY KEY (`sales_order_id`),
  KEY `customer_id` (`customer_id`),
  KEY `sales_person_id` (`sales_person_id`),
  KEY `territory_id` (`territory_id`),
  KEY `bill_to_address_id` (`bill_to_address_id`),
  KEY `ship_to_address_id` (`ship_to_address_id`),
  KEY `ship_method_id` (`ship_method_id`),
  KEY `currency_rate_id` (`currency_rate_id`),
  KEY `credit_card_id` (`credit_card_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='销售订单。客户下的订单。全部已经发货（status 为 5）。';

CREATE TABLE `sales_order_header_sales_reason` (
  `sales_order_id` INT NOT NULL COMMENT '销售订单编号',
  `sales_reason_id` INT NOT NULL COMMENT '购买原因编号',
  PRIMARY KEY (`sales_order_id`,`sales_reason_id`),
  KEY `sales_reason_id` (`sales_reason_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='订单购买原因关系。记录某张订单的购买原因，一张订单可以有多个。';

CREATE TABLE `sales_person` (
  `business_entity_id` INT NOT NULL COMMENT '销售员编号。和员工、人员的编号相同',
  `territory_id` INT COMMENT '销售区域编号',
  `sales_quota` DECIMAL(19,4) COMMENT '销售指标。美元',
  `bonus` DECIMAL(19,4) NOT NULL COMMENT '奖金。美元，完成指标后发放',
  `commission_pct` DECIMAL(19,4) NOT NULL COMMENT '提成比例。小数',
  `sales_ytd` DECIMAL(19,4) NOT NULL COMMENT '今年累计销售额。美元，原库记录的数，不会随订单变化',
  `sales_last_year` DECIMAL(19,4) NOT NULL COMMENT '去年销售额。美元，原库记录的数',
  PRIMARY KEY (`business_entity_id`),
  KEY `territory_id` (`territory_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='销售员。负责门店客户的销售员。姓名在“人员”里，编号相同。';

CREATE TABLE `sales_person_quota_history` (
  `business_entity_id` INT NOT NULL COMMENT '销售员编号',
  `quota_date` DATE NOT NULL COMMENT '指标日期',
  `sales_quota` DECIMAL(19,4) NOT NULL COMMENT '销售指标。美元',
  `record_key` VARCHAR(20) COMMENT '记录编号。由本表主键各列拼成，日期写成 8 位数字，每条记录唯一',
  PRIMARY KEY (`business_entity_id`,`quota_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='销售指标记录。销售员各期的销售指标。';

CREATE TABLE `sales_reason` (
  `sales_reason_id` INT NOT NULL COMMENT '购买原因编号',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  `reason_type` VARCHAR(20) NOT NULL COMMENT '原因类别',
  PRIMARY KEY (`sales_reason_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='购买原因。客户购买的原因，例如价格、促销、质量。';

CREATE TABLE `sales_tax_rate` (
  `sales_tax_rate_id` INT NOT NULL COMMENT '税率编号',
  `state_province_id` INT NOT NULL COMMENT '州省编号',
  `tax_type` INT NOT NULL COMMENT '适用范围。1 零售，2 批发，3 全部',
  `tax_rate` DECIMAL(19,4) NOT NULL COMMENT '税率。百分数',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  PRIMARY KEY (`sales_tax_rate_id`),
  KEY `state_province_id` (`state_province_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='销售税率。各州省的税率。';

CREATE TABLE `sales_territory` (
  `territory_id` INT NOT NULL COMMENT '销售区域编号',
  `name` VARCHAR(20) NOT NULL COMMENT '名称',
  `country_region_code` VARCHAR(20) NOT NULL COMMENT '国家地区代码',
  `territory_group` VARCHAR(20) NOT NULL COMMENT '大区',
  `sales_ytd` DECIMAL(19,4) NOT NULL COMMENT '今年累计销售额。美元，原库记录的数，不会随订单变化',
  `sales_last_year` DECIMAL(19,4) NOT NULL COMMENT '去年销售额。美元，原库记录的数',
  `cost_ytd` DECIMAL(19,4) NOT NULL COMMENT '今年累计成本。美元',
  `cost_last_year` DECIMAL(19,4) NOT NULL COMMENT '去年成本。美元',
  PRIMARY KEY (`territory_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='销售区域。销售区域，归在北美、欧洲、太平洋三个大区下。';

CREATE TABLE `sales_territory_history` (
  `business_entity_id` INT NOT NULL COMMENT '销售员编号',
  `territory_id` INT NOT NULL COMMENT '销售区域编号',
  `start_date` DATE NOT NULL COMMENT '开始日期',
  `end_date` DATE COMMENT '结束日期。为空表示现在仍有效',
  `record_key` VARCHAR(20) COMMENT '记录编号。由本表主键各列拼成，日期写成 8 位数字，每条记录唯一',
  PRIMARY KEY (`business_entity_id`,`start_date`,`territory_id`),
  KEY `territory_id` (`territory_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='销售员区域记录。销售员负责过哪些区域。end_date 为空的是当前区域。';

CREATE TABLE `scrap_reason` (
  `scrap_reason_id` INT NOT NULL COMMENT '报废原因编号',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  PRIMARY KEY (`scrap_reason_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='报废原因。生产报废的原因。';

CREATE TABLE `shift` (
  `shift_id` INT NOT NULL COMMENT '班次编号',
  `name` VARCHAR(20) NOT NULL COMMENT '名称',
  `start_time` TIME NOT NULL COMMENT '开始时间',
  `end_time` TIME NOT NULL COMMENT '结束时间',
  PRIMARY KEY (`shift_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='班次。早、中、晚班的起止时间。';

CREATE TABLE `ship_method` (
  `ship_method_id` INT NOT NULL COMMENT '运输方式编号',
  `name` VARCHAR(20) NOT NULL COMMENT '名称',
  `ship_base` DECIMAL(19,4) NOT NULL COMMENT '最低运费。美元',
  `ship_rate` DECIMAL(19,4) NOT NULL COMMENT '每磅运费。美元',
  PRIMARY KEY (`ship_method_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='运输方式。承运方式和基本运费。';

CREATE TABLE `shopping_cart_item` (
  `shopping_cart_item_id` INT NOT NULL COMMENT '购物车明细编号',
  `shopping_cart_id` VARCHAR(20) NOT NULL COMMENT '购物车编号',
  `quantity` INT NOT NULL COMMENT '数量',
  `product_id` INT NOT NULL COMMENT '产品编号',
  `date_created` DATETIME NOT NULL COMMENT '加入时间',
  PRIMARY KEY (`shopping_cart_item_id`),
  KEY `shopping_cart_id` (`shopping_cart_id`),
  KEY `product_id` (`product_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='购物车明细。网店购物车里还没有下单的产品。';

CREATE TABLE `special_offer` (
  `special_offer_id` INT NOT NULL COMMENT '促销编号',
  `description` VARCHAR(60) NOT NULL COMMENT '说明',
  `discount_pct` DECIMAL(19,4) NOT NULL COMMENT '折扣。小数，0.1 表示减一成',
  `type` VARCHAR(20) NOT NULL COMMENT '促销类型',
  `category` VARCHAR(20) NOT NULL COMMENT '适用对象。经销商、客户或不限',
  `start_date` DATE NOT NULL COMMENT '开始日期',
  `end_date` DATE NOT NULL COMMENT '结束日期',
  `min_qty` INT NOT NULL COMMENT '最低购买数量',
  `max_qty` INT COMMENT '最高购买数量',
  PRIMARY KEY (`special_offer_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='促销。促销和批量折扣。编号 1 是“没有折扣”。';

CREATE TABLE `special_offer_product` (
  `special_offer_id` INT NOT NULL COMMENT '促销编号',
  `product_id` INT NOT NULL COMMENT '产品编号',
  PRIMARY KEY (`special_offer_id`,`product_id`),
  KEY `product_id` (`product_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='促销产品关系。记录某个促销适用于哪些产品。';

CREATE TABLE `state_province` (
  `state_province_id` INT NOT NULL COMMENT '州省编号',
  `state_province_code` VARCHAR(20) NOT NULL COMMENT '州省代码',
  `country_region_code` VARCHAR(20) NOT NULL COMMENT '国家地区代码',
  `is_only_state_province_flag` VARCHAR(1) NOT NULL COMMENT '是否无州省代码。是表示没有州省代码，用国家代码代替（是、否）',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  `territory_id` INT NOT NULL COMMENT '销售区域编号',
  PRIMARY KEY (`state_province_id`),
  KEY `territory_id` (`territory_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='州省。州或省，归属某个国家和销售区域。';

CREATE TABLE `store` (
  `business_entity_id` INT NOT NULL COMMENT '门店编号',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  `sales_person_id` INT COMMENT '销售员编号',
  `annual_sales` DECIMAL(19,4) COMMENT '年销售额。美元',
  `annual_revenue` DECIMAL(19,4) COMMENT '年收入。美元',
  `bank_name` VARCHAR(60) COMMENT '开户银行',
  `business_type` VARCHAR(20) COMMENT '经营类型。BM 自行车制造，BS 自行车专卖，OS 其他运动用品',
  `year_opened` INT COMMENT '开业年份。没有平移',
  `specialty` VARCHAR(20) COMMENT '主营方向。Mountain 山地车，Road 公路车，Touring 旅行车',
  `square_feet` INT COMMENT '营业面积。平方英尺',
  `brands` VARCHAR(20) COMMENT '经营品牌数。例如 2、4+、AW',
  `internet` VARCHAR(20) COMMENT '上网方式',
  `number_employees` INT COMMENT '员工人数',
  PRIMARY KEY (`business_entity_id`),
  KEY `sales_person_id` (`sales_person_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='门店客户。经销本公司产品的零售店。';

CREATE TABLE `transaction_history` (
  `transaction_id` INT NOT NULL COMMENT '流水编号',
  `product_id` INT NOT NULL COMMENT '产品编号',
  `reference_order_id` INT NOT NULL COMMENT '来源单据编号。按流水类型分别是工单、销售订单或采购订单的编号',
  `reference_order_line_id` INT NOT NULL COMMENT '来源单据行号',
  `transaction_date` DATE NOT NULL COMMENT '流水日期',
  `transaction_type` VARCHAR(20) NOT NULL COMMENT '流水类型。W 生产工单，S 销售订单，P 采购订单',
  `quantity` INT NOT NULL COMMENT '数量。都是正数，进出方向看流水类型',
  `actual_cost` DECIMAL(19,4) NOT NULL COMMENT '实际成本。美元',
  PRIMARY KEY (`transaction_id`),
  KEY `product_id` (`product_id`),
  KEY `reference_order_id` (`reference_order_id`),
  KEY `reference_order_line_id` (`reference_order_line_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品流水。2026-01-27 以来的产品出入记录，来源有工单、销售订单和采购订单。更早的在“产品流水（归档）”。';

CREATE TABLE `transaction_history_archive` (
  `transaction_id` INT NOT NULL COMMENT '流水编号',
  `product_id` INT NOT NULL COMMENT '产品编号',
  `reference_order_id` INT NOT NULL COMMENT '来源单据编号。按流水类型分别是工单、销售订单或采购订单的编号',
  `reference_order_line_id` INT NOT NULL COMMENT '来源单据行号',
  `transaction_date` DATE NOT NULL COMMENT '流水日期',
  `transaction_type` VARCHAR(20) NOT NULL COMMENT '流水类型。W 生产工单，S 销售订单，P 采购订单',
  `quantity` INT NOT NULL COMMENT '数量。都是正数，进出方向看流水类型',
  `actual_cost` DECIMAL(19,4) NOT NULL COMMENT '实际成本。美元',
  PRIMARY KEY (`transaction_id`),
  KEY `product_id` (`product_id`),
  KEY `reference_order_id` (`reference_order_id`),
  KEY `reference_order_line_id` (`reference_order_line_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='产品流水（归档）。2026-01-26 及以前的产品出入记录。';

CREATE TABLE `unit_measure` (
  `unit_measure_code` VARCHAR(20) NOT NULL COMMENT '计量单位代码',
  `name` VARCHAR(20) NOT NULL COMMENT '名称',
  PRIMARY KEY (`unit_measure_code`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='计量单位。计量单位，用代码作编号。';

CREATE TABLE `vendor` (
  `business_entity_id` INT NOT NULL COMMENT '供应商编号',
  `account_number` VARCHAR(20) NOT NULL COMMENT '账号',
  `name` VARCHAR(60) NOT NULL COMMENT '名称',
  `credit_rating` INT NOT NULL COMMENT '信用评级。1 最好，5 最差',
  `preferred_vendor_status` VARCHAR(1) NOT NULL COMMENT '是否首选（是、否）',
  `active_flag` VARCHAR(1) NOT NULL COMMENT '是否仍在使用（是、否）',
  `purchasing_web_service_url` VARCHAR(60) COMMENT '采购接口网址',
  PRIMARY KEY (`business_entity_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='供应商。供应零件和产品的公司。';

CREATE TABLE `work_order` (
  `work_order_id` INT NOT NULL COMMENT '工单编号',
  `product_id` INT NOT NULL COMMENT '产品编号',
  `order_qty` INT NOT NULL COMMENT '计划数量',
  `stocked_qty` INT COMMENT '入库数量',
  `scrapped_qty` INT NOT NULL COMMENT '报废数量',
  `start_date` DATE NOT NULL COMMENT '开工日期',
  `end_date` DATE COMMENT '完工日期',
  `due_date` DATE NOT NULL COMMENT '要求完工日期',
  `scrap_reason_id` INT COMMENT '报废原因编号',
  `late_days` INT AS (GREATEST(DATEDIFF(`end_date`,`due_date`),0)) STORED COMMENT '逾期天数。完工日期晚于到期日期的天数，按期为 0',
  `delivery_status` VARCHAR(20) AS (IF(`end_date`>`due_date`,'逾期完工','按期完工')) STORED COMMENT '交付状态：按期完工、逾期完工',
  PRIMARY KEY (`work_order_id`),
  KEY `product_id` (`product_id`),
  KEY `scrap_reason_id` (`scrap_reason_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='生产工单。生产某个产品的工单。全部已经完工；end_date 晚于 due_date 的是逾期完工。';

CREATE TABLE `work_order_routing` (
  `work_order_id` INT NOT NULL COMMENT '工单编号',
  `product_id` INT NOT NULL COMMENT '产品编号',
  `operation_sequence` INT NOT NULL COMMENT '工序号',
  `location_id` INT NOT NULL COMMENT '地点编号',
  `scheduled_start_date` DATE NOT NULL COMMENT '计划开始日期',
  `scheduled_end_date` DATE NOT NULL COMMENT '计划结束日期',
  `actual_start_date` DATE COMMENT '实际开始日期',
  `actual_end_date` DATE COMMENT '实际结束日期',
  `actual_resource_hrs` DECIMAL(9,4) COMMENT '实际工时。小时',
  `planned_cost` DECIMAL(19,4) NOT NULL COMMENT '计划成本。美元',
  `actual_cost` DECIMAL(19,4) COMMENT '实际成本。美元',
  PRIMARY KEY (`work_order_id`,`product_id`,`operation_sequence`),
  KEY `product_id` (`product_id`),
  KEY `location_id` (`location_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci COMMENT='工单工序。工单在各工作中心的加工步骤，有计划和实际的时间、成本。';
