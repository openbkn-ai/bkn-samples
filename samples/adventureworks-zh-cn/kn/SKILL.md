---
name: adventureworks-full
description: 自行车制造商经营全景（AdventureWorks），查询销售、采购、生产、库存和人力资源数据
---

# 自行车制造商经营全景（AdventureWorks）

一家虚构的自行车制造商的完整业务，67 个对象类，分 8 个概念组。数据来自微软 AdventureWorks 示例库，日期整体后移 546 天，数字没有改。

业务日期是 2026-12-29，“现在、今天、当前”都指这一天。金额单位是美元。

- 客户分两种：门店客户通过 store_id 找到门店，个人零售客户通过 person_id 找到人员。
- 人员、员工、销售员、门店、供应商共用一套主体编号，地址和联系人都通过“往来主体”查到。
- 员工的上下级通过 manager_id 逐级查。
- 销售额按订单行的 line_total 或订单的 sub_total 计算，不含税和运费；total_due 含税和运费。
- 产品总库存要把产品库存里各地点的 quantity 加起来。
- 销售订单全部已发货，生产工单全部已完工。
- 采购比销售多记了几个月：有采购订单和产品流水的日期晚于业务日期，统计到“今天”为止时要按日期排除。

## 销售与客户

客户、销售订单、促销、购物车和付款用的信用卡。

- 客户：object_types/customer.bkn
- 门店客户：object_types/store.bkn
- 销售订单：object_types/sales_order.bkn
- 销售订单行：object_types/sales_order_detail.bkn
- 订单购买原因关系：object_types/sales_order_reason.bkn
- 购买原因：object_types/sales_reason.bkn
- 促销：object_types/special_offer.bkn
- 促销产品关系：object_types/special_offer_product.bkn
- 购物车明细：object_types/shopping_cart_item.bkn
- 信用卡：object_types/credit_card.bkn
- 人员信用卡关系：object_types/person_credit_card.bkn

## 销售团队与区域

销售员、销售指标和销售区域。

- 销售员：object_types/sales_person.bkn
- 销售指标记录：object_types/sales_person_quota_history.bkn
- 销售区域：object_types/sales_territory.bkn
- 销售员区域记录：object_types/sales_territory_history.bkn

## 税率与货币

销售税率、货币和汇率。

- 销售税率：object_types/sales_tax_rate.bkn
- 货币：object_types/currency.bkn
- 汇率：object_types/currency_rate.bkn
- 国家货币关系：object_types/country_region_currency.bkn

## 产品资料

产品分类、型号、说明、图片、文档、标价和成本。

- 产品：object_types/product.bkn
- 产品大类：object_types/product_category.bkn
- 产品小类：object_types/product_subcategory.bkn
- 产品型号：object_types/product_model.bkn
- 产品说明：object_types/product_description.bkn
- 型号说明关系：object_types/product_model_description.bkn
- 语言：object_types/culture.bkn
- 产品标价历史：object_types/product_list_price_history.bkn
- 产品成本历史：object_types/product_cost_history.bkn
- 产品评价：object_types/product_review.bkn
- 产品图片：object_types/product_photo.bkn
- 产品图片关系：object_types/product_product_photo.bkn
- 技术文档：object_types/document.bkn
- 产品文档关系：object_types/product_document.bkn
- 装配图：object_types/illustration.bkn
- 型号装配图关系：object_types/product_model_illustration.bkn
- 计量单位：object_types/unit_measure.bkn

## 生产与库存

物料清单、工单、工序、库存和产品流水。

- 物料清单：object_types/bill_of_materials.bkn
- 生产工单：object_types/work_order.bkn
- 工单工序：object_types/work_order_routing.bkn
- 报废原因：object_types/scrap_reason.bkn
- 库位与工作中心：object_types/location.bkn
- 产品库存：object_types/product_inventory.bkn
- 产品流水：object_types/product_transaction.bkn
- 产品流水（归档）：object_types/product_transaction_archive.bkn

## 采购与供应商

供应商、供货条件和采购订单。

- 供应商：object_types/vendor.bkn
- 供应商供货条件：object_types/product_vendor.bkn
- 采购订单：object_types/purchase_order.bkn
- 采购订单行：object_types/purchase_order_detail.bkn
- 运输方式：object_types/ship_method.bkn

