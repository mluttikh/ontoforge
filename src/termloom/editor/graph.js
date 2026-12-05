// The graph of a module's ontology: classes as boxes (with their value properties inside), "is a kind of"
// as arrows with an open head, relationships and rules as labelled arrows. Problems are marked on the
// boxes. Read-only: clicking a box opens its form. The layout is deterministic, so the same ontology
// always looks the same.

import { NS, iri } from "./turtle.js";
import { unsatisfiable } from "./ontology.js";

const RDFS = (n) => NS.rdfs + n;
const OWL = (n) => NS.owl + n;
const HOW = { someValuesFrom: "at least one", allValuesFrom: "only", onClass: "" };

/** Nodes and edges for module `moduleId`: { nodes: [{ id, label, kind: own|other|external, lines, problem,
 * deprecated, definition }], edges: [{ from, to, kind: sub|rel|rule, label }], loose: [property iris] }. */
export function graphModel(O, moduleId) {
  const g = O.g;
  const own = O.classes(moduleId).map((c) => c.iri);
  const ownSet = new Set(own);
  const nodes = new Map();
  const edges = [];
  const loose = [];
  const node = (v) => {
    if (!nodes.has(v)) {
      const item = O.items.get(v);
      const ext = O.external && O.external.get(v);
      nodes.set(v, {
        id: v, label: O.name(v), lines: [], problem: null,
        kind: ownSet.has(v) ? "own" : item ? "other" : "external",
        sub: ownSet.has(v) ? "" : item ? `${(O.s.modules.find((m) => m.id === item.module) || {}).title || ""}` : O.externalTitle(v) || "",
        definition: item ? item.definition : ext ? ext.definition : "",
        deprecated: item ? item.status === "deprecated" : false,
      });
    }
    return nodes.get(v);
  };
  const edge = (from, to, kind, label = "", prop = "") => {
    if (!edges.some((e) => e.from === from && e.to === to && e.kind === kind && e.label === label)) edges.push({ from, to, kind, label, prop });
  };
  const isClassRef = (v) => !O.isDatatype(v);
  for (const c of [...own].sort()) {
    node(c);
    for (const o of g.objects(iri(c), RDFS("subClassOf"))) {
      if (o.t === "iri") { node(o.v); edge(c, o.v, "sub"); continue; }
      if (o.t !== "bnode") continue;
      // A rule: "has driver at least one Person".
      const prop = g.value(o, OWL("onProperty"));
      if (!prop || prop.t !== "iri") continue;
      for (const [p, how] of Object.entries(HOW)) {
        const filler = g.value(o, OWL(p));
        if (!filler || filler.t !== "iri") continue;
        if (!isClassRef(filler.v)) { node(c).lines.push(`${O.name(prop.v)}: ${how ? how + " " : ""}${O.name(filler.v)}`); continue; }
        const n = ["minQualifiedCardinality", "qualifiedCardinality", "maxQualifiedCardinality"].map((k) => [k, g.value(o, OWL(k))]).find(([, x]) => x);
        const words = n ? { minQualifiedCardinality: "at least", qualifiedCardinality: "exactly", maxQualifiedCardinality: "at most" }[n[0]] + " " + n[1].v : how;
        node(filler.v);
        edge(c, filler.v, "rule", `${O.name(prop.v)} ${words}`.trim(), prop.v);
      }
    }
  }
  for (const p of O.properties(moduleId)) {
    const s = iri(p.iri);
    const domains = g.objects(s, RDFS("domain")).filter((x) => x.t === "iri").map((x) => x.v);
    const ranges = g.objects(s, RDFS("range")).filter((x) => x.t === "iri").map((x) => x.v);
    if (p.kind === "datatype" || ranges.some((r) => O.isDatatype(r))) {
      if (!domains.length) { loose.push(p.iri); continue; }
      for (const d of domains) node(d).lines.push(`${O.name(p.iri)}: ${ranges.map((r) => O.name(r)).join(", ") || "a value"}`);
    } else if (domains.length && ranges.length) {
      for (const d of domains) for (const r of ranges) { node(d); node(r); edge(d, r, "rel", O.name(p.iri), p.iri); }
    } else loose.push(p.iri);
  }
  // A relationship that a rule between the same classes says more about is drawn once, as the rule.
  const ruled = new Set(edges.filter((e) => e.kind === "rule").map((e) => `${e.from} ${e.prop} ${e.to}`));
  for (let i = edges.length - 1; i >= 0; i--) if (edges[i].kind === "rel" && ruled.has(`${edges[i].from} ${edges[i].prop} ${edges[i].to}`)) edges.splice(i, 1);
  // Problems: classes that can never have members (errors), and own classes without a definition.
  const name = (v) => O.name(v);
  for (const p of unsatisfiable(g, [...O.classes().map((c) => c.iri)], name)) {
    if (nodes.has(p.cls)) nodes.get(p.cls).problem = { level: "error", text: `${name(p.cls)} ${p.text}` };
  }
  for (const c of own) {
    const n = nodes.get(c);
    if (!n.problem && !n.definition) n.problem = { level: "warning", text: "No definition yet." };
  }
  for (const n of nodes.values()) n.lines.sort();
  return { nodes: [...nodes.values()].sort((a, b) => (a.id < b.id ? -1 : 1)), edges, loose };
}

