import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type DragEvent } from "react";
import {
  ReactFlow, ViewportPortal, Background, BackgroundVariant, Controls, Position, MarkerType,
  useNodesState, useEdgesState, useReactFlow, useKeyPress,
  type NodeTypes, type Edge, type Connection, type Viewport,
} from "@xyflow/react";
import { StructureDialog, titles, type StructureRequest } from "./structure-dialog";
import { Library, dragType } from "./library-panel";
import type { FileLibrary } from "./types";
import { CodexDialog } from "./codex-dialog";
import type { LinkStatus, Proposal } from "./desktop";
import { api, desktop } from "./api";
import { canvasViewport, projectCanvas, visibleSelection, memberIds } from "./compound";
import { CompoundDialog, type CompoundMode } from "./compound-dialog";
import { DefinitionUpdate, FlowDialog, type FlowAction } from "./flow-dialog";
import { CanvasMenu, type CanvasMenuState, type MenuItem } from "./canvas-menu";
import { combine, edgeId, hitTest, internalEdges, rectangle, type Bounds } from "./selection";
import { ExecutionButtons, EffectDialog } from "./execution-panel";
import { AnalysisNode, Status, displayValue, type FlowNode, type NodeActions } from "./analysis-node";
import { ResultInspector } from "./result-inspector";
import { acceptView, cancelMove, displayPosition, freePosition, type BoardSnapshot } from "./layout";
import { readTheme, rememberTheme, type Theme } from "./theme";
import { allowedDuringExecution, executionControls } from "./execution-controls";
import type { BoardView, Command, CommandResponse, Definition, EditorNode, Link, Scope, ProjectCommand, GroupOptions } from "./types";

const nodeTypes: NodeTypes = { analysis: AnalysisNode };

function savedTheme(): Theme {
  try { return readTheme(localStorage); }
  catch { return "light"; }
}

function Inspector({ node, latest, disabled, update, links, close, inspect }: { latest?:Definition; disabled:boolean; update:()=>void; node: EditorNode; links: Link[]; close: () => void; inspect: (port: string) => void }) {
  return <aside className="inspector" aria-label="Node details">
    <div className="inspector-header">
      <div><div className="eyebrow">NODE DETAILS</div><h3>{node.definition.name}</h3></div>
      <button className="icon-button" aria-label="Close details" onClick={close}>×</button>
    </div>
    <div className="inspector-body">
      <Status state={node.state} unavailable={node.unavailable} />
      {node.unavailable && <p className="object-warning">{node.unavailable}. Saved standard results remain inspectable; copy an output to use it as a data source.</p>}
      {node.definition.effect && <p className="object-warning">Explicit approval required: {node.definition.effect}</p>}
      <dl className="details-list">
        <div><dt>Instance</dt><dd>{node.id}</dd></div>
        <div><dt>{node.structure?"Body revision":"Definition version"}</dt><dd>{node.structure ? node.definition.version.slice(0,10) : node.definition.version}</dd></div>
        <div><dt>Category</dt><dd>{node.definition.category}</dd></div>
      </dl>
      <DefinitionUpdate key={node.id} node={node} latest={latest} disabled={disabled} update={update} />
      <h4>{node.source ? "Immutable data source · no inputs" : "Input bindings"}</h4>
      {node.definition.inputs.map(port => {
        const connection = links.find(link => link.target_node === node.id && link.target_port === port.id);
        const parameter = node.parameters.find(p => p.name === port.id);
        return <div className="detail-binding" key={port.id}><strong>{port.id} <small>{port.type}</small></strong>
          <span>{connection ? `${connection.source_node}.${connection.source_port}`
            : parameter ? `Local Constant: ${displayValue(parameter.summary)}` : "Required · unconnected"}</span></div>;
      })}
      {node.definition.parameters.filter(p => p.kind === "fixed").map(p =>
        <div className="detail-binding" key={p.name}><strong>{p.name} <small>fixed</small></strong>
          <span>{p.fixed_summary ?? p.type} · read-only</span></div>)}
      <h4>Latest successful results</h4>
      {node.results === null ? <p className="muted">This node has not run successfully.</p> :
        Object.entries(node.results).map(([port, value]) => <div className="detail-binding" key={port}>
          <strong>{port}</strong><span>{displayValue(value)}{node.state.dirty ? " (old result)" : ""}</span>
          <button className="small-button" onClick={() => inspect(port)}>Inspect result ↗</button>
        </div>)}
      {node.state.error && <><h4>Error</h4><p className="error-text">{node.state.error}</p></>}
    </div>
    <p className="inspector-footer">Read-only summary. Inspecting a node never executes it.</p>
  </aside>;
}

