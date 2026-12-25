export type Theme = "light" | "dark";
export const THEME_KEY = "scientificflow.theme";

export function readTheme(storage: Pick<Storage, "getItem">): Theme {
  try { return storage.getItem(THEME_KEY) === "dark" ? "dark" : "light"; }
  catch { return "light"; }
}

export function rememberTheme(storage: Pick<Storage, "setItem">, theme: Theme): void {
  try { storage.setItem(THEME_KEY, theme); }
  catch { /* localStorage can be unavailable; session theme still works. */ }
}
