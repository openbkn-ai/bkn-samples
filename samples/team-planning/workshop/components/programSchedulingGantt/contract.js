// A product focus filters the rendered task tree, never the joint allocation input.
export function contractIssue(c,fields=[]){
 if(!c.standardTree)return "";
 if(c.scopeBill && c.scopeBill===c.scopeProduct)return "预测单和产品必须使用两个不同的联动取值";
 const types=new Map(fields.map(x=>[x.key,x]));
 const bad=[];
 for(const [name,role] of Object.entries({id:"taskKey",parent:"parentTask",displayName:"taskName",status:"status",detail:"analysisDetail",checks:"checkResults",decision:"decisionField",followUp:"followUpField"})){
 const f=types.get(c[role]||name);
 if(f?.type && !["string","text"].includes(f.type))bad.push(f.label||name);
 }
 if(bad.length)return "数据 → 编辑模型 → 输出字段，请将「"+bad.join("、")+"」改为文本，保存后重新计算。";
 const date=types.get(c.target||"target");
 if(date?.type==="number")return "请将目标交付改为日期，保存后重新计算。";
 if((c.scopeProduct||c.scopeBill)&&fields.length&&!types.has(c.analysisDetail||"detail"))
 return "缺少交期影响。请绑定包含预测单和产品编码的齐套与交期明细。";
 return "";
}
