// Only exact, unique business labels. Never infer a variable or an operation.
export function bind(config, source, roles) {
  const next = {...config};
  const fields = source?.fields || [];
  for (const [role, names] of Object.entries(roles)) {
    if (next[role]) continue;
    const matches = fields.filter(f => names.includes(String(f.label ?? "").trim()));
    if (matches.length === 1 && matches[0].key) next[role] = matches[0].key;
  }
  return next;
}

export function missing(config, source, roles) {
  const keys = new Set((source?.fields || []).map(f => f.key));
  if (!keys.size && source?.rows?.length)
    for (const row of source.rows) for (const key of Object.keys(row)) keys.add(key);
  return Object.entries(roles).filter(([k]) => !config[k] || (keys.size && !keys.has(config[k])))
    .map(([, label]) => label);
}