// -- layout -------------------------------------------------------------------------------------------

const CHAR = 7.2;
const LINE = 15;

export function boxSize(n) {
  const w = Math.max(n.label.length * (CHAR + 0.6), ...n.lines.map((l) => l.length * (CHAR - 0.8)), (n.sub || "").length * (CHAR - 1.5), 60) + 20;
  return { w: Math.round(w), h: 30 + (n.sub ? 13 : 0) + n.lines.length * LINE };
}

/** Positions {id: {x, y, w, h}} (centres): broader classes above narrower ones, linked boxes close, none
 * overlapping. Deterministic for the same model. */
export function layout(model, { iterations = 400 } = {}) {
  const ns = model.nodes;
  const pos = new Map();
  // Layers: "is a kind of" goes up, so a class's layer is one below its lowest parent.
  const parents = new Map(ns.map((n) => [n.id, []]));
  for (const e of model.edges) if (e.kind === "sub" && parents.has(e.from)) parents.get(e.from).push(e.to);
  const layer = new Map();
  const depth = (v, seen = new Set()) => {
    if (layer.has(v)) return layer.get(v);
    if (seen.has(v)) return 0;
    seen.add(v);
    const d = Math.max(-1, ...parents.get(v).map((p) => depth(p, seen))) + 1;
    layer.set(v, d);
    return d;
  };
  ns.forEach((n) => depth(n.id));
  const rows = new Map();
  for (const n of ns) rows.set(layer.get(n.id), [...(rows.get(layer.get(n.id)) || []), n]);
  for (const [d, row] of rows) {
    row.forEach((n, i) => {
      const { w, h } = boxSize(n);
      pos.set(n.id, { x: (i - (row.length - 1) / 2) * 220 + (d % 2) * 40, y: d * 140, w, h, vx: 0, vy: 0 });
    });
  }
  const links = model.edges.filter((e) => e.from !== e.to && pos.has(e.from) && pos.has(e.to));
  for (let it = 0; it < iterations; it++) {
    const t = 1 - it / iterations;
    const list = [...pos.values()];
    for (let i = 0; i < list.length; i++) {
      for (let j = i + 1; j < list.length; j++) {
        const a = list[i], b = list[j];
        let dx = a.x - b.x, dy = a.y - b.y;
        if (!dx && !dy) { dx = (i - j) * 0.01; dy = 0.01; }
        const d2 = dx * dx + dy * dy;
        const f = 60000 / Math.max(d2, 100);
        const d = Math.sqrt(d2);
        a.vx += (dx / d) * f; a.vy += (dy / d) * f * 0.5;
        b.vx -= (dx / d) * f; b.vy -= (dy / d) * f * 0.5;
      }
    }
    for (const e of links) {
      const a = pos.get(e.from), b = pos.get(e.to);
      const dx = b.x - a.x, dy = b.y - a.y;
      const d = Math.sqrt(dx * dx + dy * dy) || 1;
      const want = e.kind === "sub" ? 150 : 240;
      const f = (d - want) * 0.02;
      a.vx += (dx / d) * f; a.vy += (dy / d) * f;
      b.vx -= (dx / d) * f; b.vy -= (dy / d) * f;
    }
    for (const [id, p] of pos) {
      p.vy += (layer.get(id) * 140 - p.y) * 0.08; // stay near the layer
      p.vx -= p.x * 0.002;
      p.x += Math.max(-40, Math.min(40, p.vx)) * t;
      p.y += Math.max(-40, Math.min(40, p.vy)) * t;
      p.vx *= 0.5; p.vy *= 0.5;
    }
  }
  // Push apart boxes that still overlap.
  const list = [...pos.values()];
  for (let pass = 0; pass < 60; pass++) {
    let moved = false;
    for (let i = 0; i < list.length; i++) {
      for (let j = i + 1; j < list.length; j++) {
        const a = list[i], b = list[j];
        const ox = (a.w + b.w) / 2 + 24 - Math.abs(a.x - b.x);
        const oy = (a.h + b.h) / 2 + 20 - Math.abs(a.y - b.y);
        if (ox > 0 && oy > 0) {
          moved = true;
          if (ox < oy) { const s = a.x < b.x || (a.x === b.x && i < j) ? -1 : 1; a.x += (s * ox) / 2; b.x -= (s * ox) / 2; }
          else { const s = a.y < b.y || (a.y === b.y && i < j) ? -1 : 1; a.y += (s * oy) / 2; b.y -= (s * oy) / 2; }
        }
      }
    }
    if (!moved) break;
  }
  const out = {};
  for (const [id, p] of pos) out[id] = { x: Math.round(p.x), y: Math.round(p.y), w: p.w, h: p.h };
  return out;
}

