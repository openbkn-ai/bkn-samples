export const DAY = 86400000;
export const str = value => value == null ? "" : String(value);
export const html = value => str(value).replace(/[&<>"']/g, char => (
  { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char]
));
export const field = (row, config, role) => config[role] ? row[config[role]] : undefined;
export const list = value => {
  if (Array.isArray(value)) return value.map(str).filter(Boolean);
  if (typeof value !== "string") return [];
  if (value.trimStart().startsWith("[")) {
    try { const parsed = JSON.parse(value); return Array.isArray(parsed) ? parsed.map(str).filter(Boolean) : []; }
    catch { return []; }
  }
  return value.split(/[，,\n]/).map(item => item.trim()).filter(Boolean);
};
export const stamp = value => {
  if (typeof value !== "string" || !/^\d{4}-\d{2}-\d{2}(?:$|[T ])/.test(value)) return null;
  const iso = value.replace(" ", "T");
  const parsed = Date.parse(iso.length > 10 && !/(Z|[+-]\d\d:?\d\d)$/.test(iso) ? iso+"Z" : iso);
  return Number.isFinite(parsed) ? parsed : null;
};
export const dateLabel = ms => ms == null ? "—" : new Date(ms).toISOString().slice(0,10);
export const endOf = value => {
  const ms = stamp(value);
  return ms == null ? null : ms + (/^\d{4}-\d{2}-\d{2}$/.test(value) ? DAY : 0);
};
export function geometry(values, anchor, rangeDays) {
  const dates = values.filter(value => value != null);
  const min = dates.reduce((a,b) => Math.min(a,b),Infinity);
  const max = dates.reduce((a,b) => Math.max(a,b),-Infinity);
  const first = Math.floor((stamp(anchor) ?? (Number.isFinite(min) ? min : Date.now())) / DAY)*DAY;
  const until = Math.max(first+DAY, rangeDays ? first+rangeDays*DAY : (Number.isFinite(max) ? max+DAY : first+14*DAY));
  return {first,until,x: ms => (ms-first)*100/(until-first)};
}
export function axis(bounds) {
  const lastDay=Math.ceil((bounds.until-bounds.first)/DAY)-1;
  const offsets=new Set(Array.from({length:5},(_,i)=>Math.round(lastDay*i/4)));
  return '<div class="axis">'+[...offsets].map(offset=>{
    const tick=bounds.first+offset*DAY;
    return '<time style="left:'+bounds.x(tick)+'%">'+dateLabel(tick).slice(5)+'</time>';
  }).join("")+'</div>';
}
export function bar(bounds,start,end,type,caption,{description=caption,status="",progress=null}={}) {
  if (start == null || end == null || end<=start || end<=bounds.first || start>=bounds.until) return "";
  const first = bounds.x(Math.max(start,bounds.first));
  const last = bounds.x(Math.min(end,bounds.until));
  return '<span class="bar '+type+'" style="left:'+first+'%;width:'+(last-first)+'%" role="img" aria-label="'+html(description)+'" title="'+html(description)+'">'+
    (progress===null?"":'<span class="progress-fill" style="width:'+progress+'%"></span>')+
    (status?'<span class="bar-status">'+html(status)+'</span>':"")+'<span class="bar-caption">'+html(caption)+'</span></span>';
}
export function mark(bounds,date,type,label) {
  if (date == null || date<bounds.first || date>=bounds.until) return "";
  return '<span class="mark '+type+'" style="left:'+bounds.x(date)+'%" title="'+html(label)+'" aria-label="'+html(label)+'"></span>';
}

