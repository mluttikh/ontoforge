import { test } from "node:test";
import assert from "node:assert/strict";
import { Vocabulary } from "../../src/termloom/editor/model.js";
import { Ontology } from "../../src/termloom/editor/ontology.js";
import { Shapes } from "../../src/termloom/editor/shapes.js";

const BASE = "https://example.org/t/";
const ONS = BASE + "ontology/";
const XSD = "http://www.w3.org/2001/XMLSchema#";
const SH = "http://www.w3.org/ns/shacl#";
const settings = {
  baseIri: BASE, ontologyNs: ONS, individualsNs: BASE + "id/", languages: ["en"], defaultLanguage: "en",
  prefixes: { t: BASE, to: ONS, owl: "http://www.w3.org/2002/07/owl#", rdfs: "http://www.w3.org/2000/01/rdf-schema#", xsd: XSD, sh: SH,
    rdf: "http://www.w3.org/1999/02/22-rdf-syntax-ns#" },
  statuses: {}, modules: [{ id: "fleet", path: "vocab/fleet" }], shapes: { dirs: ["shapes"], ns: BASE + "shapes/" },
  datatypeNames: { [XSD + "decimal"]: "number", [XSD + "string"]: "text" },
};
const P = "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .\n"
  + `@prefix t: <${BASE}> .\n@prefix to: <${ONS}> .\n@prefix sh: <${SH}> .\n@prefix shapes: <${BASE}shapes/> .\n`;
const SHAPE = P + `shapes:Truck a sh:NodeShape ;
  sh:targetClass to:Truck ;
  sh:property [ sh:path to:plate ; sh:minCount 1 ; sh:maxCount 1 ; sh:pattern "^[A-Z0-9-]+$" ; sh:name "plate" ] ,
    [ sh:path to:fuel ; sh:in ( "diesel" "electric" ) ; sh:severity sh:Warning ] ,
    [ sh:path ( to:hasDriver to:name ) ; sh:minCount 1 ] .
shapes:Other a sh:NodeShape ; sh:targetClass to:Vehicle .
`;
const files = {
  "vocab/fleet/_ontology/Vehicle.ttl": P + 'to:Vehicle a owl:Class ; rdfs:label "Vehicle"@en ; rdfs:isDefinedBy t:fleet .\n',
  "vocab/fleet/_ontology/Truck.ttl": P + `to:Truck a owl:Class ; rdfs:label "Truck"@en ; rdfs:isDefinedBy t:fleet ; rdfs:subClassOf to:Vehicle,
    [ a owl:Restriction ; owl:onProperty to:hasDriver ; owl:qualifiedCardinality "1"^^xsd:nonNegativeInteger ; owl:onClass to:Person ] .\n`,
  "vocab/fleet/_ontology/Person.ttl": P + 'to:Person a owl:Class ; rdfs:label "Person"@en ; rdfs:isDefinedBy t:fleet .\n',
  "vocab/fleet/_ontology/hasDriver.ttl": P + 'to:hasDriver a owl:ObjectProperty ; rdfs:label "has driver"@en ; rdfs:isDefinedBy t:fleet ; rdfs:domain to:Truck ; rdfs:range to:Person .\n',
  "vocab/fleet/_ontology/maxLoad.ttl": P + 'to:maxLoad a owl:DatatypeProperty, owl:FunctionalProperty ; rdfs:label "max load"@en ; rdfs:isDefinedBy t:fleet ; rdfs:domain to:Truck ; rdfs:range xsd:decimal .\n',
  "shapes/fleet.ttl": SHAPE,
};
const setup = () => { const V = new Vocabulary(settings, files); const O = new Ontology(V); return { V, O, SH: new Shapes(V) }; };
const clone = (x) => JSON.parse(JSON.stringify(x));

test("a class's checks are read from its node shape; what the form can't edit is kept", () => {
  const { SH: S } = setup();
  const form = S.toForm(ONS + "Truck", "Truck");
  assert.equal(form.path, "shapes/fleet.ttl");
  const [fuel, plate, path] = form.rows; // by property name; what the form can't edit last
  assert.deepEqual([plate.prop, plate.min, plate.max, plate.pattern], [ONS + "plate", 1, 1, "^[A-Z0-9-]+$"]);
  assert.equal(plate.extra.length, 1); // sh:name, kept
  assert.deepEqual(fuel.values.map((x) => x.v), ["diesel", "electric"]);
  assert.equal(fuel.severity, SH + "Warning");
  assert.ok(path.fixed); // a path of two steps
});

test("saving unchanged checks changes nothing; a change rewrites only this class's shape", () => {
  const { V, SH: S } = setup();
  const original = S.toForm(ONS + "Truck", "Truck");
  const form = clone(original);
  assert.deepEqual(S.fileChanges(form, original, ONS + "Truck", "Truck"), []);
  form.rows[1].max = "";
  form.rows[0].values.push({ t: "lit", v: "hydrogen", lang: "", dt: "" });
  const [change] = S.fileChanges(form, original, ONS + "Truck", "Truck");
  assert.equal(change.path, "shapes/fleet.ttl");
  assert.doesNotMatch(change.text, /sh:maxCount/);
  assert.match(change.text, /sh:in \( "diesel" "electric" "hydrogen" \)/);
  assert.match(change.text, /sh:name "plate"/); // kept
  assert.match(change.text, /sh:path \( to:hasDriver to:name \)/); // kept as written
  assert.match(change.text, /shapes:Other/); // another class's shape stays
  V.setFile(change.path, change.text);
  const again = S.toForm(ONS + "Truck", "Truck");
  assert.equal(again.rows.length, 3);
  assert.equal(again.rows[1].max, "");
  assert.equal(again.rows[0].values.length, 3);
});

test("checks for a class without them start from its rules and properties, in a new file", () => {
  const { O, SH: S } = setup();
  const rows = S.fromRules(O, ONS + "Truck");
  assert.deepEqual(rows.map((r) => [O.name(r.prop), r.min, r.max, O.name(r.value || "")]), [
    ["has driver", 1, 1, "Person"], ["max load", "", 1, "number"]]);
  const form = S.toForm(ONS + "Person", "Person");
  assert.ok(form.isNew);
  form.rows = [{ prop: ONS + "name", min: 1, max: "", value: XSD + "string", values: [], pattern: "", message: "needs a name.", severity: "", extra: [] }];
  const [change] = S.fileChanges(form, S.toForm(ONS + "Person", "Person"), ONS + "Person", "Person");
  assert.equal(change.path, "shapes/Person.ttl");
  assert.match(change.text, /shapes:Person\s+a sh:NodeShape ;\s+sh:targetClass to:Person ;\s+sh:property \[\s+sh:path to:name ;/);
  assert.match(change.text, /sh:datatype xsd:string/);
  assert.match(change.text, /sh:message "needs a name."@en/);
  assert.match(change.text, /sh:targetClass to:Person/);
});

test("problems with checks", () => {
  const { O, SH: S } = setup();
  const form = { rows: [{ prop: "" }, { prop: ONS + "maxLoad", min: 3, max: 1, pattern: "(" }] };
  assert.deepEqual(S.check(form, O).map((p) => p.message), [
    "Choose a property for this check, or remove it.",
    "max load: at least 3 and at most 1 can never both be true.",
    "The pattern isn't valid: Invalid regular expression: /(/: Unterminated group"]);
});
