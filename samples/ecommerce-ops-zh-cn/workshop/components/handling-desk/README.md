# 售后协同处置台

组件从 after_sales_case、as_collaboration_summary 和 as_collaboration_record 读取售后事实、进展和历史。配置中的 selection 关联当前售后单，actions 指定登记、升级和主管处理的七项行动。每次确认生成 submission_id，同一次行动重放使用相同编号。结果不确定时先查看登记历史，再决定是否重新提交。

使用 1755 号单体验升级、退回、补材料与同意，使用 1815 号单核对少退。不会直接退款或修改售后原始事实。
