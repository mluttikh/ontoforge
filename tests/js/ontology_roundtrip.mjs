// Reads {settings, files} as JSON on stdin. For every class and property: open it in its form and save,
// once unchanged and once with a new definition. Prints {path: {iri: {same, changed}}} (the file's text
// after each save), so tests/test_editor.py can check that nothing else changes.
import { Vocabulary } from "../../src/termloom/editor/model.js";
import { Ontology } from "../../src/termloom/editor/ontology.js";

let input = "";
for await (const chunk of process.stdin) input += chunk;
const { settings, files } = JSON.parse(input);
const V = new Vocabulary(settings, files);
const O = new Ontology(V);
const out = {};
for (const item of O.items.values()) {
  const f = V.files.get(item.path);
  const save = (change) => {
    const form = O.toForm(item.iri, f.triples, item.module);
    change(form);
    return V.write(O.applyForm(f.triples, O.tidy(form)), f.prefixes);
  };
  (out[item.path] ||= {})[item.iri] = {
    same: save(() => {}),
    changed: save((form) => { form.definitions[settings.defaultLanguage] = "Changed in the editor."; }),
    kept: O.toForm(item.iri, f.triples, item.module).kept.map((k) => k.words),
    fixedRules: O.toForm(item.iri, f.triples, item.module).rules.filter((r) => r.fixed).map((r) => r.fixed),
    rules: O.toForm(item.iri, f.triples, item.module).rules.map((r) => (r.fixed ? null : O.expressionText(r))),
    defined: (O.toForm(item.iri, f.triples, item.module).defined || []).map((d) => O.expressionText(d)),
  };
}
process.stdout.write(JSON.stringify(out));