// -- drawing ------------------------------------------------------------------------------------------

const SVG_NS = "http://www.w3.org/2000/svg";
function s(tag, attrs = {}, ...children) {
  const el = document.createElementNS(SVG_NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== null && v !== undefined && v !== false) el.setAttribute(k, v);
  for (const c of children.flat()) if (c !== null && c !== undefined) el.append(c.nodeType ? c : document.createTextNode(String(c)));
  return el;
}

/** Where the line from the centre of box `a` towards point (x, y) leaves the box. */
function border(a, x, y) {
  const dx = x - a.x, dy = y - a.y;
  if (!dx && !dy) return { x: a.x, y: a.y };
  const sx = (a.w / 2) / Math.abs(dx || 1e-9), sy = (a.h / 2) / Math.abs(dy || 1e-9);
  const k = Math.min(sx, sy);
  return { x: a.x + dx * k, y: a.y + dy * k };
}

/** An <svg> of the model; `open(id, node)` is called when a box is clicked. Drag to pan, wheel to zoom. */
export function drawGraph(model, positions, { open = () => {} } = {}) {
  const xs = Object.values(positions);
  const pad = 40;
  const minX = Math.min(...xs.map((p) => p.x - p.w / 2)) - pad, maxX = Math.max(...xs.map((p) => p.x + p.w / 2)) + pad;
  const minY = Math.min(...xs.map((p) => p.y - p.h / 2)) - pad, maxY = Math.max(...xs.map((p) => p.y + p.h / 2)) + pad;
  let view = [minX, minY, maxX - minX, maxY - minY];
  const svg = s("svg", { class: "ed-graph", viewBox: view.join(" "), role: "img", "aria-label": "Graph of the classes and how they relate" },
    s("defs", {},
      s("marker", { id: "ed-arrow-sub", viewBox: "0 0 12 12", refX: 11, refY: 6, markerWidth: 12, markerHeight: 12, orient: "auto-start-reverse" },
        s("path", { d: "M1,1 L11,6 L1,11 Z", class: "head-sub" })),
      s("marker", { id: "ed-arrow-rel", viewBox: "0 0 10 10", refX: 9, refY: 5, markerWidth: 9, markerHeight: 9, orient: "auto-start-reverse" },
        s("path", { d: "M0,0 L10,5 L0,10 Z", class: "head-rel" }))));
  const edgeLayer = s("g", {});
  const labelLayer = s("g", {});
  const nodeLayer = s("g", {});
  svg.append(edgeLayer, labelLayer, nodeLayer); // class names stay readable where a label runs under a box
  // Several edges between the same two boxes are bent apart.
  const pairCount = new Map();
  for (const e of model.edges) {
    const a = positions[e.from], b = positions[e.to];
    if (!a || !b) continue;
    const key = [e.from, e.to].sort().join(" ");
    const k = pairCount.get(key) || 0;
    pairCount.set(key, k + 1);
    if (e.from === e.to) {
      const x = a.x + a.w / 2, y = a.y;
      edgeLayer.append(s("path", { d: `M${x},${y - 6} c40,-30 40,30 0,12`, class: `edge ${e.kind}`, "marker-end": "url(#ed-arrow-rel)" }));
      labelLayer.append(s("text", { x: x + 34, y: y + 4, class: "edge-label" }, e.label));
      continue;
    }
    const bend = k ? (k % 2 ? 1 : -1) * Math.ceil(k / 2) * 40 : 0;
    const mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
    const len = Math.hypot(b.x - a.x, b.y - a.y) || 1;
    const cx = mx - ((b.y - a.y) / len) * bend, cy = my + ((b.x - a.x) / len) * bend;
    const p1 = border(a, cx, cy), p2 = border(b, cx, cy);
    edgeLayer.append(s("path", { d: `M${p1.x},${p1.y} Q${cx},${cy} ${p2.x},${p2.y}`, class: `edge ${e.kind}`,
      "marker-end": e.kind === "sub" ? "url(#ed-arrow-sub)" : "url(#ed-arrow-rel)" },
      s("title", {}, e.kind === "sub" ? `${model.nodes.find((n) => n.id === e.from).label} is a kind of ${model.nodes.find((n) => n.id === e.to).label}` : e.label)));
    if (e.label) labelLayer.append(s("text", { x: (p1.x + 2 * cx + p2.x) / 4, y: (p1.y + 2 * cy + p2.y) / 4 - 3, class: "edge-label", "text-anchor": "middle" }, e.label));
  }
  for (const n of model.nodes) {
    const p = positions[n.id];
    const x = p.x - p.w / 2, y = p.y - p.h / 2;
    const cls = ["node", n.kind, n.problem ? n.problem.level : "", n.deprecated ? "deprecated" : ""].filter(Boolean).join(" ");
    const tip = [n.label, n.sub, n.definition, n.problem ? `⚠ ${n.problem.text}` : ""].filter(Boolean).join("\n");
    const box = s("g", { class: cls, tabindex: n.kind === "external" ? null : 0, role: "link", "aria-label": `${n.label}${n.problem ? ": " + n.problem.text : ""}` },
      s("title", {}, tip),
      s("rect", { x, y, width: p.w, height: p.h, rx: 6 }),
      s("text", { x: p.x, y: y + 19, class: "name", "text-anchor": "middle" }, n.label),
      n.sub ? s("text", { x: p.x, y: y + 32, class: "sub", "text-anchor": "middle" }, n.sub) : null,
      n.lines.map((l, i) => s("text", { x: x + 10, y: y + 30 + (n.sub ? 13 : 0) + (i + 1) * LINE - 3, class: "line" }, l)),
      n.problem ? s("text", { x: x + p.w - 8, y: y + 14, class: "mark", "text-anchor": "end" }, n.problem.level === "error" ? "✗" : "!") : null);
    box.addEventListener("click", () => open(n.id, n));
    box.addEventListener("keydown", (e) => { if (e.key === "Enter") open(n.id, n); });
    nodeLayer.append(box);
  }
  // Pan and zoom.
  let drag = null;
  const scale = () => view[2] / svg.getBoundingClientRect().width;
  svg.addEventListener("pointerdown", (e) => { if (e.target === svg || e.target.closest(".edge")) { drag = { x: e.clientX, y: e.clientY, v: [...view] }; svg.setPointerCapture(e.pointerId); } });
  svg.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const k = scale();
    view = [drag.v[0] - (e.clientX - drag.x) * k, drag.v[1] - (e.clientY - drag.y) * k, view[2], view[3]];
    svg.setAttribute("viewBox", view.join(" "));
  });
  svg.addEventListener("pointerup", () => { drag = null; });
  svg.addEventListener("wheel", (e) => {
    e.preventDefault();
    const r = svg.getBoundingClientRect();
    const f = Math.exp(e.deltaY * 0.0015);
    const px = view[0] + ((e.clientX - r.left) / r.width) * view[2], py = view[1] + ((e.clientY - r.top) / r.height) * view[3];
    view = [px - (px - view[0]) * f, py - (py - view[1]) * f, view[2] * f, view[3] * f];
    svg.setAttribute("viewBox", view.join(" "));
  }, { passive: false });
  return svg;
}

/** The same graph as sentences, for screen readers and for reading. */
export function graphInWords(model) {
  const name = new Map(model.nodes.map((n) => [n.id, n.label]));
  return model.nodes.filter((n) => n.kind === "own").map((n) => {
    const parts = [];
    const ups = model.edges.filter((e) => e.from === n.id && e.kind === "sub").map((e) => name.get(e.to));
    if (ups.length) parts.push(`is a kind of ${ups.join(" and ")}`);
    for (const e of model.edges.filter((x) => x.from === n.id && x.kind !== "sub")) parts.push(`${e.label} ${name.get(e.to)}`);
    for (const l of n.lines) parts.push(`has ${l}`);
    return { id: n.id, label: n.label, text: parts.join("; "), problem: n.problem };
  });
}
