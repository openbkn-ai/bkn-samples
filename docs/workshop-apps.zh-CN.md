# 样例自带的 Workshop 应用

只有企业版安装随样例附带的 Workshop 应用。社区版和专业版在首次安装及重试时都会跳过应用创建、组件上传和应用发布。专业版仍安装知识网络支持的函数和指标。

样例可以自带 Workshop 应用，安装后直接在样例自己的知识网络上打开使用。把应用带到客户环境用的也是同一个文件：在应用列表里导出，再到客户环境导入。

## 应用文件是什么

应用文件（`<名称>.app.yaml`）就是应用列表导出的应用草稿，原样保存。

- `dependencies.knowledgeNetwork` 指应用所基于的知识网络。
- `sources[].objectType`、行动 ID（`…operations[].action.id`）和各字段名，按 ID 指向该网络的对象类、行动和属性。
- 规则函数（`programRuleTools[]` 和 `resourceRuleTools[]`）用 `tool.boxName`（工具箱名）和 `tool.toolName`（函数名）指明。导出文件还带着 `tool.box` / `tool.tool`，也就是原环境里的 ID。这些 ID 换了环境就没用了：在新环境里找不到这些 ID 时，Workshop 会按工具箱名和函数名调用同名函数。
- `app.id` 是导出时那个应用的 ID，导入或安装时会给新应用分配新的 ID。
- `components[]` 列出页面用到的自定义组件：每个 `type`（`x-<前缀>.<名称>`）和画它的组件包 `package`。Workshop 按组件包文件的 SHA-256 保存，同样的文件在哪个环境里都是同一个组件包 ID。应用列表的导出只有这个文件，不带组件包。样例里的应用文件可以不写 `package`，安装时按上传后的 ID 写入。
- 指标卡片和图表系列用 `metric: { id, version }` 指对象指标。平台建指标时总是分配新 ID，所以换了环境 ID 就不对了；指标的 `code` 在一个网络里唯一，换环境不变。

## 给样例加应用

1. 安装样例后，在应用工坊里基于样例的知识网络建好应用，排程应用可使用项目排程甘特和资源排产甘特。
2. 在应用列表里导出。
3. 保存为 `samples/<样例>/workshop/apps/<名称>.app.yaml`。安装器可以直接用导出文件。仓库里的副本最好不带环境 ID：删掉 `app.id` 和规则函数里的 `box` / `tool` 两行。
4. 其他语言的样例各带一份，在该样例的网络上建，文案用该语言。
5. 应用用到自定义组件时，把每个组件包放进 `samples/<样例>/workshop/components/<目录>/`：组件包的文件，`manifest.json` 在最上层。`workshop pull` 写进工程目录 `components/` 的就是这个样子，可以直接拷过来。组件要打包生成的（例如把 three.js 打进去），打包结果不进仓库：源码放在 `workshop/component-sources/<目录>/`，带 `package.json`（`build` 脚本把组件包文件写到 `dist/`）和 `package-lock.json`；组件包目录只放 `manifest.json` 等其余文件，应用文件里删掉 `package` 一行。构建候选包时在临时目录运行 `npm ci --ignore-scripts` 和 `npm run build`，`dist/` 里的文件放进组件包目录。
6. 应用用到对象指标时，把每个指标的定义放进 `samples/<样例>/kn/object_metrics/<code>.json`（`bkn pull` 拉下来的定义），保留导出时的 `id`：它是样例给这个指标起的名字，应用文件里的 `metric.id` 照旧写它。样例的平台安装步骤负责建好并发布这些指标。

安装器逐个检查：

- `apiVersion` 为 `workshop.openbkn.ai/v1`；
- 应用有名称，不超过 128 个字符；
- `dependencies.knowledgeNetwork.id` 是样例的知识网络；
- 至少有一个页面；
- 每个规则函数都写了 `boxName` 和 `toolName`；
- `components[]` 里的每个组件在 `workshop/components/` 下都有组件包目录，其 `manifest.json` 写的就是这个 `type`；两个目录不能是同一个类型，每个组件包打包后不超过 5 MiB；
- 每个 `metric.id` 都是 `kn/object_metrics/` 里某个定义的 `id`。

构建候选包时还检查：每个源码目录都有 `package.json` 和 `package-lock.json`，构建成功并在 `dist/` 写出文件，且这些文件没有同名文件已在仓库里。

