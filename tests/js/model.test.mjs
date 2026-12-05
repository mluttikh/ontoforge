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
