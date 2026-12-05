// Reads {settings, files} as JSON on stdin. For every term, class and property in the files: open it in
// its form and save, once unchanged and once with a new definition. Prints
// {path: {iri: {same, changed}}} (the file's text after each save), so tests/test_corpus.py can check
// that the graph doesn't change otherwise.
import { Vocabulary } from "../../src/termloom/editor/model.js";
import { Ontology } from "../../src/termloom/editor/ontology.js";

let input = "";
for await (const chunk of process.stdin) input += chunk;
const { settings, files } = JSON.parse(input);
const V = new Vocabulary(settings, files);
const O = new Ontology(V);
const lang = settings.defaultLanguage;
const out = { errors: {}, saved: {} };
for (const [path, f] of V.files) if (f.error) out.errors[path] = f.error;
for (const t of V.terms.values()) {
  const f = V.files.get(t.path);
  const save = (change) => {
    const form = V.toForm(t.iri, f.triples, t.module);
    change(form);
    return V.write(V.applyForm(f.triples, form), f.prefixes);
  };
  (out.saved[t.path] ||= {})[t.iri] = {
    same: save(() => {}),
    changed: save((form) => { form.definitions[lang] = "Changed in the editor."; }),
  };
}
for (const item of O.items.values()) {
  const f = V.files.get(item.path);
  const save = (change) => {
    const form = O.toForm(item.iri, f.triples, item.module);
    change(form);
    return V.write(O.applyForm(f.triples, O.tidy(form)), f.prefixes);
  };
  (out.saved[item.path] ||= {})[item.iri] = {
    same: save(() => {}),
    changed: save((form) => { form.definitions[lang] = "Changed in the editor."; }),
  };
}
process.stdout.write(JSON.stringify(out));
