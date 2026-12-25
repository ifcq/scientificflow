import {test} from "node:test";
import assert from "node:assert/strict";
import {libraryTree} from "../src/library-tree.ts";
import {desktopApi} from "../src/desktop.ts";

const path="Libraries/分析/Filters";
const files={builtin:{"core.add":"Builtin/Math","group:sort":"Builtin/Group operations"},
  entries:[{kind:"folder",path:"UserNodes"},{kind:"folder",path:"Libraries"},
  {kind:"folder",path:"Libraries/分析"},{kind:"folder",path},
  {path:path+"/Multi.py", kind:"python",ids:["a","b"]},
  {path:path+"/Draft.py",kind:"python"},{path:path+"/Pair.sfnode",kind:"compound"}]};
const make=(id,name)=>({id,name,category:"Ignored",parameters:[],inputs:[],outputs:[{type:"float"}]});
const defs=[make("a","Smooth"),make("b","Filter"),make("core.add","Add"),
  {...make("file1","Pair"),nodeFile:path+"/Pair.sfnode"}];

test("folder mapping, empty folders, grouped functions and special entries",()=>{
  const t=libraryTree(files,defs,{sort:"Sort"},"");
  assert.equal(t.count,6);
  assert.equal(t.children.get("UserNodes").count,0);
  assert.equal(t.children.get("Builtin").children.get("Group operations").items[0].group,"sort");
  assert.equal(t.children.get("Builtin").children.get("Math").count,1);
  const leaf=t.children.get("Libraries").children.get("分析").children.get("Filters");
  assert.deepEqual(leaf.items.map(i=>i.name),["Draft.py","Smooth","Filter","Pair"]);
  assert.equal(leaf.items[0].definition,undefined);
  assert.equal(leaf.items[1].file.path,path+"/Multi.py");
  assert.equal(leaf.items[3].file.kind,"compound");
  assert.equal(t.children.has("Ignored"),false);
});

test("search keeps matching ancestors, management paths and files with multiple functions",()=>{
  const tree=q=>libraryTree(files,defs,{},q);
  assert.equal(tree("分析").count,4);
  assert.equal(tree("multi.py").count,2);
  assert.equal(tree("smooth").children.get("Libraries").folder.path,"Libraries");
  assert.equal(tree("smooth").count,1);
  assert.equal(tree("pair").count,1);
  assert.equal(tree("No match").children.size,0);
  assert.equal(libraryTree(undefined,defs.slice(0,2),{},"").children.get("Ignored").count,2);
});

test("library sharing is opt-in, UI cannot supply an OS grant or replace proposed source",async()=>{
  let receive;
  const sent=[];
  const api=desktopApi({addEventListener:(_,cb)=>receive=cb,postMessage:msg=>sent.push(msg)});
  const scope={board:"board-1",project:"x"};
  const calls=[api.startLink(scope),api.startLink(scope,true),api.review(scope,"UserNodes/A.py","r1"),
    api.files(scope,"approve",{digest:"abc",version:"r1",path:"UserNodes/A.py"}),
    api.files(scope,"import",{path:"Libraries",version:"r2"}),api.loadProposal(scope,"t",true)];
  assert.deepEqual(sent.map(m=>m.op),["link_start","link_start","library","library_trust","library_import","link_install"]);
  assert.equal(sent[0].args.library,false);
  assert.equal(sent[1].args.library,true);
  assert.deepEqual(sent[5].args,{token:"t"});
  for(const m of sent) {
    assert.equal("grant" in m,false);
    receive({data:{id:m.id,value:null}});
  }
  await Promise.all(calls);
});
