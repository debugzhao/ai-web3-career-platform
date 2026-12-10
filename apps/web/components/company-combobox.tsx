"use client";

// Company name box of the "排除公司" menu. Replaces a native <datalist>, whose popup is drawn by the
// browser (white, unbounded height) and cannot be styled. Suggestions appear only once something is typed,
// sit in the page flow under the input (so the menu's own scroll never clips them) and are capped in height.
// Without JavaScript the input still submits whatever was typed.

import { useId, useMemo, useState } from "react";

const MAX_SUGGESTIONS = 50;

/** Prefix matches first, then names containing the text; each group keeps alphabetical order. */
function match(names: string[], text: string): string[] {
  const q = text.trim().toLowerCase();
  if (!q) return [];
  const prefix: string[] = [];
  const inner: string[] = [];
  for (const n of names) {
    const i = n.toLowerCase().indexOf(q);
    if (i === 0) prefix.push(n);
    else if (i > 0) inner.push(n);
  }
  return [...prefix, ...inner].slice(0, MAX_SUGGESTIONS);
}

function Highlight({ name, text }: { name: string; text: string }) {
  const i = name.toLowerCase().indexOf(text.trim().toLowerCase());
  if (i < 0 || !text.trim()) return <>{name}</>;
  const end = i + text.trim().length;
  return (
    <>
      {name.slice(0, i)}
      <mark>{name.slice(i, end)}</mark>
      {name.slice(end)}
    </>
  );
}

export function CompanyCombobox({ names }: { names: string[] }) {
  const id = useId();
  const listId = `${id}-list`;
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const items = useMemo(() => match(names, text), [names, text]);
  const shown = open && items.length > 0;

  const choose = (name: string, form: HTMLFormElement | null) => {
    setText(name);
    setOpen(false);
    const input = form?.elements.namedItem("exclude_name");
    if (input instanceof HTMLInputElement) input.value = name;
    form?.requestSubmit();
  };

  return (
    <div className="combo">
      <div className="combo-row">
        <input
          name="exclude_name"
          value={text}
          onChange={(e) => {
            setText(e.target.value);
            setOpen(true);
            setActive(-1);
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setOpen(false)}
          onKeyDown={(e) => {
            if (e.key === "ArrowDown" && items.length) {
              e.preventDefault();
              setOpen(true);
              setActive((a) => (a + 1) % items.length);
            } else if (e.key === "ArrowUp" && items.length) {
              e.preventDefault();
              setOpen(true);
              setActive((a) => (a <= 0 ? items.length - 1 : a - 1));
            } else if (e.key === "Enter" && shown && active >= 0) {
              e.preventDefault();
              choose(items[active], e.currentTarget.form);
            } else if (e.key === "Escape" && shown) {
              // Close the suggestions only; the menu itself stays open (MenuCloser listens on document).
              e.stopPropagation();
              setOpen(false);
            }
          }}
          placeholder="输入公司名，例如 Binance"
          aria-label="要排除的公司"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={shown}
          aria-controls={listId}
          aria-activedescendant={shown && active >= 0 ? `${listId}-${active}` : undefined}
          autoComplete="off"
          maxLength={120}
          required
          data-testid="exclude-input"
        />
        <button type="submit" data-testid="exclude-submit">
          排除
        </button>
      </div>
      {shown && (
        <ul className="combo-list" id={listId} role="listbox" aria-label="匹配的公司" data-testid="exclude-suggestions">
          {items.map((name, i) => (
            <li
              key={name}
              id={`${listId}-${i}`}
              role="option"
              aria-selected={i === active}
              className={i === active ? "on" : ""}
              // mousedown, not click: keeps focus in the input so onBlur doesn't close the list first.
              onMouseDown={(e) => {
                e.preventDefault();
                choose(name, (e.currentTarget.closest("form") as HTMLFormElement | null) ?? null);
              }}
              onMouseEnter={() => setActive(i)}
            >
              <Highlight name={name} text={text} />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
