import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parse, serialize, iri } from "../../src/termloom/editor/turtle.js";
import { Graph, Ontology } from "../../src/termloom/editor/ontology.js";
import { parseExpression, writeExpression, readExpression, expressionText, expressionWords, ExpressionError } from "../../src/termloom/editor/expressions.js";

const CASES = JSON.parse(readFileSync(new URL("../expression-cases.json", import.meta.url)));
const SUBJECT = CASES.names.Vehicle.replace(/[^/]*$/, "Thing1");
const OWL = "http://www.w3.org/2002/07/owl#";
const resolve = (name) => CASES.names[name] || CASES.labels[name] || null;
const isDt = (v) => v.startsWith("http://www.w3.org/2001/XMLSchema#");
function short(v) {
  for (const [k, x] of Object.entries(CASES.names)) if (x === v && !k.includes(":")) return k;
  for (const [p, ns] of Object.entries(CASES.prefixes)) if (v.startsWith(ns)) return `${p}:${v.slice(ns.length)}`;
  return `<${v}>`;
}

test("text to Turtle and back, as in Python (tests/expression-cases.json)", () => {
  for (const c of CASES.cases) {
    const x = parseExpression(c.text, resolve);
    const out = [];
    const node = writeExpression(x, out, isDt);
    out.push([iri(SUBJECT), iri(OWL + "equivalentClass"), node]);
    assert.equal(serialize(out, CASES.prefixes), c.turtle, c.text);
    const g = new Graph(parse(c.turtle).triples);
    const back = readExpression(g, g.value(iri(SUBJECT), OWL + "equivalentClass"));
    assert.equal(expressionText(back, short), c.printed, c.text);
    assert.deepEqual(parseExpression(c.printed, resolve), back, c.text);
  }
});

test("mistakes are explained, as in Python", () => {
  for (const c of CASES.errors) {
    assert.throws(() => parseExpression(c.text, resolve), (e) => e instanceof ExpressionError && e.message === c.error, c.text);
  }
});

test("in words, as describe puts the same triples", () => {
  const describer = { describe: Ontology.prototype.describe };
  for (const c of CASES.cases) {
    const g = new Graph(parse(c.turtle).triples);
    const node = g.value(iri(SUBJECT), OWL + "equivalentClass");
    assert.equal(expressionWords(parseExpression(c.text, resolve), short), describer.describe(node, short, g), c.text);
  }
});
