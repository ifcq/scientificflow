import type { BoardView, EditorNode } from "./types";


// Preserve real link IDs for disconnect. Only the endpoints drawn by React
// Flow change when a member disappears under its outermost folded ancestor.
export function projectCanvas(view: BoardView | null) {
  const groups = [...(view?.compounds ?? [])].sort((a,b)=>b.compound!.members.length-a.compound!.members.length);
  const owner = new Map<string,string>();
  const frames: EditorNode[] = [], cards: EditorNode[] = [];
  for (const group of groups) {
    const members = group.compound!.members;
    if (owner.has(members[0])) continue;
    if (group.expanded) frames.push(group);
    else {
      cards.push(group);
      members.forEach(id=>owner.set(id,group.id));
    }
  }
  const nodes = [...(view?.nodes ?? []).filter(n=>!owner.has(n.id)), ...cards];
  const links = (view?.connections ?? []).flatMap(link=>{
    const src = owner.get(link.source_node);
    const dst = owner.get(link.target_node);
    if (src && src===dst) return [];
    return [{original:link, source_node:src ?? link.source_node, target_node:dst ?? link.target_node,
      source_port:src ? link.source_node+"."+link.source_port : link.source_port,
      target_port:dst ? link.target_node+"."+link.target_port : link.target_port}];
  });
  return {nodes, links, frames, owner};
}

type Positioned = {position:{x:number;y:number}; measured?:{width?:number;height?:number}};

// React Flow fits node rectangles only. Keep the frame title, toolbar and
// lower left controls clear, even when the desktop window is narrow.
export function canvasViewport(nodes:Positioned[], width:number, height:number, toolbar:number, frames:number) {
  const pad = frames ? 16+(frames-1)*12 : 0;
  const left = Math.min(...nodes.map(n=>n.position.x))-pad;
  const top = Math.min(...nodes.map(n=>n.position.y))-(frames ? 56+(frames-1)*48 : 0);
  const right = Math.max(...nodes.map(n=>n.position.x+(n.measured?.width??232)))+pad;
  const bottom = Math.max(...nodes.map(n=>n.position.y+(n.measured?.height??270)))+pad;
  const zoom = Math.max(0.2,Math.min(1,(width-90)/(right-left),(height-toolbar-48)/(bottom-top)));
  return {x:(width+36-(left+right)*zoom)/2,y:(height+toolbar+8-(top+bottom)*zoom)/2,zoom};
}

export function visibleSelection(view:BoardView, ids:string[]) {
  const {owner} = projectCanvas(view);
  return [...new Set(ids.map(id=>owner.get(id) ?? id))];
}

export function memberIds(view:BoardView|null, ids:string[]) {
  return ids.flatMap(id=>view?.compounds?.find(g=>g.id===id)?.compound?.members ?? [id]);
}