同一样例的应用不能重名。

## 安装与卸载

- 安装包带上 `workshop/` 目录，并声明能力 `sample.workshop-apps`；带组件包时还声明 `sample.workshop-components`，应用用到对象指标时还声明 `sample.workshop-metrics`。不支持这些能力的样例服务会在下载前拒绝这个包。
- 平台检查通过后，安装器依次：
  1. 只在本次安装创建的工具箱里，按工具箱名和函数名查出每个规则函数的 ID，写进应用；找不到函数就在创建任何应用之前失败，并报出缺少哪些函数。按 `kn/object_metrics/` 里的定义把每个 `metric.id` 换成指标的 `code`，在样例网络已发布的指标里按 `code` 查出本次安装的 ID 和版本，写进应用；找不到指标同样在创建应用之前失败，并报出缺少哪些指标。
  2. 在样例网络上逐个创建应用，把文件写为草稿。
  3. 把应用用到的组件包打成 zip 上传进应用；文件里没写组件包 ID，或与 Workshop 返回的不同时，按返回的 ID 保存草稿。
  4. 发布应用，使其页面能从应用列表打开。
  5. 把应用 ID 记在安装记录（`workshopApps`）里，每次变更后立即写入。
- 再次安装或重试失败的安装时，先删除记录中的应用和样例网络上的同名应用，再重新创建。
- 卸载时先删除记录中的应用，再删除它们所在的知识网络。组件包留在平台上：Workshop 没有删除组件包的接口，别处的应用也可能用着同一个组件包。
- 安装的管理员需要有创建 Workshop 应用的权限。
- Workshop 属于企业版。平台没有 Workshop 时，它的所有接口都返回 404，安装器就安装样例而不带应用，诊断日志记下跳过了这一步。

## 在客户环境复用应用（给 FDE）

### 1. 导出

在应用列表里打开应用的菜单，选择导出，得到 `<应用 ID>.app.yaml`。样例的应用也可以直接用仓库里 `workshop/apps/` 下的文件。

### 2. 准备客户环境

应用只读写文件里写到的东西。导入前，客户环境要具备：

- **同 ID 的知识网络对象。** 每个 `sources[].objectType` 及应用用到的属性都要存在，ID 相同。应用用到的属性见 `field`、`start`、`resourceKey`、`taskName`、`target`、`pairs` 等。供应链应用用到需求预测单、齐套排产计划、产线、停线窗口，产线检查还要用到产品。装上样例就全有；用客户自己的网络时，先建好或对应好这些对象类。
- **应用会执行的行动。** 即 `operations` 下的 `action.id`，例如供应链应用的 `<网络>_kitplan_create` 和 `<网络>_kitplan_adjust`。它们要在该网络上存在，且参数与文件中的映射一致。
- **规则函数。** 要挂载在名称等于文件中 `boxName` 的工具箱里，并以 `toolName` 的名称启用。中文样例是 `供应链原生计算函数` / `齐套检查`、`产线可生产`，英文样例是 `Supply_EN_Functions` / `Kit_Check`、`Line_Can_Build`。找不到函数时，页面上显示“未能校验”，方案不能采用。

### 3. 导入

1. 在应用列表里选择“导入”，选中文件。
2. Workshop 按 `dependencies.knowledgeNetwork` 在你能看到的网络里先按 ID、再按名称匹配，对照该网络检查对象类和行动，然后新建一个草稿应用。
3. 如果同名应用已经存在，先改文件里的名称，方便区分。
4. 在构建器里用预览打开草稿；要让业务用户使用，就发布它。

样例安装器按工具箱名和函数名绑定 ID 并上传组件包。跨环境手动导入时，需先确认当前环境能读取对应组件包，再核对函数绑定。

### 4. 改成客户自己的数据

- **网络或对象类 ID 不同：** 导入前修改文件中的 `dependencies.knowledgeNetwork.id`、每个 `objectType` 和行动 ID，字段名与客户的属性保持一致。
- **状态取值不同**（例如“已取消”“已关闭”）：同时改 `where`、`finishedValue`、`active` 和 `classify` 各个分支的取值。待排需求等派生数据靠这些取值互相对上。
- **文案和语言不同：** 页面标题、图层名称和计算字段名称都是文件里的普通文本。翻译时连同筛选条件要比较的分类取值一起改。
- 函数名称变化时，在 `resourceRuleTools` 中核对工具箱与函数名称。

