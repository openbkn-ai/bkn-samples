import {
  WorkshopElement,
  html,
  str,
  field,
  stamp,
  endOf,
  dateLabel,
  geometry,
  axis,
  bar,
  mark,
  facts,
} from "./shared.js";

import { loadResources } from "./engine.js";
import { Board } from "./board.js";
import {planBindings,bindingProblem,candidateIssue} from "./preset.js";
class ResourceSchedulingGantt extends WorkshopElement {
  picked = null;
  resource = "";
  filter = "all";
  page = 0;
  busy = false;
  constructor() {
    super();
    this.main.addEventListener("click", (event) => this.click(event));
    this.main.addEventListener("change", (event) => {
      if (event.target.matches("[data-resource-filter]")) {
        this.resource = event.target.value;
        this.page = 0;
        this.queue();
      }
    });
    this.main.addEventListener("submit", (event) => {
      event.preventDefault();
      if (!this.settings.lineSource) this.submit(new FormData(event.target));
    });
  }
  loadDowntime() {
    const c = this.settings;
    if (!c.downtimeType || !this.runtime?.query) {
      this.downtime = null;
      this.downtimeError = "";
      this.downtimeRequest = null;
      return;
    }
    if (
      this.downtimeRequest?.source === this.source &&
      this.downtimeRequest.type === c.downtimeType
    )
      return;
    const request = { source: this.source, type: c.downtimeType };
    this.downtimeRequest = request;
    this.downtime = null;
    this.downtimeError = "";
    this.runtime
      .query({ kind: "objects", objectType: request.type, limit: 5000 })
      .then((result) => {
        if (this.downtimeRequest !== request) return;
        this.downtime = result;
        this.queue();
      })
      .catch(() => {
        if (this.downtimeRequest !== request) return;
        this.downtimeError = this.word(
          "不可用时段记录暂不可读。时间冲突结果未包括独立不可用时段数据源。",
          "Downtime records unavailable. Checks omit the separate downtime source.",
        );
        this.queue();
      });
  }
  plan() {
    if (
      this.rowsRef !== this.source ||
      this.configRef !== this.settings ||
      this.downtimeRef !== this.downtime
    ) {
      this.rowsRef = this.source;
      this.configRef = this.settings;
      this.downtimeRef = this.downtime;
      this.model = loadResources(
        this.source?.rows ?? [],
        this.settings,
        this.downtime,
      );
    }
    return this.model;
  }
  currentTask() {
    const data = this.plan(),
      external = this.binding[this.settings.selection];
    return this.picked?.object
      ? data.tasks.find(
          (task) =>
            task.row._object?.id === this.picked.object &&
            task.row._object?.type === this.picked.type,
        )
      : (data.tasks.find(
          (task) => external != null && task.row._object?.id === external,
        ) ?? data.byId.get(this.picked?.local));
  }
  click(event) {
    if (this.settings.lineSource) return;
    const button = event.target.closest("button");
    if (!button) return;
    const { click } = button.dataset;
    if (click === "task") {
      const task = this.plan().byId.get(button.value);
      this.picked = {
        object: task?.row._object?.id,
        type: task?.row._object?.type,
        local: task?.id,
      };
      this.selected(task?.row);
      this.message = "";
    }
    if (click === "filter") {
      this.filter = button.value;
      this.page = 0;
    }
    if (click === "page") this.page += Number(button.value);
    if (click === "ask") {
      const task = this.currentTask();
      if (task)
        this.ask(
          this.word(
            "解释该任务的排产检查和可调整窗口。任务：",
            "Explain resource checks and alternative scheduling windows. Task: ",
          ) +
            task.name +
            " (" +
            str(task.row._object?.id) +
            ")",
        );
    }
    this.queue();
  }
  async submit(values) {
    const task = this.currentTask(),
      c = this.settings,
      t = (zh, en) => this.word(zh, en);
    if (
      this.busy ||
      this.pageMode !== "run" ||
      !c.adjustAction ||
      !task?.row._object ||
      !this.runtime
    )
      return;
    const resource = values.get("resource"),
      start = values.get("start"),
      end = values.get("end");
    if (
      !resource ||
      stamp(start) === null ||
      stamp(end) === null ||
      stamp(end) < stamp(start) ||
      !this.plan().groups.has(resource)
    ) {
      this.message = t(
        "请选择已配置的资源和有效的起止日期。",
        "Choose a configured resource and a valid date range.",
      );
      this.queue();
      return;
    }
    this.busy = true;
    this.message = t(
      "等待 Workshop 行动确认。",
      "Waiting for the Workshop action confirmation.",
    );
    this.queue();
    try {
      const result = await this.runtime.act({
        actionType: c.adjustAction,
        objects: [task.row._object],
        params: {
          [c.resourceInput]: resource,
          [c.startInput]: start,
          [c.endInput]: end,
        },
      });
      this.message =
        result?.status === "pending_approval"
          ? t("已提交审批。", "Submitted for approval.")
          : t(
              "行动已提交，等待数据源刷新。",
              "Action submitted. Waiting for the source to refresh.",
            );
    } catch (error) {
      this.message =
        error?.code === "cancelled"
          ? t("已取消。", "Cancelled.")
          : t(
              "行动未提交，请核对权限、参数和规则。",
              "Action not submitted. Check permissions, inputs and rules.",
            );
    } finally {
      this.busy = false;
      this.queue();
    }
  }
  render() {
    if (this.boundData !== this.source || this.boundConfig !== this.rawSettings) {
      this.boundData = this.source;
      this.boundConfig = this.rawSettings;
      this.settings = planBindings(this.rawSettings ?? {}, this.source);
    }
    const problem = bindingProblem(this.settings, this.source) || candidateIssue(this.settings,this.source);
    if (problem) return this.empty(false,problem);
    if (this.settings.lineSource) {
      if (!this.board) this.board = new Board(this);
      return this.board.render();
    }
    const c = this.settings,
      t = (zh, en) => this.word(zh, en);
    if (!c.resourceKey || !c.start || !c.end)
      return this.empty(
        false,
        t(
          "请绑定资源编号、计划开始和计划结束。",
          "Bind resource ID, scheduled start and scheduled end.",
        ),
      );
    if (!this.source?.rows?.length)
      return this.empty(
        true,
        t(
          "当前范围没有资源或排产任务。",
          "No resources or bookings in the current scope.",
        ),
      );
    this.loadDowntime();
    const { groups, tasks } = this.plan();
    const selected = this.currentTask();
    const conflicts = tasks.filter((task) => task.conflicts.size);
    const pending = tasks.filter((task) => !task.resource || !task.knownTiming);
    const bounds = geometry([
      ...tasks.flatMap((task) => [task.start, task.end, task.target]),
      ...[...groups.values()].flatMap((group) =>
        group.windows.flatMap((win) => [win.start, win.end]),
      ),
    ]);
    const reason = (task) =>
      [
        task.conflicts.has("capacity")
          ? t("超过并行上限", "Parallel capacity exceeded")
          : "",
        task.conflicts.has("window")
          ? t("与不可用时段时段重叠", "Overlaps downtime")
          : "",
        str(field(task.row, c, "constraintStatus")),
      ]
        .filter(Boolean)
        .join(" · ");
    const entries = [];
    for (const group of groups.values()) {
      if (this.resource && this.resource !== group.id) continue;
      const shown = group.tasks.filter((task) =>
        this.filter === "pending"
          ? !task.knownTiming
          : this.filter === "conflict"
            ? task.conflicts.size
            : task.knownTiming,
      );
      if (this.filter !== "all" && !shown.length) continue;
      entries.push({ group });
      for (const task of shown) entries.push({ task });
    }
    if (!this.resource && this.filter !== "conflict")
      for (const task of pending)
        if (this.filter === "all" || !task.resource) entries.push({ task });
    const limit = 70;
    this.page = Math.min(
      Math.max(this.page, 0),
      Math.max(0, Math.ceil(entries.length / limit) - 1),
    );
    const rows = entries
      .slice(this.page * limit, (this.page + 1) * limit)
      .map(({ group, task }) => {
        if (group)
          return (
            '<div class="col picked"><strong part="resource-label">' +
            html(group.name) +
            "</strong><br><small>" +
            t("并行上限 ", "Parallel capacity ") +
            html(group.capacity ?? "—") +
            '</small></div><div class="track picked">' +
            group.windows
              .map((win) => bar(bounds, win.start, win.end, "window", win.name))
              .join("") +
            "</div>"
          );
        const active = selected?.id === task.id;
        const downtime = groups.get(task.resource)?.windows ?? [];
        return (
          '<div class="name ' +
          (active ? "picked" : "") +
          '"><button type="button" class="label" data-click="task" data-focus="task' +
          task.id +
          '" value="' +
          task.id +
          '" aria-current="' +
          active +
          '"><strong>' +
          html(task.name) +
          "</strong><small>" +
          html(
            reason(task) ||
              (!task.resource || !task.knownTiming
                ? t("待排", "Unassigned")
                : ""),
          ) +
          "</small></button></div>" +
          '<div class="track ' +
          (active ? "picked" : "") +
          '">' +
          downtime
            .map((win) => bar(bounds, win.start, win.end, "window", win.name))
            .join("") +
          bar(
            bounds,
            task.start,
            task.end,
            task.conflicts.size ? "warning" : "",
            task.name,
          ) +
          mark(
            bounds,
            task.target,
            "target",
            t("时间目标 ", "Target ") + dateLabel(task.target),
          ) +
          "</div>"
        );
      })
      .join("");
    const options = (chosen) =>
      [...groups.values()]
        .map(
          (group) =>
            '<option value="' +
            html(group.id) +
            '" ' +
            (chosen === group.id ? "selected" : "") +
            ">" +
            html(group.name) +
            "</option>",
        )
        .join("");
    const actionReady = Boolean(
      c.adjustAction &&
      c.resourceInput &&
      c.startInput &&
      c.endInput &&
      new Set([c.resourceInput, c.startInput, c.endInput]).size === 3,
    );
    const dateField = (id, label, ms) =>
      "<label>" +
      label +
      '<input name="' +
      id +
      '" type="date" required value="' +
      (ms === null ? "" : dateLabel(ms)) +
      '"></label>';
    const editor =
      selected && actionReady && selected.row._object
        ? this.pageMode === "run"
          ? '<form class="tools"><label>' +
            t("调整至资源", "Move to resource") +
            '<select name="resource" required><option value="">' +
            t("请选择", "Select") +
            "</option>" +
            options(selected.resource) +
            "</select></label>" +
            dateField(
              "start",
              t("计划开始", "Scheduled start"),
              selected.start,
            ) +
            dateField(
              "end",
              t("计划结束", "Scheduled end"),
              stamp(field(selected.row, c, "end")),
            ) +
            '<button type="submit" ' +
            (this.busy ? "disabled" : "") +
            ">" +
            t("提交排产调整", "Submit change") +
            "</button></form>"
          : '<p class="muted">' +
            t(
              "排产行动在运行页确认提交。",
              "Scheduling changes are confirmed on the run page.",
            ) +
            "</p>"
        : "";
    const detail = selected
      ? '<aside class="detail" part="detail"><h3>' +
        html(selected.name) +
        "</h3>" +
        facts([
          [t("资源", "Resource"), groups.get(selected.resource)?.name],
          [t("计划开始", "Scheduled start"), dateLabel(selected.start)],
          [
            t("计划结束", "Scheduled end"),
            dateLabel(stamp(field(selected.row, c, "end"))),
          ],
          [t("排产检查", "Scheduling checks"), reason(selected)],
          [
            t("业务校验依据", "Business validation evidence"),
            field(selected.row, c, "evidence"),
          ],
        ]) +
        editor +
        '<div class="tools"><button type="button" data-click="ask" data-focus="ask">' +
        t("让助手解释", "Ask assistant") +
        "</button></div></aside>"
      : "";
    this.describe(
      t(
        "资源排产甘特，展示资源占用、待排任务和时间冲突。",
        "Resource Scheduling Gantt with bookings, backlog and conflicts.",
      ),
      {
        resources: groups.size,
        tasks: tasks.length,
        conflicts: conflicts.length,
        unassigned: pending.length,
        truncated: this.source.truncated || Boolean(this.downtime?.truncated),
        downtimeUnavailable: Boolean(this.downtimeError),
        selected: selected
          ? {
              object: selected.row._object,
              label: selected.name,
              resource: selected.resource,
              start: dateLabel(selected.start),
              end: dateLabel(stamp(field(selected.row, c, "end"))),
              checks: reason(selected).slice(0, 400),
              evidence: str(field(selected.row, c, "evidence")).slice(0, 400),
            }
          : null,
      },
    );
    this.show(
      '<div class="tools">' +
        [
          ["all", t("排产概览", "Schedule")],
          [
            "conflict",
            t("时间冲突", "Time conflicts") + " " + conflicts.length,
          ],
          ["pending", t("待排", "Unassigned") + " " + pending.length],
        ]
          .map(
            ([id, label]) =>
              '<button data-click="filter" data-focus="filter' +
              id +
              '" type="button" value="' +
              id +
              '" aria-pressed="' +
              (this.filter === id) +
              '">' +
              html(label) +
              "</button>",
          )
          .join("") +
        '<select data-resource-filter data-focus="resource" aria-label="' +
        t("筛选资源", "Filter resources") +
        '"><option value="">' +
        t("全部资源", "All resources") +
        "</option>" +
        options(this.resource) +
        "</select></div>" +
        (this.source.truncated || this.downtime?.truncated
          ? '<div class="banner" role="status">' +
            t(
              "数据源已截断，冲突仅基于当前可见记录。",
              "Rows are truncated. Conflict checks cover visible records only.",
            ) +
            "</div>"
          : "") +
        (this.downtimeError
          ? '<div class="banner" role="status">' +
            html(this.downtimeError) +
            "</div>"
          : "") +
        (this.message
          ? '<div class="banner" role="status">' + html(this.message) + "</div>"
          : "") +
        '<div class="split"><section class="panel"><div class="grid"><div class="col">' +
        t("资源 / 任务", "Resource / task") +
        "</div>" +
        axis(bounds) +
        rows +
        "</div>" +
        (entries.length === 0
          ? '<p class="muted">' +
            t("当前筛选无记录。", "No matching rows.") +
            "</p>"
          : "") +
        (entries.length > limit
          ? '<div class="tools">' +
            [-1, 1]
              .map(
                (step) =>
                  '<button type="button" data-click="page" data-focus="page' +
                  step +
                  '" value="' +
                  step +
                  '" ' +
                  ((
                    step < 0
                      ? this.page === 0
                      : (this.page + 1) * limit >= entries.length
                  )
                    ? "disabled"
                    : "") +
                  ">" +
                  (step < 0 ? t("上一页", "Previous") : t("下一页", "Next")) +
                  "</button>",
              )
              .join("") +
            "</div>"
          : "") +
        "</section>" +
        detail +
        "</div>",
    );
  }
}
customElements.define(
  "openbkn-resource-scheduling-gantt",
  ResourceSchedulingGantt,
);
