import {test} from "node:test";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { createElement as h } from "react";
import { renderToStaticMarkup as render } from "react-dom/server";
import { transformWithOxc } from "vite";

const modules = new Map();
const source = new URL("../src/",import.meta.url);
for (const path of ["result-renderers/index.tsx","result-renderers/custom.tsx",
                    "result-renderers/display.tsx","result-renderers/photometry.tsx","wave-preview.tsx"]) {
  const url = new URL(path,source);
  const {code} = await transformWithOxc(await readFile(url,"utf8"),fileURLToPath(url),
    {jsx:{runtime:"automatic"}});
  modules.set(url.href,code);
}
const registryURL=new URL("result-renderers/registry.ts",source).href;
const hook = registerHooks({
  resolve(specifier,context,next) {
    if(specifier.startsWith(".") && context.parentURL?.startsWith(source.href)) {
      const url = new URL(specifier,context.parentURL).href;
      for(const candidate of [url+".tsx",url+".ts"]) {
        if(modules.has(candidate) || candidate===registryURL)
          return {url:candidate,shortCircuit:true};
      }
    }
    return next(specifier,context);
  },
  load(url,context,next) {
    return modules.has(url)?{format:"module",source:modules.get(url),shortCircuit:true}:next(url,context);
  }
});
let ResultContent,registerResultRenderer,resolveResultRenderer;
try {
  ({ResultContent}=await import(new URL("result-renderers/index.tsx",source).href));
  ({registerResultRenderer,resolveResultRenderer}=await import(registryURL));
} finally { hook.deregister(); }

function view(data) {
  return render(h(ResultContent,{data:{result_key:"one",summary:"result",...data}}));
}

test("transient tables retain headings, event totals and unavailable metrics",()=>{
  const html=view({kind:"display",renderer:"photometry.transients",data:{
    title:"Transient morphology",columns:["peak_time_s","tau_s","auc"],count:2,
    rows:[[1,null,-3],[2,.5,4]]}});
  assert.match(html,/Transient morphology/);
  assert.match(html,/2 events/);
  assert.match(html,/tau_s/);
  assert.match(html,/—/);
  assert.match(html,/-3/);
});

test("trial response table retains animal, event, time window and missing rows",()=>{
  const html=view({kind:"display",renderer:"photometry.trial_metrics",data:{
    title:"Trial AUC",columns:["trial_index","auc (mV·s)","valid"],count:2,
    row_label:"trials",subtitle:"M01 · Reward",start_s:0,end_s:3,
    rows:[[0,4,1],[1,null,0]]}});
  assert.match(html,/M01 · Reward/);
  assert.match(html,/0 to 3 s/);
  assert.match(html,/2 trials/);
  assert.match(html,/auc \(mV·s\)/);
  assert.match(html,/—/);
});

test("masked Wave preview never joins across missing samples",()=>{
  const html=view({kind:"wave",points:[[0,1],[1,2],[4,5],[5,6]],breaks:[2],
    invalid_samples:2,sampling_rate:1,samples:6,duration:5});
  assert.equal((html.match(/<polyline /g) ?? []).length,2);
  assert.match(html,/2 invalid samples/);
});

test("basic, table, Wave and collection previews retain their existing rendering",()=>{
  assert.match(view({kind:"scalar",text:"12"}),/<pre[^>]*>12<\/pre>/);
  assert.match(view({kind:"text",text:"<b>example</b>"}),/&lt;b&gt;example&lt;\/b&gt;/);
  assert.match(view({kind:"array",shape:[1,1],dtype:"int64",rows:[["7"]]}),/<td>7<\/td>/);
  assert.match(view({kind:"wave",points:[[0,1],[1,2]],sampling_rate:1,samples:2,duration:1}),/Read-only Wave/);
  const members = ResultContent({data:{kind:"members",count:70,offset:32,
    members:[{index:32,type:"int",summary:"4"}]}});
  // Server render verifies display and paging affordances; Python tests check the actual member data.
  assert.ok(members);
  assert.match(view({kind:"members",count:70,offset:32,members:[{index:32,type:"int",summary:"4"}]}),/\[32\]/);
  assert.match(view({kind:"unknown",text:"No preview"}),/No preview/);
});

test("JSON fallback and custom HTML component receive data without HTML injection",()=>{
  const data={kind:"display",type:"display",renderer:"example.summary",data:{"Name":"<script>payload</script>","Count":4}};
  const html=view(data);
  assert.match(html,/result-summary-card/);
  assert.match(html,/&lt;script&gt;payload&lt;\/script&gt;/);
  assert.doesNotMatch(html,/<script>/);
  const fallback=view({...data,renderer:"missing.renderer"});
  assert.match(fallback,/Renderer missing.renderer unavailable/);
  assert.match(fallback,/JSON/);
  assert.match(fallback,/&lt;script&gt;/);
  assert.match(view({...data,renderer:"json",data:null}),/<pre[^>]*>null<\/pre>/);
});

