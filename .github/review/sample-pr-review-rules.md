# AI review for sample pull requests

The concise review policy lives in [.github/REVIEW_RULES.md](../../.github/REVIEW_RULES.md).
The AI reviewer checks installation correctness, update safety, version integrity and
pluggable compatibility. Only source-backed findings confirmed by an independent
verification pass request changes. Advisory questions do not block.

The workflow follows Foundry PR #1985 and Studio PR #814: plan, review, verify,
then a deterministic verdict. It uses Claude Code Action with Claude Opus 5.5:
review runs at effort `high`, verify at `xhigh`.

Each ready, same-repository PR update is reviewed, including data and skill
Markdown. Maintainers can request another round using `/review`, `@deepseek`, or
the compatible `@claude` command in a top-level PR comment. Rules and controllers come
from main; the automatic entry point is `pull_request`. PR source is read from
Git objects and exported as inert text without executing it. Up to two more passes run
when the last one leaves no valid result or lists unread source. Missing or incomplete
reviews and stale commit results cannot approve. Humans decide whether to merge.

Unresolved findings persist in reviews authored by the configured reviewer bot.
Every round independently verifies both old and new findings. Only source-backed
proof of a fix or an incorrect finding closes it; incomplete verification keeps
the finding and fails the final check. Advisory output is capped at two items on
the first round and one on later rounds by the deterministic controller.

The review state also records the last commit whose source was read in full, and
its diff base. A re-review must read every PR file whose new or base version has
changed since then. If no round has finished reading, or one of those commits is
gone, it reads the whole PR again.

The gate is the explicit `sample-ai-review` commit status on the reviewed head SHA,
shared by automatic, comment and manual review. Planning sets pending; the final
verdict publishes success, failure or error. Missing or pending statuses cannot
satisfy the gate. Native job checks are not the gate because comment/manual jobs
may belong to main. Manual runs must select main. Inline comments are read as
evidence but do not trigger execution. Maintainers review the initial installation
themselves before the trusted entry point is available.

See the [workflow setup](../../.github/workflows/README.md) and
[Chinese overview](sample-pr-review-rules_cn.md). The independent sample-release
protocol and actual platform verification remain separate implementation work.
