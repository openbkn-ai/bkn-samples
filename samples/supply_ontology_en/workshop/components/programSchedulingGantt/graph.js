import { str, field, list, stamp, endOf, dateLabel, bar } from "./shared.js";
function interval(start, end) {
  return { start: stamp(start), end: stamp(end), edge: endOf(end) };
}

function progressOf(value) {
  if (typeof value !== "number" && (typeof value !== "string" || !value.trim()))
    return null;
  const percent = Number(value);
  return Number.isFinite(percent) && percent >= 0 && percent <= 100
    ? percent
    : null;
}

function span(bounds, period, type, label, status = "", progress = null) {
  if (period.start === null || period.end === null || period.end < period.start)
    return "";
  const start = dateLabel(period.start),
    end = dateLabel(period.end);
  const caption =
    start === end ? start.slice(5) : start.slice(5) + " – " + end.slice(5);
  const description =
    label + " " + start + " → " + end + (status ? " · " + status : "");
  return bar(bounds, period.start, period.edge, type, caption, {
    description,
    status,
    progress,
  });
}

function analysisOf(value) {
  if (typeof value === "string") {
    try {
      value = JSON.parse(value);
    } catch {
      return {};
    }
  }
  return value && typeof value === "object" && !Array.isArray(value)
    ? value
    : {};
}

// Workshop calls the selected model once per scope. No per-row network requests.
function readChecks(value) {
  try {
    const items = typeof value === "string" ? JSON.parse(value) : value;
    if (
      Array.isArray(items) &&
      items.length &&
      items.every(
        (item) =>
          item &&
          typeof item.name === "string" &&
          item.name.trim() &&
          typeof item.text === "string" &&
          ["block", "warn", "unknown", "pass"].includes(item.severity),
      )
    )
      return items;
  } catch {
    /* Unverified results must never appear as passed. */
  }
  return [{ name: "", severity: "unknown", text: "" }];
}

function taskGraph(rows, config) {
  const tasks = new Map(),
    duplicates = new Set();
  for (const row of rows) {
    const id = str(field(row, config, "taskKey") ?? row._object?.id);
    if (!id) continue;
    if (tasks.has(id)) {
      duplicates.add(id);
      continue;
    }
    const analysis = analysisOf(field(row, config, "analysisDetail"));
    const title = str(field(row, config, "taskName")) || id;
    const code = str(
      field(row, config, "taskCode") ?? analysis.material ?? analysis.product,
    );
    const name =
      code && code !== title && !title.startsWith(code + " · ")
        ? code + " · " + title
        : title;
    const projected = (Array.isArray(row._ruleResults) ? row._ruleResults : []).filter(r=>r.projection);
    const forecast = projected.length === 1 ? projected[0].projection : null;
    tasks.set(id, {
      forecast, conflictingForecast: projected.length>1,
      original: interval(field(row,config,"start"),field(row,config,"end")),
      checks: [
        ...(config.checkResults
          ? readChecks(field(row, config, "checkResults"))
          : []),
        ...(Array.isArray(row._ruleResults) ? row._ruleResults : []),
      ],
      decision: str(field(row, config, "decisionField")),
      follow: analysisOf(field(row, config, "followUpField")),
      id,
      row,
      analysis,
      name,
      code,
      title,
      parent: str(field(row, config, "parentTask")),
      status: str(field(row, config, "status")),
      excluded: field(row, config, "excluded") === true,
      predecessors: list(
        field(row, config, "predecessors") ?? analysis.predecessors,
      ),
      plan: interval(
        forecast?.start ?? analysis.booking?.start ?? field(row, config, "start"),
        forecast?.end ?? analysis.booking?.end ?? field(row, config, "end"),
      ),
      trial: interval(analysis.trial_window?.start, analysis.trial_window?.end),
      actual: interval(
        field(row, config, "actualStart"),
        field(row, config, "actualEnd"),
      ),
      progress: progressOf(field(row, config, "completionPercent")),
      target: stamp(str(field(row, config, "target")).slice(0,10)),
      ready: stamp(field(row, config, "available") ?? analysis.ready),
      children: [],
      successors: [],
    });
  }
  const roots = [];
  for (const task of tasks.values()) {
    const parent = tasks.get(task.parent);
    if (!parent) roots.push(task);
    else parent.children.push(task);
    for (const id of task.predecessors) tasks.get(id)?.successors.push(task.id);
  }
  const order = [],
    seen = new Set();
  function walk(root) {
    const stack = [[root, 0]];
    while (stack.length) {
      const [task, depth] = stack.pop();
      if (seen.has(task.id)) continue;
      seen.add(task.id);
      order.push({ task, depth });
      for (let i = task.children.length - 1; i >= 0; i--)
        stack.push([task.children[i], depth + 1]);
    }
  }
  roots.forEach(walk);
  const cycle = seen.size !== tasks.size;
  tasks.forEach((task) => {
    if (!seen.has(task.id)) walk(task);
  });
  return { tasks, order, duplicates, cycle };
}

export { taskGraph, span };
