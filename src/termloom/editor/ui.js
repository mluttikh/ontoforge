// Small helpers for building the editor's screens: elements, messages and copies of plain data.

export const $ = (sel) => document.querySelector(sel);

/** An element: h("a", { href, onclick }, "text", child, [more children]). */
export function h(tag, attrs = {}, ...children) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === false || v === null || v === undefined) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (k in el && typeof v !== "string") el[k] = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c !== null && c !== undefined && c !== false) el.append(c.nodeType ? c : String(c));
  return el;
}

export const clone = (x) => JSON.parse(JSON.stringify(x));

/** A short message at the bottom that disappears by itself. */
export function toast(text) {
  const t = $("#ed-toast");
  t.textContent = text;
  t.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => { t.hidden = true; }, 3000);
}

/** A message under the top bar that stays until the next one (text, or a list of elements). */
export function notice(text, error = false) {
  const n = $("#ed-notice");
  n.replaceChildren(...(Array.isArray(text) ? text : [text || ""]));
  n.className = "ed-notice" + (error ? " error" : "");
  n.hidden = !text;
}

/** "3 March 2026", or "today" / "yesterday". */
export function day(iso) {
  const d = new Date(iso);
  if (isNaN(d)) return "";
  const today = new Date();
  const same = (a, b) => a.toDateString() === b.toDateString();
  if (same(d, today)) return "today";
  if (same(d, new Date(today.getTime() - 864e5))) return "yesterday";
  return d.toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}
