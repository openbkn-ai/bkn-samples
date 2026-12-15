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

export function loadResources(rows, c, downtime) {
  const groups = new Map(),
    tasks = [];
  function groupFor(id) {
    if (!groups.has(id))
      groups.set(id, { id, name: id, capacity: null, tasks: [], windows: [] });
    return groups.get(id);
  }
  rows.forEach((row, index) => {
    const resource = str(field(row, c, "resourceKey"));
    const kind = str(field(row, c, "rowKind"));
    const group = resource ? groupFor(resource) : null;
    if (group) {
      group.name = str(field(row, c, "resourceName")) || group.name;
      group.parent = str(field(row, c, "resourceParent")) || group.parent;
      const capacity = Number(field(row, c, "capacity"));
      if (Number.isInteger(capacity) && capacity > 0) group.capacity = capacity;
    }
    if (c.resourceValue && kind === c.resourceValue) return;
    const start = stamp(field(row, c, "start")),
      end = endOf(field(row, c, "end"));
    if (c.windowValue && kind === c.windowValue) {
      if (group && start !== null && end !== null && end > start)
        group.windows.push({
          start,
          end,
          name: str(field(row, c, "taskName")),
        });
      return;
    }
    const task = {
      id: String(index),
      row,
      resource,
      start,
      end,
      target: stamp(field(row, c, "target")),
      name: str(field(row, c, "taskName") || row._object?.id),
      knownTiming: start !== null && end !== null && end > start,
      conflicts: new Set(),
    };
    tasks.push(task);
    if (group) group.tasks.push(task);
  });
  const windowsByResource = new Map();
  for (const record of downtime?.rows ?? []) {
    const id = str(record[c.downtimeResource]);
    const start = stamp(record[c.downtimeStart]),
      end = endOf(record[c.downtimeEnd]);
    if (!id || start === null || end === null || end <= start) continue;
    if (!windowsByResource.has(id)) windowsByResource.set(id, []);
    windowsByResource
      .get(id)
      .push({ start, end, name: str(record[c.downtimeName]) });
  }
  for (const group of groups.values()) {
    group.windows.push(...(windowsByResource.get(group.id) ?? []));
    if (group.parent && group.parent !== group.id)
      group.windows.push(...(windowsByResource.get(group.parent) ?? []));
    const scheduled = group.tasks.filter((task) => task.knownTiming);
    const events = scheduled.flatMap((task) => [
      { time: task.start, add: true, task },
      { time: task.end, add: false, task },
    ]);
    const active = new Set();
    events.sort((a, b) => a.time - b.time || Number(a.add) - Number(b.add));
    for (const event of events) {
      if (!event.add) {
        active.delete(event.task);
        continue;
      }
      active.add(event.task);
      if (group.capacity !== null && active.size > group.capacity)
        for (const task of active) task.conflicts.add("capacity");
    }
    if (group.windows.length)
      for (const task of scheduled)
        if (
          group.windows.some(
            (win) => win.start < task.end && task.start < win.end,
          )
        )
          task.conflicts.add("window");
  }
  return { groups, tasks, byId: new Map(tasks.map((task) => [task.id, task])) };
}

