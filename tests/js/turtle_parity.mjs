// Reads {prefixes, languages, files: {path: text}, edits: [...]} as JSON on stdin and prints, per file,
// what the browser editor's Turtle module makes of it. Used by tests/test_editor.py.
import { format, serialize, iri, lit } from "../../src/termloom/editor/turtle.js";

let input = "";
for await (const chunk of process.stdin) input += chunk;
const { prefixes, languages, files, edits } = JSON.parse(input);
const out = { files: {}, edits: [] };
for (const [path, text] of Object.entries(files)) {
  try {
    out.files[path] = { text: format(text, prefixes, languages) };
  } catch (e) {
    out.files[path] = { error: e.message };
  }
}
for (const triples of edits || []) {
  const t = (x) => (x.iri ? iri(x.iri) : lit(x.lit, x.lang || "", x.dt || ""));
  out.edits.push(serialize(triples.map(([s, p, o]) => [t(s), t(p), t(o)]), prefixes, languages));
}
process.stdout.write(JSON.stringify(out));
