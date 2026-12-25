import type { FileLibrary, LibraryResult, Definition, BoardView, Bootstrap, Command, CommandResponse, ProjectCommand, ResultPreview, Scope } from "./types";

export interface LinkStatus { session:string; revision:string; undo:boolean }
export interface Proposal { token:string; source:string; path?:string }
export interface LinkEvent extends LinkStatus {
  files?:FileLibrary; library?:Definition[]; operation?:string;
  changed:boolean; view?:BoardView; count?:number; proposal?:Proposal;
}

interface WebView {
  addEventListener(name: "message", handler: (event: MessageEvent) => void): void;
  postMessage(request: unknown): void;
}

/** Only the native host can attach a file path. Proposed source is display-only. */
export function desktopApi(webview: WebView) {
  let sequence = 0;
  let seen: string | undefined;
  let lastDraftCount = 0;
  const pending = new Map<number, { resolve: (v: unknown) => void; reject: (error: Error) => void }>();
  webview.addEventListener("message", ({ data }) => {
    const handler = pending.get(data?.id);
    if (!handler) return;
    pending.delete(data.id);
    if (typeof data.error === "string") handler.reject(new Error(data.error));
    else handler.resolve(data.value);
  });
  function call<T>(op: string, scope: Scope | null, args: Record<string,unknown> = {}) {
    return new Promise<T>((resolve, reject) => {
      const id = ++sequence;
      pending.set(id, {resolve: value => resolve(value as T), reject});
      try { webview.postMessage({id, op, scope, args, ...(seen && !op.startsWith("link_") ? {seen} : {})}); }
      catch (error) { pending.delete(id); reject(error); }
    });
  }
  return {
    folder: () => call<boolean>("library_folder",null),
    files: (scope:Scope, action:string, payload:Record<string,unknown>) =>
      call<LibraryResult|null>(action==="import"?"library_import":action==="approve"?"library_trust":"library",
        scope,{action,payload}),
    review: (scope:Scope, path:string, version:string) =>
      call<{source:string;digest:string}>("library",scope,{action:"review",payload:{path,version}}),
    startLink: (scope:Scope, library=false) => call<LinkStatus>("link_start",scope,{library}),
    stopLink: (scope:Scope) => { seen=undefined; return call<null>("link_stop",scope); },
    pollLink: async (scope:Scope, revision:string, blocked:boolean) => {
      const event = await call<LinkEvent|null>("link_poll",scope,{revision,blocked});
      seen = event?.revision;
      return event;
    },
    undoLink: (scope:Scope, revision:string) =>
      call<LinkStatus & {view:BoardView}>("link_undo",scope,{revision}),
    rejectProposal: (scope:Scope, token:string) => call<null>("link_reject",scope,{token}),
    loadProposal: (scope:Scope, token:string, install=false) =>
      call<LinkStatus & Pick<Bootstrap,"library"|"view"|"files"> & {loaded:string[]} | null>(install?"link_install":"link_load",scope,{token}),
    saveFlow: (scope: Scope, kind:"template"|"snapshot", nodes:string[], includeInputs:boolean) =>
      call<string | null>("save_" + kind, scope, {nodes, include_inputs:kind === "snapshot" && includeInputs}),
    importFlow: (scope: Scope, x:number, y:number, includeInputs:boolean) =>
      call<CommandResponse | null>("import_flow", scope, {x,y,include_inputs:includeInputs}),
    loadPython: (scope: Scope) => call<Pick<Bootstrap,"library"|"view"> & {
      loaded:string[]; resolved:number; log:string; environment:string;
    } | null>("load_python",scope),
    // Host-only close warning. Draft values never enter the command pipe.
    draftCount: (count: number) => {
      if (count === lastDraftCount) return;
      webview.postMessage({op:"draft_count", count});
      lastDraftCount = count;
    },
    bootstrap: () => call<Bootstrap>("bootstrap", null),
    state: (scope: Scope) => call<BoardView>("state", scope, {since:null}),
    poll: (scope: Scope, since: string | null) => call<BoardView | null>("state", scope, {since}),
    command: (scope: Scope, action: Command, payload: Record<string, unknown>) =>
      call<CommandResponse>("command", scope, {action,payload}),
    projectCommand: (scope: Scope, action: ProjectCommand, payload: Record<string, unknown>) =>
      call<CommandResponse>("project", scope, {action,payload}),
    preview: (scope: Scope, node: string, port: string, path: number[], offset: number) =>
      call<ResultPreview>("preview", scope, {node,port,path,offset}),
    save: (scope: Scope) => call<string | null>("save",scope),
    open: (scope: Scope) => call<CommandResponse | null>("open",scope),
    importFile: (scope: Scope, x: number, y: number) => call<CommandResponse | null>("import",scope,{x,y}),
    exportFile: (scope: Scope, node: string, port: string, key: string) =>
      call<string | null>("export",scope,{node,port,key}),
  };
}
