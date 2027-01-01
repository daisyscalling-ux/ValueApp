import assert from 'node:assert/strict';
import { auswerten, titelLuecken, type Befund } from './tabellen-luecken-regeln';
import { jahresreiheOffen } from './jahresreihe-offen';
import { kbvFuerLuecken } from './kbv-roic-luecken';
import { kennzahlenJeAktie, KBV_ROIC_METHODE } from './src/lib/kennzahlen-je-aktie';

const NOW = Date.parse('2026-12-28T12:00:00Z');
const jahr = (j: number, fields = {}, rest = {}) => ({ end: `${j}-12-31`, currency: 'USD', fields: { eps_diluted: 2, net_income: 200, equity: 1000, shares: 100, ...fields }, kurs: { schluss: 20, datum: `${j}-12-31`, waehrung: 'USD' }, ...rest });
const jahre = () => [2022, 2023, 2024, 2025].map((j) => jahr(j));
const q = (e: string) => ({ quarter_end: e, revenue: 250, net_income_common: 50, ebit: null });
const ENDEN = ['2025-03-31', '2025-06-30', '2025-09-30', '2025-12-31', '2026-03-31', '2026-06-30', '2026-09-30'];
const datei = (o: Record<string, any> = {}) => ({ symbol: 'NYSE:X', annual: { end: '2025-12-31', currency: 'USD', fields: { revenue: 1000, net_income: 200, weighted_shares: 100 } },
  per_share: { method: 'yahoo_annual_per_share_v1', jahre: jahre() }, quartal_ist: { method: 'yahoo_quarterly_actuals_v1', usable: true, currency: 'USD', quartale: ENDEN.map(q) }, ...o });
const zeile = (o = {}) => ({ ticker: 'X', listing_symbol: 'NYSE:X', price: 20, currency: 'USD', playbook: 'quality',
  jahresreihe_offen: jahresreiheOffen({ jahresreihe: [2022, 2023, 2024, 2025].map((j) => ({ jahr: j, umsatz: 1, ebitda: 1, fcf: 1 })) }), ...o });
const finde = (b: Befund[], feld: string) => b.filter((x) => x.feld === feld);

// Vollständiger Titel: nur das EPS der letzten vier Quartale ist ohne Aktienzahl je Quartal nicht belegt.
assert.deepEqual(titelLuecken(datei(), zeile(), NOW), [{ feld: 'Heute (nur Gewinn je Aktie)', art: 'luecke', grund: 'Aktienzahl der Quartale nicht belegt' }]);

// Verlustjahr und negatives Eigenkapital sind gewollt leer, fehlende Rohwerte und Kurse nicht.
{ const j = jahre(); j[0] = jahr(2022, { eps_diluted: -5, net_income: -500, equity: -10 }); j[1] = jahr(2023, { eps_diluted: null, equity: null }); j[2] = jahr(2024, {}, { kurs: null }); j[3] = jahr(2025, { shares: null });
  const b = titelLuecken(datei({ per_share: { method: 'yahoo_annual_per_share_v1', jahre: j } }), zeile(), NOW);
  assert.deepEqual(finde(b, 'KGV').map((x) => [x.art, x.grund, x.jahre]), [['gewollt', 'Verlustjahr', [2022]], ['luecke', 'Gewinn je Aktie fehlt', [2023]], ['luecke', 'kein Kurs zum Geschäftsjahresende (z. B. vor der Erstnotierung)', [2024]]]);
  assert.deepEqual(finde(b, 'KBV').map((x) => [x.art, x.grund, x.jahre]), [['gewollt', 'negatives Eigenkapital', [2022]], ['luecke', 'Eigenkapital fehlt', [2023]], ['luecke', 'kein Kurs zum Geschäftsjahresende (z. B. vor der Erstnotierung)', [2024]], ['luecke', 'Aktienzahl fehlt', [2025]]]);
  assert.deepEqual(finde(b, 'Gewinn je Aktie')[0].jahre, [2023]); }
