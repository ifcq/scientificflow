import { test } from "node:test";
import assert from "node:assert/strict";
import { executionControls, allowedDuringExecution } from "../src/execution-controls.ts";

const view = (phase, active = phase !== "idle", projectActive = active) => ({
  nodes: [{}], active, project: {active: projectActive},
  execution: {phase, pause_id: phase === "paused" ? "boundary" : null}, stop_requested: phase === "stopping",
});

test("all live execution phases lock edits and prevent a new run", () => {
  for (const phase of ["running", "pausing", "paused", "awaiting_authorization", "stopping"]) {
    const policy = executionControls(view(phase), false, false);
    assert.equal(policy.locked, true, phase);
    assert.equal(policy.canRun, false, phase);
    assert.equal(policy.canStep, phase === "paused", phase);
    assert.equal(policy.canPause, phase === "running", phase);
    assert.equal(policy.canResume, ["paused", "pausing"].includes(phase), phase);
    assert.equal(policy.canStop, phase !== "stopping", phase);
  }
});

test("another board is read-only, not a second active plan", () => {
  const policy = executionControls(view("idle", false, true), false, false);
  assert.equal(policy.locked, true);
  for (const key of ["canRun", "canStep", "canPause", "canResume", "canStop"]) assert.equal(policy[key], false);
});

test("idle plan unlocks; pending commands and uncommitted moves cannot launch runs", () => {
  assert.equal(executionControls(view("idle"), false, false).canRun, true);
  assert.equal(executionControls(view("idle"), false, false).canStep, true);
  assert.equal(executionControls(view("idle"), true, false).canRun, false);
  assert.equal(executionControls(view("idle"), false, true).canStep, false);
  assert.equal(executionControls(null, false, false).canRun, false);
});

test("only plan controls can cross the editing lock", () => {
  for (const action of ["stop","pause","resume","continue_step","authorize_effect"]) assert.equal(allowedDuringExecution(action), true);
  for (const action of ["start_step", "remove_nodes", "move_nodes", "disconnect_many"]) assert.equal(allowedDuringExecution(action), false);
  for (const action of ["parameter","connect","disconnect","run","run_selected","move","place","place_group","remove","set_expanded","copy_result"]) assert.equal(allowedDuringExecution(action), false);
});
