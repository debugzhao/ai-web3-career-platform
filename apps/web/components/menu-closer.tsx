"use client";

// Filter dropdowns and the source-health popover are native <details> elements, so they work without
// JavaScript. This only adds what <details> lacks: one open menu at a time, close on outside click or Escape.

import { useEffect } from "react";

export function MenuCloser() {
  useEffect(() => {
    const openMenus = () => Array.from(document.querySelectorAll<HTMLDetailsElement>("details.menu-host[open]"));
    const onClick = (e: MouseEvent) => {
      const inside = (e.target as Element | null)?.closest("details.menu-host");
      for (const d of openMenus()) if (d !== inside) d.open = false;
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      for (const d of openMenus()) {
        d.open = false;
        d.querySelector("summary")?.focus();
      }
    };
    document.addEventListener("click", onClick);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("click", onClick);
      document.removeEventListener("keydown", onKey);
    };
  }, []);
  return null;
}
