import { useLayoutEffect, useRef } from "react";
import type { Point } from "./layout";

export type CanvasMenuState = {at: Point; position: Point; target: "pane" | "node" | "edge"};
export type MenuItem = {
  label: string; shortcut?: string; disabled?: boolean; danger?: boolean;
  run: () => void;
};

export function CanvasMenu({at, items, close}: {at:Point; items:MenuItem[]; close:()=>void}) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const menu = ref.current!;
    menu.style.left = Math.max(6, Math.min(at.x, window.innerWidth-menu.offsetWidth-6)) + "px";
    menu.style.top = Math.max(6, Math.min(at.y, window.innerHeight-menu.offsetHeight-6)) + "px";
    (menu.querySelector<HTMLButtonElement>("button:enabled") ?? menu).focus({preventScroll:true});
    const outside = (e: Event) => { if (!menu.contains(e.target as Node)) close(); };
    window.addEventListener("pointerdown",outside,true);
    window.addEventListener("wheel",outside,true);
    window.addEventListener("blur",close);
    window.addEventListener("resize",close);
    return () => {
      window.removeEventListener("pointerdown",outside,true);
      window.removeEventListener("wheel",outside,true);
      window.removeEventListener("blur",close);
      window.removeEventListener("resize",close);
    };
  },[at,close]);
  return <div role="menu" aria-label="Canvas actions" ref={ref} tabIndex={-1} className="canvas-menu"
    onContextMenu={e=>e.preventDefault()} onKeyDown={e=>{
      if (e.key === "Escape" || e.key === "Tab") {e.stopPropagation(); close(); return;}
      if (e.key !== "ArrowDown" && e.key !== "ArrowUp") return;
      e.preventDefault(); e.stopPropagation();
      const choices = Array.from(e.currentTarget.querySelectorAll<HTMLButtonElement>("button:enabled"));
      const index = choices.indexOf(document.activeElement as HTMLButtonElement);
      choices[(index + (e.key === "ArrowDown" ? 1 : -1) + choices.length) % choices.length]?.focus();
    }}>
    {items.map(item => <button type="button" role="menuitem" key={item.label}
      className={item.danger ? "danger" : ""} disabled={item.disabled}
      onClick={() => {close(); item.run();}}>
      <span>{item.label}</span>{item.shortcut && <kbd>{item.shortcut}</kbd>}
    </button>)}
  </div>;
}
