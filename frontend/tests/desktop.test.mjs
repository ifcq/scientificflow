import { test } from "node:test";
import assert from "node:assert/strict";
import { desktopApi } from "../src/desktop.ts";
import { rectangle, overlaps, internalEdges, combine, hitTest } from "../src/selection.ts";

const scope = {board:"board-1", project:"project"};
test("flow grants are native-only, template never requests inputs, cancelled import returns null", async () => {
  const {api,sent,reply} = bridge();
  const exports = [api.saveFlow(scope,"template",["n1"],true),
    api.saveFlow(scope,"snapshot",["n1","n2"],true),api.importFlow(scope,12,30,false)];
  assert.deepEqual(sent.map(({op,args})=>[op,args]),[
    ["save_template",{nodes:["n1"],include_inputs:false}],
    ["save_snapshot",{nodes:["n1","n2"],include_inputs:true}],
    ["import_flow",{x:12,y:30,include_inputs:false}],
  ]);
  for (const r of sent) reply({id:r.id,value:null});
  assert.deepEqual(await Promise.all(exports),[null,null,null]);
});

test("Codex shares only the scoped board and the desktop controls undo and script grants", async () => {
  const {api,sent,reply} = bridge();
  const initial = api.startLink(scope);
  reply({id:1,value:{session:"example",revision:"r1",undo:false}});
  assert.equal((await initial).revision,"r1");
  const poll = api.pollLink(scope,"r1",true);
  assert.deepEqual(sent.at(-1), {id:2,op:"link_poll",scope,args:{revision:"r1",blocked:true}});
  reply({id:2,value:{changed:true,view:{nodes:[1]},revision:"r2"}});
  assert.equal((await poll).view.nodes.length,1);
  const calls = [api.undoLink(scope,"r2"),api.loadProposal(scope,"one"),
    api.rejectProposal(scope,"two"),api.stopLink(scope)];
  assert.deepEqual(sent.slice(2).map(({op,args})=>[op,args]),[
    ["link_undo",{revision:"r2"}],["link_load",{token:"one"}],
    ["link_reject",{token:"two"}],["link_stop",{}],
  ]);
  for (const request of sent.slice(2)) {
    assert.equal("grant" in request,false);
    reply({id:request.id,value:null});
  }
  await Promise.all(calls);
});
test("Python loading sends no page path or source and handles native cancel", async () => {
  const {api, sent, reply} = bridge();
  const loading = api.loadPython(scope);
  assert.deepEqual(sent, [{id:1,op:"load_python",scope,args:{}}]);
  reply({id:1,value:null});
  assert.equal(await loading, null);
});
test("draft notifications contain only counts and never consume a Python request ID", async () => {
  const {api, sent, reply} = bridge();
  for (const count of [0,1,1,2,0]) api.draftCount(count);
  assert.deepEqual(sent, [1,2,0].map(count => ({op:"draft_count",count})));
  const state = api.bootstrap();
  assert.equal(sent.at(-1).id, 1);
  reply({id:1,value:"ok"});
  assert.equal(await state,"ok");
});
function bridge() {
  const sent = [];
  let receive;
  const api = desktopApi({
    addEventListener: (_, handler) => { receive = data => handler({data}); },
    postMessage: req => sent.push(req),
  });
  return {api, sent, reply: data => receive(data)};
}

test("desktop matches out-of-order replies, rejects errors and ignores unrelated messages", async () => {
  const {api, sent, reply} = bridge();
  const initial = api.bootstrap(), edit = api.projectCommand(scope,"cut_nodes",{nodes:["n1"]});
  assert.deepEqual(sent[0], {id:1, op:"bootstrap", scope:null, args:{}});
  assert.equal(sent[1].args.action, "cut_nodes");
  reply({id:55, value:false});
  reply({id:2, error:"editing locked"});
  reply({id:1, value:"ready"});
  reply({id:1, value:"late"});
  await assert.rejects(edit, /editing locked/);
  assert.equal(await initial, "ready");
});

test("file actions send no OS paths or grants and handle cancellation", async () => {
  const {api, sent, reply} = bridge();
  const pending = [api.open(scope), api.save(scope), api.importFile(scope,2,3),
    api.exportFile(scope,"n2","result","k")];
  assert.deepEqual(sent.map(r => [r.op,r.args]), [["open",{}],["save",{}],
    ["import",{x:2,y:3}],["export",{node:"n2",port:"result",key:"k"}]]);
  for (const r of sent) {
    assert.equal("grant" in r, false);
    reply({id:r.id,value:null});
  }
  assert.deepEqual(await Promise.all(pending),[null,null,null,null]);
});

test("reversed box and additive selection carry only links within the selection", () => {
  const box = rectangle({x:60,y:40},{x:10,y:20});
  assert.deepEqual(box,{left:10,right:60,top:20,bottom:40});
  assert.equal(overlaps(box,rectangle({x:52,y:10},{x:70,y:35})),true);
  assert.equal(overlaps(box,rectangle({x:61,y:10},{x:70,y:35})),false);
  const ids = combine(["a"],["a","b"],true);
  assert.deepEqual(ids,["a","b"]);
  assert.deepEqual(combine(ids,["c"],false),["c"]);
  const links = ["b","c"].map(target_node=>({source_node:"a",target_node,target_port:"v"}));
  assert.deepEqual(internalEdges(ids, links),["b:v"]);
});

test("wire-only marquee checks transformed paths, not just bounding boxes", () => {
  const matrix = {a:2,b:0};
  const path = {
    getScreenCTM:()=>matrix,
    closest:()=>({getAttribute:()=>"b:v"}),
    getBoundingClientRect:()=>({left:20,top:0,right:220,bottom:200}),
    getTotalLength:()=>100,
    getPointAtLength:t=>({matrixTransform:m=>({x:20+m.a*t,y:m.a*t})}),
  };
  const nodes = [];
  const canvas = {querySelectorAll:s=>s.includes("node")?nodes:[path]};
  const box = rectangle({x:116,y:96},{x:124,y:104});
  assert.deepEqual(hitTest(canvas,box),{nodes:[],edges:["b:v"]});
  assert.deepEqual(hitTest(canvas,rectangle({x:70,y:96},{x:74,y:104})).edges,[]);
  nodes.push({dataset:{id:"a"},getBoundingClientRect:()=>box});
  assert.deepEqual(hitTest(canvas,box),{nodes:["a"],edges:[]});
});
