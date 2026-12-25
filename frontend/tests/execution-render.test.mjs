// Exercise actual production JSX, React Flow handles and form controls offline.
// No development server, browser, DOM mocks or network requests are needed.
import { test } from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { createElement as h } from "react";
import { renderToStaticMarkup as render } from "react-dom/server";
import { ReactFlowProvider } from "@xyflow/react";
import { transformWithOxc } from "vite";
import { executionControls } from "../src/execution-controls.ts";

async function loadComponent(path) {
  const file = new URL(path, import.meta.url);
  const { code } = await transformWithOxc(await readFile(file, "utf8"), fileURLToPath(file),
    { jsx: {runtime: "automatic"} });
  const hook = registerHooks({load(url, context, next) {
    return url === file.href ? {format: "module", source: code, shortCircuit: true} : next(url, context);
  }});
  try { return await import(file.href); } finally { hook.deregister(); }
}
const { AnalysisNode } = await loadComponent("../src/analysis-node.tsx");
const { ExecutionButtons, EffectDialog } = await loadComponent("../src/execution-panel.tsx");
const { FlowDialog, DefinitionUpdate } = await loadComponent("../src/flow-dialog.tsx");

test("snapshot defaults to current boundary data and imports are additive", () => {
  const save = render(h(FlowDialog,{initial:"snapshot",count:2}));
  assert.match(save,/2 selected/);
  assert.match(save,/type="checkbox" checked=""/);
  assert.doesNotMatch(render(h(FlowDialog,{initial:"template",count:1})),/type="checkbox"/);
  assert.match(render(h(FlowDialog,{initial:"import",count:0})),/Existing nodes stay/);
});

const {CodexDialog} = await loadComponent("../src/codex-dialog.tsx");
test("sharing is explicit and the Python review renders proposed code only as text", () => {
  const share=render(h(CodexDialog,{proposal:null,busy:false}));
  assert.match(share,/Share board/);
  assert.match(share,/Results and script contents are excluded/);
  const review=render(h(CodexDialog,{proposal:{source:"<script>hidden()</script>",token:"nonce"},busy:true}));
  assert.match(review,/&lt;script&gt;hidden\(\)&lt;\/script&gt;/);
  assert.doesNotMatch(review,/<script>|nonce/);
  assert.match(review,/disabled="">Save &amp; load Python/);
});

const { StructureDialog, initialSpec } = await loadComponent("../src/structure-dialog.tsx");
const leaves = ["Integer Input","Constant · int","Offset","Scale"].map((name,i)=>({
  id:"d"+i,name,category:"Math",version:"1",effect:null,
  inputs:[{id:"value",type:"int"}],
  parameters:[{name:"value",kind:i<2?"configurable":"required",type:"int"}],
  outputs:[{id:"result",type:"int"}],
}));

test("loop editor binds the typed item or zero-based index and collects outputs",()=>{
  for(const kind of ["each","range"]){
    const spec = initialSpec(kind,leaves);
    assert.equal(spec.branches[0].steps[0].inputs.value,kind==="each"?"item":"index");
    assert.deepEqual(spec.branches[0].outputs,["s1.result"]);
    const html=render(h(StructureDialog,{library:leaves,request:{kind}}));
    assert.match(html,/Collect in order/);
    assert.match(html,/Place frame/);
    assert.match(html,/Add function 1/);
  }
});

test("If editor rejects a mismatched Else output and appends to the chosen branch",()=>{
  const spec=initialSpec("if",leaves);
  const node={structure:{spec,definitions:{s1:leaves[0],s2:leaves[1]}}};
  const extra={...leaves[3],id:"text",outputs:[{id:"result",type:"str"}]};
  const html=render(h(StructureDialog,{library:[...leaves,extra],request:{kind:"if",node,append:extra,branch:1}}));
  assert.match(html,/Branch output types must match/);
  assert.match(html,/disabled="">Apply changes/);
  assert.ok(html.indexOf("Function s3")>html.indexOf("Else · false"));
  assert.match(html,/s2.result/);
  assert.equal(spec.branches[1].steps.length,1);
});

