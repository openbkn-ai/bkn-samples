import {missing} from "./bind.js";
export {planBindings} from "./aliases.js";
export function bindingProblem(c, data) {
  const check = (label, src, roles) => {
    const gaps = missing(c,src,roles);
    return gaps.length ? label+" · 请确认"+gaps.join("、") : "";
  };
  return check("有效计划",data,{resourceKey:"资源编号",start:"计划开始",end:"计划结束"}) ||
    (c.lineSource && data?.lines && check("资源档案",data.lines,{
      lineKey:"资源编码", ...(c.groupValue ? {lineKind:"类型"} : {}),
      ...(c.lineCapacity ? {lineCapacity:"并行上限"} : {}), ...(c.lineParent ? {lineParent:"上级资源"} : {})
    })) ||
    (!c.ruleCalendar && c.calendarSource && data?.calendar && check("不可用时段窗口",data.calendar,{
      downtimeResource:"资源编码",downtimeStart:"开始",downtimeEnd:"结束"
    })) ||
    (!c.initialRef && c.backlogSource && data?.backlog && check("待排需求",data.backlog,{
      demandBill:"主对象编号",demandProduct:"子对象编号"
    })) || "";
}

export function candidateIssue(c,data){
 if (!c.lineSource) return "";
 if(c.ruleCalendar&&(!c.resourceRuleTools?.length||!c.lineDailyCapacity||!(c.dailyLoad||c.loadPercent)))return "事件模式需要检查函数、每日容量和投入";
 if(c.start && c.start===c.end)return "请分别选择计划开工和计划完工属性";
 if(c.calendarSource && c.downtimeStart && c.downtimeStart===c.downtimeEnd)return "不可用时段窗口的开始和结束不能使用同一属性";
 if(c.resourceRuleTools?.some(r=>!r?.tool?.box||!r?.tool?.tool||!r?.name?.trim()))return "试排检查函数未选完整，请核对规则名称与业务函数";
 const rows=data?.lines?.rows||[];
 const keys=new Set();
 for(const r of rows){
 const id=String(r[c.lineKey]??"").trim();
 if(!id||keys.has(id))return "资源档案 · 资源编码为空或重复，请选择唯一编码";
 keys.add(id);
 }
 if(c.lineParent && c.lineKind && !c.groupValue && rows.some(r=>keys.has(String(r[c.lineParent]??""))))return "资源档案包含上级分组，请指定不可排的上级类型，避免将分组当作资源";
 return "";
}

export function trialQuestion(task,draft,line,issues,results,busy,failed){
 const data = [
   "仅依据下面这次试排已返回的检查结果直接简答，无需另查单据。先说明能否加入方案，再给下一步。存在不可用时段或阻塞时不能加入。本次检查只针对这项任务和时段，不代表整体目标能够达成。",
   [task?.bill,task?.product,task?.name].filter(Boolean).join(" · "),
   "拟排到"+(line?.name||draft.resource||"待选资源")+"，"+(draft.start||"待定")+" 至 "+(draft.end||"待定")+"。",
   ...issues.map(x=>"冲突或待核实项 · "+x)
 ];
 if(!issues.length)data.push("资源时段内未发现已接入的占用冲突。");
 if(busy||failed||!results?.length)data.push("业务检查"+(busy?"尚未完成":failed?"失败":"暂无结果")+"，不得视为通过。");
 else for(const r of results)data.push((r.name||"业务检查")+" · "+({block:"阻塞",warn:"提醒",pass:"通过"}[r.severity]||"待核实")+" · "+(r.text||"无补充说明"));
 return data.join("\n");
}
