// Run: node --test tests/js
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const S = require('../../dashboard/stats.js');
const F = JSON.parse(readFileSync(new URL('../fixtures/planner_cases.json', import.meta.url)));

test('normal quantiles match scipy to 1e-8', () => {
  for (const { p, z } of F.quantiles) assert.ok(Math.abs(S.normInv(p) - z) < 1e-8, `p=${p}`);
});

test('sample size per group matches the Python implementation exactly', () => {
  for (const c of F.sample_size) {
    assert.equal(S.sampleSizePerGroup(c.baseline, c.mde, c.alpha, c.power), c.n, JSON.stringify(c));
  }
});

test('duration matches the Python implementation', () => {
  for (const c of F.duration) assert.equal(S.durationDays(c.n, c.daily, c.allocation), c.days);
});

test('invalid planner inputs throw', () => {
  for (const c of F.invalid) assert.throws(() => S.sampleSizePerGroup(c.baseline, c.mde, c.alpha, c.power));
  assert.throws(() => S.sampleSizePerGroup(NaN, 0.05, 0.05, 0.8));
  assert.throws(() => S.durationDays(100, 0, 1));
  assert.throws(() => S.durationDays(100, 10, 0));
  assert.throws(() => S.durationDays(100, 10, 1.5));
});

test('smaller effects need larger samples', () => {
  const ns = [0.1, 0.05, 0.03, 0.01].map(m => S.sampleSizePerGroup(0.3, m, 0.05, 0.8));
  for (let i = 1; i < ns.length; i++) assert.ok(ns[i] > ns[i - 1]);
  // Halving the MDE roughly quadruples n.
  const r = S.sampleSizePerGroup(0.3, 0.025, 0.05, 0.8) / S.sampleSizePerGroup(0.3, 0.05, 0.05, 0.8);
  assert.ok(r > 3.6 && r < 4.4, String(r));
});

test('power at the computed n reaches the target', () => {
  const n = S.sampleSizePerGroup(0.35, 0.05, 0.05, 0.8);
  assert.ok(S.power(0.35, 0.05, n, 0.05) >= 0.8 - 1e-6);
  assert.ok(S.power(0.35, 0.05, n - 1, 0.05) < 0.8 + 1e-4);
});
