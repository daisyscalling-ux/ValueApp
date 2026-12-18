// Monatsschlüsse für P38 (monatsschluss_total_return_v1): Positiv- und Negativfälle, dazu der Weg durch exportRisk.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import registry from './market-proxies.json';
process.env.RISK_EXPORT_LIBRARY = '1';
const { exportRisk } = await import('./export-risk');
import { monatsschluesse, monatsreihePruefen, aufFuenfJahre, MONATE_MAX, MONATSKURSE_JAHRE, MIN_TAGE_JE_MONAT } from './monatskurse';
import { riskHistory } from './worker/risk-data';

const DAY = 86400000, now = Date.parse('2026-12-17T12:00:00Z');
const werktage = (n: number) => Array.from({ length: n }, (_, i) => new Date(now - (n - i) * DAY).toISOString().slice(0, 10)).filter(d => ![0, 6].includes(new Date(d).getUTCDay()));
const reihe = (dates: string[], o: any = {}) => ({ symbol: 'NYSE:T0', currency: 'USD', adjustment: 'total_return', retrievedAt: new Date(now - 3600000).toISOString(), bars: dates.map((date, i) => ({ date, close: 100 + i })), ...o });
let ok = 0;
const check = (name: string, fn: () => void) => { fn(); ok++; };

check('letzter Handelstag je Monat, laufender Monat fehlt, höchstens 60 Monate', () => {
  assert.equal(MONATE_MAX, 60);
  assert.equal(MONATSKURSE_JAHRE, 5);
  const r = monatsschluesse(reihe(werktage(7 * 366 + 40)), 'NYSE:T0', now);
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
check('aufFuenfJahre: Siebenjahresreihe wird exakt auf das bisherige Fünfjahresfenster gekürzt', () => {
  const lang = reihe(werktage(7 * 366), { requestedYears: 7, requestedFrom: '2019-12-19' });
  const kurz = aufFuenfJahre(lang);
  assert.equal(kurz.requestedYears, 5);
  assert.equal(kurz.requestedFrom, '2021-12-19');
  assert.ok(kurz.bars.every((b: any) => b.date >= '2021-12-19'));
  assert.equal(kurz.bars.length, lang.bars.filter((b: any) => b.date >= '2021-12-19').length);
  assert.ok(kurz.bars.length < lang.bars.length);
  const fuenf = reihe(werktage(100), { requestedYears: 5 });
  assert.equal(aufFuenfJahre(fuenf), fuenf, 'Fünfjahresreihe bleibt unverändert');
  assert.throws(() => aufFuenfJahre({ ...lang, retrievedAt: 'x' }), /Abrufzeit/);
});

const urls: string[] = [];
const roh = (o: any = {}) => async (u: string) => { urls.push(u); const von = new URL(u).searchParams.get('date.gte')!;
  if (o.verweigern && !o.verweigert) { o.verweigert = true; return new Response('', { status: 402 }); }
  return new Response(JSON.stringify({ symbol: 'NYSE:T0', currency: 'USD', data: werktage(7 * 366 + 40).filter(d => d >= von).reverse().map((date, i) => ({ date, close: 100 + i * .01 })) })); };
await (async () => {
  urls.length = 0;
  const h = await riskHistory('NYSE:T0', 'fixture-only', roh() as any, now, 7);
  check('riskHistory mit 7 Jahren: Beginn 7 Jahre zurück, zwei Seiten', () => {
    assert.equal(h.requestedYears, 7);
    assert.equal(new URL(urls[0]).searchParams.get('date.gte'), '2019-12-19');
  });
  urls.length = 0;
  const g = await riskHistory('NYSE:T0', 'fixture-only', roh({ verweigern: true }) as any, now, 7);
  check('riskHistory: bei 402 fällt 7 auf 5 Jahre zurück, nicht auf 2', () => {
    assert.equal(g.requestedYears, 5);
    assert.equal(new URL(urls[1]).searchParams.get('date.gte'), '2021-12-19');
  });
  const f = await riskHistory('NYSE:T0', 'fixture-only', roh({ verweigern: true }) as any, now);
  check('riskHistory ohne Angabe: weiterhin 5 Jahre, bei 402 dann 2 Jahre (App unverändert)', () => assert.equal(f.requestedYears, 2));
})();

// Weg durch exportRisk: Datei liegt neben der Ausgabe, nicht im Repo; ausgeschiedene Notierungen fallen heraus.
const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'monatskurse-test-')), output = path.join(folder, 'risk.json'), input = path.join(folder, 'universe.json');
const row = { listing_symbol: 'NYSE:T0', name_full: 'Company 0', industry: 'Major banks', isin: 'TEST0', currency: 'USD', security_type: 'stock', sub_industry: null };
const summary = (s: string) => ({ schema: 1, format: 'risk-summary', symbol: s, currency: 'USD', adjustment: 'total_return', retrievedAt: new Date(now - 3600000).toISOString(), statistics: { observations: 620, first: '2024-01-01', last: '2026-12-16', error: '', es: .02, dd: .2, worst: .1, drawdown: .1 } });
fs.writeFileSync(input, JSON.stringify({ kandidaten: [row] }));
fs.writeFileSync(output, JSON.stringify({ schema: 1, stocks: {}, benchmarks: Object.fromEntries(registry.map((r: any) => [r.proxy, summary('AMEX:' + r.proxy)])) }));
fs.writeFileSync(path.join(folder, 'cf_monatskurse.json'), JSON.stringify({ schema: 1, methode: 'monatsschluss_total_return_v1', reihen: { 'NYSE:ALT': { inputSymbol: 'NYSE:ALT' } } }));
urls.length = 0;
const fetcher: any = roh();
await exportRisk({ env: { ROIC_API_KEY: 'fixture-only', RISK_UNIVERSE_PATH: input, RISK_OUTPUT_PATH: output, RISK_BUDGET_MIN: '1', RISK_QUEUE_PATH: path.join(folder, 'none.json'), RISK_YAHOO_PATH: path.join(folder, 'none') }, fetcher, clock: () => now, sleep: async () => { } });
check('exportRisk schreibt Monatskurse neben die Ausgabe und entfernt ausgeschiedene Notierungen', () => {
  const m = JSON.parse(fs.readFileSync(path.join(folder, 'cf_monatskurse.json'), 'utf8'));
  assert.equal(m.scoreContribution, 0);
  assert.deepEqual(Object.keys(m.reihen), ['NYSE:T0']);
  assert.equal(monatsreihePruefen(m.reihen['NYSE:T0'], 'NYSE:T0', now), null);
  assert.ok(m.reihen['NYSE:T0'].punkte.length >= 58 && m.reihen['NYSE:T0'].punkte.length <= MONATE_MAX);
  assert.equal(new URL(urls.find(u => u.includes('NYSE%3AT0') || u.includes('NYSE:T0'))!).searchParams.get('date.gte'), '2021-12-19');
});
check('exportRisk: Risikokennzahlen sehen weiterhin nur fünf Jahre', () => {
  const r = JSON.parse(fs.readFileSync(output, 'utf8'));
  const s = r.stocks['NYSE:T0'];
  assert.equal(s.requestedYears, 5);
  assert.equal(s.requestedFrom, '2021-12-19');
  assert.ok(s.statistics.first >= '2021-12-19', s.statistics.first);
});
console.log(`monatskurse: ${ok} Prüfungen bestanden`);
