const assert = require('node:assert/strict');
const test = require('node:test');
let Desk;
global.HTMLElement = class {};
global.customElements = {define: (_, component) => { Desk = component; }};
require('../workshop/components/handling-desk/index.js');

test('refresh uses only object reads and keeps the case and task versions', async () => {
  const requests = [];
  const desk = Object.assign(Object.create(Desk.prototype), {
    cfg: {summaryType: 'as_collaboration_summary', recordType: 'as_collaboration_record'},
    caseId: '1755', generation: 0, page: 0, isConnected: true,
    describe() {}, render() {},
    api: {
      act() { throw Error('refresh must never write'); },
      async query(request) {
        requests.push(request);
        if (request.objectType === 'as_collaboration_summary') {
          return {rows: [{task_id: 'T', task_version: 3, case_version: 'v',
                          latest_record_id: 'R', record_count: 1}]};
        }
        return {rows: [{record_id: 'R', payload_json: '{"opinion":"ok"}', snapshot_json: {}}]};
      },
    },
  });
  const loaded = desk.load.bind(desk);
  let done;
  desk.load = () => { done = loaded(); };
  desk.click({target: {closest: () => ({dataset: {command: 'refresh'}})}});
  await done;
  assert.deepEqual(requests.map(r => r.objectType), [desk.cfg.summaryType, desk.cfg.recordType]);
  assert.ok(requests.every(r => r.kind === 'objects' && r.where.case_id === 1755));
  assert.equal(desk.records()[0].payload.opinion, 'ok');
  assert.equal(desk.task().version, 3);
  assert.equal(desk.summary.case_version, 'v');
  desk.api.query = async () => { throw Error('unavailable'); };
  await loaded();
  assert.equal(desk.summary, null);
  assert.deepEqual(desk.records(), []);
});

test('selection writes once and reloads case facts, versions and history', async () => {
  let submitted;
  const desk = Object.assign(Object.create(Desk.prototype), {
    cfg: {caseType:'after_sales_case',summaryType:'as_collaboration_summary',recordType:'as_collaboration_record'},
    caseId:'91003', generation:0, page:0, isConnected:true,
    describe() {}, render() {},
    api: {
      async act(request) {
        assert.equal(submitted, undefined);
        submitted = request;
        return {executionIds:['execution']};
      },
      async query({objectType,where}) {
        assert.equal(where.case_id, 91003);
        if (objectType === 'after_sales_case') return {rows:[{status:'received', approved_amount:12000, refund_amount:0}]};
        if (objectType === 'as_collaboration_summary') return {rows:[{
          case_version:'v1', record_count:submitted?1:0, latest_record_id:submitted?'new':null
        }]};
        return {rows:[{record_id:'new',payload_json:{},snapshot_json:{}}]};
      }
    }
  });
  await desk.load();
  await desk.submit({id:'followup',operation:'followup'},{opinion:'verify'});
  assert.equal(submitted.objects[0].id,desk.caseId);
  assert.equal(submitted.params.expected_case_version,'v1');
  assert.equal(desk.records()[0].record_id,'new');
  assert.equal(desk.caseFacts.refund_amount,0);
  assert.equal(desk.caseFacts.status,'received');
});

let Story;
global.customElements = {define: (_, component) => { Story = component; }};
require('../workshop/components/story-console/index.js');

test('rolling windows align inclusive metrics and exclusive order bounds across leap day', async () => {
  const story = Object.assign(Object.create(Story.prototype), {
    api:{query:async()=>({rows:[{created_at:'2024-02-29T16:00:00Z'}]})}
  });
  story.endDay=await story.latestDay();
  assert.equal(story.endDay,'2024-03-01');
  const request=(period,kind)=>story.request({period,request:JSON.stringify({kind})});
  assert.deepEqual(request('current','metric').timeRange,{from:'2024-02-24',to:'2024-03-01'});
  assert.deepEqual(request('current','cypher').params,{fr:'2024-02-24',to:'2024-03-02'});
  assert.deepEqual(request('previous','cypher').params,{fr:'2024-02-17',to:'2024-02-24'});
  assert.deepEqual(request(undefined,'cypher'),{kind:'cypher'});
});

test('manual date skips latest lookup and failed refresh clears old data', async () => {
  const story=Object.assign(Object.create(Story.prototype),{
    cfg:{queries:[{id:'orders',period:'current',request:'{"kind":"cypher"}'}]},
    generation:0,selectedDay:'2026-01-01',isConnected:true,render(){},describe(){},
    api:{async query(r){assert.equal(r.params.to,'2026-01-02');return {rows:[{value:3}]};}}
  });
  await story.load();
  assert.equal(story.value('orders'),3);
  story.api.query=async()=>{throw Error('timeout');};
  await story.load(true);
  assert.equal(story.value('orders'),null);
  assert.deepEqual(story.rows('orders'),[]);
});