export function Workspace() {
  const [snapshot, setSnapshot] = useState<BoardSnapshot>({ view: null, draft: null });
  const { view, draft } = snapshot;
  const canvas = useMemo(()=>projectCanvas(view),[view]);
  const [structure,setStructure]=useState<StructureRequest|null>(null);
  const [compoundMode,setCompoundMode] = useState<CompoundMode|null>(null);
  const boardId = view?.board.id;
  const projectId = view?.project.id;
  const scope = useMemo<Scope | null>(() => boardId && projectId ? {board: boardId, project: projectId} : null,
    [boardId, projectId]);
  const setView = useCallback((next: BoardView, settledMove?: string) => {
    setSnapshot(previous => acceptView(previous, next, settledMove));
  }, []);
  const [theme, setTheme] = useState<Theme>(savedTheme);
  useLayoutEffect(() => {
    document.documentElement.dataset.theme = theme;
    try { rememberTheme(localStorage, theme); } catch { /* session theme still works */ }
  }, [theme]);
  const [files,setFiles]=useState<FileLibrary>();
  const [definitions, setDefinitions] = useState<Definition[]>([]);
  const [groupOptions, setGroupOptions] = useState<GroupOptions>({operations:{}, elements:[]});
  const [groupDialog, setGroupDialog] = useState<{operation:string; element:string; count:string}|null>(null);
  const [nodes, setNodes, onNodesChange] = useNodesState<FlowNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [selection, setSelection] = useState<string[]>([]);
  const selectedNode = selection.length === 1 ? selection[0] : null;
  const setSelectedNode = useCallback((id: string | null) => setSelection(id === null ? [] : [id]), []);
  const [wireIds, setWireIds] = useState<string[]>([]);
  const highlighted = useMemo(() => new Set(selection.length ?
    internalEdges(memberIds(view,selection),view?.connections ?? []) : wireIds), [selection,view,wireIds]);
  const [menu, setMenu] = useState<CanvasMenuState | null>(null);
  const closeMenu = useCallback(() => setMenu(null), []);
  const space = useKeyPress("Space");
  const gesture = useRef<{x:number; y:number; pointer:number; additive:boolean; ids?:string[];
    anchor:{x:number;y:number}; moved:boolean} | null>(null);
  const [box, setBox] = useState<Bounds | null>(null);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const [resultPort, setResultPort] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadingPython, setLoadingPython] = useState(false);
  const [pythonInfo, setPythonInfo] = useState("");
  const [flowDialog, setFlowDialog] = useState<FlowAction | null>(null);
  const [logOpen, setLogOpen] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  useEffect(()=>{
    if (!notice) return;
    const timeout = window.setTimeout(()=>setNotice(null),2600);
    return ()=>window.clearTimeout(timeout);
  },[notice]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const requestBusy = useRef(false);
  const commandError = useRef("");
  const requestGeneration = useRef(0);
  const canvasRef = useRef<HTMLDivElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const importRef = useRef<HTMLInputElement>(null);
  const openRef = useRef<HTMLInputElement>(null);
  const viewportByBoard = useRef(new Map<string, Viewport>());
  const [prepared, setPrepared] = useState<{blob: Blob; name: string} | null>(null);
  const [downloadLink, setDownloadLink] = useState<{blob: Blob; url: string} | null>(null);
  const [nameDialog, setNameDialog] = useState<{action: "new_board" | "rename_board" | "rename_project"; name: string} | null>(null);
  const [openCandidate, setOpenCandidate] = useState<File | null>(null);
  const [hiddenApproval, setHiddenApproval] = useState<string | null>(null);
  // Unsaved text only, scoped to the open project. Never sent to a plan or a save.
  const drafts = useMemo(() => new Map<string, Map<string, string>>(), [projectId]);
  const [hasDrafts, setHasDrafts] = useState(false);
  const draftsChanged = useCallback(() => {
    let count = 0;
    for (const fields of drafts.values()) count += fields.size;
    desktop?.draftCount(count);
    setHasDrafts(count > 0);
    return count;
  }, [drafts]);
  useLayoutEffect(() => { draftsChanged(); }, [draftsChanged]);
  const flow = useReactFlow<FlowNode, Edge>();
  const scopeKey = scope ? `${scope.project}:${scope.board}` : "";
  const pendingFit = useRef(false);
  const fitCanvas = useCallback(()=>{
    const el = canvasRef.current;
    if (!el || !nodes.length) return;
    const bar = el.querySelector<HTMLElement>(".canvas-actions");
    const toolbar = bar ? bar.offsetTop+bar.offsetHeight : 55;
    void flow.setViewport(canvasViewport(nodes,el.clientWidth,el.clientHeight,toolbar,canvas.frames.length));
  },[flow,nodes,canvas.frames]);
  useEffect(() => {
    const saved = viewportByBoard.current.get(scopeKey);
    pendingFit.current = !saved && !!view?.nodes.length;
    if (scopeKey) void flow.setViewport(saved ?? {x: 0, y: 0, zoom: 1});
  }, [scopeKey]); // scope changes only on tab switch/open
  useEffect(() => {
    // A saved graph can be entirely outside the default viewport. Wait for
    // actual card dimensions and fit once, preserving later manual navigation.
    if (!pendingFit.current || !nodes.length || nodes.length !== canvas.nodes.length ||
        nodes.some((n,i) => n.data.model !== canvas.nodes[i] || !n.measured?.width || !n.measured?.height)) return;
    const frame = requestAnimationFrame(()=>{ pendingFit.current=false; fitCanvas(); });
    return ()=>{cancelAnimationFrame(frame);};
  }, [fitCanvas, nodes, canvas.nodes]);
  useEffect(() => {
    if (!prepared) { setDownloadLink(null); return; }
    const url = URL.createObjectURL(prepared.blob);
    setDownloadLink({blob: prepared.blob, url});
    return () => URL.revokeObjectURL(url);
  }, [prepared]);

  const bootstrap = useCallback(async () => {
    try {
      const data = await api.bootstrap();
      if (!data.view.project) throw new Error("This server uses the older single-board API. Start the Session 07 server without closing your original workspace.");
      if (!data.group_options) throw new Error("Start the Session 08 server on a separate port; this backend is an older version.");
      if (!data.view.execution || !("pause_id" in data.view.execution)) throw new Error("Start the updated Session 09 server on a separate port. This server uses older execution controls.");
      setFiles(data.files);
      setDefinitions(data.library);
      setGroupOptions(data.group_options);
      setView(data.view);
      setLoadError(null);
    } catch (error) {
      setLoadError(error instanceof Error ? error.message : String(error));
    }
  }, [setView]);
  useEffect(() => { void bootstrap(); }, [bootstrap]);

  const command = useCallback(async (
    action: Command, payload: Record<string, unknown>,
  ): Promise<CommandResponse | null> => {
    const moving = action === "move_nodes" && Array.isArray(payload.nodes) ? payload.nodes[0] as string :
      action === "move" && typeof payload.node_id === "string" ? payload.node_id : undefined;
    if ((view?.project.active || view?.active) && !allowedDuringExecution(action)) {
      setMessage("Execution is active. Editing is locked until completion or stop.");
      if (moving !== undefined) setSnapshot(previous => cancelMove(previous, moving));
      return null;
    }
    if (!scope || requestBusy.current) {
      setMessage("Another edit is being applied. Please retry in a moment.");
      if (moving !== undefined) setSnapshot(previous => cancelMove(previous, moving));
      return null;
    }
    requestBusy.current = true;
    requestGeneration.current++;
    setBusy(true);
    setMessage(null);
    setPrepared(null);
    try {
      const response = await api.command(scope, action, payload);
      if (action==="place_structure" || action==="edit_structure" || action==="group_nodes" || action==="ungroup" || action==="add_members" ||
          (action==="set_expanded" && String(payload.node_id).startsWith("c"))) pendingFit.current = true;
      setView(response.view, moving);
      if (response.created) {
        setSelectedNode(response.created);
        setWireIds([]);
        setResultPort(null);
      }
      return response;
    } catch (error) {
      commandError.current=error instanceof Error ? error.message : String(error);
      setMessage(commandError.current);
      // Restore the authoritative graph even after a rejected move/connection.
      try { setView(await api.state(scope), moving); }
      catch {
        // If recovery is unavailable, show the last known authoritative layout.
        if (moving !== undefined) setSnapshot(previous => cancelMove(previous, moving));
      }
      return null;
    } finally {
      requestBusy.current = false;
      setBusy(false);
    }
  }, [scope, setView, setSelectedNode, view?.project.active, view?.active]);

  useEffect(() => {
    if (!scope || (!view?.project.active && !view?.active)) return;
    let disposed = false;
    let inFlight = false;
    const timer = window.setInterval(async () => {
      if (disposed || inFlight || requestBusy.current) return;
      inFlight = true;
      const generation = requestGeneration.current;
      try {
        const latest = await api.poll(scope, view.execution.poll_key);
        if (latest && !disposed && !requestBusy.current && generation === requestGeneration.current) {
          setView(latest);
          if (latest.report?.outcome === "failed") setMessage(latest.report.error ?? "Node execution failed.");
        }
      } catch (error) {
        if (!disposed) setMessage(error instanceof Error ? error.message : String(error));
      } finally { inFlight = false; }
    }, 180);
    return () => { disposed = true; window.clearInterval(timer); };
  }, [view?.project.active, view?.active, view?.execution.poll_key, scope, setView]);

  useEffect(()=>{
    if (!desktop || !scope || !files || view?.project.active) return;
    const host=desktop;
    let disposed=false, pending=false;
    const timer=window.setInterval(async()=>{
      if(disposed || pending || requestBusy.current || gesture.current || document.querySelector("dialog[open], .dialog-backdrop")) return;
      const generation=requestGeneration.current;
      pending=true;
      try {
        const fresh=await host.files(scope,"poll",{version:files.version});
        if(fresh && !disposed && generation===requestGeneration.current && !requestBusy.current) {
          setFiles(fresh.files);setDefinitions(fresh.library);setView(fresh.view);
        }
      } catch(e) { if(!disposed) setMessage(String(e)); }
      finally {pending=false;}
    },2500);
    return ()=>{disposed=true;window.clearInterval(timer);};
  },[files,scope,view?.project.active,setView]);

  async function manageFiles(action:string, payload:Record<string,unknown>) {
    if(!desktop || !scope || !files || requestBusy.current || view?.project.active || draft) return false;
    requestBusy.current=true;requestGeneration.current++;setBusy(true);setMessage(null);
    try {
      const data=await desktop.files(scope,action,{...payload,version:files.version});
      if(!data) return false;
      if(data.files){setFiles(data.files);setDefinitions(data.library);}
      setView(data.view);
      if(action==="place") {
        chooseNodes(visibleSelection(data.view,data.created_nodes??[]));
        pendingFit.current=true;
      } else setNotice(({refresh:"Library refreshed",import:"Copied to library. Review the file to enable its nodes.",
        approve:"Registered Python nodes",archive:"Moved to ArchivedNodes",save_compound:"Compound saved to library",
        mkdir:"Folder created",move:"Moved in library"} as Record<string,string>)[action]);
      return true;
    } finally {requestBusy.current=false;setBusy(false);}
  }

  const [link, setLink] = useState<LinkStatus|null>(null);
  const [sharing, setSharing] = useState(false);
  const [proposal, setProposal] = useState<Proposal|null>(null);
  const [linkError, setLinkError] = useState<string|null>(null);
  const applyExternal = useCallback((next:BoardView)=>{
    pendingFit.current = next.nodes.length > 0;
    setView(next);
    setSelection(ids => ids.filter(id => [...next.nodes, ...next.compounds ?? []].some(n => n.id === id)));
    setWireIds([]);
    setMenu(null);
    setPrepared(null);
    setMessage(null);
  },[setView]);

  useEffect(()=>{
    const host = desktop;
    if (!host || !scope || !link) return;
    let disposed = false, waiting = false;
    const timer = window.setInterval(async ()=>{
      if (waiting || requestBusy.current || disposed) return;
      const blocked = !!(gesture.current || draft || drafts.size ||
        document.querySelector("dialog[open], .dialog-backdrop, input:focus, textarea:focus, select:focus"));
      waiting = true;
      try {
        const event = await host.pollLink(scope, link.revision, blocked);
        if (disposed || !event) return;
        setLink({revision:event.revision, session:event.session, undo:event.undo});
        if(event.files && event.library){setFiles(event.files);setDefinitions(event.library);}
        if(event.operation) setNotice("Codex · "+event.operation);
        if (event.view && event.changed) {
          applyExternal(event.view);
          setNotice(`Codex applied ${event.count} edit(s). No nodes ran.`);
        } else if (event.view) setView(event.view);
        if (event.proposal) { setLinkError(null); setProposal(event.proposal); }
      } catch (error) {
        if (!disposed) {
          setMessage(String(error));
          setLink(null); setProposal(null);
          void host.stopLink(scope).catch(()=>{});
        }
      } finally { waiting = false; }
    }, 200);
    return ()=>{disposed=true; window.clearInterval(timer);};
  },[scope,link,applyExternal,draft,drafts,setView]);

  async function linkAction(action:"start"|"stop"|"undo"|"load"|"reject", library=false) {
    if (!desktop || !scope || requestBusy.current) return;
    requestBusy.current=true; requestGeneration.current++; setBusy(true); setLinkError(null);
    try {
      if (action==="start") {
        setLink(await desktop.startLink(scope,library));
        setSharing(false);
        setNotice("Board shared. Ask Codex to read the ScientificFlow board.");
      } else if (action==="stop") {
        await desktop.stopLink(scope);
        setLink(null);
        setNotice("Codex sharing ended.");
      } else if (action==="undo" && link) {
        const result = await desktop.undoLink(scope,link.revision);
        setLink({revision:result.revision, session:result.session, undo:false});
        applyExternal(result.view);
        setNotice("Undid the latest Codex edit.");
      } else if (action==="load" && proposal) {
        const result = await desktop.loadProposal(scope,proposal.token,!!proposal.path);
        if (!result) return;
        setLink({revision:result.revision,session:result.session,undo:false});
        if(result.files) setFiles(result.files);
        setDefinitions(result.library);
        setView(result.view);
        setProposal(null);
        setNotice(`Saved and loaded ${result.loaded.join(", ")}`);
      } else if (action==="reject" && proposal) {
        await desktop.rejectProposal(scope,proposal.token);
        setProposal(null);
        setNotice("Python proposal rejected.");
      }
    } catch (error) {
      if (sharing || proposal) setLinkError(String(error));
      else setMessage(String(error));
    } finally { requestBusy.current=false; setBusy(false); }
  }

  const activate = useCallback((next: BoardView) => {
    setLink(null); setProposal(null); setSharing(false);
    if (scopeKey) viewportByBoard.current.set(scopeKey, flow.getViewport());
    setSnapshot({view: next, draft: null});
    setSelectedNode(null); setWireIds([]); setResultPort(null); setDetailsOpen(false);
    setMenu(null); gesture.current = null; setBox(null);
    setNodes([]); setEdges([]);
  }, [scopeKey, flow, setSelectedNode, setNodes, setEdges]);

  const projectEdit = useCallback(async (action: ProjectCommand, payload: Record<string, unknown>) => {
    if (!scope || requestBusy.current || draft || view?.project.active) return;
    requestBusy.current = true; requestGeneration.current++; setBusy(true); setMessage(null);
    try {
      const response = await api.projectCommand(scope, action, payload);
      if (action !== "copy_nodes" && action !== "copy_snapshot" && action !== "save_compound") setPrepared(null);
      if (action === "save_compound") setNotice("Saved to My compounds. New placements have independent parameters.");
      if (action === "place_compound") pendingFit.current = true;
      if (response.view.board.id !== scope.board) activate(response.view);
      else setView(response.view);
      if (response.created_nodes?.length) {
        setSelection(visibleSelection(response.view,response.created_nodes)); setWireIds([]);
        setDetailsOpen(false); setResultPort(null);
      }
      if (action === "copy_snapshot") setNotice("Snapshot copied with available input data. Paste to place independent nodes.");
      if (action === "update_instance") setNotice("Instance updated. Run the node to refresh results.");
      if (action === "cut_nodes") {
        for (const id of memberIds(view,payload.nodes as string[])) drafts.delete(`${scopeKey}:${id}`);
        draftsChanged();
        setSelection([]); setWireIds([]); setDetailsOpen(false); setResultPort(null);
      }
      if (action === "copy_nodes" || action === "cut_nodes")
        setNotice(`${action === "cut_nodes" ? "Cut" : "Copied"} ${response.view.project.clipboard_count} node(s) with internal links and results.`);
    } catch (error) { setMessage(error instanceof Error ? error.message : String(error)); }
    finally { requestBusy.current = false; setBusy(false); }
  }, [scope, draft, activate, setView, view, drafts, draftsChanged, scopeKey]);

  async function switchBoard(id: string) {
    if (!scope || id === scope.board || requestBusy.current || draft) return;
    requestBusy.current = true; requestGeneration.current++; setBusy(true); setMessage(null);
    try { activate(await api.state({board: id, project: scope.project})); }
    catch (error) { setMessage(error instanceof Error ? error.message : String(error)); }
    finally { requestBusy.current = false; setBusy(false); }
  }

  async function transferFlow(kind:FlowAction, include:boolean) {
    setFlowDialog(null);
    if (!desktop || !scope || requestBusy.current || draft || view?.project.active) return;
    requestBusy.current = true; requestGeneration.current++; setBusy(true); setMessage(null);
    try {
      if (kind === "import") {
        const pos = nextPosition();
        const response = await desktop.importFlow(scope,pos.x,pos.y,include);
        if (!response) return;
        setView(response.view);
        chooseNodes(visibleSelection(response.view,response.created_nodes ?? []));
        setLogOpen(false);
        setPrepared(null);
        pendingFit.current = true;
        setNotice(`Imported ${response.created_nodes?.length} nodes. No functions ran.`);
      } else {
        const file = await desktop.saveFlow(scope,kind,selection,include);
        if (file) setNotice(`Saved ${file}`);
      }
    } catch (error) { setMessage(error instanceof Error ? error.message : String(error)); }
    finally { requestBusy.current = false; setBusy(false); }
  }

  async function loadPython() {
    if (!desktop || !scope || requestBusy.current || draft || view?.project.active) return;
    requestBusy.current = true; requestGeneration.current++; setBusy(true); setLoadingPython(true); setMessage(null);
    try {
      const response = await desktop.loadPython(scope);
      if (!response) return;
      setDefinitions(response.library);
      setView(response.view);
      setPythonInfo(`Python environment ${response.environment.slice(0,12)}\nLoaded ${response.loaded.join(", ")}\n${response.log}`);
      setNotice(`Loaded ${response.loaded.length} Python function(s) · ${response.resolved} node(s) reconnected`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : String(error));
    } finally { requestBusy.current = false; setBusy(false); setLoadingPython(false); }
  }

  async function saveProject() {
    if (!scope || requestBusy.current || draft || view?.project.active) return;
    if (!desktop && drafts.size && !window.confirm(
      `${draftsChanged()} unapplied parameter(s) will not be saved. Save only applied values?`)) return;
    requestBusy.current = true; requestGeneration.current++; setBusy(true); setPrepared(null); setMessage(null);
    try {
      if (desktop) {
        const file = await desktop.save(scope);
        if (file) setNotice(`Saved ${file}`);
      } else setPrepared({blob: await api.saveProject(scope), name: view?.project.name ?? "Project"});
    }
    catch (error) { setMessage(error instanceof Error ? error.message : String(error)); }
    finally { requestBusy.current = false; setBusy(false); }
  }

  async function openProject(file?: File) {
    if (!scope || requestBusy.current || draft || view?.project.active) return;
    setOpenCandidate(null);
    requestBusy.current = true; requestGeneration.current++; setBusy(true); setMessage(null);
    try {
      const response = desktop ? await desktop.open(scope) : await api.openProject(scope, file!);
      if (!response) return;
      viewportByBoard.current.clear(); setPrepared(null); activate(response.view);
    } catch (error) { setMessage(error instanceof Error ? error.message : String(error)); }
    finally { requestBusy.current = false; setBusy(false); }
  }

  const actions: NodeActions = useMemo(() => ({
    drafts, draftsChanged, scopeKey,
    run: (id: string) => { void command("run", { target: id }); },
    inspect: (id: string, port: string) => {
      setLogOpen(false); setSelectedNode(id); setWireIds([]); setResultPort(port); setDetailsOpen(true);
    },
    parameter: async (id: string, name: string, text: string) => {
      const response = await command("parameter", { node_id:id, name, text });
      return response?.view.nodes.find(n => n.id === id)?.parameters.find(p => p.name === name)?.value ?? undefined;
    },
    useLocal: (node_id:string, name:string) => { void command("use_local",{node_id,name}); },
    editStructure: (node:EditorNode) => {
      if (node.structure) setStructure({kind:node.structure.spec.kind,node});
    },
    editCompound: (id:string) => { setSelectedNode(id); setWireIds([]); setResultPort(null); setCompoundMode("edit"); },
    expand: (id: string, expanded: boolean) => {
      if (id.startsWith("c")) {
        setSelectedNode(expanded ? null : id);
        setWireIds([]); setDetailsOpen(false); setResultPort(null);
      }
      void command("set_expanded",{node_id:id, expanded});
    },
  }), [command, drafts, draftsChanged, scopeKey, setSelectedNode]);

  useEffect(() => {
    if (!view) return;
    setNodes(previous => {
      const old = new Map(previous.map(n => [n.id, n]));
      return canvas.nodes.map(model => ({
        ...old.get(model.id),
        id: model.id,
        type: "analysis",
        position: displayPosition(model, old.get(model.id)?.position, draft),
        dragHandle: ".node-header",
        sourcePosition: Position.Right,
        targetPosition: Position.Left,
        selected: selection.includes(model.id),
        data: { model, actions, active: view.project.active || view.active, busy },
      }));
    });
    setEdges(canvas.links.map(link => ({
      id: edgeId(link.original), source: link.source_node, target: link.target_node,
      sourceHandle: `out:${link.source_port}`, targetHandle: `in:${link.target_port}`,
      selected: highlighted.has(edgeId(link.original)), type: "default",
      markerEnd: { type: MarkerType.ArrowClosed, width: 15, height: 15,
        color: highlighted.has(edgeId(link.original)) ? (theme === "dark" ? "#b3abff" : "#6c64cb") : (theme === "dark" ? "#8994aa" : "#8c92a3") },
      style: { stroke: highlighted.has(edgeId(link.original)) ? "var(--edge-selected)" : "var(--edge)", strokeWidth: highlighted.has(edgeId(link.original)) ? 2.8 : 1.8 },
    })));
  }, [view, canvas, draft, actions, busy, selection, highlighted, theme, setNodes, setEdges]);

  const removeSelection = useCallback(async () => {
    if (busy || draft || view?.project.active) return;
    if (selection.length) {
      if (await command("remove_nodes", {nodes: selection})) {
        for (const id of memberIds(view,selection)) drafts.delete(`${scopeKey}:${id}`);
        draftsChanged();
        setSelectedNode(null);
        setDetailsOpen(false);
        setResultPort(null);
      }
    } else if (wireIds.length) {
      const links = view?.connections.filter(link => wireIds.includes(edgeId(link)));
      if (links?.length && await command("disconnect_many", {links})) setWireIds([]);
    }
  }, [busy, draft, view, selection, wireIds, command, drafts, draftsChanged, scopeKey]);

  function chooseNodes(ids: string[]) {
    setSelection(ids); setWireIds([]); setDetailsOpen(false); setResultPort(null);
  }

  function chooseWires(ids: string[]) {
    setSelection([]); setWireIds(ids); setDetailsOpen(false); setResultPort(null);
  }

  const runAll = useCallback(() => {
    if (!busy && !draft && view && !view.project.active && view.nodes.length) void command("run", { target: null });
  }, [busy, draft, view, command]);

  useEffect(() => {
    function keydown(event: KeyboardEvent) {
      if (document.querySelector("dialog[open]")) return;
      if (event.key === "Escape" && gesture.current) {
        cancelGesture(); return;
      }
      if (nameDialog || openCandidate || groupDialog) {
        if (event.key === "Escape") { setNameDialog(null); setOpenCandidate(null); setGroupDialog(null); }
        return;
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault(); searchRef.current?.focus(); return;
      }
      if (event.key === "F5") { event.preventDefault(); runAll(); return; }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
        event.preventDefault(); closeMenu(); void saveProject(); return;
      }
      const target = event.target as HTMLElement | null;
      if (target?.matches("input, textarea, select, [contenteditable=true]")) return;
      const ctrl = event.ctrlKey || event.metaKey;
      const key = event.key.toLowerCase();
      if (ctrl || event.key === "Delete") closeMenu();
      if (ctrl && key === "g") {
        event.preventDefault();
        if (busy || draft || view?.project.active) return;
        if (event.shiftKey && selection.length===1 && selection[0].startsWith("c")) void ungroup(selection[0]);
        else if (!event.shiftKey && selection.length>=2) setCompoundMode("create");
        return;
      }
      if (ctrl && key === "a") {
        event.preventDefault(); chooseNodes(canvas.nodes.map(n=>n.id)); return;
      }
      if (ctrl && (key === "c" || key === "x")
          && selection.length && !window.getSelection()?.toString() && !view?.project.active) {
        event.preventDefault(); void projectEdit(key === "x" ? "cut_nodes" : "copy_nodes", {nodes: selection});
      }
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "v"
          && view?.project.clipboard_count && !view?.project.active) {
        event.preventDefault(); const pos = nextPosition(); void projectEdit("paste_nodes", pos);
      }
      if (event.key === "Delete") { event.preventDefault(); void removeSelection(); }
      if (event.key === "Escape") {
        closeMenu(); chooseNodes([]);
      }
    }
    window.addEventListener("keydown", keydown);
    return () => window.removeEventListener("keydown", keydown);
  }, [removeSelection, runAll, selection, view, projectEdit, nameDialog, openCandidate, groupDialog, busy, draft, command, canvas]);

  function nextPosition(size?:{width:number;height:number}) {
    if (!canvasRef.current) return { x: 0, y: 0 };
    const rect = canvasRef.current.getBoundingClientRect();
    const origin = flow.screenToFlowPosition({x:rect.left + 32, y:rect.top + 70});
    const viewport = flow.getViewport();
    const visible = {...origin, width:(rect.width - (detailsOpen ? 342 : 64))/viewport.zoom,
      height:(rect.height - 98)/viewport.zoom};
    const position = freePosition(visible, flow.getNodes().map(n => ({
      ...n.position, width:n.measured?.width ?? 232, height:n.measured?.height ?? 270,
    })),size);
    if (position.y > visible.y + Math.max(0, visible.height - 270)) {
      void flow.setViewport({...viewport, y:70-position.y*viewport.zoom});
    }
    return position;
  }
  function place(definition: Definition, position?: { x: number; y: number }) {
    if (busy || draft || view?.project.active || !canvasRef.current) return;
    if (definition.category==="Control flow" && definition.id.startsWith("frame:")) {
      setStructure({kind:definition.id.slice(6) as StructureRequest["kind"],position});
      return;
    }
    const next = position ?? nextPosition();
    if (definition.nodeFile) {
      void manageFiles("place",{path:definition.nodeFile,...next}).catch(e=>setMessage(String(e)));
      return;
    }
    if (definition.category === "My compounds" && definition.id.startsWith("compound:")) {
      void projectEdit("place_compound",{name:definition.name,...next});
      return;
    }
    void command("place", { definition_id: definition.id, x: next.x, y: next.y });
  }
  async function importObject(file?: File) {
    if (!scope || requestBusy.current || view?.project.active || !view) return;
    requestBusy.current = true; requestGeneration.current++; setBusy(true); setMessage(null);
    const position = nextPosition();
    try {
      const response = desktop ? await desktop.importFile(scope, position.x, position.y) :
        await api.importObject(scope, file!, position.x, position.y);
      if (!response) return;
      setPrepared(null);
      setView(response.view);
      setSelectedNode(response.created ?? null); setWireIds([]);
      setLogOpen(false); setResultPort(response.created ? "result" : null); setDetailsOpen(!!response.created);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : String(error));
    } finally { requestBusy.current = false; setBusy(false); }
  }
  function drop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    const id = event.dataTransfer.getData(dragType);
    const definition = available.find(d => d.id === id);
    const card=(event.target as Element).closest(".structure-node")?.closest("[data-id]")?.getAttribute("data-id");
    const frame=view?.nodes.find(n=>n.id===card);
    if (frame?.structure && definition && definitions.includes(definition) && !busy && !draft && !view?.project.active) {
      const target=(event.target as Element).closest("[data-branch]")?.getAttribute("data-branch");
      const branch=target===null || target===undefined ? frame.structure.selected ?? 0 : Number(target);
      setStructure({kind:frame.structure.spec.kind,node:frame,append:definition,branch});
      return;
    }
    if (definition) place(definition, flow.screenToFlowPosition({ x: event.clientX, y: event.clientY }));
  }
  function connect(connection: Connection) {
    if (busy || view?.project.active) return;
    if (!connection.sourceHandle?.startsWith("out:") || !connection.targetHandle?.startsWith("in:")) return;
    void command("connect", {
      source_node: connection.source, source_port: connection.sourceHandle.slice(4),
      target_node: connection.target, target_port: connection.targetHandle.slice(3),
    });
  }
  const available = useMemo<Definition[]>(()=>[
    ...Object.entries(titles).map(([kind,name])=>({id:"frame:"+kind, name, version:"1",
      category:"Control flow",inputs:[],outputs:[],parameters:[],effect:null})),
    ...(files?.entries??[]).filter(e=>e.kind==="compound").map(({path})=>({
      id:"nodefile:"+path, nodeFile:path,name:path.split("/").at(-1)!.slice(0,-7),version:"1",
      category:"My compounds",inputs:[],outputs:[],parameters:[],effect:null})),
    ...(view?.project.templates ?? []).map(name=>({id:"compound:"+name, name, version:"1",
      category:"My compounds", inputs:[],outputs:[],parameters:[], effect:null})), ...definitions
  ],[files,view?.project.templates,definitions]);
  const selected = canvas.nodes.find(n=>n.id===selectedNode) ?? canvas.frames.find(n=>n.id===selectedNode);
  async function ungroup(node_id:string) {
    if (await command("ungroup",{node_id})) chooseNodes([]);
  }
  const controls = executionControls(view, busy, !!draft);
  const {running, phase, locked: projectRunning} = controls;
  const report = view?.report;
  const execution = view?.execution;
  const authorization = phase === "awaiting_authorization" ? execution?.authorization : null;
  const executedCount = execution?.executed.length ?? 0;
  const skippedCount = execution?.skipped.length ?? 0;
  const lockText = "Editing locked";
  function showMenu(e: React.MouseEvent | MouseEvent, target: CanvasMenuState["target"], id?: string) {
    if ((e.target as Element).closest("input,textarea,select,[contenteditable=true]")) {
      e.stopPropagation(); return;
    }
    e.preventDefault(); e.stopPropagation();
    if (!view || draft) return;
    if (id && target === "node" && !selection.includes(id)) chooseNodes([id]);
    if (id && target === "edge" && !wireIds.includes(id)) chooseWires([id]);
    const at = {x:e.clientX,y:e.clientY};
    setMenu({target, at, position:flow.screenToFlowPosition(at)});
  }
  function menuItems(current: CanvasMenuState): MenuItem[] {
    const items: MenuItem[] = [];
    const locked = busy || projectRunning || !!draft;
    if (selection.length) {
      if (selected?.structure) items.push({label:"Edit body…",disabled:locked,run:()=>actions.editStructure(selected)});
      if (selected) items.push({label:"Node details", run:()=>{setLogOpen(false);setResultPort(null);setDetailsOpen(true);}});
      items.push(
        {label:selection.length > 1 ? "Run selected" : "Run node",disabled:locked || !!selected?.source || !!selected?.unavailable,
          run:()=>void command("run_selected",{targets:selection})},
        {label:"Copy",shortcut:"Ctrl+C",disabled:locked,run:()=>void projectEdit("copy_nodes",{nodes:selection})},
        {label:"Copy snapshot",disabled:locked,run:()=>void projectEdit("copy_snapshot",{nodes:selection})},
        {label:"Cut",shortcut:"Ctrl+X",disabled:locked,run:()=>void projectEdit("cut_nodes",{nodes:selection})},
      );
    }
    if (selection.length>1) items.push({label:"Create compound…",shortcut:"Ctrl+G",disabled:locked,run:()=>setCompoundMode("create")});
    if (selected?.compound) {
      items.push({label:selected.expanded?"Fold compound":"Expand compound",disabled:locked,
          run:()=>actions.expand(selected.id,!selected.expanded)},
        {label:"Edit ports & name…",disabled:locked,run:()=>setCompoundMode("edit")},
        {label:"Ungroup",shortcut:"Ctrl+Shift+G",disabled:locked,run:()=>void ungroup(selected.id)});
      if (view?.project.templates) items.push({label:"Save to library…",disabled:locked,run:()=>setCompoundMode("library")});
    }
    if (desktop && selection.length) items.push({label:"Save selection…",disabled:locked,run:()=>setFlowDialog("snapshot")});
    if (desktop && current.target==="pane") items.push({label:"Import flow…",disabled:locked,run:()=>setFlowDialog("import")});
    if (wireIds.length) items.push({label:"Select connected nodes",run:()=>{
      const links = canvas.links.filter(l=>wireIds.includes(edgeId(l.original)));
      chooseNodes([...new Set(links.flatMap(l=>[l.source_node,l.target_node]))]);
    }});
    items.push({label:"Paste here",shortcut:"Ctrl+V",disabled:locked || !view?.project.clipboard_count,
      run:()=>void projectEdit("paste_nodes",current.position)});
    if (selection.length || wireIds.length) items.push({
      label:wireIds.length ? "Disconnect" : "Delete",shortcut:"Del",danger:true,disabled:locked,run:removeSelection,
    });
    if (current.target === "pane") items.push(
      {label:"Select all",shortcut:"Ctrl+A",disabled:!view?.nodes.length,run:()=>chooseNodes(canvas.nodes.map(n=>n.id))},
      {label:"Fit view",disabled:!nodes.length,run:fitCanvas},
    );
    return items;
  }
  function cancelGesture() {
    if (gesture.current?.ids) setSnapshot(previous=>({...previous,draft:null}));
    gesture.current = null; setBox(null);
  }
  function beginGesture(e: React.PointerEvent<HTMLDivElement>) {
    if (!e.isPrimary || e.button !== 0 || space || draft || busy) return;
    const target = e.target as Element;
    const id = target.closest(".node-header")?.closest("[data-id]")?.getAttribute("data-id");
    if (id && (projectRunning || target.closest("button,input,textarea,select,.nodrag"))) return;
    if (!id && (!target.classList.contains("react-flow__pane") || e.pointerType === "touch")) return;
    const at = {x:e.clientX,y:e.clientY};
    gesture.current = {...at,pointer:e.pointerId,additive:e.ctrlKey || e.shiftKey || e.metaKey,
      anchor:flow.screenToFlowPosition(at), moved:false,
      ids:id ? [id,...(selection.includes(id) ? selection.filter(n=>n!==id) : [])] : undefined};
    // Keep simple pane clicks available to React Flow, including cancelling a pending connection.
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
  }
  function updateGesture(e: React.PointerEvent<HTMLDivElement>, finish: boolean) {
    const start = gesture.current;
    if (!start || start.pointer !== e.pointerId) return;
    const bounds = rectangle(start,{x:e.clientX,y:e.clientY});
    const moved = start.moved || Math.hypot(start.x-e.clientX,start.y-e.clientY) >= 4;
    if (start.ids) {
      if (finish) gesture.current = null;
      if (!moved || !view) return;
      if (!start.moved) {
        start.moved = true;
        chooseNodes(start.ids);
      }
      if (!finish) e.currentTarget.setPointerCapture(e.pointerId);
      // Derive the final delta from pointer-up, even if WebView2 coalesced
      // all intermediate mouse moves. Never accumulate rounded deltas.
      const point = flow.screenToFlowPosition({x:e.clientX,y:e.clientY});
      const dx = point.x-start.anchor.x, dy = point.y-start.anchor.y;
      const id = start.ids[0], ids = new Set(start.ids);
      const moving = new Set(memberIds(view,start.ids));
      const positions = new Map([...canvas.nodes,...canvas.frames]
        .filter(n=>ids.has(n.id) || (n.compound ? n.compound.members.every(id=>moving.has(id)) : moving.has(n.id)))
        .map(n=>[n.id,{x:n.x+dx,y:n.y+dy}]));
      if (!positions.has(id)) { cancelGesture(); return; }
      setSnapshot(previous=>({...previous, draft:{id, phase:finish?"saving":"dragging",
        position:positions.get(id)!,positions}}));
      if (finish) void command("move_nodes",{nodes:start.ids,dx,dy});
      return;
    }
    if (!finish) {
      if (moved) {
        e.currentTarget.setPointerCapture(e.pointerId);
        setBox(bounds);
      }
      return;
    }
    gesture.current = null; setBox(null);
    if (!moved) return;
    const hits = hitTest(e.currentTarget,bounds);
    if (hits.nodes.length) chooseNodes(combine(selection,hits.nodes,start.additive));
    else if (hits.edges.length) chooseWires(combine(wireIds,hits.edges,start.additive));
    else if (!start.additive) chooseNodes([]);
  }
  const reportText = running && execution?.body_call ?
    `${phase==="awaiting_authorization"?"Awaiting approval":phase} · ${execution.body_call}` : !running && projectRunning ? "Another board has an active plan" : report ? report.outcome === "completed"
    ? `Run complete · ${report.executed.length} executed · ${report.skipped.length} skipped`
    : report.outcome === "cancelled" ? "Plan stopped · previous successful results retained"
      : `Run failed · ${report.error ?? "Unknown error"}`
    : running ? (phase === "stopping" ? "Stop requested — waiting for current call or boundary" :
      phase === "paused" ? `Paused · next ${execution?.next_node ?? "node"} · ${executedCount} executed` :
      phase === "pausing" ? "Pause requested — waiting for current call" :
      phase === "awaiting_authorization" ? `Awaiting approval · ${execution?.next_node ?? "node"}` :
      `Running plan… · ${executedCount} executed · ${skippedCount} skipped`)
      : "Ready · execution is manual";

  return <div className="app-shell">
    <header className="topbar">
      <div className="brand"><span className="brand-mark" aria-hidden="true">∿</span><strong>ScientificFlow</strong></div>
      <div className="divider" />
      <button className="project-name project-title" disabled={!scope || busy || !!draft || projectRunning}
        title="Rename project" onClick={() => setNameDialog({action:"rename_project",name:view?.project.name ?? "Untitled project"})}>
        {view?.project.name ?? "Local workspace"} <span>Manual save</span></button>
      <div className="topbar-spacer" />
      <div className="toolbar" aria-label="Project files">
        <input ref={openRef} type="file" accept=".sfproject" hidden onChange={event => {
          const file = event.target.files?.[0]; event.target.value = "";
          if (file) setOpenCandidate(file);
        }} />
        <button className="button" disabled={!scope || projectRunning || busy || !!draft}
          onClick={() => desktop ? void openProject() : openRef.current?.click()} title="Open project from disk">Open</button>
        <button className="button" disabled={!scope || projectRunning || busy || !!draft}
          onClick={() => void saveProject()} title="Save all boards and results">Save</button>
        <input ref={importRef} type="file" accept=".sfobj" hidden onChange={event => {
          const file = event.target.files?.[0]; event.target.value = "";
          if (file) void importObject(file);
        }} />
        <button className="button" disabled={!view || projectRunning || busy} onClick={() => desktop ? void importObject() : importRef.current?.click()}>
          <span>↥</span> Import object
        </button>
      </div>
      <div className="toolbar execution" aria-label="Run controls">
        <ExecutionButtons controls={controls} selected={selected}
          selection={selection} command={command} onRunNode={actions.run} runAll={runAll} />
      </div>
      <div className="local-indicator"><span className="local-dot" /> Local Python</div>
    </header>
    <div className="tabbar">
      <div className="board-tabs" role="tablist" aria-label="Project boards">
        {view?.project.boards.map(board => <button key={board.id} type="button" role="tab"
          aria-selected={board.id === view.board.id} className={`board-tab ${board.id === view.board.id ? "active" : ""}`}
          disabled={busy || !!draft} title={board.name} onClick={() => void switchBoard(board.id)}
          onDoubleClick={() => {
            if (board.id === view.board.id && !projectRunning) setNameDialog({action:"rename_board",name:board.name});
          }}><span className="board-icon">▤</span><span>{board.name}</span>{board.active && <span className="running-dot" />}</button>)}
      </div>
      <button className="small-button add-board" disabled={!scope || busy || !!draft || projectRunning} title="Add an independent board"
        onClick={() => setNameDialog({action:"new_board",name:`Board ${(view?.project.boards.length ?? 0) + 1}`})}>＋ Board</button>
      <button className="small-button add-board" disabled={!scope || busy || !!draft || projectRunning} title="Rename this board"
        onClick={() => setNameDialog({action:"rename_board",name:view?.board.name ?? ""})}>Rename</button>
      {desktop && <button className="small-button add-board codex-link" aria-pressed={!!link}
        title={link ? `Stop sharing this board · session ${link.session}` : "Share this board with Codex"}
        disabled={!scope || busy || !!draft || (!link && projectRunning)}
        onClick={()=>{if (link) void linkAction("stop"); else {setLinkError(null);setSharing(true);}}}>
        {link ? "Codex on · Stop" : "Codex"}</button>}
      {link?.undo && !projectRunning && <button className="small-button add-board"
        disabled={busy || !!draft || hasDrafts}
        onClick={()=>void linkAction("undo")}>Undo Codex</button>}
      <div className="tab-spacer" />
      {projectRunning && <span className="editing-lock" role="status">▣ {lockText}</span>}
      {authorization && hiddenApproval === authorization.id &&
        <button autoFocus className="button primary" onClick={() => setHiddenApproval(null)}>Review approval</button>}
      <span className="session-note">{link ? (hasDrafts ? "Apply or discard drafts to allow Codex edits" : "Session " + link.session)
        : `${view?.project.boards.length ?? 0} boards · ${desktop ? "Desktop" : "Local web"}`}</span>
      <button type="button" className="theme-button"
        aria-label={theme === "light" ? "Switch to dark mode" : "Switch to light mode"}
        title={theme === "light" ? "Switch to dark mode" : "Switch to light mode"}
        onClick={() => setTheme(previous => previous === "light" ? "dark" : "light")}>
        <span aria-hidden="true">{theme === "light" ? "☾" : "☀"}</span>
        {theme === "light" ? "Dark mode" : "Light mode"}
      </button>
    </div>
    <main className="work-area">
      <div className="canvas-wrapper">
        <div className="canvas" ref={canvasRef} onDrop={drop}
          onPointerDownCapture={beginGesture} onPointerMoveCapture={e=>updateGesture(e,false)}
          onPointerUpCapture={e=>updateGesture(e,true)} onPointerCancel={cancelGesture}
          onDragOver={event => { event.preventDefault(); event.dataTransfer.dropEffect = "copy"; }}>
          {loadError ? <div className="load-error" role="alert"><h3>Unable to connect to Python</h3><p>{loadError}</p>
            <button className="button primary" onClick={() => void bootstrap()}>Retry</button></div> :
          <ReactFlow<FlowNode, Edge>
            nodes={nodes} edges={edges} nodeTypes={nodeTypes}
            onNodesChange={onNodesChange} onEdgesChange={onEdgesChange}
            onConnect={connect}
            onNodeClick={(event, node) => {
              if (event.shiftKey || event.ctrlKey || event.metaKey) {
                setSelection(ids => ids.includes(node.id) ? ids.filter(id => id !== node.id) : [...ids, node.id]);
                setDetailsOpen(false); setResultPort(null);
              } else { if (selectedNode !== node.id) setResultPort(null); setSelectedNode(node.id); }
              setWireIds([]);
            }}
            onEdgeClick={(e, edge) => chooseWires(e.shiftKey || e.ctrlKey || e.metaKey ?
              (wireIds.includes(edge.id) ? wireIds.filter(id=>id!==edge.id) : [...wireIds,edge.id]) : [edge.id])}
            onPaneClick={() => chooseNodes([])}
            onNodeContextMenu={(e,n)=>showMenu(e,"node",n.id)}
            onEdgeContextMenu={(e,l)=>showMenu(e,"edge",l.id)}
            onPaneContextMenu={e=>showMenu(e,"pane")}
            nodesDraggable={false} nodesConnectable={!projectRunning && !busy}
            edgesReconnectable={false} deleteKeyCode={null} minZoom={0.2} maxZoom={2}
            forceColorMode={theme}
            panOnDrag={space ? true : [1]} selectionKeyCode={null} selectionOnDrag={false} multiSelectionKeyCode={null} connectOnClick
            defaultViewport={{ x: 0, y: 0, zoom: 1 }}
            proOptions={{ hideAttribution: false }}
          >
            <ViewportPortal>
              {canvas.frames.map(frame=>{
                const members = new Set(frame.compound!.members);
                const children = nodes.filter(n=>members.has(n.id) ||
                  n.data.model.compound?.members.every(id=>members.has(id)));
                if (!children.length) return null;
                const depth = canvas.frames.filter(f=>members.has(f.compound!.members[0]) &&
                  f.compound!.members.length<members.size).length;
                const pad = 16 + depth*12;
                const left = Math.min(...children.map(n=>n.position.x))-pad;
                const top = Math.min(...children.map(n=>n.position.y))-56-depth*48;
                const width = Math.max(...children.map(n=>n.position.x+(n.measured?.width??232)))+pad-left;
                const height = Math.max(...children.map(n=>n.position.y+(n.measured?.height??260)))+pad-top;
                const locked = busy || projectRunning || !!draft;
                const outside = selection.length && memberIds(view,selection).every(id=>!members.has(id));
                return <div key={frame.id} className={"compound-frame"+(selectedNode===frame.id?" chosen":"")}
                  style={{left,top,width,height}} data-id={frame.id}>
                  <header className="node-header nopan" onContextMenu={e=>showMenu(e,"node",frame.id)}
                    onClick={e=>{if (!(e.target as Element).closest("button")) chooseNodes([frame.id]);}}>
                    <strong title={frame.definition.name}>◇ {frame.definition.name}</strong>
                    <span>{frame.id}</span>
                    {!!outside && <button className="small-button" disabled={locked}
                      onClick={()=>void command("add_members",{node_id:frame.id,nodes:selection})}>+ Selection</button>}
                    <button className="small-button" disabled={locked} onClick={()=>actions.editCompound(frame.id)}>Edit ports</button>
                    <button className="small-button" disabled={locked} onClick={()=>actions.expand(frame.id,false)}>Fold</button>
                  </header>
                </div>;
              })}
            </ViewportPortal>
            <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="var(--grid-dot)" />
            <Controls showFitView={false} showInteractive={false} position="bottom-left" />
          </ReactFlow>}
          {box && <div aria-hidden="true" className="selection-box" style={{left:box.left,top:box.top,
            width:box.right-box.left,height:box.bottom-box.top}}/>}
          {!loadError && view && view.nodes.length === 0 && <div className="empty-state">
            <div className="empty-icon">∿</div><h2>Build your first workflow</h2>
            <p>Place a function from the library to the right.<br />Connect typed ports, configure inputs, then run explicitly.</p>
            <div className="empty-steps"><span>1 · Place</span><span>2 · Connect</span><span>3 · Run</span></div>
          </div>}
          {!loadError && !view && <div className="empty-state">Connecting to Python…</div>}
          <div className="canvas-actions">
            <span className="canvas-caption">{selection.length || wireIds.length ?
              `${selection.length} node${selection.length === 1 ? "" : "s"} · ${highlighted.size} link${highlighted.size === 1 ? "" : "s"}` : "Drag to select · Space + drag to pan"}</span>
            {selection.length>1 && <button className="small-button" disabled={projectRunning || busy || !!draft}
              title="Create compound (Ctrl+G)" onClick={()=>setCompoundMode("create")}>◇ Group</button>}
            {selected?.compound && <>
              <button className="small-button" disabled={projectRunning || busy || !!draft}
                onClick={()=>void ungroup(selected.id)}>Ungroup</button>
              {view?.project.templates && <button className="small-button" disabled={projectRunning || busy || !!draft}
                onClick={()=>setCompoundMode("library")}>Save to library</button>}
            </>}
            {desktop && <button className="small-button" disabled={!scope || projectRunning || busy || !!draft}
              title="Add a saved template or snapshot to this board" onClick={()=>setFlowDialog("import")}>Import flow</button>}
            {desktop && !!selection.length && <button className="small-button" disabled={projectRunning || busy || !!draft}
              onClick={()=>setFlowDialog("snapshot")}>Save selection</button>}
            <button className="small-button" title="Fit all nodes" disabled={!nodes.length}
              onClick={fitCanvas}>Fit view</button>
            <button className="small-button" disabled={!selected} onClick={() => {setLogOpen(false);setDetailsOpen(logOpen || !detailsOpen);}}>Details</button>
            <button className="small-button" disabled={!selection.length || projectRunning || busy}
              title="Copy full nodes, results and internal links (Ctrl+C); Shift-click to select multiple"
              onClick={() => void projectEdit("copy_nodes", {nodes: selection})}>Copy {selection.length > 1 ? `(${selection.length})` : ""}</button>
            <button className="small-button" disabled={!view?.project.clipboard_count || projectRunning || busy}
              title="Paste independent nodes (Ctrl+V)"
              onClick={() => void projectEdit("paste_nodes", nextPosition())}>Paste {view?.project.clipboard_count ? `(${view.project.clipboard_count})` : ""}</button>
            <button className="small-button danger" disabled={(!selection.length && !wireIds.length) || projectRunning || busy || !!draft}
              onClick={() => void removeSelection()}>{wireIds.length ? `Disconnect (${wireIds.length})` : selection.length > 1 ? `Delete (${selection.length})` : "Delete"}</button>
          </div>
          {downloadLink && prepared?.blob === downloadLink.blob && <div className="project-save-banner" role="status">
            <div><strong>{prepared.name} is ready to save</strong><small>{prepared.blob.size.toLocaleString()} bytes · all boards and current results</small></div>
            <a className="button primary download-link" href={downloadLink.url} download="scientificflow-project.sfproject">↓ Download project</a>
            <button className="icon-button" aria-label="Close project download" onClick={() => setPrepared(null)}>×</button>
          </div>}
          {notice && !message && <div className="canvas-notice" role="status">{notice}</div>}
          {message && <div className="message" role="alert"><span className="message-icon">!</span>
            <span>{message}</span><button aria-label="Dismiss message" onClick={() => setMessage(null)}>×</button></div>}
          {logOpen && <aside className="inspector execution-log" aria-label="Run log">
            <div className="inspector-header"><div><div className="eyebrow">LAST PLAN · THIS BOARD</div><h3>Run log</h3></div>
              <button className="icon-button" aria-label="Close log" onClick={()=>setLogOpen(false)}>×</button></div>
            <div className="inspector-body">
              {pythonInfo && <pre>{pythonInfo}</pre>}
              {!view?.run_log?.length && <p className="muted">No events yet. Run a node to see its status and duration.</p>}
              {view?.run_log?.map((row,i)=><div key={i} className="run-event">
                <strong>{row.node} · {row.status}</strong>{row.ms !== null && <span>{row.ms} ms</span>}
                {row.detail && <pre>{row.detail}</pre>}
              </div>)}
            </div>
          </aside>}
          {!logOpen && detailsOpen && selected && scope && (resultPort ? <ResultInspector key={`${scopeKey}:${selected.id}:${resultPort}:${selected.result_keys[resultPort]}:${selected.state.dirty}`}
            scope={scope} node={selected} port={resultPort} disabled={projectRunning || busy}
            close={() => { setDetailsOpen(false); setResultPort(null); }}
            back={() => setResultPort(null)} copy={result_key => {
              const position = nextPosition();
              void command("copy_result", {node_id: selected.id, port: resultPort, result_key, ...position});
            }} /> : <Inspector node={selected} links={canvas.links}
            latest={definitions.find(d=>d.id===selected.definition.id)} disabled={busy || projectRunning || !!draft}
            update={()=>{
              const latest = definitions.find(d=>d.id===selected.definition.id);
              if (latest) void projectEdit("update_instance",{node:selected.id,previous:selected.definition.version,version:latest.version});
            }}
            close={() => setDetailsOpen(false)} inspect={setResultPort} />)}
        </div>
        <footer className="statusbar" aria-live="polite">
          <span className={`footer-status ${report?.outcome === "failed" ? "status-error" : ""}`}>
            <span className={running ? "running-dot" : "local-dot"} />{reportText}
          </span>
          <span className="footer-spacer" />
          <button className="small-button log-button" aria-pressed={logOpen} onClick={()=>setLogOpen(!logOpen)}>Run log</button>
          {view?.plan.length ? <span className="plan-label" title={view.plan.join(" → ")}>Plan: {view.plan.join(" → ")}</span> : null}
          <span>{view?.nodes.length ?? 0} nodes · {view?.connections.length ?? 0} links</span>
        </footer>
      </div>
      <Library files={files} manage={manageFiles} review={path=>desktop!.review(scope!,path,files!.version)}
        onLoad={loadPython} loading={loadingPython} definitions={available} disabled={!view || projectRunning || busy || !!draft} onPlace={place} searchRef={searchRef}
        groupOptions={groupOptions} onGroup={operation => setGroupDialog({operation, element:"int", count: operation==="create" || operation==="unpack" ? "2" : "0"})}/>
    </main>
    {structure && <StructureDialog request={structure} library={definitions}
      cancel={()=>setStructure(null)} submit={async spec=>{
        const {node,position}=structure;
        if (node && drafts.get(scopeKey+":"+node.id)?.size) return "Apply or discard parameter drafts before editing the body.";
        commandError.current="";
        const result=node ? await command("edit_structure",{node_id:node.id,spec}) :
          await command("place_structure",{spec,...(position ?? nextPosition({width:spec.kind==="if"?390:314,height:460}))});
        if (!result) return commandError.current || "Unable to apply this structure.";
        setStructure(null);setDetailsOpen(false);setResultPort(null);
        return null;
      }}/>}
    {compoundMode && view && <CompoundDialog folders={files?.entries.filter(e=>e.kind==="folder").map(e=>e.path)} mode={compoundMode} node={selected} leaves={view.nodes}
      cancel={()=>setCompoundMode(null)} submit={(name,inputs,outputs)=>{
        setCompoundMode(null);
        if (compoundMode==="create") {
          setDetailsOpen(false);
          void command("group_nodes",{nodes:selection,name});
        } else if (selected && compoundMode==="edit") {
          setResultPort(null);
          void command("configure_compound",{node_id:selected.id,name,inputs,outputs});
        } else if(selected && files) {
          void manageFiles("save_compound",{node:selected.id,path:name}).catch(e=>setMessage(String(e)));
        } else if (selected) void projectEdit("save_compound",{node:selected.id,name});
      }}/>}
    {flowDialog && <FlowDialog initial={flowDialog} count={selection.length} cancel={()=>setFlowDialog(null)}
      submit={(kind,include)=>void transferFlow(kind,include)}/>}
    {menu && <CanvasMenu at={menu.at} items={menuItems(menu)} close={closeMenu} />}
    {authorization && hiddenApproval !== authorization.id && <EffectDialog authorization={authorization}
      busy={busy} command={command} minimize={() => setHiddenApproval(authorization.id)} />}
    {(sharing || proposal) && <CodexDialog canShareLibrary={!!files} proposal={proposal} busy={busy} error={linkError}
      cancel={()=>proposal ? void linkAction("reject") : setSharing(false)}
      accept={library=>void linkAction(proposal ? "load":"start",library)} />}
    {nameDialog && <div className="dialog-backdrop"><form className="project-dialog" role="dialog" aria-modal="true" aria-labelledby="name-dialog-title"
      onSubmit={event => {
        event.preventDefault();
        if (!nameDialog.name.trim()) return;
        const {action,name} = nameDialog;
        setNameDialog(null);
        void projectEdit(action,{name:name.trim()});
      }}>
      <h3 id="name-dialog-title">{nameDialog.action === "new_board" ? "New board" : nameDialog.action === "rename_board" ? "Rename board" : "Rename project"}</h3>
      <p className="muted">{nameDialog.action === "new_board" ? "Create an independent canvas in this project." : "Only the display name changes."}</p>
      <label className="dialog-label">Name<input autoFocus required maxLength={120} value={nameDialog.name}
        onChange={event=>setNameDialog({...nameDialog,name:event.target.value})} /></label>
      <div className="dialog-actions">
        <button className="button" type="button" onClick={() => setNameDialog(null)}>Cancel</button>
        <button className="button primary" type="submit" disabled={!nameDialog.name.trim()}>{nameDialog.action === "new_board" ? "Create board" : "Rename"}</button>
      </div>
    </form></div>}
    {openCandidate && <div className="dialog-backdrop"><section className="project-dialog" role="alertdialog" aria-modal="true" aria-labelledby="open-dialog-title">
      <h3 id="open-dialog-title">Open project?</h3>
      <p className="dialog-file">{openCandidate.name}</p>
      <p>Opening this project replaces the current in-memory workspace. Save your work first. The file is validated before any replacement.</p>
      <div className="dialog-actions">
        <button autoFocus className="button" onClick={() => setOpenCandidate(null)}>Cancel</button>
        <button className="button primary" onClick={() => void openProject(openCandidate)}>Open project</button>
      </div>
    </section></div>}
    {groupDialog && <div className="dialog-backdrop"><form className="project-dialog" role="dialog" aria-modal="true" aria-labelledby="group-dialog-title"
      onSubmit={event => {
        event.preventDefault();
        const {operation, element, count} = groupDialog;
        setGroupDialog(null);
        void command("place_group",{operation, element:element.trim(), count:Number(count), ...nextPosition()});
      }}>
      <h3 id="group-dialog-title">{groupOptions.operations[groupDialog.operation]}</h3>
      <p className="muted">Choose the exact element type. Ports are fixed for this instance, so existing connections cannot silently change.</p>
      <label className="dialog-label">Element type <input autoFocus required list="group-types" value={groupDialog.element}
        maxLength={200} onChange={e=>setGroupDialog({...groupDialog,element:e.target.value})}/></label>
      <datalist id="group-types">{groupOptions.elements.flatMap(t=>[t,`group[${t}]`]).map(t=><option value={t} key={t}/>)}</datalist>
      {["create","unpack"].includes(groupDialog.operation) && <label className="dialog-label">{groupDialog.operation==="create"?"Input members":"Output members"}
        <input required type="number" min={groupDialog.operation==="unpack"?1:0} max={32} step={1} value={groupDialog.count}
          onChange={e=>setGroupDialog({...groupDialog,count:e.target.value})}/></label>}
      <p className="muted">Nested types use group[int], group[wave], etc. Unpack requires an exact member count.</p>
      <div className="dialog-actions"><button type="button" className="button" onClick={()=>setGroupDialog(null)}>Cancel</button>
        <button type="submit" className="button primary">Place Group node</button></div>
    </form></div>}
  </div>;
}