## 人员与地址

人员、联系方式、地址和地区。

- 人员：object_types/person.bkn
- 往来主体：object_types/business_entity.bkn
- 主体地址关系：object_types/business_entity_address.bkn
- 主体联系人关系：object_types/business_entity_contact.bkn
- 联系人角色：object_types/contact_type.bkn
- 地址：object_types/address.bkn
- 地址类型：object_types/address_type.bkn
- 邮箱：object_types/email_address.bkn
- 人员电话：object_types/person_phone.bkn
- 电话类型：object_types/phone_number_type.bkn
- 州省：object_types/state_province.bkn
- 国家地区：object_types/country_region.bkn

## 人力资源

部门、员工、班次、任职、调薪和应聘。

- 员工：object_types/employee.bkn
- 部门：object_types/department.bkn
- 班次：object_types/shift.bkn
- 员工任职记录：object_types/employee_department_history.bkn
- 员工调薪记录：object_types/employee_pay_history.bkn
- 应聘者：object_types/job_candidate.bkn

## 关系

- 员工的人员：relation_types/employee_business_entity.bkn
- 员工的上级员工：relation_types/employee_manager.bkn
- 员工任职记录的部门：relation_types/employee_department_history_department.bkn
- 员工任职记录的员工：relation_types/employee_department_history_business_entity.bkn
- 员工任职记录的班次：relation_types/employee_department_history_shift.bkn
- 员工调薪记录的员工：relation_types/employee_pay_history_business_entity.bkn
- 地址的州省：relation_types/address_state_province.bkn
- 主体地址关系的地址：relation_types/business_entity_address_address.bkn
- 主体地址关系的地址类型：relation_types/business_entity_address_address_type.bkn
- 主体地址关系的往来主体：relation_types/business_entity_address_business_entity.bkn
- 主体联系人关系的联系人：relation_types/business_entity_contact_person.bkn
- 主体联系人关系的联系人角色：relation_types/business_entity_contact_contact_type.bkn
- 主体联系人关系的往来主体：relation_types/business_entity_contact_business_entity.bkn
- 邮箱的人员：relation_types/email_address_business_entity.bkn
- 人员的往来主体：relation_types/person_business_entity.bkn
- 人员电话的人员：relation_types/person_phone_business_entity.bkn
- 人员电话的电话类型：relation_types/person_phone_phone_number_type.bkn
- 州省的国家地区：relation_types/state_province_country_region.bkn
- 州省的销售区域：relation_types/state_province_territory.bkn
- 物料清单的上级组件：relation_types/bill_of_materials_product_assembly.bkn
- 物料清单的零件：relation_types/bill_of_materials_component.bkn
- 物料清单的计量单位：relation_types/bill_of_materials_unit_measure.bkn
- 产品的尺寸单位：relation_types/product_size_unit_measure.bkn
- 产品的重量单位：relation_types/product_weight_unit_measure.bkn
- 产品的产品型号：relation_types/product_product_model.bkn
- 产品的产品小类：relation_types/product_product_subcategory.bkn
- 产品成本历史的产品：relation_types/product_cost_history_product.bkn
- 产品库存的地点：relation_types/product_inventory_location.bkn
- 产品库存的产品：relation_types/product_inventory_product.bkn
- 产品标价历史的产品：relation_types/product_list_price_history_product.bkn
- 型号说明关系的产品说明：relation_types/product_model_description_product_description.bkn
- 型号说明关系的语言：relation_types/product_model_description_culture.bkn
- 型号说明关系的产品型号：relation_types/product_model_description_product_model.bkn
- 产品评价的产品：relation_types/product_review_product.bkn
- 产品小类的产品大类：relation_types/product_subcategory_product_category.bkn
- 产品流水的产品：relation_types/product_transaction_product.bkn
- 产品流水（归档）的产品：relation_types/product_transaction_archive_product.bkn
- 生产工单的产品：relation_types/work_order_product.bkn
- 生产工单的报废原因：relation_types/work_order_scrap_reason.bkn
- 工单工序的地点：relation_types/work_order_routing_location.bkn
- 工单工序的工单：relation_types/work_order_routing_work_order.bkn
- 工单工序的产品：relation_types/work_order_routing_product.bkn
- 供应商供货条件的产品：relation_types/product_vendor_product.bkn
- 供应商供货条件的计量单位：relation_types/product_vendor_unit_measure.bkn
- 供应商供货条件的供应商：relation_types/product_vendor_business_entity.bkn
- 采购订单行的产品：relation_types/purchase_order_detail_product.bkn
- 采购订单行的采购订单：relation_types/purchase_order_detail_purchase_order.bkn
- 采购订单的制单员工：relation_types/purchase_order_employee.bkn
- 采购订单的供应商：relation_types/purchase_order_vendor.bkn
- 采购订单的运输方式：relation_types/purchase_order_ship_method.bkn
- 供应商的往来主体：relation_types/vendor_business_entity.bkn
- 国家货币关系的国家地区：relation_types/country_region_currency_country_region.bkn
- 国家货币关系的货币：relation_types/country_region_currency_currency.bkn
- 汇率的原货币：relation_types/currency_rate_from_currency.bkn
- 汇率的目标货币：relation_types/currency_rate_to_currency.bkn
- 客户的个人：relation_types/customer_person.bkn
- 客户的门店：relation_types/customer_store.bkn
- 客户的销售区域：relation_types/customer_territory.bkn
- 销售订单行的销售订单：relation_types/sales_order_detail_sales_order.bkn
- 销售订单行的促销产品关系：relation_types/sales_order_detail_special_offer_product.bkn
- 销售订单行的产品：relation_types/sales_order_detail_product.bkn
- 销售订单行的促销：relation_types/sales_order_detail_special_offer.bkn
- 销售订单的账单地址：relation_types/sales_order_bill_to_address.bkn
- 销售订单的送货地址：relation_types/sales_order_ship_to_address.bkn
- 销售订单的汇率：relation_types/sales_order_currency_rate.bkn
- 销售订单的客户：relation_types/sales_order_customer.bkn
- 销售订单的销售员：relation_types/sales_order_sales_person.bkn
- 销售订单的运输方式：relation_types/sales_order_ship_method.bkn
- 销售订单的销售区域：relation_types/sales_order_territory.bkn
- 销售订单的信用卡：relation_types/sales_order_credit_card.bkn
- 订单购买原因关系的购买原因：relation_types/sales_order_reason_sales_reason.bkn
- 订单购买原因关系的销售订单：relation_types/sales_order_reason_sales_order.bkn
- 销售员的员工：relation_types/sales_person_business_entity.bkn
- 销售员的销售区域：relation_types/sales_person_territory.bkn
- 销售指标记录的销售员：relation_types/sales_person_quota_history_business_entity.bkn
- 销售税率的州省：relation_types/sales_tax_rate_state_province.bkn
- 销售区域的国家地区：relation_types/sales_territory_country_region.bkn
- 销售员区域记录的销售员：relation_types/sales_territory_history_business_entity.bkn
- 销售员区域记录的销售区域：relation_types/sales_territory_history_territory.bkn
- 购物车明细的产品：relation_types/shopping_cart_item_product.bkn
- 促销产品关系的产品：relation_types/special_offer_product_product.bkn
- 促销产品关系的促销：relation_types/special_offer_product_special_offer.bkn
- 门店客户的往来主体：relation_types/store_business_entity.bkn
- 门店客户的销售员：relation_types/store_sales_person.bkn
- 人员信用卡关系的人员：relation_types/person_credit_card_business_entity.bkn
- 人员信用卡关系的信用卡：relation_types/person_credit_card_credit_card.bkn
- 技术文档的负责人：relation_types/document_owner.bkn
- 技术文档的上级文档：relation_types/document_parent_node.bkn
- 产品文档关系的产品：relation_types/product_document_product.bkn
- 产品文档关系的技术文档：relation_types/product_document_document_node.bkn
- 产品图片关系的产品：relation_types/product_product_photo_product.bkn
- 产品图片关系的图片：relation_types/product_product_photo_product_photo.bkn
- 型号装配图关系的产品型号：relation_types/product_model_illustration_product_model.bkn
- 型号装配图关系的装配图：relation_types/product_model_illustration_illustration.bkn
- 应聘者的员工：relation_types/job_candidate_employee.bkn