### 供应链 · 齐套排产

中英文的 `kit-schedule.app.yaml` 保留两页。第一页面向交付，按预测单号和产品编码匹配有效计划，第二页用于首次排产和改排。中文样例的申请审批流程在独立的 `schedule.app.yaml` 中。

1. 在需求范围选择 `YCD2026100200000061`，应看到六款产品。切到按产品，选择同单的 `U00-000151`。待排仅表示没有匹配的有效计划，不能据此断定缺料或延期。
2. 在产线视角查看当前需求，选择待排产品，指定产线和日期。先核对产线能力、并行上限及停线，再核对齐套。其他需求在同一产线的占用仍参与计算。
3. 核对操作。首次排产用创建计划，已有计划用调整计划。冲突时先改日期或换线。加入方案后回到需求页核对目标与起止日期。只有正式采用才写回，跟练时丢弃方案。

### 制造业：机台排产

制造业样例各带一个应用 `workshop/apps/machine-scheduling.app.yaml`：中文网络 `manufacturing_industry_zh_cn` 上的 **机台排产**，英文网络 `manufacturing_industry_en_us` 上的 **Machine Scheduling**。它把工序和维修工单排到生产设备上，直接修改这两种对象，所以只有一页，没有计划记录。

客户环境需要（按 ID）：

- **调度对象：** `manufacturing_operations`（日期 `planned_start_date` / `planned_end_date`，机台 `planned_machine_id`，`status`，`production_order_id`，`operation_name`，`predecessor_operation_id`）和 `maintenance_work_orders`（`planned_start_date` / `planned_end_date`，`machine_id`，应保养日 `planned_date`，`status`，`maintenance_plan_id`）。
- **资源和关联：** `production_machines`（`machine_name`、`work_center_id`）、`work_centers`（`work_center_name`）、`production_orders`（`due_date`，工序的目标）和 `maintenance_plans`（`plan_name`，维修单试排时显示），以及文件里用到的关系：工序的生产工单、前序工序，设备的工作中心，维修工单的保养计划。
- **行动：** `<网络>_adjust_operation_schedule`（工序、计划机台、开始、结束）和 `<网络>_adjust_maintenance_work_order`（维修工单、开始、结束）。维修工单只能改时间，留在本设备那一行。
- **规则函数**，在工具箱 `制造业排程规则`（中文）或 `Manufacturing_Schedule_Rules`（英文）里：`工单齐套` / `Work_Order_Kit`、`设备能力` / `Machine_Capability`、`人员资质与班次` / `Operator_Qualification_And_Shift`、`换型提示` / `Changeover`。它们自己读网络里的物料、能力、排班和工艺对象；客户网络需要相同的对象类，或者用同名的函数换成客户自己的。英文应用页面上的规则名称是 Work order kit、Machine capability、Operator qualification and shift、Changeover：页面名称是 `name`，函数是 `tool.toolName`。

#### 试排一次机台冲突

1. 在同一页上下放置两个资源排产甘特（随包提供），共享设备档案和方案。两处均开启独占，每台设备同一时段只容纳一项任务。上图把维修作为不可用时段，下图把生产作为不可用时段。已完成值分别为 `已完成` 和 `completed`。
2. 将基准日期设为 2027-03-01。在下图选择维修单 `MWO-042`，保持原机台，将结束日期延至 3 月 14 日。此时 4 号机台已被工序 `OP-2703-09-10` 占用，不能加入方案。收起试排。
3. 在上图选择这道工序，点击调整。4 号机台的五轴铣削能力暂停。保留 3 月 13 至 14 日，改选 `MACH-MILL-01`。核对齐套、设备能力、人员资质与班次、换型。前三项通过后，确认换型提醒并加入方案。
4. 再次试排同一维修单。原机台对应时段已释放。核对工单交期和后续工序，确认维修单只改起止日期。跟练时丢弃方案。正式采用前应复核最新占用和行动权限。

### 排程函数随应用迁移

项目排程和资源排产组件分别使用 `programRuleTools[].tool` 和 `resourceRuleTools[].tool`，通过 `boxName`、`toolName` 定位。模型数据源的 `sources[].model.tool` 使用 `boxName`、`name`。安装时应先注册并启用对应函数，再生成应用。应用文件不包含函数实现，申请事件、建议行动、写入目标需由样例安装步骤提供。