export const styles = `
:host{display:block;color:var(--workshop-color-text);font-family:var(--workshop-font-family,system-ui);font-size:var(--workshop-font-size,13px)}
*{box-sizing:border-box}button,select,input{font:inherit;color:inherit}
button,input,select{border:1px solid var(--workshop-color-border,#9996);border-radius:5px;background:var(--workshop-color-surface,transparent);padding:5px 8px;max-width:100%}
button{cursor:pointer}button:disabled{cursor:default;opacity:.6}button[aria-pressed=true],button[aria-current=true]{background:var(--workshop-color-surface-alt,#9992);color:var(--workshop-color-primary, #3875c5)}
button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--workshop-color-primary,#3875c5);outline-offset:-2px}
main{display:grid;gap:8px}.tools{display:flex;flex-wrap:wrap;align-items:center;gap:6px}.muted,small{color:var(--workshop-color-text-muted,#737883)}
.banner{padding:6px 8px;background:var(--workshop-color-surface-alt,#9992);border-radius:5px}
.split{display:grid;grid-template-columns:minmax(0,1fr) minmax(190px,28%);gap:10px;align-items:start}.panel{min-width:0}
.grid{display:grid;grid-template-columns:minmax(110px,35%) minmax(0,1fr);border:1px solid var(--workshop-color-border,#9996);border-radius:6px;overflow:hidden}
.col,.axis{border-bottom:1px solid var(--workshop-color-border,#9996);padding:6px;min-height:31px}
.axis{position:relative;color:var(--workshop-color-text-muted,#737883);font-size:11px}
.axis time{position:absolute;transform:translateX(-50%);top:6px}.axis time:first-child{transform:none}.axis time:last-child{transform:translateX(-100%)}
.name,.track{min-width:0;min-height:36px;position:relative;border-bottom:1px solid var(--workshop-color-border,#9996)}
.name{display:flex;align-items:center;padding-left:min(6px + var(--depth,0)*9px,60px)}.name button{border:0;text-align:left;background:none}.name .label{min-width:0;flex:1;overflow:hidden}.name strong,.name small{display:block;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.track{border-left:1px solid var(--workshop-color-border,#9996);background-image:linear-gradient(90deg,var(--workshop-color-border,#9996) 1px,transparent 1px);background-size:var(--day-width,25%) 100%}
.picked{background-color:var(--workshop-color-surface-alt,#9992)}
.bar.projected{background:#7251b5}.bar{position:absolute;height:17px;top:9px;border-radius:3px;background:var(--workshop-color-primary,#3875c5);color:white;padding:0 4px;line-height:17px;overflow:hidden;white-space:nowrap;text-overflow:ellipsis}
.bar.warning{background:var(--workshop-color-danger,#ae3545)}.bar.window{height:100%;top:0;border-radius:0;color:inherit;background:repeating-linear-gradient(135deg,transparent 0 4px,var(--workshop-color-border,#9996) 4px 7px);opacity:.65}
.mark{position:absolute;top:7px;height:22px;border-left:2px dashed var(--workshop-color-info,#3875c5);z-index:1}.mark.available{top:14px;height:8px;width:8px;transform:rotate(45deg);border:0;background:var(--workshop-color-warning,#b56a27)}
.detail{border:1px solid var(--workshop-color-border,#9996);border-radius:5px;padding:8px;overflow-wrap:anywhere}.detail h3,.detail p{margin:0 0 7px}.detail dl{margin:0}.detail dl div{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr);gap:5px;border-bottom:1px solid var(--workshop-color-border,#9996);padding:4px 0}.detail dd{margin:0}.detail dt{color:var(--workshop-color-text-muted,#737883)}
.detail .tools{margin-top:8px}.route{margin:6px 0;padding:0;display:flex;gap:4px;flex-wrap:wrap}.route button{padding:3px 5px}.alert{color:var(--workshop-color-danger,#ae3545)}
@media(max-width:650px){.split{grid-template-columns:1fr}}@media(max-width:360px){.axis time:nth-child(even){display:none}}
`;

export const facts = fields => '<dl>'+fields.filter(([,value]) => value != null && value !== "").map(([label,value]) =>
  '<div><dt>'+html(label)+'</dt><dd>'+html(value)+'</dd></div>'
).join("")+'</dl>';

export class WorkshopElement extends HTMLElement {
  settings = {};
  source = null;
  language = "zh-CN";
  binding = {};
  runtime;
  constructor() {
    super();
    this.attachShadow({mode:"open"});
    this.shadowRoot.innerHTML = '<style>'+styles+'</style><main></main>';
    this.main = this.shadowRoot.querySelector("main");
  }
  set config(value) { this.settings = value ?? {}; this.queue(); }
  set data(value) { this.source = value; this.queue(); }
  set locale(value) { this.language = value; this.queue(); }
  set variables(value) { this.binding = value ?? {}; this.queue(); }
  set workshop(value) { this.runtime = value; this.queue(); }
  set theme(_value) { this.queue(); }
  set mode(value) { this.pageMode = value; this.queue(); }
  connectedCallback() { this.queue(); }
  queue() {
    if (this.pending) return;
    this.pending = true;
    queueMicrotask(() => { this.pending = false; if (this.isConnected) this.render(); });
  }
  word(zh,en) { return this.language?.startsWith("zh") ? zh : en; }
  selected(row) {
    const object = row?._object;
    if (object?.id && object?.type) this.dispatchEvent(new CustomEvent("workshop:select",{
      detail:{objectType:object.type,ids:[object.id]}, bubbles:true, composed:true
    }));
  }
  describe(summary,details) {
    const serialized = JSON.stringify({summary,details});
    if (serialized===this.lastDescription || !this.runtime) return;
    this.lastDescription = serialized;
    this.runtime.describe?.({summary:summary.slice(0,500),details});
  }
  ask(question) {
    this.runtime?.ask?.(question.slice(0,1500)).catch(() => {
      this.message=this.word("无法打开 Agent 对话","Could not open Agent Chat");
      this.queue();
    });
  }
  show(markup) {
    const current = this.shadowRoot.activeElement;
    const focusKey = current?.dataset?.focus;
    const caret = current?.selectionStart;
    this.main.innerHTML = markup;
    if (focusKey != null) {
      const now = Array.from(this.main.querySelectorAll("[data-focus]")).find(el => el.dataset.focus===focusKey);
      now?.focus();
      if (caret != null && now?.setSelectionRange) now.setSelectionRange(caret,caret);
    }
  }
  empty(configured,label) {
    this.describe(label,{state:configured?"missingData":"missingConfiguration"});
    this.show('<p class="banner" role="status">'+html(label)+'</p>');
  }
}
