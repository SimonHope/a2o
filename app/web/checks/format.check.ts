// Self-check for the typed-date parser: node checks/format.check.ts
import assert from "node:assert/strict";
import { fromThai, toThai } from "../src/format.ts";

assert.equal(fromThai("18/12/2569"), "2026-12-18");
assert.equal(fromThai("18-12-69"), "2026-12-18");
assert.equal(fromThai("18.12.2026"), "2026-12-18");
assert.equal(fromThai(" 1/1/2570 "), "2027-01-01");
assert.equal(fromThai("29/2/2567"), "2024-02-29");
assert.equal(fromThai("29/2/2569"), null); // not a leap year
assert.equal(fromThai("31/4/2569"), null);
assert.equal(fromThai("18/12"), null);
assert.equal(fromThai(""), "");
assert.equal(fromThai("1/1/1800"), null);
assert.equal(fromThai("12/2569", true), "2026-12");
assert.equal(fromThai("13/2569", true), null);
assert.equal(toThai("2026-12-18"), "18/12/2569");
assert.equal(toThai("2026-01"), "1/2569");
assert.equal(toThai(""), "");
for (const iso of ["2026-12-18", "2000-02-29", "1999-12-31"]) assert.equal(fromThai(toThai(iso)), iso);
console.log("format.check: ok");
