import {bind,missing} from "./bind.js";
export function demandFields(config,source){
 const c=bind(config,source,{bill:["预测单号","需求单号","需求预测单号"],product:["物料编码","产品编码","成品编码"],name:["物料名称","产品名称","成品名称"],due:["预测交货日期","目标交付日","需求日期"],qty:["预测数量","需求数量","需求量"]});
 const gaps=missing(c,source,{bill:"主对象编号",product:"子对象编号"});
 if(c.bill && c.bill===c.product)gaps.push("主对象与子对象不能绑定同一属性");
 return {c,gaps};
}
