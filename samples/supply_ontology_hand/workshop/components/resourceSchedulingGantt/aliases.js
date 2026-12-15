import {bind} from "./bind.js";
export function planBindings(raw, data) {
  let c = bind(raw, data, {
    resourceKey:["产线编码","资源编号","设备编码"],start:["计划开工","计划开始"],
    end:["计划完工","计划结束"],taskName:["计划号","工单编号"],
    planProduct:["产品编码"],planBill:["预测单号"],planQuantity:["数量","计划数量"]
  });
  if (!c.lineSource) return c;
  c = bind(c, data?.lines, {
    lineKey:["产线编码","资源编号","设备编码"],lineName:["产线名称","资源名称","设备名称"],
    lineCapacity:["并行上限"],lineParent:["上级编码"],lineKind:["类型","产线类型"]
  });
  if (c.calendarSource) c = bind(c,data?.calendar,{
    downtimeResource:["产线或工厂编码","资源编号"],downtimeStart:["开始时间"],
    downtimeEnd:["结束时间"],downtimeName:["原因"]
  });
  if (c.backlogSource) c = bind(c,data?.backlog,{
    demandBill:["预测单号"],demandProduct:["产品编码","物料编码"],demandTarget:["预测交货日期"],
    demandName:["物料名称","产品名称"],demandQuantity:["预测数量","需求数量"]
  });
  return c;
}
