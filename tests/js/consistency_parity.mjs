// Reads {settings, files} as JSON on stdin and prints the editor's list of classes that can never have
// members ([{cls, text}]), to compare with termloom/consistency.py. Used by tests/test_ontology.py.
import { Vocabulary } from "../../src/termloom/editor/model.js";
import { Ontology, unsatisfiable } from "../../src/termloom/editor/ontology.js";

let input = "";
for await (const chunk of process.stdin) input += chunk;
const { settings, files } = JSON.parse(input);
const O = new Ontology(new Vocabulary(settings, files));
const classes = O.classes().map((c) => c.iri);
process.stdout.write(JSON.stringify(unsatisfiable(O.g, classes, (v) => O.name(v))));
