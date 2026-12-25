import type { Definition, FileLibrary, NodeFile } from "./types";

export type Leaf = {name:string; detail:string; definition?:Definition; file?:NodeFile; group?:string};
export interface Branch {
  path:string; label:string; children:Map<string,Branch>; items:Leaf[]; folder?:NodeFile; count:number;
}

export function libraryTree(files:FileLibrary|undefined, definitions:Definition[],
                            groups:Record<string,string>, search:string) {
  const query=search.trim().toLowerCase();
  const root:Branch={path:"",label:"",children:new Map(),items:[],count:0};
  function branch(path:string) {
    let parent=root;
    for (const label of path.split("/").filter(Boolean)) {
      const key=parent.path?parent.path+"/"+label:label;
      if (!parent.children.has(label))
        parent.children.set(label,{path:key,label,children:new Map(),items:[],count:0});
      parent=parent.children.get(label)!;
    }
    return parent;
  }
  const builtin=new Map(Object.entries(files?.builtin??{}));
  const byPath=new Map(files?.entries.map(file=>[file.path,file]));
  const matches=(s:string)=>s.toLowerCase().includes(query);
  function add(path:string, leaf:Leaf) {
    const d=leaf.definition;
    if (matches([path,leaf.name,leaf.detail,leaf.file?.path,d?.category,d?.id,
        ...d?.inputs.map(p=>p.type)??[],...d?.outputs.map(p=>p.type)??[]].join(" ")))
      branch(path).items.push(leaf);
  }
  const managed = new Map<string,NodeFile>();
  for(const file of files?.entries??[]) {
    if(file.kind==="folder") {
      if(!query || matches(file.path)) branch(file.path).folder=file;
    } else if(file.ids?.length) {
      for(const id of file.ids) managed.set(id,file);
    } else if(file.kind==="python") {
      add(file.path.slice(0,file.path.lastIndexOf("/")), {
        name:file.path.split("/").at(-1)!, detail:file.error??"Review Python to enable", file
      });
    }
  }
  for(const d of definitions) {
    const file=d.nodeFile?byPath.get(d.nodeFile):managed.get(d.id);
    const path=file?file.path.slice(0,file.path.lastIndexOf("/")):
      builtin.get(d.id)??(d.isolated?"Session/"+d.category:d.category);
    const required=d.parameters.filter(p=>p.kind==="required").length;
    const config=d.parameters.filter(p=>p.kind==="configurable").length;
    const detail=d.nodeFile?"Compound · .sfnode":file?file.path.split("/").at(-1)!+" · v"+d.version:
      d.id.startsWith("frame:")?(d.id==="frame:if"?"Run one branch":"Collect ordered results"):
      d.id.startsWith("compound:")?"Compound · Independent copy":
      (d.isolated?"Session · ":"")+required+" required · "+config+" config · "+d.outputs.map(p=>p.type).join(", ");
    add(path,{name:d.name,detail,definition:d,file});
  }
  for(const [op,name] of Object.entries(groups))
    add(builtin.get("group:"+op)??"Group operations",{name,detail:"Choose type"+(["create","unpack"].includes(op)?" & arity":""),group:op});
  function count(b:Branch) {
    b.folder=byPath.get(b.path);
    b.count=b.items.length;
    for(const child of b.children.values()) {count(child); b.count+=child.count;}
  }
  count(root);
  return root;
}
