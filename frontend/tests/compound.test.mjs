import { test } from "node:test";
import assert from "node:assert/strict";
import { canvasViewport, projectCanvas, visibleSelection, memberIds } from "../src/compound.ts";

function board(expanded) {
  const nodes = ["n1","n2","n3","n4"].map(id=>({id}));
  const compounds = [
    {id:"c1",expanded:false,compound:{members:["n2","n3"]}},
    {id:"c2",expanded,compound:{members:["n1","n2","n3"]}},
  ];
  const connections = nodes.slice(1).map(({id},i)=>({
    source_node:nodes[i].id,source_port:"result",target_node:id,target_port:"value"
  }));
  return {nodes,compounds,connections};
}

test("collapsed nesting projects only the outer boundary and preserves disconnect identity",()=>{
  const view=board(false);
  const {nodes,links,frames}=projectCanvas(view);
  assert.deepEqual(nodes.map(n=>n.id),["n4","c2"]);
  assert.equal(frames.length,0);
  assert.equal(links.length,1);
  assert.equal(links[0].source_port,"n3.result");
  assert.equal(links[0].original,view.connections[2]);
  assert.deepEqual(visibleSelection(view,["n1","n2","n3"]),["c2"]);
  assert.deepEqual(memberIds(view,["c2"]),["n1","n2","n3"]);
});

test("expanding keeps a folded child connected on both sides",()=>{
  const {nodes,links,frames}=projectCanvas(board(true));
  assert.deepEqual(nodes.map(n=>n.id),["n1","n4","c1"]);
  assert.deepEqual(frames.map(n=>n.id),["c2"]);
  assert.equal(links.length,2);
  assert.equal(links[0].target_node,"c1");
  assert.equal(links[0].target_port,"n2.value");
  assert.equal(links[1].source_node,"c1");
});

test("narrow window fits nested frame title below a wrapped toolbar",()=>{
  const nodes=[{position:{x:-100,y:-30},measured:{width:232,height:180}},
               {position:{x:550,y:180},measured:{width:232,height:350}}];
  for(const frames of [0,1,2]) {
    const {x,y,zoom}=canvasViewport(nodes,660,400,78,frames);
    assert.ok(y+(-30-frames*52-4)*zoom>=78);
    assert.ok(y+(530+28)*zoom<=400);
    assert.ok(x-128*zoom>0 && x+810*zoom<=660);
  }
});