export function scheduleModel(data, c) {
  const lines = (data.lines?.rows ?? []).filter(
    (r) => !c.groupValue || r[c.lineKind] !== c.groupValue,
  );
  const base = loadResources(data.rows, c, null);
  const groups = new Map();
  for (const line of lines) {
    const id = str(line[c.lineKey]);
    if (!id) continue;
    const cap = c.exclusive ? 1 : Number(line[c.lineCapacity]);
    groups.set(id, {
      id,
      record:line,name: line[c.lineName] || id,
      capacity: Number.isInteger(cap) && cap > 0 ? cap : null,
      parent: line[c.lineParent],
      windows: [],
      tasks: [],
    });
  }
  const projects = new Map();
  for (const row of data.project?.rows ?? []) {
    try {
      const d = JSON.parse(row.detail);
      if (!row.parent) projects.set(JSON.stringify([d.bill, d.product]), d);
    } catch {}
  }
  const tasks = [];
  function add(row, create, old = {}) {
    const key = row._object?.id;
    const bill = str(row[create ? c.demandBill : c.planBill]),
      product = str(row[create ? c.demandProduct : c.planProduct]);
    const project = projects.get(JSON.stringify([bill, product]));
    const task = {
      ...old,
      id: JSON.stringify([create, key]),
      key,
      create,
      row,
      bill,
      product,
      project,
      name: row[create ? (c.initialRef?c.catalogTitle:c.demandName) : c.taskName] || product || key,
      qty: row[create ? c.demandQuantity : c.planQuantity],
      target: stamp(project?.target ?? row[create ? c.demandTarget : c.target]),
      conflicts: new Set(),
    };
    tasks.push(task);
    const group = groups.get(task.resource);
    if (!create && group && task.knownTiming) group.tasks.push(task);
    else if (!create) task.conflicts.add("unassigned");
  }
  const reserved=new Set()
  const link=row=>str(row[c.taskRef]||row[c.initialRef])
  const pair=(a,b)=>JSON.stringify([str(a),str(b)])
  for(const t of base.tasks){
    let row=t.row
    if(c.initialRef){
      reserved.add(link(row))
      row={...row,[c.taskRef]:link(row)}
    }else if(c.matchDemand)reserved.add(pair(row[c.planBill],row[c.planProduct]))
    add(row,false,t)
  }
  for(const r of data.backlog?.rows??[]){
    if(c.initialRef){
      if(reserved.has(str(r[c.catalogKey]))||(c.catalogProgress&&Number(r[c.catalogProgress])===100))continue
      const row={...r}
      if(c.dailyLoad){
        const qty=Number(r[c.firstLoad])/(c.firstDuration?Number(r[c.firstDuration]):1)
        row[c.dailyLoad]=qty>0&&Number.isFinite(qty)?qty:null
      }
      const start=stamp(r[c.firstStart]),end=endOf(r[c.firstEnd])
      add(row,true,{start,end,knownTiming:start!=null&&end>start})
    }else if(!c.matchDemand||!reserved.has(pair(r[c.demandBill],r[c.demandProduct])))add(r,true)
  }
  for (const group of groups.values()) {
    for (const r of data.calendar?.rows ?? []) {
      const id = str(r[c.downtimeResource]);
      if (!id || (id !== group.id && id !== group.parent)) continue;
      const start = stamp(r[c.downtimeStart]),
        end = endOf(r[c.downtimeEnd]);
      if (start !== null && end > start)
        group.windows.push({ start, end, name: r[c.downtimeName], from:r[c.downtimeStart], to:r[c.downtimeEnd] });
    }
    group.tasks.sort((a, b) => a.start - b.start);
    const lanes = [];
    for (const task of group.tasks) {
      const i = lanes.findIndex((end) => end <= task.start);
      task.lane = i < 0 ? lanes.length : i;
      lanes[task.lane] = task.end;
    }
    group.lanes = lanes.length;
    const active = new Set();
    for (const task of group.tasks) {
      for (const prev of active)
        if (prev.end <= task.start) active.delete(prev);
      active.add(task);
      if (group.capacity && active.size > group.capacity)
        for (const item of active) item.conflicts.add("capacity");
      if (group.windows.some((w) => task.start < w.end && w.start < task.end))
        task.conflicts.add("window");
    }
  }
  return { groups, tasks, byId: new Map(tasks.map((t) => [t.id, t])) };
}

export function checkSlot(group, id, start, end) {
  const problems = [];
  if (!group || start == null || end == null || start >= end)
    return ["请选择资源并填写有效起止日期"];
  for (const w of group.windows)
    if (w.start < end && start < w.end)
      problems.push(
        "不可用时段 · " + (w.name || group.name) + " " + (w.from || dateLabel(w.start)) + " 至 " + (w.to || dateLabel(w.end-1)),
      );
  const overlapping = group.tasks.filter(
    (t) => t.id !== id && t.start < end && start < t.end,
  );
  if (!group.capacity) problems.push("并行上限待核实");
  else {
    const events = overlapping
      .flatMap((t) => [
        [t.start, 1, t],
        [t.end, -1, t],
      ])
      .sort((a, b) => a[0] - b[0] || a[1] - b[1]);
    const active = new Set();
    for (const [, delta, t] of events) {
      if (delta < 0) active.delete(t);
      else active.add(t);
      if (active.size >= group.capacity) {
        problems.push(
          "并行上限 " +
            group.capacity +
            " · 与 " +
            [...active].map((r) => r.product || r.name).join("、") +
            " 冲突",
        );
        break;
      }
    }
  }
  return problems;
}