assert.deepEqual(finde(titelLuecken(datei({ per_share: { method: 'yahoo_annual_per_share_v1', jahre: [...jahre().slice(0, 3), jahr(2025, { eps_diluted: 0.001, net_income: 0.1 })] } }), zeile(), NOW), 'KGV').map((x) => [x.art, x.jahre]), [['gewollt', [2025]]]);
// Widersprüchliche Jahre (jahr_stimmig_v1, P98): eigener Grund statt „fehlt“.
{ const b = titelLuecken(datei({ per_share: { method: 'yahoo_annual_per_share_v1', jahre: [jahr(2022, { eps_diluted: 0.5 }), ...jahre().slice(1)] } }), zeile(), NOW);
  assert.deepEqual(['Gewinn je Aktie', 'KGV'].map((k) => [finde(b, k)[0].grund, finde(b, k)[0].jahre]), [['Gewinn je Aktie widerspricht Gewinn ÷ Aktien', [2022]], ['Gewinn je Aktie widerspricht Gewinn ÷ Aktien', [2022]]]); assert.equal(finde(b, 'KBV').length, 0); }
// KBV aus ROIC (kbv_roic_v1, P109): schließt die Lücke nur mit gültiger Methode und passenden anderen Jahren.
{ const d = datei({ per_share: { method: 'yahoo_annual_per_share_v1', jahre: jahre().map((x, i) => (i === 3 ? { ...x, fields: { ...x.fields, equity: null, bvps: null } } : x)) } });
  const je = kennzahlenJeAktie(d, zeile() as any, NOW), k = (m = 1, methode = KBV_ROIC_METHODE) => zeile({ kbv_roic: { methode, jahre: je.jahre.map((x) => ({ ende: x.ende, wert: (x.kbv ?? 3) * m })) } });
  assert.equal(finde(titelLuecken(d, zeile(), NOW), 'KBV')[0].grund, 'Eigenkapital fehlt');
  assert.equal(finde(titelLuecken(d, k(), NOW), 'KBV').length, 0); assert.equal(finde(titelLuecken(d, k(1.1), NOW), 'KBV').length, 1); assert.equal(finde(titelLuecken(d, k(1, 'x' as any), NOW), 'KBV').length, 1);
  const fund = { ...zeile(), _fundamental_supplement: d, _roic_raw: { multiples: [{ period_end_date: je.jahre[0].ende, currency: 'USD', price_currency: 'USD', pr_to_book_ratio: 2 }] } };
  assert.deepEqual(kbvFuerLuecken(fund, NOW), { methode: KBV_ROIC_METHODE, jahre: [{ ende: je.jahre[0].ende, wert: 2 }] });
  assert.equal(kbvFuerLuecken({ ...fund, _fundamental_supplement: datei() }, NOW), null); assert.equal(kbvFuerLuecken({ ...fund, _roic_raw: null }, NOW), null); }
// Andere Währung ist ein eigener Grund, zu wenige Jahre auch.
assert.equal(finde(titelLuecken(datei({ per_share: { method: 'yahoo_annual_per_share_v1', jahre: jahre().map((x) => ({ ...x, currency: 'EUR' })) } }), zeile(), NOW), 'KGV')[0].grund, 'Abschluss- und Kurswährung verschieden');
// Mit geprüftem EZB-Kurs (ezb_jahreskurs_v1, P127) ist die Lücke geschlossen; mit falscher Quelle nicht.
for (const [quelle, offen] of [['https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip', 0], ['https://example.org', 1]] as const)
  assert.equal(finde(titelLuecken(datei({ share_basis: { kind: 'ordinary', ordinary_shares_per_unit: 1 }, per_share: { method: 'yahoo_annual_per_share_v1', jahre: jahre().map((x) => ({ ...x, currency: 'EUR',
    umrechnung: { method: 'ezb_jahreskurs_v1', von: 'EUR', nach: 'USD', datum: x.kurs.datum, eur_von: 1, eur_nach: 1.1, faktor: 1.1, source_url: quelle, sha256: 'a'.repeat(64), importiert: '2027-01-01T00:00:00Z' } })) } }), zeile(), NOW), 'KGV').length, offen);
