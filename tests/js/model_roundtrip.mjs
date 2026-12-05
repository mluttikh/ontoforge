// For every term in the given files: open it in the edit form and save without changes. The file must
// come out byte for byte the same, so opening and saving a term never causes a spurious change.
import { Vocabulary } from "../../src/termloom/editor/model.js";

let input = "";
for await (const chunk of process.stdin) input += chunk;
const { settings, files } = JSON.parse(input);
const V = new Vocabulary(settings, files);
const out = { terms: 0, differences: [] };
for (const t of V.terms.values()) {
  const f = V.files.get(t.path);
  const form = V.toForm(t.iri, f.triples, t.module);
  const text = V.write(V.applyForm(f.triples, form), f.prefixes);
  out.terms++;
  if (text !== f.text) out.differences.push({ path: t.path, text });
}
process.stdout.write(JSON.stringify(out));
