// Canonical Turtle for the browser editor: a parser for the Turtle that `termloom fmt` writes, and a
// serializer that produces exactly the same bytes as termloom's Python formatter (src/termloom/turtle.py),
// so files saved from the browser pass the format check. The two are tested against each other.
//
// Terms: { t: "iri", v } or { t: "lit", v, lang?, dt? }. A graph is a list of [subject, predicate, object].
// Blank nodes are not supported: files with blank nodes (such as SHACL shapes) are read-only in the editor.

export const NS = {
  rdf: "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
  rdfs: "http://www.w3.org/2000/01/rdf-schema#",
  xsd: "http://www.w3.org/2001/XMLSchema#",
  skos: "http://www.w3.org/2004/02/skos/core#",
  owl: "http://www.w3.org/2002/07/owl#",
  dcterms: "http://purl.org/dc/terms/",
  adms: "http://www.w3.org/ns/adms#",
  sh: "http://www.w3.org/ns/shacl#",
};
const RDF_TYPE = NS.rdf + "type";
const XSD = (n) => NS.xsd + n;

export const iri = (v) => ({ t: "iri", v });
export const lit = (v, lang = "", dt = "") => ({ t: "lit", v, ...(lang ? { lang } : {}), ...(dt ? { dt } : {}) });

export class TurtleError extends Error {}

// -- parsing ----------------------------------------------------------------------------------------

const ESCAPES = { t: "\t", b: "\b", n: "\n", r: "\r", f: "\f", '"': '"', "'": "'", "\\": "\\" };

