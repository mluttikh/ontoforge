// The engine patches its indexes file by file. These tests check that after any series of edits the
// patched indexes are exactly what a full rebuild from the same files gives, and that checking an
// unsaved form against an overlay finds what checking a copy of the whole ontology finds.
import { test } from "node:test";
import assert from "node:assert/strict";
import { Vocabulary } from "../../src/termloom/editor/model.js";
import { Ontology, unsatisfiable } from "../../src/termloom/editor/ontology.js";
import { Graph } from "../../src/termloom/editor/store.js";
import { parse, termKey } from "../../src/termloom/editor/turtle.js";
import { SETTINGS, syntheticFiles } from "./fixtures/synthetic.mjs";

const ONS = SETTINGS.ontologyNs;
// Blank nodes get new ids each time a file is read, so they are compared as "_".
const k = (t) => (t.t === "bnode" ? "_" : termKey(t));
const sortedKeys = (g) => g.triples.map(([s, p, o]) => `${k(s)} ${p.v} ${k(o)}`).sort();

/** The indexes, in a form that two models can be compared by. */
function snapshot(V, O) {
  const items = [...O.items.values()].map((i) => JSON.stringify(i)).sort();
  const terms = [...V.terms.values()].map((t) => JSON.stringify(t)).sort();
  const children = [...V.children].map(([k, v]) => `${k} ${[...v].sort().join(" ")}`).sort();
  const sorted = [...V.terms.keys()].sort().map((v) => `${v} ${V.childrenOf(v).join(" ")}`); // cached lists
  const subs = O.classes().map((c) => `${c.iri} ${O.subclassesOf(c.iri).join(" ")}`).sort();
  return { items, terms, children, sorted, subs, roots: V.roots("m"), classRoots: O.roots("m"), triples: sortedKeys(O.g), never: O.neverMembers() };
}

function rebuilt(V) {
  const files = Object.fromEntries([...V.files].map(([p, f]) => [p, f.text]));
  const W = new Vocabulary(SETTINGS, files);
  return [W, new Ontology(W)];
}

test("edits patch the indexes to exactly what a rebuild gives", () => {
  const V = new Vocabulary(SETTINGS, syntheticFiles(60, 40, 12));
  const O = new Ontology(V);
  snapshot(V, O); // fills the caches, which the edits must keep right
  const edit = (path, f) => V.setFile(path, f(V.files.get(path).text));
  // A new parent, a new name, a rule that makes a class impossible, a deleted class, a new file, a broken file,
  // a term moved under another, a file that says two things.
  edit("vocab/m/_ontology/C12.ttl", (t) => t.replace("to:C2 ", "to:C7 "));
  edit("vocab/m/t9.ttl", (t) => t.replace('"term number 9"@en', '"renamed"@en').replace("t:t2 ", "t:t5 "));
  edit("vocab/m/_ontology/C20.ttl", (t) => t.replace(/ \.\n$/, " ;\n    owl:disjointWith to:C3 .\n"));
  V.setFile("vocab/m/_ontology/C33.ttl", null);
  V.setFile("vocab/m/_ontology/New.ttl", V.files.get("vocab/m/_ontology/C5.ttl").text.replaceAll("to:C5 ", "to:New ").replace('"Class 5"', '"New"'));
  V.setFile("vocab/m/t30.ttl", "this is not turtle");
  assert.ok(!V.files.get("vocab/m/_ontology/C20.ttl").error);
  edit("vocab/m/t31.ttl", (t) => t + "t:t32 a skos:Concept ; skos:prefLabel \"another 32\"@en .\n");
  V.setFile("vocab/m/t31.ttl", V.files.get("vocab/m/t31.ttl").text); // unchanged
  const [W, P] = rebuilt(V);
  assert.deepEqual(snapshot(V, O), snapshot(W, P));
  assert.equal(V.label(SETTINGS.baseIri + "t9"), "renamed");
  assert.ok(V.childrenOf(SETTINGS.baseIri + "t5").includes(SETTINGS.baseIri + "t9"));
  assert.ok(!O.items.has(ONS + "C33") && O.items.get(ONS + "New").kind === "class");
  assert.ok(O.neverMembers().some((p) => p.cls === ONS + "C20"));
  // The last file that says something is a concept describes it, as a rebuild does.
  V.setFile("vocab/m/t31.ttl", null);
  const [W2, P2] = rebuilt(V);
  assert.deepEqual(snapshot(V, O), snapshot(W2, P2));
});

