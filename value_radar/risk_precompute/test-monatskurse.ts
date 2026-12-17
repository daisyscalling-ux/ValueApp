// Monatsschlüsse für P38 (monatsschluss_total_return_v1): Positiv- und Negativfälle, dazu der Weg durch exportRisk.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import registry from './market-proxies.json';
process.env.RISK_EXPORT_LIBRARY = '1';
const { exportRisk } = await import('./export-risk');
import { monatsschluesse, monatsreihePruefen, MONATE_MAX, MIN_TAGE_JE_MONAT } from './monatskurse';

const DAY = 86400000, now = Date.parse('2026-12-17T12:00:00Z');
const werktage = (n: number) => Array.from({ length: n }, (_, i) => new Date(now - (n - i) * DAY).toISOString().slice(0, 10)).filter(d => ![0, 6].includes(new Date(d).getUTCDay()));
const reihe = (dates: string[], o: any = {}) => ({ symbol: 'NYSE:T0', currency: 'USD', adjustment: 'total_return', retrievedAt: new Date(now - 3600000).toISOString(), bars: dates.map((date, i) => ({ date, close: 100 + i })), ...o });
let ok = 0;
const check = (name: string, fn: () => void) => { fn(); ok++; };

check('letzter Handelstag je Monat, laufender Monat fehlt, höchstens 60 Monate', () => {
  const r = monatsschluesse(reihe(werktage(5 * 366 + 40)), 'NYSE:T0', now);
  assert.equal(r.punkte.length, MONATE_MAX);
  assert.ok(r.punkte.every((p: any) => p[0] < '2026-12'), 'laufender Monat zählt nicht');
  assert.equal(r.punkte.at(-1)[0], '2026-11');
  assert.equal(r.punkte.at(-1)[1], '2026-11-30');
  assert.equal(monatsreihePruefen(r, 'NYSE:T0', now), null);
});
check('Monat mit zu wenigen Handelstagen fehlt (Börsengang mitten im Monat)', () => {
  const tage = werktage(70).filter(d => d >= '2026-10-25');
  const r = monatsschluesse(reihe(tage), 'NYSE:T0', now);
  assert.deepEqual(r.punkte.map((p: any) => p[0]), ['2026-11']);
  assert.ok(tage.filter(d => d.startsWith('2026-10')).length < MIN_TAGE_JE_MONAT);
});
check('unbereinigte Reihe, fehlende Währung, Nullkurs, widersprüchlicher Tag werden verworfen', () => {
  const t = werktage(60);
  assert.throws(() => monatsschluesse(reihe(t, { adjustment: 'split_only' }), 'NYSE:T0', now), /bereinigte/);
  assert.throws(() => monatsschluesse(reihe(t, { currency: '' }), 'NYSE:T0', now), /Währung/);
  const null0 = reihe(t); null0.bars[3].close = 0;
  assert.throws(() => monatsschluesse(null0, 'NYSE:T0', now), /fehlerhafter/);
  const doppelt = reihe(t); doppelt.bars.push({ date: t[5], close: 999 });
  assert.throws(() => monatsschluesse(doppelt, 'NYSE:T0', now), /widersprüchliche/);
});
check('Prüfung beim Lesen: falsche Notierung, alter Abruf, falsche Methode, kaputter Punkt', () => {
  const r = monatsschluesse(reihe(werktage(200)), 'NYSE:T0', now);
  assert.equal(monatsreihePruefen(r, 'NYSE:T1', now), 'Notierung passt nicht');
  assert.match(String(monatsreihePruefen(r, 'NYSE:T0', now + 50 * DAY)), /älter als 45/);
  assert.equal(monatsreihePruefen({ ...r, methode: 'x' }, 'NYSE:T0', now), 'Schema oder Methode passt nicht');
  assert.equal(monatsreihePruefen({ ...r, punkte: [['2026-11', '2026-10-30', 5]] }, 'NYSE:T0', now), 'Punkt fehlerhaft');
  assert.equal(monatsreihePruefen({ ...r, punkte: [r.punkte[1], r.punkte[0]] }, 'NYSE:T0', now), 'Monate nicht aufsteigend');
});

// Weg durch exportRisk: Datei liegt neben der Ausgabe, nicht im Repo; ausgeschiedene Notierungen fallen heraus.
const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'monatskurse-test-')), output = path.join(folder, 'risk.json'), input = path.join(folder, 'universe.json');
const row = { listing_symbol: 'NYSE:T0', name_full: 'Company 0', industry: 'Major banks', isin: 'TEST0', currency: 'USD', security_type: 'stock', sub_industry: null };
const summary = (s: string) => ({ schema: 1, format: 'risk-summary', symbol: s, currency: 'USD', adjustment: 'total_return', retrievedAt: new Date(now - 3600000).toISOString(), statistics: { observations: 620, first: '2024-01-01', last: '2026-12-16', error: '', es: .02, dd: .2, worst: .1, drawdown: .1 } });
fs.writeFileSync(input, JSON.stringify({ kandidaten: [row] }));
fs.writeFileSync(output, JSON.stringify({ schema: 1, stocks: {}, benchmarks: Object.fromEntries(registry.map((r: any) => [r.proxy, summary('AMEX:' + r.proxy)])) }));
fs.writeFileSync(path.join(folder, 'cf_monatskurse.json'), JSON.stringify({ schema: 1, methode: 'monatsschluss_total_return_v1', reihen: { 'NYSE:ALT': { inputSymbol: 'NYSE:ALT' } } }));
const tage = werktage(800);
const fetcher: any = async () => new Response(JSON.stringify({ symbol: 'NYSE:T0', currency: 'USD', data: tage.slice().reverse().map((date, i) => ({ date, close: 100 + i * .01 })) }));
await exportRisk({ env: { ROIC_API_KEY: 'fixture-only', RISK_UNIVERSE_PATH: input, RISK_OUTPUT_PATH: output, RISK_BUDGET_MIN: '1', RISK_QUEUE_PATH: path.join(folder, 'none.json'), RISK_YAHOO_PATH: path.join(folder, 'none') }, fetcher, clock: () => now, sleep: async () => { } });
check('exportRisk schreibt Monatskurse neben die Ausgabe und entfernt ausgeschiedene Notierungen', () => {
  const m = JSON.parse(fs.readFileSync(path.join(folder, 'cf_monatskurse.json'), 'utf8'));
  assert.equal(m.scoreContribution, 0);
  assert.deepEqual(Object.keys(m.reihen), ['NYSE:T0']);
  assert.equal(monatsreihePruefen(m.reihen['NYSE:T0'], 'NYSE:T0', now), null);
  assert.ok(m.reihen['NYSE:T0'].punkte.length >= 24);
});
console.log(`monatskurse: ${ok} Prüfungen bestanden`);
