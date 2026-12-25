import { test } from "node:test";
import assert from "node:assert/strict";
import { acceptView, cancelMove, displayPosition, freePosition } from "../src/layout.ts";

test("a batch drag preserves every released position until one acknowledgement", () => {
  const drag = {id:"n1", ids:["n1","n2"], phase:"dragging"};
  const other = {id:"n2",x:300,y:0};
  const moved = {x:470,y:70};
  assert.deepEqual(displayPosition(other,moved,drag), moved);
  const saving = {id:"n1",phase:"saving",position:released,positions:new Map([["n2",moved]])};
  assert.deepEqual(displayPosition(other,undefined,saving),moved);
  assert.equal(acceptView({view:oldView,draft:saving},oldView,"n1").draft,null);
});

test("placement fills visible gaps and avoids tall nodes in scrolled views", () => {
  const view = {x:-300,y:400,width:760,height:600};
  const first = {...view,width:232,height:560};
  const third = {...first,x:220};
  assert.deepEqual(freePosition(view,[third,first]),{x:-40,y:400});
  assert.deepEqual(freePosition(view,[third]),{x:-300,y:400});
  assert.deepEqual(freePosition({...view,width:250},[first]),{x:-300,y:984});
});

const model = { id: "n1", x: 10, y: 20 };
const oldView = { nodes: [model] };
const released = { x: 180, y: 90 };
const saving = { id: "n1", phase: "saving", position: released };

test("selection or busy redraw cannot reset a live drag to old server position", () => {
  const dragging = { id: "n1", phase: "dragging" };
  assert.deepEqual(displayPosition(model, released, dragging), released);
  assert.deepEqual(displayPosition(model, undefined, dragging), { x: 10, y: 20 });
  assert.deepEqual(displayPosition({ id: "n2", x: 30, y: 40 }, released, dragging), { x: 30, y: 40 });
});

test("mouse release holds exact position through unrelated/stale view updates", () => {
  let snapshot = { view: oldView, draft: saving };
  for (const unrelated of [undefined, "n2"]) {
    snapshot = acceptView(snapshot, { nodes: [{ ...model }] }, unrelated);
    assert.equal(snapshot.draft, saving);
    assert.deepEqual(displayPosition(snapshot.view.nodes[0], { x: 10, y: 20 }, snapshot.draft), released);
  }
});

test("successful server acknowledgement settles position and draft atomically", () => {
  const next = { nodes: [{ ...model, ...released }] };
  const snapshot = acceptView({ view: oldView, draft: saving }, next, "n1");
  assert.equal(snapshot.draft, null);
  assert.equal(snapshot.view, next);
  assert.deepEqual(displayPosition(snapshot.view.nodes[0], released, snapshot.draft), released);
});

test("rejection restores authoritative layout rather than pretending to save", () => {
  const pending = { view: oldView, draft: saving };
  const recovered = acceptView(pending, oldView, "n1");
  assert.equal(recovered.draft, null);
  assert.deepEqual(displayPosition(model, released, recovered.draft), { x: 10, y: 20 });
  assert.equal(cancelMove(pending, "n2"), pending);
  assert.equal(cancelMove(pending, "n1").draft, null);
});

test("a different board or newly opened project cannot inherit a pending node draft", () => {
  const view = { ...oldView, board: {id:"board-1"}, project: {id:"project-a"} };
  const snapshot = {view,draft:saving};
  assert.equal(acceptView(snapshot, {...view,board:{id:"board-2"}}).draft, null);
  assert.equal(acceptView(snapshot, {...view,project:{id:"project-b"}}).draft, null);
  assert.equal(acceptView(snapshot, {...view}).draft, saving);
});
