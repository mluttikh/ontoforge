// For every term in the given files: open it in the edit form and save without changes. The file must
// come out byte for byte the same, so opening and saving a term never causes a spurious change.
import { Vocabulary } from "../../src/termloom/editor/model.js";
import { Ontology } from "../../src/termloom/editor/ontology.js";

let input = "";
for await (const chunk of process.stdin) input += chunk;
const { settings, files } = JSON.parse(input);
const V = new Vocabulary(settings, files);
const O = new Ontology(V);
const out = { terms: 0, ontology: 0, differences: [] };
for (const item of O.items.values()) {
  const f = V.files.get(item.path);
  const form = O.toForm(item.iri, f.triples, item.module);
  const text = V.write(O.applyForm(f.triples, form), f.prefixes);
  out.ontology++;
  if (text !== f.text) out.differences.push({ path: item.path, text });
  // Rules written by the form itself come out the same as the demo's (which termloom wrote).
  const fresh = { ...form, rules: form.rules.map(({ orig, ...r }) => r) };
  const again = V.write(O.applyForm(f.triples, fresh), f.prefixes);
  if (again !== f.text) out.differences.push({ path: item.path, text: again, fresh: true });
}
for (const t of V.terms.values()) {
  const f = V.files.get(t.path);
  const form = V.toForm(t.iri, f.triples, t.module);
  const text = V.write(V.applyForm(f.triples, form), f.prefixes);
  out.terms++;
  if (text !== f.text) out.differences.push({ path: t.path, text });
}
process.stdout.write(JSON.stringify(out));
