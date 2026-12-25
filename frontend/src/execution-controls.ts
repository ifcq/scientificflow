import type { BoardView, Command } from "./types";

// Pure, testable projection of the Python plan state. Never schedule analysis here.
export function executionControls(view: BoardView | null, busy: boolean, dragging: boolean) {
  const phase = view?.execution.phase ?? "idle";
  const running = !!view?.active;
  const locked = running || !!view?.project.active || phase !== "idle";
  const idle = !!view && !locked && !busy && !dragging;
  return {
    phase, running, locked, idle, pauseId: view?.execution.pause_id,
    canRun: idle && !!view?.nodes.length,
    canStep: !!view?.nodes.length && !busy && !dragging && (idle || (running && phase === "paused" && !!view.execution.pause_id)),
    canPause: running && phase === "running" && !busy,
    canResume: running && (phase === "paused" || phase === "pausing") && !busy,
    canStop: running && phase !== "stopping" && !view?.stop_requested && !busy,
  };
}

export function allowedDuringExecution(action: Command): boolean {
  return ["stop", "pause", "resume", "continue_step", "authorize_effect"].includes(action);
}
