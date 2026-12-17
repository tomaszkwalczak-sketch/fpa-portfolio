// Golden fixture for milestone 4.1 (FS-01): runs the mockup's own JavaScript engine in Node on fixed inputs and
// saves inputs and results to fixture_engine.json. The Python engine must reproduce every line and month within EUR 1.
//
//   node apps/forecast-studio/tests/golden/make_fixture.mjs
//
// The script takes the code between the two marker comments of docs/mockups/forecast-studio-v3.html (helpers,
// calendar and master data, engine, applyAdj, cashCalc, the mockup's fixed history). Nothing in the mockup is changed.
// The fixture is committed; rerun this only if the mockup engine is changed on purpose.
//
// Cases avoid the places where the real specification (FORECAST_STUDIO.md section 4.2) differs from the mockup on purpose:
//  - the pipeline method uses cycle 0 (the mockup repeats created[0] before the cycle ends, the spec uses open deals);
//  - named deals exist only in regions that use the pipeline method (the mockup ignores deals for other methods,
//    the spec adds them on top of every method).
// Those two rules have their own hand-checked unit tests in test_engine.py.

import fs from 'node:fs';
import path from 'node:path';
import vm from 'node:vm';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const mockup = fs.readFileSync(path.join(here, '..', '..', '..', '..', 'docs', 'mockups', 'forecast-studio-v3.html'), 'utf8');
const start = mockup.indexOf('/* ============ helpers ============ */');
const end = mockup.indexOf('/* ============ state ============ */');
if (start < 0 || end < 0) throw new Error('marker comments not found in the mockup');
const code = mockup.slice(start, end) + `
;({engine, applyAdj, cashCalc, DEF0, S0, CS0, nbMult, clone, REG, PROD, DEPTS, ACC, DEF_IDX, UPF, TAX, INT, HEB, FNS})`;
const M = vm.runInNewContext(code, { document: { querySelector: () => null }, Math, JSON, Object, Array });

const { engine, applyAdj, cashCalc, DEF0, S0, CS0, nbMult, clone } = M;

// ---- the cases (each is a complete driver set, built from the mockup's defaults) ----
const cases = [];
const add = (name, D, adj = []) => cases.push({ name, D, adj });

{ const D = clone(DEF0); D.deals = []; D.costs.oneoffs = []; D.capex.oneoffs = []; add('defaults', D); }

{ // the mockup's defaults including its one-off cost and its capex project
  const D = clone(DEF0); D.deals = [];
  add('defaults with one-offs and projects', D);
}

{ // monthly and pipeline methods, named deals in the pipeline regions only
  const D = clone(DEF0);
  D.regions[0].method = 'monthly';
  D.regions[1].method = 'pipeline'; D.regions[1].pipe.cycle = 0; D.regions[1].pipe.win = 25;
  D.regions[2].method = 'pipeline'; D.regions[2].pipe.cycle = 0; D.regions[2].pipe.created = [90,100,80,95,110,70,60,120,100,90,85,80].map(v => v * 1000);
  D.deals = [{ name: 'A', region: 1, product: 0, arr: 250000, month: 3, prob: 40 }, { name: 'B', region: 2, product: 2, arr: 180000, month: 7, prob: 60 }];
  add('monthly and pipeline methods with deals', D);
}

{ // upside and downside presets, as the mockup defines them
  const up = clone(DEF0); up.deals = []; nbMult(up, 1.15); up.regions.forEach(g => { g.churnA *= 0.85; g.expA *= 1.1; });
  add('upside preset', up);
  const down = clone(DEF0); down.deals = []; nbMult(down, 0.7); down.regions.forEach(g => { g.churnA *= 1.6; g.expA *= 0.8; }); down.fx.end = 1.2;
  add('downside preset with a falling dollar', down);
}

{ // people, costs, capex and FX drivers changed
  const D = clone(DEF0); D.deals = [];
  D.people.merit = 6; D.people.commission = 11;
  D.people.depts.forEach((p, i) => { p.attrA = 6 + i * 2; p.cph *= 1 + i * 0.01; p.hires = p.hires.map((h, m) => (m % 4 === i % 4 ? h + 2 : h)); });
  D.usagePct = 4.5; D.psRate = 12500; D.uplift = 5; D.prodMix = [50, 30, 20];
  D.seasNB = [1.1, 0.9, 1.2, 0.8, 1.0, 1.3, 0.7, 1.0, 1.1, 0.9, 1.0, 1.0];
  D.costs.acc['5010'].method = 'fixed'; D.costs.acc['5010'].val = 180000;
  D.costs.acc['6040'].method = 'perHead'; D.costs.acc['6040'].val = 900;
  D.costs.acc['6220'].method = 'pctRev'; D.costs.acc['6220'].val = 1.2;
  D.costs.acc['6120'].val = 760;
  D.costs.oneoffs = [{ acc: '6230', month: 2, amt: 45000, desc: 'x' }, { acc: '6050', month: 9, amt: 30000, desc: 'y' }];
  D.capex.pct = 1.8; D.capex.perHire = 2500; D.capex.oneoffs = [{ month: 4, amt: 300000, desc: 'p1' }, { month: 10, amt: 90000, desc: 'p2' }];
  D.fx.start = 1.12; D.fx.end = 1.02; D.fx.naUsd = 80; D.fx.hostUsd = 45;
  add('people, costs, capex and FX changed', D);
}