test("image accepts only local PNG/JPEG data and type mappings are opt-in",()=>{
  const png="iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a/2QAAAAASUVORK5CYII=";
  const result={kind:"display",renderer:"image",data:{mime:"image/png",base64:png}};
  assert.match(view(result),/src="data:image\/png;base64,/);
  assert.match(view({...result,data:{mime:"image/svg+xml",base64:png}}),/Invalid image preview/);
  assert.match(view({...result,data:{mime:"image/png",base64:"https://example.org"}}),/Invalid image preview/);
  const Renderer=({data})=>h("output",null,data.text);
  registerResultRenderer("test.custom",Renderer,"test.value");
  assert.equal(resolveResultRenderer({kind:"unknown",type:"test.value"}).component,Renderer);
  assert.match(view({kind:"unknown",type:"test.value",text:"42"}),/<output>42<\/output>/);
  assert.throws(()=>registerResultRenderer("test.custom",Renderer));
  assert.throws(()=>registerResultRenderer("test.other",Renderer,"test.value"));
  assert.equal(resolveResultRenderer({kind:"display",renderer:"__proto__"}).component,undefined);
});

test("peri-event heatmap represents real cells, zero time and missing samples",()=>{
  const data={kind:"display",type:"peri_event_trials",renderer:"photometry.heatmap",data:{
    shape:[2,3],time:[-1,0,1],rows:[1,2],event_times:[5,9],center_times:[5,9],
    matrix:[[1,2,3],[null,-2,4]],limits:[-2,4],sampled:false,unit:"%",subject_id:"M01",
    event_name:"Reward",baseline_corrected:false}};
  const html=view(data);
  assert.match(html,/Peri-event heatmap/);
  assert.match(html,/data-trial="2" data-value="missing"/);
  assert.match(html,/data-value="-2"/);
  assert.match(html,/peth-event-line/);
  assert.match(html,/Export preserves the full trial matrix/);
  assert.match(view({...data,data:{...data.data,shape:[0,3],rows:[],event_times:[],center_times:[],matrix:[],limits:null}}),/No accepted trials/);
});

test("individual PETH renders SEM only for columns with two or more valid trials",()=>{
  const payload={kind:"display",type:"mean_sem",renderer:"photometry.mean_sem",data:{
    points:[[-1,1,null,1],[0,2,.5,2],[1,3,1,2],[2,null,null,0]],trial_count:2,
    n_min:0,n_max:2,sampled:false,samples:4,unit:"z-score",subject_id:"M01",
    event_name:"Reward",baseline_corrected:true}};
  const html=view(payload);
  assert.match(html,/peth-sem/);
  assert.match(html,/effective n 0–2/);
  assert.match(html,/sample SEM where n ≥ 2/);
  const single=view({...payload,data:{...payload.data,points:[[-1,1,null,1],[0,2,null,1]],trial_count:1,n_min:1,n_max:1}});
  assert.doesNotMatch(single,/class="peth-sem"/);
  assert.match(single,/SEM unavailable/);
  const empty=view({...payload,data:{...payload.data,points:[[0,null,null,0]],trial_count:0,n_min:0,n_max:0}});
  assert.match(empty,/No valid trials or samples/);
});

test("group PETH identifies animal-level sample counts and SEM",()=>{
  const payload={kind:"display",type:"mean_sem",renderer:"photometry.mean_sem",data:{
    points:[[-1,1,null,1],[0,4,1.1547,3],[1,6,1,2]],trial_count:null,level:"group",subject_count:3,
    n_min:1,n_max:3,sampled:false,samples:3,unit:"z-score",subject_id:"",
    event_name:"Reward",baseline_corrected:true}};
  const html=view(payload);
  assert.match(html,/Group PETH/);
  assert.match(html,/3 animals/);
  assert.match(html,/effective n 1–3/);
  assert.match(html,/Animals weighted equally/);
  assert.match(html,/peth-sem/);
  assert.match(view({...payload,data:{...payload.data,subject_count:1}}),/Invalid mean\/SEM data/);
});

test("animal metrics display valid n, units and missing values safely",()=>{
  const payload={kind:"display",type:"display",renderer:"photometry.window_metrics",data:{
    count:3,start_s:0,end_s:3,peak_mode:"max",units:["z-score·s","z-score","s"],
    rows:[["A",4,4,1],["<script>B</script>",8,8,2],["C",null,null,null]],
    statistics:[{mean:6,sem:2,n:2},{mean:6,sem:2,n:2},{mean:1.5,sem:.5,n:2}]}};
  const html=view(payload);
  assert.match(html,/Animal window metrics/);
  assert.match(html,/AUC.*z-score·s/);
  assert.match(html,/Across animals/);
  assert.match(html,/AUC individual animals and mean with sample SEM/);
  assert.match(html,/Peak individual animals and mean with sample SEM/);
  assert.match(html,/&lt;script&gt;B&lt;\/script&gt;/);
  assert.match(html,/<td>—<\/td>/);
  assert.match(view({...payload,data:{...payload.data,statistics:[]}}),/Invalid animal metrics/);
});
