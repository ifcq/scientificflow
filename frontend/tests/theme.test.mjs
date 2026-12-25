import { test } from "node:test";
import assert from "node:assert/strict";
import { readTheme, rememberTheme, THEME_KEY } from "../src/theme.ts";

test("default and invalid theme preferences keep the current light appearance", () => {
  assert.equal(readTheme({getItem: () => null}), "light");
  assert.equal(readTheme({getItem: () => "invalid"}), "light");
});

test("the user's explicit dark/light preference survives a reload", () => {
  const entries = new Map();
  const storage = { getItem: key => entries.get(key) ?? null, setItem: (key, value) => entries.set(key, value) };
  rememberTheme(storage, "dark");
  assert.equal(entries.get(THEME_KEY), "dark");
  assert.equal(readTheme(storage), "dark");
  rememberTheme(storage, "light");
  assert.equal(readTheme(storage), "light");
});

test("denied browser storage does not prevent using the app", () => {
  const unavailable = { getItem: () => { throw new Error("denied"); }, setItem: () => { throw new Error("denied"); } };
  assert.equal(readTheme(unavailable), "light");
  assert.doesNotThrow(() => rememberTheme(unavailable, "dark"));
});
