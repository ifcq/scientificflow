export interface Port {
  id: string;
  type: string;
}
export interface ParameterDefinition {
  name: string;
  type: string;
  kind: "required" | "configurable" | "fixed";
  unit: string | null;
  fixed_summary?: string;
}
export interface Definition {
  nodeFile?: string;
  isolated?: boolean;
  id: string;
  version: string;
  name: string;
  category: string;
  effect: string | null;
  parameters: ParameterDefinition[];
  inputs: Port[];
  outputs: Port[];
}
export interface ParameterView {
  name: string;
  type: string;
  unit: string | null;
  summary: string;
  value: string | null;
  control: "int" | "float" | "str" | "bool" | "list[int]" | "list[float]" | null;
  connected: boolean;
  editable: boolean;
}
export interface NodeState {
  has_result: boolean;
  dirty: boolean;
  running: boolean;
  error: string | null;
  cancelled: boolean;
  missing_inputs: string[];
  upstream_dirty: boolean;
}
interface BoundaryPort { type:string; required:boolean; control?:boolean }
export type StructureKind = "each" | "range" | "if";
export interface BodyStep { id:string; function:string; inputs:Record<string,string> }
export interface BodyBranch { steps:BodyStep[]; outputs:string[] }
export interface StructureSpec { kind:StructureKind; branches:BodyBranch[] }
export interface StructureView {
  spec:StructureSpec;
  selected?:number|null;
  definitions:Record<string,Definition>;
  missing:Record<string,string>;
}
export interface EditorNode {
  structure?:StructureView;
  compound?: {members:string[]; inputs:Record<string,BoundaryPort>; outputs:Record<string,BoundaryPort>};
  id: string;
  definition: Definition;
  x: number;
  y: number;
  parameters: ParameterView[];
  state: NodeState;
  results: Record<string, string> | null;
  result_keys: Record<string, string>;
  source: boolean;
  unavailable: string | null;
  expanded: boolean;
  subgraph: SubgraphView | null;
}
export interface SubgraphView {
  members: {id: string; kind: "constant" | "function"; name: string}[];
  links: {source: string; source_port: string; target: string; target_port: string; active: boolean}[];
  inputs: {id: string; node: string; port: string; external: boolean}[];
  outputs: {id: string; node: string; port: string}[];
  controls: Record<string,string>;
}
export interface Link {
  source_node: string;
  source_port: string;
  target_node: string;
  target_port: string;
}
export interface Report {
  plan: { order: string[]; target: string | null; targets: string[] };
  outcome: "completed" | "failed" | "cancelled";
  executed: string[];
  skipped: string[];
  failed_node: string | null;
  error: string | null;
  cancelled_node: string | null;
}
export interface EffectRequest {
  id: string;
  node_id: string;
  name: string;
  effect: string;
  inputs: [string, string, string][];
}
export interface ExecutionProgress {
  phase: "idle" | "running" | "pausing" | "paused" | "awaiting_authorization" | "stopping";
  executed: string[];
  skipped: string[];
  next_node: string | null;
  authorization: EffectRequest | null;
  pause_id: string | null;
  poll_key: string | null;
  body_call?: string | null;
}
export interface BoardView {
  compounds?: EditorNode[];
  run_log: {node:string; status:string; ms:number|null; detail:string}[];
  board: { id: string; name: string };
  nodes: EditorNode[];
  connections: Link[];
  active: boolean;
  stop_requested: boolean;
  execution: ExecutionProgress;
  plan: string[];
  report: Report | null;
  project: ProjectCatalog;
}
export interface ProjectCatalog {
  templates?: string[] | null;
  id: string;
  name: string;
  boards: { id: string; name: string; active: boolean }[];
  active: boolean;
  clipboard_count: number;
}
export interface Scope {
  board: string;
  project: string;
}
export interface NodeFile {
  path:string; kind:"python"|"folder"|"compound"; ids?:string[]; error?:string;
}
export interface FileLibrary {
  entries:NodeFile[]; builtin:Record<string,string>; version:string; skipped:number;
}
export interface LibraryResult extends CommandResponse {
  files:FileLibrary; library:Definition[];
}
export interface Bootstrap {
  files?:FileLibrary;
  library: Definition[];
  view: BoardView;
  group_options: GroupOptions;
}
export interface GroupOptions { operations: Record<string,string>; elements: string[]; }
export interface CommandResponse {
  view: BoardView;
  created?: string;
  stop_accepted?: boolean;
  created_nodes?: string[];
}
export type ProjectCommand = "place_compound" | "save_compound" | "new_board" | "rename_board" | "rename_project" | "copy_nodes" | "cut_nodes" | "paste_nodes" | "copy_snapshot" | "update_instance";
export type Command =
  | "place_structure" | "edit_structure"
  | "group_nodes" | "ungroup" | "configure_compound" | "add_members"
  | "place" | "move" | "move_nodes" | "remove" | "remove_nodes" | "connect" | "disconnect" | "disconnect_many"
  | "parameter" | "use_local" | "run" | "run_selected" | "start_step" | "continue_step" | "pause" | "resume" | "authorize_effect" | "stop"
  | "copy_result" | "place_group" | "set_expanded";

export type JsonValue = null | boolean | number | string | JsonValue[] | {[key:string]:JsonValue};

export interface ResultPreview {
  result_key: string;
  type: string;
  summary: string;
  kind: "scalar" | "text" | "array" | "members" | "unknown" | "wave" | "display";
  renderer?: string;
  data?: JsonValue;
  points?: [number, number][];
  invalid_samples?: number;
  breaks?: number[];
  samples?: number;
  sampling_rate?: number;
  duration?: number;
  unit?: string;
  name?: string;
  subject_id?: string;
  channel?: string;
  time_unit?: string;
  text?: string;
  length?: number;
  truncated?: boolean;
  shape?: number[];
  dtype?: string;
  rows?: string[][];
  count?: number;
  offset?: number;
  members?: { index: number; type: string; summary: string }[];
  old: boolean;
  source: boolean;
}