test("on-canvas frame marks the selected branch, keeps results readable and locks editing",()=>{
  const spec=initialSpec("if",leaves);
  const structure={spec,definitions:{s1:leaves[0],s2:leaves[1]},missing:{},selected:1};
  const data={model:{...model,structure,subgraph:null},actions:{},busy:false,active:true};
  const html=render(h(ReactFlowProvider,null,h(AnalysisNode,{data})));
  assert.match(html,/ELSE · FALSE<strong> · Selected/);
  assert.match(html,/data-branch="0"/);
  assert.match(html,/data-branch="1"/);
  assert.match(html,/disabled="">Edit body/);
  assert.match(html,/Inspect result/);
});

test("compound markup binds shortcut drafts to the leaf and lists real output ports",()=>{
  const group = {...model,id:"c1",compound:{members:["n1","n2"]},subgraph:null,
    definition:{...model.definition,category:"Compound",inputs:[{id:"n1.value",type:"int"}],
      outputs:[{id:"n2.result",type:"int"}]},
    parameters:[{...model.parameters[0],name:"n1.value"}],results:{"n2.result":"20"}};
  const actions = {scopeKey:"board",drafts:new Map([["board:n1",new Map([["value","9"]])]])};
  const html=render(h(ReactFlowProvider,null,h(AnalysisNode,{data:{model:group,actions}})));
  assert.match(html,/Expand · 2 nodes/);
  assert.match(html,/Edit ports/);
  assert.match(html,/value="9"/);
  assert.match(html,/out:n2.result/);
  assert.match(html,/Inspect result/);
});

test("compound dialog keeps crossing outputs required and allows additional ports",async()=>{
  const {CompoundDialog}=await loadComponent("../src/compound-dialog.tsx");
  const node={definition:{name:"Pair",inputs:[],outputs:[{id:"n1.result"}]},
    compound:{inputs:{},outputs:{"n1.result":{type:"int",required:true},"n2.result":{type:"int",required:false}}}};
  const html=render(h(CompoundDialog,{node,mode:"edit",leaves:[model]}));
  const boxes=html.match(/<input type="checkbox"[^>]*>/g);
  assert.equal(boxes.length,2);
  assert.match(boxes[0],/disabled/);
  assert.doesNotMatch(boxes[1],/disabled/);
});

test("instance update requires another compatible version", () => {
  const definition = {id:"add",version:"1",name:"Add",parameters:[],outputs:[{id:"x",type:"int"}]};
  const update = latest => render(h(DefinitionUpdate,{node:{id:"n2",definition},latest,disabled:false}));
  assert.equal(update(definition),"");
  assert.match(update({...definition,version:"2"}),/Update instance/);
  assert.match(update({...definition,version:"2",outputs:[]}),/contracts differ/);
});

const model = {
  id: "n1", source: false, unavailable: null,
  definition: {name: "Input", category: "Basic", parameters: [],
    inputs: [{id: "value", type: "int"}, {id: "flag", type: "bool"}],
    outputs: [{id: "result", type: "int"}]},
  state: {missing_inputs: [], dirty: false}, results: {result: "2"},
  parameters: [{name: "value", value: "2", editable: true, control: "int"},
    {name: "flag", value: "true", editable: true, control: "bool"}],
  subgraph: {inputs: [{id: "value", node: "raw", port: "value"}, {id: "flag", node: "raw", port: "flag"}],
    controls: {value: "const:value", flag: "const:flag"}, links: [], outputs: []},
};

