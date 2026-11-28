# 安装实现与开发工具

客户和伙伴使用一键体验或离线包导入，操作见[安装与验收指南](../docs/openbkn-hand-import-guide_cn.md)。本目录不是独立安装入口。

标准 hooks 使用下列脚本完成安装和验证：

| 用途 | 脚本 |
| --- | --- |
| 数据加载 | `load_sample_data.py`（由 `db/load_supply.py` 调用） |
| 知识网络导入与资源绑定 | `import_kn.py`、`setup_catalog.py`、`bind_kn_resources.py`、`setup_kit_plan_dataset.py`、`setup_metrics.py` |
| 函数和 Skill 发布 | `register_native_function_toolbox.py`、`register_skills.py` |
| 平台验收 | `smoke_test.py` |

`fn/planning.py` 是两个原生计算函数（可做数量与可承诺量、需求齐套与缺料）的实现，`fn/kitrules.py` 是齐套检查与产线可生产的唯一实现，排程规则函数（`schedule_rules.py`）和齐套排产函数（`kit_schedule.py`，写入齐套排产计划时记录的齐套结论）都用它，`fn/kitplan.py` 只放齐套状态取值，`setup_kit_plan_dataset.py` 在安装时建计划数据集并写入排产历史、建空的交期变更单数据集，`date_change.py` 是交期变更（提交即批准，写交期变更单）和告警通知（只记录）两个函数的实现，`setup_metrics.py` 按依赖顺序建好并发布 `kn/object_metrics/` 里的对象指标（平台没有指标时跳过），`managed_execution.py` 负责函数运行时读取数据，由注册脚本打包发布。`config.example.yaml` 是开发参考，标准安装 hooks 自动生成运行配置。`verify_sample.py` 校验源码交付契约。

开发检查可在样例目录执行：

```sh
PYTHONPATH=tools python -m pytest tools/tests -q
```

离线检查不能代替实际安装与 MCP 业务验收；评测说明见 [v4 业务场景测试集](../bkn-eval/baselines/2026-10-30-business-scenarios-v4/README.md)。
