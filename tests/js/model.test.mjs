import { test } from "node:test";
import assert from "node:assert/strict";
import { Vocabulary } from "../../src/termloom/editor/model.js";

const BASE = "https://example.org/t/";
const settings = {
  baseIri: BASE, languages: ["en"], defaultLanguage: "en", prefixes: { t: BASE, skos: "http://www.w3.org/2004/02/skos/core#" },
  statuses: { draft: "http://purl.org/adms/status/UnderDevelopment" }, modules: [{ id: "fleet", path: "vocab/fleet" }],
};
const term = (id, label) => `@prefix skos: <http://www.w3.org/2004/02/skos/core#> .\n@prefix t: <${BASE}> .\n\nt:${id}\n    a skos:Concept ;\n    skos:prefLabel "${label}"@en ;\n    skos:inScheme t:fleet .\n`;

test("a new identifier that differs from an existing one only in case is refused", () => {
  const V = new Vocabulary(settings, { "vocab/fleet/pallet.ttl": term("pallet", "Pallet") });
  const form = V.newForm("fleet");
  form.labels.en = "Big pallet";
  const ids = (id) => V.check(form, id).filter((p) => p.field === "id").map((p) => p.message);
  assert.match(ids("Pallet")[0], /There is already a term "pallet" \(Pallet\)\. .*upper\/lower case/);
  assert.match(ids("pallet")[0], /There is already a term with the identifier "pallet"/);
  assert.deepEqual(ids("big-pallet"), []);
});

test("new terms go where the module's layout puts them (same rule as Python)", () => {
  const s = { ...settings, modules: [{ id: "fleet", path: "vocab/fleet", layout: "by-letter" }, { id: "flat", path: "vocab/flat" }] };
  const V = new Vocabulary(s, { "vocab/fleet/p/pallet.ttl": term("pallet", "Pallet") });
  assert.equal(V.terms.get(BASE + "pallet").module, "fleet");
  assert.equal(V.pathFor("fleet", "Pallet"), "vocab/fleet/p/Pallet.ttl");
  assert.equal(V.pathFor("fleet", "9-tonner"), "vocab/fleet/9/9-tonner.ttl");
  assert.equal(V.pathFor("fleet", "_draft"), "vocab/fleet/_/_draft.ttl");
  assert.equal(V.pathFor("flat", "crate"), "vocab/flat/crate.ttl");
});

test("terms in a hand-written file with several terms are found, and new terms can't take its place", () => {
  const shared = term("light-roast", "Light roast") + "\n" + term("dark-roast", "Dark roast").split("\n\n")[1];
  const V = new Vocabulary(settings, { "vocab/fleet/roasts.ttl": shared });
  assert.equal(V.terms.get(BASE + "dark-roast").path, "vocab/fleet/roasts.ttl");
  const form = V.newForm("fleet");
  form.labels.en = "Roasts";
  const ids = (id) => V.check(form, id).filter((p) => p.field === "id").map((p) => p.message);
  assert.match(ids("dark-roast")[0], /There is already a term with the identifier "dark-roast"/);
  assert.match(ids("roasts")[0], /The file vocab\/fleet\/roasts\.ttl already exists and holds other terms/);
  assert.match(ids("_roasts")[0], /can't start with an underscore/);
  assert.deepEqual(ids("medium-roast"), []);
  // Saving one term of the file keeps the other.
  const edit = V.toForm(BASE + "dark-roast", V.files.get("vocab/fleet/roasts.ttl").triples, "fleet");
  edit.definitions.en = "Roasted until the oils show.";
  const out = V.applyForm(V.files.get("vocab/fleet/roasts.ttl").triples, edit);
  assert.ok(out.some(([s, , o]) => s.v === BASE + "light-roast" && o.v === "Light roast"));
});