function nodeMarkup(active, expanded) {
  // editable=true intentionally tests the client guard even with stale metadata.
  const data = {model: {...model, expanded}, active, busy: false, actions: {}};
  return render(h(ReactFlowProvider, null, h(AnalysisNode, {data})));
}
for (const expanded of [false, true]) {
  test("rendered parameter and port locks, expanded=" + expanded, () => {
    for (const locked of [true, false]) {
      const html = nodeMarkup(locked, expanded);
      const fields = html.match(/<(?:input|select)\b[^>]*>/g);
      const ports = html.match(/<div data-handleid=[^>]+>/g);
      assert.equal(fields.length, 2);
      assert.equal(ports.length, 3);
      for (const field of fields) assert.equal(field.includes('disabled=""'), locked);
      for (const port of ports) {
        assert.ok(port.includes('aria-disabled="' + locked + '"'));
        assert.equal(/\bconnectable(?:start|end)?\b/.test(port), !locked);
      }
      assert.match(html, /<button class="result-inspect [^>]+>Inspect result/);
      assert.doesNotMatch(html, /<button class="result-inspect [^>]*disabled/);
      assert.equal(/<button class="node-run [^>]*disabled/.test(html), locked);
      assert.equal(/<button class="subgraph-toggle [^>]*disabled/.test(html), locked);
    }
  });
}

test("toolbar renders only the applicable actions at each plan boundary", () => {
  for (const [phase, expected] of Object.entries({
    idle: ["Run node", "Run selected", "Step", "Run all"],
    running: ["Pause", "Stop"], pausing: ["Resume", "Stop"],
    paused: ["Step", "Resume", "Stop"], awaiting_authorization: ["Stop"], stopping: [],
  })) {
    const active = phase !== "idle";
    const controls = executionControls({nodes:[model], active, project:{active}, execution:{phase,pause_id:"boundary"}}, false, false);
    const html = render(h(ExecutionButtons, {controls, selected:model, selection:[model.id]}));
    const buttons = Array.from(html.matchAll(/<button([^>]*)>(.*?)<\/button>/gs));
    assert.equal(buttons.length, 6);
    const enabled = buttons.filter(m => !m[1].includes("disabled")).map(m => m[2].replace(/<span>.*?<\/span>/g, "").trim());
    assert.deepEqual(enabled, expected, phase);
  }
});

test("numeric list drafts survive a component remount but remain hidden during execution", () => {
  const parameter = {...model.parameters[0], control:"list[float]", value:"[1.0]"};
  const drafts = new Map([["board:n1", new Map([["value", "[2.0]"]])]]);
  function markup(active, scopeKey, value = parameter.value) {
    const data = {model:{...model,parameters:[{...parameter,value}]},
      actions:{scopeKey,drafts},active,busy:false};
    return render(h(ReactFlowProvider,null,h(AnalysisNode,{data})));
  }
  assert.match(markup(false,"board"), /<textarea[^>]*>\[2\.0\]<\/textarea>/);
  assert.match(markup(false,"board"), /Not applied/);
  assert.match(markup(true,"board"), /<textarea[^>]*disabled=""[^>]*>\[1\.0\]<\/textarea>/);
  assert.doesNotMatch(markup(false,"other"), /Not applied/);
  assert.match(markup(false,"other",null), /Apply replaces the full list/);
});

test("Step distinguishes start and continuation and requires the current pause", () => {
  const commands = [];
  function button(phase, pause_id) {
    const controls = executionControls({nodes:[model], active:phase !== "idle", project:{active:phase !== "idle"},
      execution:{phase,pause_id}}, false, false);
    const panel = ExecutionButtons({controls,selection:["n1"],command:(...args)=>commands.push(args)});
    return panel.props.children.find(child => child.props.children === "Step");
  }
  button("idle",null).props.onClick();
  button("paused","pause-one").props.onClick();
  const missing = button("paused",null);
  assert.equal(missing.props.disabled,true);
  missing.props.onClick();
  assert.deepEqual(commands, [["start_step",{targets:["n1"]}],["continue_step",{pause_id:"pause-one"}]]);
});

test("Wave preview labels small spans relative to an epoch origin", async () => {
  const { WavePreview } = await loadComponent("../src/wave-preview.tsx");
  const html = render(h(WavePreview,{data:{points:[[1700000000,0],[1700000000.01,2]],
    duration:.01,samples:2,sampling_rate:100}}));
  assert.match(html,/Relative seconds from 1700000000 s/);
  assert.doesNotMatch(html,/NaN|Infinity/);
});

test("approval dialog displays escaped frozen inputs and disables actions during submission", () => {
  const authorization = {id:"private-request-id", node_id:"n2", name:"Receipt", effect:"In-memory test",
    inputs:[["label","str","<example>"], ["value","int","2"]]};
  for (const busy of [true,false]) {
    const html = render(h(EffectDialog, {authorization,busy}));
    assert.match(html, /role="alertdialog"/);
    assert.match(html, /<dialog\b/);
    assert.match(html, /<h3[^>]+tabindex="-1"/i);
    assert.doesNotMatch(html, /<button[^>]+autofocus/i);
    assert.match(html, /Receipt · n2/);
    assert.match(html, /In-memory test/);
    assert.match(html, /&lt;example&gt;/);
    assert.match(html, /<dd>2<\/dd>/);
    assert.doesNotMatch(html, /private-request-id/);
    assert.match(html, /Stop without approving/);
    assert.match(html, /Authorize once/);
    assert.match(html, /View canvas/);
    assert.equal((html.match(/disabled=""/g) ?? []).length, busy ? 3 : 0);
  }
});