export function parse(text) {
  const prefixes = {};
  const triples = [];
  let i = 0;
  const n = text.length;

  const fail = (msg) => {
    const line = text.slice(0, i).split("\n").length;
    throw new TurtleError(`${msg} (line ${line})`);
  };
  function skip() {
    for (;;) {
      while (i < n && /\s/.test(text[i])) i++;
      if (text[i] === "#") { while (i < n && text[i] !== "\n") i++; continue; }
      return;
    }
  }
  function expect(ch) {
    skip();
    if (text[i] !== ch) fail(`Expected "${ch}"`);
    i++;
  }
  function iriRef() {
    const end = text.indexOf(">", i);
    if (end < 0) fail("Unclosed <IRI>");
    const v = unescapeUchar(text.slice(i + 1, end));
    i = end + 1;
    return v;
  }
  function unescapeUchar(s) {
    return s.replace(/\\u([0-9A-Fa-f]{4})|\\U([0-9A-Fa-f]{8})/g, (_, a, b) => String.fromCodePoint(parseInt(a || b, 16)));
  }
  function pname() {
    const m = /^([A-Za-z][A-Za-z0-9_.-]*)?:((?:[A-Za-z0-9_\-:%·-￿]|\\[\\_~.\-!$&'()*+,;=/?#@%]|\.(?=[A-Za-z0-9_\-:%·-￿]))*)/u.exec(text.slice(i));
    if (!m) fail("Expected a term");
    const p = m[1] || "";
    if (!(p in prefixes)) fail(`Unknown prefix "${p}:"`);
    i += m[0].length;
    return prefixes[p] + m[2].replace(/\\(.)/g, "$1");
  }
  function string() {
    const q = text[i];
    const long = text.startsWith(q.repeat(3), i);
    i += long ? 3 : 1;
    let out = "";
    for (;;) {
      if (i >= n) fail("Unclosed string");
      const c = text[i];
      if (c === "\\") {
        const e = text[i + 1];
        if (e === "u" || e === "U") {
          const len = e === "u" ? 4 : 8;
          const hex = text.slice(i + 2, i + 2 + len);
          if (!/^[0-9A-Fa-f]+$/.test(hex) || hex.length !== len) fail("Bad \\u escape");
          out += String.fromCodePoint(parseInt(hex, 16));
          i += 2 + len;
        } else if (e in ESCAPES) {
          out += ESCAPES[e];
          i += 2;
        } else fail("Bad escape");
        continue;
      }
      if (long ? text.startsWith(q.repeat(3), i) && text[i + 3] !== q : c === q) {
        i += long ? 3 : 1;
        return out;
      }
      if (!long && (c === "\n" || c === "\r")) fail("Line break in a short string");
      out += c;
      i++;
    }
  }
  function term(allowLiteral) {
    skip();
    const c = text[i];
    if (c === "<") return iri(iriRef());
    if (c === "[" || c === "(" || text.startsWith("_:", i)) {
      throw new TurtleError("This file contains blank nodes, which the editor can't change.");
    }
    if (allowLiteral && (c === '"' || c === "'")) {
      const v = string();
      if (text[i] === "@") {
        const m = /^@([A-Za-z]+(?:-[A-Za-z0-9]+)*)/.exec(text.slice(i));
        if (!m) fail("Bad language tag");
        i += m[0].length;
        return lit(v, m[1]);
      }
      if (text.startsWith("^^", i)) {
        i += 2;
        const dt = text[i] === "<" ? iriRef() : pname();
        return dt === XSD("string") ? lit(v) : lit(v, "", dt);
      }
      return lit(v);
    }
    if (allowLiteral) {
      const m = /^[+-]?(?:\d+\.\d*[eE][+-]?\d+|\.?\d+[eE][+-]?\d+|\d*\.\d+|\d+)/.exec(text.slice(i));
      if (m) {
        i += m[0].length;
        const s = m[0];
        if (/[eE]/.test(s)) return lit(s, "", XSD("double"));
        if (s.includes(".")) return lit(s, "", XSD("decimal"));
        return lit(BigInt(s).toString(), "", XSD("integer"));
      }
      const b = /^(true|false)(?![A-Za-z0-9_:-])/.exec(text.slice(i));
      if (b) { i += b[0].length; return lit(b[1], "", XSD("boolean")); }
    }
    return iri(pname());
  }
  for (;;) {
    skip();
    if (i >= n) break;
    const dir = /^(@prefix|PREFIX|prefix)\b/.exec(text.slice(i));
    if (dir) {
      i += dir[0].length;
      skip();
      const m = /^([A-Za-z][A-Za-z0-9_.-]*)?:/.exec(text.slice(i));
      if (!m) fail("Bad prefix");
      i += m[0].length;
      skip();
      if (text[i] !== "<") fail("Expected <IRI>");
      prefixes[m[1] || ""] = iriRef();
      if (dir[1] === "@prefix") expect(".");
      continue;
    }
    if (/^(@base|BASE|base)\b/.test(text.slice(i))) fail("@base is not supported");
    const s = term(false);
    for (;;) {
      skip();
      let p;
      if (text[i] === "a" && /[\s<"'_:\[(]/.test(text[i + 1] || "")) { i++; p = iri(RDF_TYPE); } else p = term(false);
      for (;;) {
        triples.push([s, p, term(true)]);
        skip();
        if (text[i] === ",") { i++; continue; }
        break;
      }
      skip();
      if (text[i] === ";") {
        while (text[i] === ";") { i++; skip(); }
        if (text[i] === ".") break;
        continue;
      }
      break;
    }
    expect(".");
  }
  return { prefixes, triples: dedupe(triples) };
}

function key(term) {
  return term.t === "iri" ? "<" + term.v : `"${term.v}"@${term.lang || ""}^${term.dt || ""}`;
}

export function termKey(term) {
  return key(term);
}

export function dedupe(triples) {
  const seen = new Set();
  return triples.filter(([s, p, o]) => {
    const k = key(s) + " " + key(p) + " " + key(o);
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });
}

// -- serializing ------------------------------------------------------------------------------------

const INDENT = "    ";
const s_ = NS.skos, r_ = NS.rdfs, d_ = NS.dcterms, o_ = NS.owl, sh_ = NS.sh;
export const PREDICATE_ORDER = [
  RDF_TYPE, s_ + "prefLabel", r_ + "label", d_ + "title", s_ + "altLabel", s_ + "hiddenLabel", s_ + "definition",
  d_ + "description", r_ + "comment", s_ + "scopeNote", s_ + "example", s_ + "broader", r_ + "subClassOf",
  s_ + "narrower", s_ + "related", s_ + "topConceptOf", s_ + "hasTopConcept", s_ + "inScheme", s_ + "exactMatch",
  s_ + "closeMatch", s_ + "broadMatch", s_ + "narrowMatch", s_ + "relatedMatch", r_ + "seeAlso", NS.adms + "status",
  o_ + "deprecated", d_ + "isReplacedBy", s_ + "notation", s_ + "note", s_ + "editorialNote", s_ + "changeNote",
  s_ + "historyNote", d_ + "creator", d_ + "contributor", d_ + "created", d_ + "modified", sh_ + "targetClass",
  sh_ + "path", sh_ + "name", sh_ + "description",
];
const PRED_RANK = new Map(PREDICATE_ORDER.map((p, i) => [p, i]));
const HEADER_TYPES = new Map([[o_ + "Ontology", 0], [s_ + "ConceptScheme", 1]]);
const PN_LOCAL = /^(?:[A-Za-z0-9_](?:[A-Za-z0-9_.\-]*[A-Za-z0-9_\-])?)?$/;
const INTEGER = /^[+-]?\d+$/;
const DECIMAL = /^[+-]?\d*\.\d+$/;

// Python compares strings by code point; JavaScript by UTF-16 unit. Same order except for
// characters above U+FFFF, which this mapping puts after U+E000-U+FFFF, as Python does.
function unit(c) {
  return c >= 0xe000 ? c - 0x800 : c >= 0xd800 ? c + 0x2000 : c;
}
export function compareStrings(a, b) {
  const len = Math.min(a.length, b.length);
  for (let k = 0; k < len; k++) {
    const x = a.charCodeAt(k), y = b.charCodeAt(k);
    if (x !== y) return unit(x) - unit(y);
  }
  return a.length - b.length;
}
function compareKeys(a, b) {
  for (let k = 0; k < Math.min(a.length, b.length); k++) {
    const x = a[k], y = b[k];
    const c = typeof x === "number" ? x - y : compareStrings(x, y);
    if (c) return c;
  }
  return a.length - b.length;
}

function escape(text, long) {
  text = text.replace(/\\/g, "\\\\").replace(/"/g, '\\"');
  if (!long) text = text.replace(/\n/g, "\\n").replace(/\r/g, "\\r").replace(/\t/g, "\\t");
  return text;
}
function quote(lex) {
  return lex.includes("\n") ? '"""' + escape(lex, true) + '"""' : '"' + escape(lex, false) + '"';
}

/** Canonical Turtle for `triples`, using `prefixes` ({name: namespace}) and the project's `languages`. */
export function serialize(triples, prefixes, languages = []) {
  triples = dedupe(triples);
  if (!triples.length) return "";
  const pfx = Object.entries(prefixes).sort((a, b) => (b[1].length - a[1].length) || compareStrings(a[0], b[0]));
  const used = new Set();
  const langRank = new Map(languages.map((l, k) => [l, k]));

  const name = (v, record = true) => {
    for (const [p, ns] of pfx) {
      if (v.startsWith(ns)) {
        const local = v.slice(ns.length);
        if (PN_LOCAL.test(local)) {
          if (record) used.add(p);
          return `${p}:${local}`;
        }
      }
    }
    return `<${v}>`;
  };
  const render = (o) => {
    if (o.t === "iri") return name(o.v);
    const lex = o.v, dt = o.dt || "";
    if (o.lang) return quote(lex) + "@" + o.lang;
    if (!dt || dt === XSD("string")) return quote(lex);
    if (dt === XSD("boolean") && (lex === "true" || lex === "false")) return lex;
    if (dt === XSD("integer") && INTEGER.test(lex)) return lex;
    if (dt === XSD("decimal") && DECIMAL.test(lex)) return lex;
    return quote(lex) + "^^" + name(dt);
  };
  const objectKey = (o, rendered) => {
    if (o.t === "iri") return [0, 0, rendered];
    const lang = o.lang || "";
    return [1, langRank.has(lang) ? langRank.get(lang) : langRank.size, lang + "\x00" + rendered];
  };

  const bySubject = new Map();
  for (const [s, p, o] of triples) {
    if (s.t !== "iri" || p.t !== "iri") throw new TurtleError("Only IRIs can be subjects and predicates.");
    if (!bySubject.has(s.v)) bySubject.set(s.v, new Map());
    const preds = bySubject.get(s.v);
    if (!preds.has(p.v)) preds.set(p.v, []);
    preds.get(p.v).push(o);
  }
  const subjectKey = (s) => {
    const types = (bySubject.get(s).get(RDF_TYPE) || []).filter((o) => o.t === "iri").map((o) => o.v);
    const rank = Math.min(9, ...types.map((t) => (HEADER_TYPES.has(t) ? HEADER_TYPES.get(t) : 9)));
    return [rank, 0, s];
  };
  const blocks = [];
  for (const s of [...bySubject.keys()].sort((a, b) => compareKeys(subjectKey(a), subjectKey(b)))) {
    const preds = bySubject.get(s);
    const pkey = (p) => [PRED_RANK.has(p) ? PRED_RANK.get(p) : PRED_RANK.size, name(p, false)];
    const lines = [];
    for (const p of [...preds.keys()].sort((a, b) => compareKeys(pkey(a), pkey(b)))) {
      const verb = p === RDF_TYPE ? "a" : name(p);
      const objs = preds.get(p).map((o) => ({ o, r: render(o) }));
      objs.sort((a, b) => compareKeys(objectKey(a.o, a.r), objectKey(b.o, b.r)));
      const [first, ...rest] = objs.map((x) => x.r);
      lines.push(INDENT + verb + " " + [first, ...rest.map((r) => INDENT + INDENT + r)].join(",\n"));
    }
    blocks.push(name(s) + "\n" + lines.join(" ;\n") + " .\n");
  }
  const header = Object.entries(prefixes)
    .sort((a, b) => compareStrings(a[0], b[0]) || compareStrings(a[1], b[1]))
    .filter(([p]) => used.has(p))
    .map(([p, ns]) => `@prefix ${p}: <${ns}> .\n`).join("");
  return header + (header && blocks.length ? "\n" : "") + blocks.join("\n");
}

/** Prefixes for writing a file, as `termloom fmt` chooses them: the project's, plus the file's own others. */
export function prefixesFor(projectPrefixes, filePrefixes = {}) {
  const out = { ...projectPrefixes };
  const known = new Set(Object.values(out));
  for (const [p, ns] of Object.entries(filePrefixes)) {
    if (p && !(p in out) && !known.has(ns)) out[p] = ns;
  }
  return out;
}

/** Re-format a Turtle text the way `termloom fmt` would. */
export function format(text, projectPrefixes, languages) {
  const { prefixes, triples } = parse(text);
  return serialize(triples, prefixesFor(projectPrefixes, prefixes), languages);
}
