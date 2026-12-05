import { test } from "node:test";
import assert from "node:assert/strict";
import { Vocabulary } from "../../src/termloom/editor/model.js";
import { Ontology } from "../../src/termloom/editor/ontology.js";
import { graphModel, layout, boxSize, graphInWords } from "../../src/termloom/editor/graph.js";

const BASE = "https://example.org/t/";
const ONS = BASE + "ontology/";
const XSD = "http://www.w3.org/2001/XMLSchema#";
const SCHEMA = "https://schema.org/";
const settings = {
  baseIri: BASE, ontologyNs: ONS, languages: ["en"], defaultLanguage: "en",
  prefixes: { t: BASE, to: ONS, owl: "http://www.w3.org/2002/07/owl#", rdfs: "http://www.w3.org/2000/01/rdf-schema#", xsd: XSD,
    skos: "http://www.w3.org/2004/02/skos/core#", schema: SCHEMA },
  statuses: { draft: "http://purl.org/adms/status/UnderDevelopment" },
  modules: [{ id: "fleet", title: "Fleet", path: "vocab/fleet" }, { id: "people", title: "People", path: "vocab/people" }],
  datatypeNames: { [XSD + "decimal"]: "number" }, datatypeChoices: [[XSD + "decimal", "number"]],
  external: [{ prefix: "schema", namespace: SCHEMA, title: "Schema.org" }],
};
const P = "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n"
  + `@prefix xsd: <${XSD}> .\n@prefix t: <${BASE}> .\n@prefix to: <${ONS}> .\n@prefix schema: <${SCHEMA}> .\n`;
const files = {
  "vocab/fleet/_ontology/Vehicle.ttl": P + 'to:Vehicle a owl:Class ; rdfs:label "Vehicle"@en ; skos:definition "Moves things."@en ; rdfs:isDefinedBy t:fleet ; rdfs:subClassOf schema:Product .\n',
  "vocab/fleet/_ontology/Truck.ttl": P + 'to:Truck a owl:Class ; rdfs:label "Truck"@en ; skos:definition "A big vehicle."@en ; rdfs:isDefinedBy t:fleet ; rdfs:subClassOf to:Vehicle, '
    + '[ a owl:Restriction ; owl:onProperty to:hasDriver ; owl:someValuesFrom to:Person ] .\n',
  "vocab/fleet/_ontology/Ghost.ttl": P + 'to:Ghost a owl:Class ; rdfs:label "Ghost"@en ; rdfs:isDefinedBy t:fleet ; rdfs:subClassOf to:Truck, to:Person .\n',
  "vocab/fleet/_ontology/hasDriver.ttl": P + 'to:hasDriver a owl:ObjectProperty ; rdfs:label "has driver"@en ; rdfs:isDefinedBy t:fleet ; rdfs:domain to:Vehicle ; rdfs:range to:Person .\n',
  "vocab/fleet/_ontology/weight.ttl": P + 'to:weight a owl:DatatypeProperty ; rdfs:label "weight"@en ; rdfs:isDefinedBy t:fleet ; rdfs:domain to:Vehicle ; rdfs:range xsd:decimal .\n',
  "vocab/fleet/_ontology/note.ttl": P + 'to:note a owl:ObjectProperty ; rdfs:label "note"@en ; rdfs:isDefinedBy t:fleet .\n',
  "vocab/people/_ontology/Person.ttl": P + 'to:Person a owl:Class ; rdfs:label "Person"@en ; skos:definition "Someone."@en ; rdfs:isDefinedBy t:people ; owl:disjointWith to:Vehicle .\n',
};
const setup = () => {
  const O = new Ontology(new Vocabulary(settings, files));
  O.setExternal({ items: [{ i: SCHEMA + "Product", k: "class", l: "Product", d: "Anything offered.", s: "schema" }] });
  return O;
};

test("the graph has the module's classes, the classes they link to, and the links", () => {
  const m = graphModel(setup(), "fleet");
  const byId = Object.fromEntries(m.nodes.map((n) => [n.id.split("/").pop(), n]));
  assert.deepEqual(Object.keys(byId).sort(), ["Ghost", "Person", "Product", "Truck", "Vehicle"]);
  assert.equal(byId.Vehicle.kind, "own");
  assert.equal(byId.Person.kind, "other");
  assert.equal(byId.Person.sub, "People");
  assert.equal(byId.Product.kind, "external");
  assert.equal(byId.Product.sub, "Schema.org");
  assert.deepEqual(byId.Vehicle.lines, ["weight: number"]); // a value property sits inside the box
  const e = (k) => m.edges.filter((x) => x.kind === k).map((x) => `${x.from.split("/").pop()} ${x.label} ${x.to.split("/").pop()}`.replace("  ", " ")).sort();
  assert.deepEqual(e("sub"), ["Ghost Person", "Ghost Truck", "Truck Vehicle", "Vehicle Product"]);
  assert.deepEqual(e("rel"), ["Vehicle has driver Person"]);
  assert.deepEqual(e("rule"), ["Truck has driver at least one Person"]);
  assert.deepEqual(m.loose, [ONS + "note"]); // says nothing about which classes it links
});

test("problems are marked: a class that can never have members, a class without a definition", () => {
  const m = graphModel(setup(), "fleet");
  const ghost = m.nodes.find((n) => n.id === ONS + "Ghost");
  assert.equal(ghost.problem.level, "error");
  assert.match(ghost.problem.text, /^Ghost can never have members: it is a kind of Person and of Vehicle, which never overlap\./);
  assert.equal(m.nodes.find((n) => n.id === ONS + "Truck").problem, null);
  const noDef = graphModel(new Ontology(new Vocabulary(settings, { "vocab/fleet/_ontology/Box.ttl": P + 'to:Box a owl:Class ; rdfs:label "Box"@en ; rdfs:isDefinedBy t:fleet .\n' })), "fleet");
  assert.deepEqual(noDef.nodes[0].problem, { level: "warning", text: "No definition yet." });
});

test("the layout is the same every time, puts broader classes above, and boxes don't overlap", () => {
  const m = graphModel(setup(), "fleet");
  const a = layout(m), b = layout(m);
  assert.deepEqual(a, b);
  assert.ok(a[ONS + "Vehicle"].y < a[ONS + "Truck"].y);
  assert.ok(a[ONS + "Truck"].y < a[ONS + "Ghost"].y);
  const ps = Object.values(a);
  for (let i = 0; i < ps.length; i++) for (let j = i + 1; j < ps.length; j++) {
    const p = ps[i], q = ps[j];
    const apart = Math.abs(p.x - q.x) >= (p.w + q.w) / 2 || Math.abs(p.y - q.y) >= (p.h + q.h) / 2;
    assert.ok(apart, `boxes ${i} and ${j} overlap`);
  }
  assert.ok(boxSize({ label: "A very long class name indeed", lines: [], sub: "" }).w > boxSize({ label: "A", lines: [], sub: "" }).w);
});

test("the graph in words", () => {
  const w = graphInWords(graphModel(setup(), "fleet"));
  assert.deepEqual(w.find((x) => x.label === "Truck").text, "is a kind of Vehicle; has driver at least one Person");
  assert.deepEqual(w.find((x) => x.label === "Vehicle").text, "is a kind of Product; has driver Person; has weight: number");
});
