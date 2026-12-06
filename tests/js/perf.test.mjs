// Performance budgets: the editor must stay fast on big vocabularies. Each operation is timed on a
// synthetic project of 20,000 terms, 8,000 classes and 3,000 properties (fixtures/synthetic.mjs), and a
// test fails when it takes longer than its budget. scripts/bench.mjs prints the same timings for any size.
// Budgets are for the model only (no screen); a frame is 16 ms.
import { test } from "node:test";
import assert from "node:assert/strict";
import v8 from "node:v8";
import vm from "node:vm";
import { measure } from "../../scripts/bench.mjs";
import { SIZES } from "./fixtures/synthetic.mjs";

v8.setFlagsFromString("--expose-gc");
globalThis.gc = vm.runInNewContext("gc");

const BUDGETS = {
  start: [3000, "reading every file (no cache yet)"],
  typeLabel: [16, "checking a class while its name is typed"],
  typeTerm: [16, "checking a term while its name is typed"],
  typeRule: [100, "checking a class after a structural change (a new broader class)"],
  saveLabel: [30, "saving a new name"],
  saveParent: [30, "saving a new broader class"],
  open: [50, "opening a class's form"],
  search: [50, "searching the terms"],
  finder: [50, "the Finder, when only a typo or a definition matches"],
  tableRows: [100, "the Facet table's rows, after a save"],
  tableFilter: [50, "choosing a value in the Facet table"],
  heapMB: [150, "memory, in MB"],
};

test("the editor's model stays within its budgets at 20,000 terms", { timeout: 120000 }, () => {
  const got = measure(SIZES.large);
  const over = Object.entries(BUDGETS).filter(([k, [max]]) => got[k] > max)
    .map(([k, [max, what]]) => `${what}: ${got[k].toFixed(1)} (budget ${max})`);
  assert.deepEqual(over, []);
});