test("an overlay is the store with triples taken away and added, without changing it", () => {
  const { triples } = parse(`@prefix ex: <http://example.org/> .
ex:a ex:p ex:b, ex:c ; ex:q "x"@en, "y" .
ex:d ex:p ex:b .`);
  const g = new Graph(triples);
  const gone = triples.find(([s, , o]) => s.v.endsWith("a") && o.v === "http://example.org/b");
  const added = parse(`@prefix ex: <http://example.org/> . ex:e ex:p ex:b .`).triples;
  const o = g.with([gone], added);
  const ex = (n) => ({ t: "iri", v: "http://example.org/" + n });
  assert.deepEqual(o.subjects("http://example.org/p", ex("b")).map((x) => x.v).sort(), ["http://example.org/d", "http://example.org/e"]);
  assert.deepEqual(g.subjects("http://example.org/p", ex("b")).map((x) => x.v).sort(), ["http://example.org/a", "http://example.org/d"]);
  assert.deepEqual(o.objects(ex("a"), "http://example.org/p").map((x) => x.v), ["http://example.org/c"]);
  assert.deepEqual(g.subjects("http://example.org/q", { t: "lit", v: "x", lang: "en" }).map((x) => x.v), ["http://example.org/a"]);
  assert.equal(o.size, 5);
  assert.equal(o.pointingTo(ex("b")).length, 2);
  // Removing and adding back keeps the store as it was.
  g.removeAll(triples);
  assert.equal(g.size, 0);
  g.addAll(triples);
  assert.deepEqual(sortedKeys(g), sortedKeys(new Graph(triples)));
});

test("checking an unsaved form finds what checking a copy of the whole ontology finds", () => {
  const V = new Vocabulary(SETTINGS, syntheticFiles(20, 60, 20));
  const O = new Ontology(V);
  const cases = [
    ["C17", (f) => { f.superclasses = [ONS + "C2", ONS + "C3"]; }], // never overlap
    ["C18", (f) => { f.disjoint = [...f.disjoint, ONS + "C3"]; }], // makes narrower classes impossible
    ["C59", (f) => { f.superclasses = [ONS + "C11"]; }], // the impossible class made possible
    ["C24", (f) => { f.labels.en = "Only a new name"; }],
  ];
  for (const [id, change] of cases) {
    const path = `vocab/m/_ontology/${id}.ttl`;
    const file = { path, triples: V.files.get(path).triples };
    const form = O.toForm(ONS + id, file.triples, "m");
    change(form);
    const got = O.consistency(form, id, file);
    // The same check the slow way: a new store with this file replaced.
    const others = [...V.files].filter(([p]) => p !== path).flatMap(([, f]) => f.triples);
    const after = new Graph([...others, ...O.applyForm(file.triples, form)]);
    const name = (v) => (v === ONS + id ? form.labels.en : O.name(v));
    const before = new Map(unsatisfiable(new Graph(V.files.values().flatMap((f) => f.triples)), O.classes().map((c) => c.iri), (v) => O.name(v)).map((p) => [p.cls, p.text]));
    const want = unsatisfiable(after, O.classes().map((c) => c.iri), name).filter((p) => p.cls === ONS + id || before.get(p.cls) !== p.text);
    assert.deepEqual(got.map((p) => p.message), want.map((p) => (p.cls === ONS + id ? `This class ${p.text}` : `With this change, ${name(p.cls)} ${p.text}`)), id);
  }
});
