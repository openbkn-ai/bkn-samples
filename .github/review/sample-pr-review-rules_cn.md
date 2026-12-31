# 样例 PR 的 AI 审核

审核规则只有一份：[.github/REVIEW_RULES.md](../../.github/REVIEW_RULES.md)。AI 检查能否安装体验、更新安全、版本真实性和可插拔兼容；只阻断有源码证据且经过独立复核的问题。

工作流参考 [foundry #1985](https://github.com/openbkn-ai/bkn-foundry/pull/1985) 和 [studio #814](https://github.com/openbkn-ai/bkn-studio/pull/814) 的四阶段机制。执行器是 Claude Code Action，模型为 Claude Opus 5.5：review 用 effort `high`，verify 用 effort `xhigh`。

每次以 main 为目标的同仓 PR 开启、重开、转为 ready 或推送新提交都会审；数据、KN JSON、BKN 和 SKILL.md 同样纳入范围。维护者可以在 PR 顶层评论写 `/review`、`@deepseek` 或兼容口令 `@claude` 复评，也可以在 main 手动填 PR 号触发。行内评论作为审核材料读取，不直接触发。

流程：固定提交和范围 → AI 评审 → 独立复核阻塞项 → 确定性脚本统一表态。无阻塞时批准，有复核通过的阻塞时请求修改；模型失败、没审完、复核缺失或结果过期不批准。待确认意见不阻断。合并由人决定。

吸收 Studio 的简短意见和复评收敛规则，以及 foundry 当前的阻塞项跨轮记录。未关闭问题保存在可信审核 bot 的评审正文中，每轮逐项复核；有证据确认已修复或不成立才关闭，无法核实保留并使最终检查失败。无需手动撤销口令，作者说明理由后用 `/review` 请求核实即可。待确认首轮最多两条、复评最多一条，由脚本控制。评审正文还记录上次完整读完源码的提交及其对比基线：此后新版本或基线版本变化过的 PR 文件，复评都必须读完；从未完整读完，或其中一个提交已不存在时，重读整个 PR。

自动入口使用 `pull_request`，规则和脚本从可信默认分支读取；PR 内容从 Git 对象读取并导出成纯文本，不签出或运行。第一轮没有有效结果或留有未审源码时，自动补审，最多两轮。AI 作业的 GitHub token 只读；可信 plan 发布 pending 状态，最终 job 发布结果与表态。运行期间 head 或 base 改变会丢弃过期结论。首期不自动审 fork 和 draft PR。

首次启用须先由人审阅引入 PR，将规则、脚本和工作流合入 main，并配置 `CLAUDE_CODE_OAUTH_TOKEN`。修改审核工作流的 PR 须由人审阅。需要强制门槛时要求提交状态 `sample-ai-review`，并启用新提交后的批准失效。该状态绑定实际审核的 head SHA，自动审核、评论复评与手动入口更新同一状态。GitHub 不允许 Actions 批准时，结果改贴评论，不冒充 APPROVED；也可沿用 reviewer App 的配置。

状态缺失、pending、failure 或 error 都不满足审核门槛。不能将原生 verdict job 作为门槛：评论或手动运行的 job 可能关联 main，无法替代 PR head 上的失败检查。

初版确定性扫描工作流和 CODEOWNERS 占位示例已移除，AI 按简明规则审核，现有契约 CI 继续独立把关。当前 v1alpha1 根 VERSION 保持兼容，独立发布协议、实际安装验收和正式发布门槛是后续交付任务。

详见 [工作流配置说明](../../.github/workflows/README.md)。未运行真实 AI review 或平台安装验收。