assert.equal(finde(titelLuecken(datei({ per_share: { method: 'yahoo_annual_per_share_v1', jahre: jahre().slice(1) } }), zeile(), NOW), 'Kennzahlen je Aktie')[0].grund, 'weniger als 4 Geschäftsjahre');
assert.equal(finde(titelLuecken(null, zeile(), NOW), 'Kennzahlen je Aktie')[0].art, 'luecke');

// Spalte „Heute“: Allstate-Fall (fünf Quartale), Halbjahresberichter, frischer Abschluss.
const heute = (o: Record<string, any>) => finde(titelLuecken(datei(o), zeile(), NOW), 'Heute')[0];
const nurQ = (e: string[]) => ({ quartal_ist: { method: 'yahoo_quarterly_actuals_v1', usable: true, currency: 'USD', quartale: e.map(q) } });
assert.deepEqual(heute(nurQ(ENDEN.slice(2))), { feld: 'Heute', art: 'luecke', grund: 'Quartale lückenhaft; ROIC nicht gefragt' });
assert.equal(heute({ annual: { end: '2026-09-30', currency: 'USD', fields: { revenue: 1000, net_income: 200 } } }).art, 'gewollt');
assert.equal(heute(nurQ(ENDEN.slice(0, 4))).grund, 'jüngstes Quartal zu alt; ROIC nicht gefragt');
assert.equal(heute({ quartal_ist: null, quartal_guv: { usable: false, reason: 'ROIC: Quartalszeilen ohne Umsatz, EBIT und Gewinn (meist Halbjahresberichter)' } }).art, 'quelle');
assert.equal(heute({ quartal_ist: null, quartal_guv: { usable: false, reason: 'ROIC: ISIN US1 statt GB1' } }).art, 'luecke', 'Identitätsproblem ist keine leere Quelle');
assert.equal(heute({ quartal_ist: null }).grund, 'keine Quartalszahlen; ROIC nicht gefragt');

// Jahresreihe: EBITDA bei Finanzwerten gewollt leer, sonst Lücke; ohne Angabe nicht geprüft.
{ const fund = { jahresreihe: [2020, 2022, 2023, 2024, 2025].map((j) => ({ jahr: j, umsatz: 1, ebitda: null, fcf: j === 2023 ? undefined : 1 })) }, o = jahresreiheOffen(fund);
  assert.deepEqual([o.jahre, o.umsatz, o.ebitda, o.fcf], [4, [], [2022, 2023, 2024, 2025], [2023]]);
  assert.equal(finde(titelLuecken(datei(), zeile({ jahresreihe_offen: o, playbook: 'financial' }), NOW), 'EBITDA')[0].art, 'gewollt');
  assert.equal(finde(titelLuecken(datei(), zeile({ jahresreihe_offen: o }), NOW), 'EBITDA')[0].art, 'luecke');
  assert.deepEqual(finde(titelLuecken(datei(), zeile({ jahresreihe_offen: o }), NOW), 'FCFF')[0].jahre, [2023]);
  assert.equal(finde(titelLuecken(datei(), zeile({ jahresreihe_offen: jahresreiheOffen({}) }), NOW), 'Jahresreihe')[0].art, 'luecke');
  assert.equal(titelLuecken(datei(), zeile({ jahresreihe_offen: undefined }), NOW).some((x) => ['Umsatz', 'EBITDA', 'FCFF', 'Jahresreihe'].includes(x.feld)), false); }

// Zusammenfassung: ein Titel zählt je Feld einmal, ungeprüfte Reihen werden ausgewiesen.
{ const a = auswerten([zeile(), zeile({ listing_symbol: 'NYSE:Y', jahresreihe_offen: undefined })], (s) => (s === 'NYSE:X' ? datei() : null), NOW);
  assert.deepEqual([a.titel, a.datei_fehlt, a.jahresreihe_geprueft], [2, 1, 1]); assert.equal(a.je_feld['Heute'].luecke, 1); assert.deepEqual(a.gruppen.find((g) => g.feld === 'Heute')!.titel, ['NYSE:Y']); }
console.log('tabellen_luecken_v1: alle Tests bestanden');
