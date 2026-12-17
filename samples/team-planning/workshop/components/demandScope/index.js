import {WorkshopElement,html,str} from "./shared.js";

import {demandFields} from "./mapping.js";

class DemandScope extends WorkshopElement {
  byProduct=false;
  query="";
  constructor(){
    super();
    this.main.addEventListener("click",e=>{
      const mode=e.target.closest("button")?.dataset.mode;
      if(this.settings.navigator!==false){
        const button=e.target.closest("button");
        if(!button)return;
        if(button.hasAttribute("data-clear")){this.query="";this.queue();return;}
        if(mode){
          this.byProduct=mode==="product";
          if(!this.byProduct)this.write(this.settings.productOutput,null);
        }else if(button.dataset.row!=null){
          const row=this.candidates[Number(button.dataset.row)][0];
          this.write(this.settings.productOutput,this.byProduct?row.code:null);
          this.write(this.settings.billOutput,row.bill);
        }
        if(button.dataset.row==null)this.query="";
        this.queue();return;
      }
      if(!mode)return;
      this.query="";
      this.byProduct=mode==="product";
      this.write(this.settings.productOutput,this.byProduct?this.currentProduct:null);
      this.queue();
    });
    this.main.addEventListener("input",e=>{
      if(e.target.type==="search"){this.query=e.target.value;this.queue();}
    });
    this.main.addEventListener("change",e=>{
      const c=this.settings, v=e.target.value;
      if(!v)return;
      if(e.target.dataset.key==="product"){
        this.write(c.productOutput,v);
        const bills=this.rows.filter(r=>r.code===v);
        if(!bills.some(r=>r.bill===this.binding[c.billOutput])) this.write(c.billOutput,bills[0].bill);
      }else if(e.target.dataset.key==="bill"){
        this.write(c.billOutput,v);
      }else return;
      this.query="";
      this.queue();
    });
  }
  write(variable,value){
    if(variable)this.dispatchEvent(new CustomEvent("workshop:set-variable",{detail:{variable,value},bubbles:true,composed:true}));
  }
  navigation(rows,bill,prod,t,byGroup,byItem){
    const c=this.settings;
    if(this.lastProduct!==prod){this.byProduct=Boolean(prod);this.lastProduct=prod;}
    const mode=this.byProduct;
    const group=new Map();
    const q=this.query.trim().toLowerCase();
    for(const r of rows){
      const id=JSON.stringify([r.bill,mode?r.code:""]);
      if(!group.has(id))group.set(id,[]);
      group.get(id).push(r);
    }
    const matches=[...group.values()].filter(list=>!q||list.some(r=>[r.bill,r.name,r.code,r.due].some(v=>v.toLowerCase().includes(q))));
    const active=list=>list[0].bill===bill&&(!mode||list[0].code===prod);
    matches.sort((a,b)=>Number(active(b))-Number(active(a))||Number(b[0].bill===bill)-Number(a[0].bill===bill));
    this.candidates=matches;
    const style=`<style>
      main{height:calc(100vh - 3px);display:flex;flex-direction:column;border:1px solid var(--workshop-color-border,#dce2eb);border-radius:10px;overflow:hidden;gap:0;background:var(--workshop-color-surface-alt,#f6f8fc)}
      header{padding:12px 10px 9px;display:grid;gap:10px}
      nav{display:flex;gap:4px}nav button{flex:1;border:0;font-weight:600;border-radius:6px;padding:8px 2px;background:transparent}
      nav button[aria-pressed=true]{background:var(--workshop-color-primary,#5046da);color:white}
      input{width:100%;padding:8px 10px;background:var(--workshop-color-surface,#fff)}
      section{overflow-y:auto;padding:0 9px 8px;scrollbar-width:thin}
      .card{display:grid;text-align:left;width:100%;gap:5px;padding:10px 11px;border-radius:7px;margin-bottom:6px;background:var(--workshop-color-surface,#fff);overflow-wrap:anywhere}
      .card:hover,.card[aria-current=true]{border-color:var(--workshop-color-primary,#5046da);background:color-mix(in srgb,var(--workshop-color-primary,#5046da) 7%,var(--workshop-color-surface,#fff))}
      .card[aria-current=true]{box-shadow:inset 3px 0 var(--workshop-color-primary,#5046da)}
      .card b{font-size:13px}.card span{font-size:12px;line-height:1.5}
      .facts{display:flex;flex-wrap:wrap;justify-content:space-between;gap:3px;color:var(--workshop-color-text-muted,#637389)}
      header small{display:flex;justify-content:space-between;align-items:center}
      header small button{color:var(--workshop-color-primary,#5046da);border:none;background:none;padding:0}
      </style>`;
    const options=matches.map((list,index)=>{
      const r=list[0],codes=new Set(list.map(item=>item.code));
      const dates=[...new Set(list.map(item=>item.due).filter(Boolean))].sort();
      const due=dates.length?[...new Set([dates[0],dates.at(-1)])].join(" ~ "):t("待确认","TBD");
      const qty=list.every(item=>item.qty!=null&&item.qty!==""&&Number.isFinite(+item.qty))?list.reduce((s,item)=>s+Number(item.qty),0).toLocaleString(this.language):"—";
      return '<button class="card" data-row="'+index+'" aria-current="'+active(list)+'"><b>'+html(mode?r.code:r.bill)+'</b>'+
        (mode?'<span>'+html(r.name)+'</span><small>'+html(r.bill)+'</small>':"")+
        '<span class="facts"><span>'+(c.due?html(due):'')+'</span><span>'+(mode?"":codes.size+t(c.qty?" 项 · ":" 项",c.qty?" items · ":" items"))+(c.qty?t("数量 ","Qty ")+html(qty):"")+'</span></span></button>';
    }).join("");
    const prev=this.main.querySelector("section")?.scrollTop||0;
    const key=JSON.stringify([bill,prod,mode,q]);
    this.show(style+'<header><nav><button data-mode="bill" aria-pressed="'+!mode+'">'+byGroup+'</button><button data-mode="product" aria-pressed="'+mode+'">'+byItem+'</button></nav>'+
      '<input type="search" data-focus="find" aria-label="'+t("查找记录","Find demand")+'" placeholder="'+t("主对象编号、子对象编码或名称","Bill, item or name")+'" value="'+html(this.query)+'">'+
      '<small>'+matches.length+(mode?t(" 个子对象"," batches"):t(" 个主对象"," groups"))+(this.source?.truncated?t(" · 仅已加载"," · partial"):"")+
      (q?'<button data-clear>'+t("清空搜索","Clear")+'</button>':"")+(mode&&prod?'<button data-mode="bill">'+t("查看全部","Whole bill")+'</button>':"")+'</small></header><section>'+
      (options||'<p class="muted">'+t("没有匹配的记录","No matches")+'</p>')+'</section>');
    if(key===this.scrollKey)this.main.querySelector("section").scrollTop=prev;
    this.scrollKey=key;
  }
  render(){
    const groupTitle=this.settings.groupLabel||"主对象",item=this.settings.itemLabel||"子对象";
    const t=(a,b)=>this.word(a,b);
    const byGroup=html(t("按"+groupTitle,"By group")),byItem=html(t("按"+item,"By item"));
    const {c,gaps:required}=demandFields(this.settings,this.source);
    if(required.length)return this.empty(false,t("数据 → 选择范围数据源，确认"+required.join("、"),"Select demand data and bind group and product code."));
    const links=[!c.billOutput&&"主对象变量",!c.productOutput&&"子对象变量"].filter(Boolean);
    if(links.length||c.billOutput===c.productOutput)return this.empty(false,t("筛选 → 手动设置联动 → "+(links.join("、")||"两个变量不能相同")+"。选择或新建两个独立取值，与甘特共用。","Bind two distinct variables under Filters."));
    if(!this.source?.rows?.length)return this.empty(true,t("没有可选的记录，请核对数据范围。","No demand rows."));
    const rows=this.rows=(this.source?.rows||[]).map(r=>({bill:str(r[c.bill]),code:str(r[c.product]),name:str(r[c.name]),due:str(r[c.due]).slice(0,10),qty:r[c.qty]})).filter(r=>r.bill&&r.code).sort((a,b)=>b.due.localeCompare(a.due)||b.bill.localeCompare(a.bill));
    if(!rows.length)return this.empty(true,t("记录行缺少主对象编号或子对象编码，请核对字段。","No usable demand rows."));
    const bill=this.binding[c.billOutput],prod=this.binding[c.productOutput];
    if(c.navigator!==false)return this.navigation(rows,bill,prod,t,byGroup,byItem);
    this.byProduct=Boolean(prod);
    const q=this.query.trim().toLowerCase();
    const match=rows.filter(r=>!q||[r.bill,r.name,r.code].some(v=>v.toLowerCase().includes(q)));
    const selected=rows.filter(r=>r.bill===bill);
    const code=this.currentProduct=prod||selected[0]?.code||rows[0]?.code;
    const relevant=this.byProduct?rows.filter(r=>r.code===code):rows;
    const group=list=>[...new Set(list.map(r=>r.bill))];
    const choices=group(this.byProduct?relevant:match);
    const products=new Map(match.map(r=>[r.code,r.name]));
    const summary=list=>{
      const dates=[...new Set(list.map(r=>r.due).filter(Boolean))].sort();
      const qty=list.length&&list.every(r=>r.qty!=null&&r.qty!==""&&Number.isFinite(+r.qty))?list.reduce((s,r)=>s+Number(r.qty),0).toLocaleString(this.language):"";
      return [!this.byProduct?new Set(list.map(r=>r.code)).size+t(" 项"," products"):"",qty?t("数量 ","Qty ")+qty:"",dates.length?t("目标 ","Due ")+[...new Set([dates[0],dates.at(-1)])].join(" ~ "):t("目标日期待确认","Due unknown")].filter(Boolean).join(" · ");
    };
    const select=(key,label,opts,current)=>'<select data-key="'+key+'" aria-label="'+label+'">'+
      (!opts.some(([k])=>k===current)?'<option value="">'+(opts.length?label:t("没有匹配项","No matches"))+'</option>':"")+
      opts.map(([k,v])=>'<option value="'+html(k)+'" '+(k===current?'selected':'')+'>'+html(v)+'</option>').join("")+'</select>';
    this.show('<style>.scope{display:flex;align-items:center;gap:8px;flex-wrap:wrap}.scope input{width:170px}.scope select{flex:1;min-width:240px}.scope button[aria-pressed=true]{font-weight:600;border-color:currentColor}.scope>*{height:34px}</style><div class="scope">'+
      ["bill","product"].map((m,i)=>'<button data-mode="'+m+'" aria-pressed="'+(!!i===this.byProduct)+'">'+(i?byItem:byGroup)+'</button>').join("")+
      '<input type="search" data-focus="find" aria-label="'+t("查找记录","Find demand")+'" placeholder="'+t("主对象编号 / 子对象名 / 编码","Bill / name / code")+'" value="'+html(this.query)+'">'+
      (this.byProduct?select("product",t("选择子对象","Choose product"),[...products].map(([k,v])=>[k,k+" · "+v]),code):"")+
      select("bill",t("选择主对象","Choose group"),choices.map(b=>[b,b+" · "+summary(relevant.filter(r=>r.bill===b))]),bill)+'</div>'+
      '<small>'+html([this.source?.truncated?t("仅列已加载记录","Partial results"):"",bill,prod||t("全部子对象","All products"),prod?t("仅显示选中子对象","Selected item"):t("显示当前范围","All items"),q?t("选择匹配项后切换","Choose a match to switch"):""].filter(Boolean).join("　·　"))+'</small>');
  }
}
customElements.define("openbkn-demand-scope",DemandScope);