// adjustments: every type, both units, per month and total, a range and picked months, a shift
const adjustments = [
  { id: 1, acc: '6040', months: [3, 4, 5], type: 'decrease', unit: 'pct', amount: 5, spread: 'perMonth', target: 6, where: 'All regions', comment: 'a', source: 'Manual', on: true },
  { id: 2, acc: '6220', months: [4], type: 'increase', unit: 'eur', amount: 40000, spread: 'perMonth', target: 6, where: 'G&A', comment: 'b', source: 'Manual', on: true },
  { id: 3, acc: '4010', months: [2, 3], type: 'increase', unit: 'eur', amount: 60000, spread: 'total', target: 6, where: 'North America', comment: 'c', source: 'Manual', on: true },
  { id: 4, acc: '6230', months: [0, 1, 2, 3], type: 'replace', unit: 'eur', amount: 52000, spread: 'perMonth', target: 6, where: 'G&A', comment: 'd', source: 'Manual', on: true },
  { id: 5, acc: '6050', months: [1, 2, 3], type: 'shift', unit: 'pct', amount: 20, spread: 'perMonth', target: 8, where: 'S&M', comment: 'e', source: 'Manual', on: true },
  { id: 6, acc: '5030', months: [0, 5, 9], type: 'shift', unit: 'eur', amount: 5000, spread: 'total', target: 11, where: 'COGS', comment: 'f', source: 'AI', on: true },
  { id: 7, acc: '5010', months: [0, 1, 2], type: 'increase', unit: 'pct', amount: 2, spread: 'perMonth', target: 6, where: 'EMEA', comment: 'g', source: 'AI', on: false },
];
cases.push({ name: 'defaults with every adjustment type', D: (() => { const D = clone(DEF0); D.deals = []; return D; })(), adj: adjustments });
cases.push({ name: 'changed drivers with every adjustment type', D: cases[5].D, adj: adjustments });

const out = {
  note: 'Generated by make_fixture.mjs from docs/mockups/forecast-studio-v3.html. Do not edit by hand.',
  regions: M.REG, products: M.PROD,
  departments: M.DEPTS.map(d => ({ key: d.k, name: d.n, function: d.fn, payrollAccount: d.acc })),
  accounts: M.ACC.map(a => ({ code: a.c, name: a.n, kind: a.t, function: a.fn || null })),
  settings: { upf: M.UPF, defIdx: M.DEF_IDX, tax: M.TAX, interest: M.INT, collect: [0.42, 0.58], pay: [0.85, 0.15], fxRef: 1.08, janIndex: 3 },
  history: { arr: S0.arr, hc: S0.hc, cash: CS0.cash, deferred: CS0.def, bills: CS0.bills, costs: CS0.costs },
  cases: [],
};
for (const c of cases) {
  const o = engine(c.D, S0, {});
  const A = applyAdj(o.pl, c.adj);
  const cash = cashCalc(A.pl, o, CS0);
  out.cases.push({
    name: c.name, drivers: c.D, adjustments: c.adj,
    expected: {
      plBefore: o.pl, pl: A.pl,
      arr: o.arr, arrByRegion: o.br,
      hc: o.hc.map(h => ({ close: h.close, hires: h.hires, leave: h.leave, cph: h.cph, pay: h.pay })),
      hcTot: o.hcTot, hcAvg: o.hcAvg, hiresTot: o.hiresTot,
      subProd: o.subProd, capex: o.capex, fx: o.fx,
      cash: { open: cash.open, rcS: cash.rcS, rcU: cash.rcU, rcP: cash.rcP, rc: cash.rc, pay: cash.pay, sup: cash.sup, supT: cash.supT, tax: cash.tax, capex: cash.capex, int: cash.int, net: cash.net, close: cash.close, fcf: cash.fcf },
      adjCells: Object.fromEntries(Object.entries(A.cell).map(([k, v]) => [k, v.map(e => [e.a.id, e.d])])),
    },
  });
}
fs.writeFileSync(path.join(here, 'fixture_engine.json'), JSON.stringify(out));
console.log(`fixture_engine.json written: ${out.cases.length} cases`);
