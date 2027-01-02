import { boersenwechselText } from './boersenwechsel';
import { GESAMTZAHL_METHODE, KONZERNAKTIEN_METHODE, konzernaktienText } from './konzernaktien';
/** Data integrity checks, independent of the desired valuation or ticker. */
type Row = Record<string, any>;
export function period(r: Row): number | null {
  const d = r.period_end_date ?? r.periodEndDate ?? r.date;
  if (typeof d === 'string' && /^\d{4}-\d{2}-\d{2}/.test(d)) {
    const n = Date.parse(d.slice(0,10));
    if (Number.isFinite(n) && new Date(n).toISOString().slice(0,10)===d.slice(0,10)) return n;
  }
  return null; // A fiscal year is not a known balance-sheet date.
}
export function latestRows(value: unknown, annual = false): Row[] {
  let rows: Row[] = [];
  if (Array.isArray(value)) rows = value;
  else if (value && typeof value === 'object') {
    const r = value as Row;
    const nested = r.data ?? r.results ?? r.rows;
    rows = Array.isArray(nested) ? nested : [r];
  }
  const rank=(r:Row)=>period(r) ?? (Number.isInteger(Number(r.fiscal_year??r.fiscalYear)) ? Date.UTC(Number(r.fiscal_year??r.fiscalYear),0,1) : -Infinity);
  return rows.filter(r => r && typeof r === 'object' && (period(r)===null||period(r)!<=Date.now()) && (!annual || !(r.period_type??r.periodType) || ['annual','fy','yearly'].includes(String(r.period_type??r.periodType).toLowerCase())))
    .slice().sort((a,b)=>rank(b)-rank(a));
}
export function normalizeFinancialRows(raw: Row): Row {
  const out = {...raw};
  for (const key of ['enterprise_value','ratios','liquidity','multiples','income','balance','cashflow']) {
    if (raw[key]) out[key] = latestRows(raw[key], ['multiples','income','balance','cashflow'].includes(key));
  }
  return out;
}
const positive = (x: unknown): x is number => typeof x === 'number' && Number.isFinite(x) && x > 0;
export const MCAP_PROVIDER_MAX_AGE_DAYS = 120, ANNUAL_SHARES_MAX_AGE_DAYS = 550;
const DR_STANDARD = [0.01,0.02,0.04,0.05,0.1,0.2,0.25,1/3,0.5,1,2,3,4,5,6,8,10,12,15,16,20,25,30,40,50,100];
/** Aktien je Notierungseinheit aus der geprüften share_basis (Spiegel von sharesPerUnit in fundamental-supplement.ts). */
function unitsFromBasis(b: Row|undefined): number|null {
  const r=b?.ordinary_shares_per_unit;
  if(r===1)return 1;
  if(b?.kind!=='ADR'||b?.method!=='share_count_and_price_ratio_v1'||typeof r!=='number'||!Number.isFinite(r)||!DR_STANDARD.some(x=>Math.abs(x/r-1)<1e-5))return null;
  const e=b.evidence;if(!(typeof e?.byShareCount==='number')||!(typeof e?.byPrice==='number')||Math.abs(e.byShareCount/r-1)>.02||Math.abs(e.byPrice/r-1)>.10)return null;
  return r;
}
/**
 * Berichtswährung → Handelswährung (seit 15.11.2026, Entscheidung des Nutzers). ROIC liefert Beträge in der
 * Berichtswährung der Zeile (risk_financial.currency, z. B. USD bei Prudential, EUR bei Vestas), der Kurs steht in der
 * Handelswährung. Umgerechnet wird mit dem EZB-Referenzkurs (≤ REPORT_FX_MAX_AGE_DAYS Tage) und gekennzeichnet
 * (report_fx); ohne passenden Kurs bleibt die Bewertung gesperrt (report_fx_status). Kursabhängige Verhältnisse
 * (KGV, KBV, EV/EBITDA) werden danach aus umgerechneten Werten neu gebildet. Ersetzt die ungekennzeichnete Umrechnung
 * über das Kursverhältnis (_roic_fx) der Pipeline. Ein bereits umgerechneter Jahresblock (applySupplement) bleibt.
 */
export const REPORT_FX_METHOD = 'ecb_reference_v1';
export const REPORT_FX_MAX_AGE_DAYS = 7;
export const ECB_URL = 'https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml';
const REPORT_AMOUNTS = ['revenue','ebitda','ebit','free_cashflow','net_income','cash','total_debt','net_debt','enterprise_value','total_assets','operating_cashflow','reported_equity_fcf','eps_trailing','book_value_ps'];
/** Felder, die ohne Umrechnung offen bleiben: Werte je Aktie und Verhältnisse zum Kurs. Reine Quoten (ROE, Margen) bleiben. */
export const WAEHRUNG_OFFEN_FELDER = ['eps_trailing','book_value_ps','pe_trailing','pb','ev_ebitda'];
const baseCur = (x: unknown) => (x==='GBp'||x==='GBX') ? 'GBP' : x;
/** Faktor Pfund ↔ Pence bei gleicher Grundwährung, sonst null (kein Wechselkurs). */
const einheitFaktor = (von: unknown, nach: unknown): number|null => typeof von!=='string' || !von || baseCur(von)!==baseCur(nach) ? null : baseCur(von)==='GBP' ? (nach==='GBP'?1:100)/(von==='GBP'?1:100) : 1;
/** Pfund und Pence (pence_einheit_v1, seit 01.01.2027, P128, eigener Fehler): Ohne Jahresblock der Ergänzungsdatei standen Londoner Kurse in Pence
 *  gegen Beträge in Pfund (LSE:GSK KGV 1.381 statt 13,8). Faktor 100, kein Wechselkurs nötig. Der Scanner führt London in Pfund, dort ändert sich nichts. */
export const PENCE_METHOD = 'pence_einheit_v1';
/** EZB-Referenzkurs rc → lc aus der Ergänzungsdatei; null ohne gültigen, aktuellen Kurs. */
function ezbKurs(fx: Row|null|undefined, rc: unknown, lc: unknown, now: number): number|null {
  const at = Date.parse(fx?.observed_at), from = fx?.rates?.[baseCur(rc) as string], to = fx?.rates?.[baseCur(lc) as string];
  if (!fx || fx.base!=='EUR' || fx.source_url!==ECB_URL || !Number.isFinite(at) || now-at<0 || now-at>REPORT_FX_MAX_AGE_DAYS*86400000 || !positive(from) || !positive(to)) return null;
  return to/from*((lc==='GBp'||lc==='GBX')?100:1);
}
export function convertReportCurrency(f: Row, fx: Row|null|undefined, now = Date.now()): void {
  if (f.report_fx || f.report_fx_status || f.report_einheit || f.annual_supplement_applied) return;
  const rc = f.risk_financial?.currency, lc = f.currency;
  if (typeof rc !== 'string' || !rc || typeof lc !== 'string' || !lc) return;
  if (baseCur(rc) === baseCur(lc)) {
    const u = einheitFaktor(rc, lc);
    if (u === null || u === 1) return;
    for (const k of REPORT_AMOUNTS) if (typeof f[k]==='number' && Number.isFinite(f[k])) f[k] *= u;
    // KGV und KBV von ROIC sind einheitenfrei: nur mit eigener Basis neu bilden, sonst bleibt der ROIC-Wert (aktuelleMultiples kennzeichnet ihn).
    if (positive(f.price) && positive(f.eps_trailing)) f.pe_trailing = f.price/f.eps_trailing;
    if (positive(f.price) && positive(f.book_value_ps)) f.pb = f.price/f.book_value_ps;
    f.report_einheit = { method: PENCE_METHOD, from: rc, to: lc, rate: u };
    return;
  }
  const rate = ezbKurs(fx, rc, lc, now);
  if (rate === null) {
    f.report_fx_status = `Abschluss in ${rc}, Notierung in ${lc}: kein aktueller EZB-Referenzkurs, Umrechnung offen`;
    // Seit 28.12.2026 (waehrung_offen_v1, P79): Kurs in lc gegen Gewinn oder Buchwert in rc ist keine Kennzahl (TBC Bank KGV 2,4).
    for (const k of WAEHRUNG_OFFEN_FELDER) f[k] = null;
    return;
  }
  for (const k of REPORT_AMOUNTS) if (typeof f[k]==='number' && Number.isFinite(f[k])) f[k] *= rate;
  const p = f.price;
  if (positive(p)) {
    f.pe_trailing = positive(f.eps_trailing) ? p/f.eps_trailing : null;
    f.pb = positive(f.book_value_ps) ? p/f.book_value_ps : null;
  }
  f.ev_ebitda = positive(f.market_cap) && typeof f.net_debt==='number' && positive(f.ebitda) ? (f.market_cap+f.net_debt)/f.ebitda : null;
  f.report_fx = { method: REPORT_FX_METHOD, from: rc, to: lc, rate, observed_at: fx!.observed_at, source_url: ECB_URL };
  f.report_fx_note = `Abschluss in ${rc}, umgerechnet in ${lc} zum EZB-Referenzkurs vom ${fx!.observed_at} (Faktor ${+rate.toPrecision(5)})`;
}
/**
 * Einheit des Jahresabschlusses je Notierungseinheit (k), seit 14.11.2026. Yahoo liefert für die US-Notierung eines ADR
 * den Abschluss teils je ADR (GSK, VOD, WPP: verwässerte Aktienzahl ≈ ADR-Anzahl), teils je Stammaktie. Die Pipeline
 * gibt die Einheit in share_basis.annual_eps_basis an ('per_unit' oder 'ordinary'); hier wird sie gegen die Daten geprüft:
 * Aktienzahl im Abschluss / Aktienzahl der Notierung muss bei 'per_unit' ≈ 1, bei 'ordinary' ≈ Verhältnis liegen
 * (± ANNUAL_UNIT_TOLERANCE). Widerspricht die Angabe den Daten, gilt der Abschluss nicht (null), er wird nicht umgedeutet.
 * EPS je Notierungseinheit = EPS im Abschluss × k; Aktienzahl in Notierungseinheiten = Aktienzahl im Abschluss / k.
 */
export const ANNUAL_UNIT_TOLERANCE = 0.15;
export function annualUnitsPerListingUnit(s: Row|null|undefined): number|null {
  const b = s?.share_basis, r = unitsFromBasis(b);
  if (r === null) return null;
  const claim = b.annual_eps_basis;
  const expected = claim==='per_unit' ? 1 : claim==='ordinary' ? r : null;
  if (expected === null) return null;
  if (r === 1) return 1;
  const w = s?.annual?.fields?.weighted_shares, sa = s?.market?.fields?.shares_out;
  if (!positive(w) || !positive(sa)) return null;
  return Math.abs((w/sa)/expected-1) <= ANNUAL_UNIT_TOLERANCE ? expected : null;
}
/**
 * Börsenwert aktuell (seit 13.11.2026, Entscheidung des Nutzers): ROIC liefert market_cap zum Stichtag des letzten
 * Abschlusses und bei Nordic-Titeln in USD (Micron: 130 statt 873 Mrd. USD). Börsenwert = Kurs × Aktienzahl,
 * gekennzeichnet; der Anbieterwert bleibt mit Stichtag/Währung (risk_financial, dieselbe Zeile) für die Prüfung erhalten.
 * annual_shares: Aktienzahl laut Jahresabschluss der Ergänzungsdatei in Notierungseinheiten (geprüfte share_basis;
 * ohne sie nur bei gleicher Berichts- und Handelswährung, sonst keine Prüfung). Idempotent.
 */
// symbol: erwartete Notierung der Ersatzdatei (Identität); weicht sie ab, wird die Datei für die Aktienzahl verworfen.
export const SHARE_CLASS_TOLERANCE = 0.15;
const STANDARD_SPLITS=[1/20,1/10,1/8,1/5,1/4,1/3,1/2,2/3,3/2,2,3,4,5,8,10,20];
// Einheitenfehler der Quelle: Jahresaktienzahl weicht um eine Zehnerpotenz ab (McDonald's 716,4 statt 716 Mio.).
// Toleranz ± 15 % (Entscheidung des Nutzers 16.11.2026, vorher ± 3 %): eigene Aktien und Rückkäufe verschieben das
// Verhältnis zusätzlich (Toyota Tsusho: Abschluss in Tausend, 1.056 Tsd. gegen 938 Mio. ausstehende Aktien).
export const DECADE_TOLERANCE = 0.15;
export function decadeError(ratio:number):number|null{
  for (let k=1;k<=6;k++) for (const e of [k,-k]) if (Math.abs(ratio/Math.pow(10,e)-1)<=DECADE_TOLERANCE) return e;
  return null;
}
/**
 * Neue Aktien nach dem Bilanzstichtag (neue_aktien_nach_abschluss_v1, seit 26.12.2026, P79, Entscheidung des Nutzers).
 * Nach Fusion oder Kapitalerhöhung teilt die Bewertung altes Eigenkapital, EBITDA und Cashflow durch die neue Aktienzahl
 * (Devon: Buchwert 13,62 statt 24,53 $ je Aktie). Liegt die heutige Aktienzahl mehr als NEUE_AKTIEN_SCHWELLE über der des
 * Bilanzstichtags, bleibt der Fair Value offen, bis ein Abschluss mit der neuen Aktienzahl vorliegt. Vergleichswert ist die
 * Aktienzahl am Stichtag (Block per_share, Stichtag ±NEUE_AKTIEN_STICHTAG_TAGE wegen 52/53-Wochen-Jahren); fehlt sie, die
 * gewichtete des Abschlusses. Belegte Splits zählen: Gesperrt wird nur, wenn der Wert mit und ohne Split-Bereinigung abweicht.
 * Nicht geprüft: mehrere Gattungen (alle_gattungen), dort zählt die Quelle am Stichtag oft nur eine Gattung (TKO).
 * Rückgänge gelten nicht als Umbau, meist sind es Rückkäufe. 25 % ist gesetzt wie UMBAU_ABWEICHUNG, nicht kalibriert.
 */
export const NEUE_AKTIEN_METHODE='neue_aktien_nach_abschluss_v1', NEUE_AKTIEN_SCHWELLE=0.25, NEUE_AKTIEN_STICHTAG_TAGE=10;
function stichtagsAktien(s: Row, ende: string): number|null {
  const b = s.per_share;
  if (b?.method !== 'yahoo_annual_per_share_v1' || !Array.isArray(b.jahre)) return null;
  const t = Date.parse(ende);
  const j = b.jahre.filter((x: Row) => positive(x?.fields?.shares) && Math.abs(Date.parse(x.end)-t) <= NEUE_AKTIEN_STICHTAG_TAGE*86400000)
    .sort((x: Row, y: Row) => Math.abs(Date.parse(x.end)-t)-Math.abs(Date.parse(y.end)-t))[0];
  return j ? j.fields.shares : null;
}
/**
 * Gesamtzahl aller Gattungen mit weiteren Belegen (alle_gattungen_v2, P80). Greift erst, wenn die Regel vom 15.11.2026 (±15 %
 * zum Jahresschnitt) nicht greift: Yahoo nennt teils auch im Abschluss nur eine Gattung (Porsche SE), nennt keine Zahl (Puig)
 * oder den Schnitt vor dem Börsengang (Medline). Die Gesamtzahl gilt, wenn sie mehr als GATTUNG_ABSTAND über der notierten
 * Gattung liegt und bis auf GATTUNG_BELEG_TOLERANZ zu einem Beleg passt: Jahresschnitt, Aktien am Bilanzstichtag oder letztes
 * Quartal (≤ GATTUNG_QUARTAL_TAGE). Die Schwelle von 5 % ist gesetzt (Entscheidung des Nutzers, 27.12.2026), nicht kalibriert. Der Beleg muss näher an der Gesamtzahl liegen als an der notierten Gattung.
 */
export const GATTUNG_METHODE='alle_gattungen_v3', GATTUNG_ABSTAND=0.05, GATTUNG_BELEG_TOLERANZ=0.05, GATTUNG_QUARTAL_TAGE=200;
export type GattungBeleg={art:'jahresschnitt'|'stichtag'|'quartal';wert:number;ende:string};
function quartalsAktien(s: Row, now: number): {wert:number;ende:string}|null {
  const g = s.quartal_guv, y = s.quartal_ist;
  const q = [...(g?.method==='roic_quartal_guv_v1' && g.usable===true && Array.isArray(g.quartale) ? g.quartale : []),
    ...(y?.method==='yahoo_quarterly_actuals_v1' && Array.isArray(y.quartale) ? y.quartale : [])]
    .filter((x: Row) => { const d = Date.parse(x?.quarter_end); return positive(x?.weighted_shares) && Number.isFinite(d) && d <= now && now-d <= GATTUNG_QUARTAL_TAGE*86400000; })
    .sort((x: Row, z: Row) => Date.parse(z.quarter_end)-Date.parse(x.quarter_end))[0];
  return q ? {wert:q.weighted_shares, ende:q.quarter_end} : null;
}
export function gattungBeleg(gesamt: unknown, notiert: unknown, belege: GattungBeleg[]): GattungBeleg|null {
  if (!positive(gesamt) || !positive(notiert) || gesamt/notiert <= 1+GATTUNG_ABSTAND) return null;
  return belege.find(b => positive(b.wert) && Math.abs(gesamt/b.wert-1) <= GATTUNG_BELEG_TOLERANZ && Math.abs(gesamt/b.wert-1) < Math.abs(notiert/b.wert-1)) ?? null;
}
export function neueAktien(f: Row): string|null {
  const a = f.annual_shares;
  // Belegt nur das letzte Quartal die Gesamtzahl, bleibt offen, ob seit dem Abschluss neue Aktien kamen: dann zählt die notierte Gattung.
  const nurQuartal = f.share_count_beleg?.art==='quartal', heute = nurQuartal ? f.shares_out_listed_class : f.shares_out;
  if (!a || !positive(heute) || (f.share_count_basis==='alle_gattungen' && !nurQuartal)) return null;
  const basis = positive(a.stichtag) ? a.stichtag : a.unadjusted, faktor = positive(a.split_factor) ? a.split_factor : 1;
  if (!positive(basis) || decadeError(heute/basis)!==null) return null;
  if (![basis, basis*faktor].every(v => heute/v > 1+NEUE_AKTIEN_SCHWELLE)) return null;
  const mio = (v: number) => (v/1e6).toLocaleString('de-DE',{maximumFractionDigits:v<1e8?1:0});
  return `Neue Aktien seit dem Jahresabschluss ${a.end.split('-').reverse().join('.')}: ${mio(basis)} Mio. ${positive(a.stichtag)?'am Stichtag':'im Jahresschnitt'}, heute ${mio(heute)} Mio. (Fusion oder Kapitalerhöhung). Fair Value offen, bis ein Abschluss mit der neuen Aktienzahl vorliegt.`;
}
/** Grund, wenn Kurs, Aktienzahl und Analystenziel nach einem Split noch gemischt sind (Regel: splitMarkt, fundamental-supplement.ts). */
export const SPLIT_MARKT_METHODE='split_markt_v1';
export function splitMarktText(u:unknown):string|null{
 const x=u as Row|null|undefined;
 if(!x||x.methode!==SPLIT_MARKT_METHODE||!positive(x.faktor)||!Array.isArray(x.alt)||!Array.isArray(x.neu)||!x.alt.length||!x.neu.length)return null;
 const z=(v:number)=>v.toLocaleString('de-DE',{maximumFractionDigits:1}),v=x.faktor>=1?`${z(x.faktor)}:1`:`1:${z(1/x.faktor)}`;
 return `Aktiensplit ${v} um den ${String(x.datum).split('-').reverse().join('.')}: ${x.neu.join(' und ')} schon umgestellt, ${x.alt.join(' und ')} noch nicht. Fair Value offen, bis alle Angaben der Quelle zusammenpassen.`;
}
/** Grund, wenn ein Umbau nach dem Jahresabschluss den Fair Value offen lässt (Regel: umbauNachAbschluss, fundamental-supplement.ts). */
export const UMBAU_METHODE='umbau_nach_abschluss_v1';
export function umbauText(u:unknown):string|null{
 const x=u as Row|null|undefined;
 if(!x||x.methode!==UMBAU_METHODE||x.offen!==true||!Number.isFinite(x.erwartet)||!Number.isFinite(x.bisher))return null;
 const pz=(v:number)=>{const r=Math.round(v*100);return `${r>0?'+':r<0?'−':''}${Math.abs(r)} %`;},tag=(d:string)=>d.split('-').reverse().join('.');
 return `Umbau nach dem Jahresabschluss ${tag(x.abschluss)}: großer Kauf oder Verkauf laut SEC-Meldung vom ${tag(x.datum)}, Umsatzwachstum ${x.basis==='gemeldet'?'gemeldet':'erwartet'} ${pz(x.erwartet)} statt bisher ${pz(x.bisher)}. Der Abschluss zeigt noch die alte Firma. Fair Value offen, bis ein Abschluss nach dem Umbau vorliegt.`;
}
function stichtagErsatz(s: Row): Row|null {
  const b = s.per_share;
  if (s.share_basis || b?.method!=='yahoo_annual_per_share_v1' || !Array.isArray(b.jahre)) return null;
  const j = b.jahre.filter((x: Row) => positive(x?.fields?.shares) && Number.isFinite(Date.parse(x.end))).sort((x: Row, y: Row) => Date.parse(y.end)-Date.parse(x.end))[0];
  return j ? { wert:j.fields.shares, end:j.end, currency:j.currency ?? null, source:b.source ?? null } : null;
}
function gattungenAusBelegen(f: Row, s: Row, now: number): void {
  const cur = (x: unknown) => (x==='GBp'||x==='GBX') ? 'GBP' : x;
  // Ohne Jahresabschluss (alle_gattungen_v3, seit 02.01.2027, P135) gilt der jüngste Bilanzstichtag aus per_share: Rocket 2.818 statt
  // 1.913 Mio. Aktien, Trelleborg 225 statt 192. Bei Exor belegt der Stichtag (202) die notierte Gattung, sie bleibt.
  const a = s.annual ?? (f.konzernaktien ? null : stichtagErsatz(s));
  if (!a || typeof a.end!=='string' || !Number.isFinite(Date.parse(a.end)) || now-Date.parse(a.end)>ANNUAL_SHARES_MAX_AGE_DAYS*86400000) return;
  // Ohne Jahresschnitt ist die Einheit nur bei gleicher Währung und ohne Hinterlegungsverhältnis klar.
  const units = s.share_basis ? annualUnitsPerListingUnit(s) : (a.currency && cur(a.currency)===cur(s.market?.currency) ? 1 : null);
  if (!units) return;
  const ann = f.annual_shares, st = stichtagsAktien(s, a.end), q = quartalsAktien(s, now), k = positive(ann?.split_factor) ? ann.split_factor : 1, belege: GattungBeleg[] = [];
  if (st!==null) belege.push({art:'stichtag',wert:st/units,ende:a.end});
  if (ann) belege.push({art:'jahresschnitt',wert:ann.unadjusted,ende:a.end});
  if (k!==1) belege.push(...belege.map(b => ({...b,wert:b.wert*k})));
  if (q) belege.push({art:'quartal',wert:q.wert/units,ende:q.ende});
  const gesamt = s.market?.fields?.implied_shares_out, b = gattungBeleg(gesamt, f.shares_out, belege);
  if (!b) return;
  const mio = (v: number) => (v/1e6).toLocaleString('de-DE',{maximumFractionDigits:v<1e8?1:0}), text = {stichtag:'Aktienzahl am Bilanzstichtag',jahresschnitt:'Jahresschnitt',quartal:'letztes Quartal'}[b.art];
  if (!ann && b.art!=='quartal') f.annual_shares = { value:b.wert, unadjusted:b.wert, split_factor:1, splits:[], end:a.end, source:s.per_share?.source ?? a.source ?? null, stichtag:b.wert };
  f.shares_out_listed_class=f.shares_out;f.shares_out=gesamt;f.share_count_basis='alle_gattungen';f.share_count_beleg={method:GATTUNG_METHODE,...b};
  f.share_count_note=`Aktienzahl aller Gattungen (${mio(gesamt)} Mio. statt ${mio(f.shares_out_listed_class)} Mio. dieser Gattung), belegt durch ${text} ${b.ende.split('-').reverse().join('.')} (${mio(b.wert)} Mio.); Börsenwert zum Kurs dieser Gattung, Kursunterschiede zwischen den Gattungen unberücksichtigt`;
}
export function normalizeMarketCap(f: Row, supplement?: Row|null, now = Date.now(), symbol?: string|null): void {
  if (f.market_cap_source === 'kurs_x_aktien') return;
  const s = supplement, a = s?.annual, w = a?.fields?.weighted_shares;
  if (s && s.schema===1 && (symbol==null || s.symbol===symbol) && positive(w) && typeof a.end==='string' && Number.isFinite(Date.parse(a.end)) && now-Date.parse(a.end)<=ANNUAL_SHARES_MAX_AGE_DAYS*86400000) {
    // Aktienzahl ist einheitenfrei; Pfund und Pence (GBP/GBp/GBX) gelten deshalb als dieselbe Währung.
    const cur = (x: unknown) => (x==='GBp'||x==='GBX') ? 'GBP' : x;
    const units = s.share_basis ? annualUnitsPerListingUnit(s) : (a.currency && cur(a.currency)===cur(s.market?.currency) ? 1 : null);
    if (units) {
      // Belegte Standard-Splits nach dem Abschlussstichtag (Abspaltungsfaktoren wie 2,39 zählen nicht).
      const end=Date.parse(a.end);let factor=1;const used:Row[]=[];
      for (const sp of Array.isArray(s.splits)?s.splits:[]) {
        const d=Date.parse(sp?.date),r=sp?.ratio;
        if (Number.isFinite(d)&&d>end&&d<=now&&positive(r)&&STANDARD_SPLITS.some(x=>Math.abs(x/r-1)<1e-4)) {factor*=r;used.push({date:sp.date,ratio:r});}
      }
      f.annual_shares = { value: w/units*factor, unadjusted: w/units, split_factor: factor, splits: used, end: a.end, source: a.source ?? null };
      const st = stichtagsAktien(s, a.end); if (st !== null) f.annual_shares.stichtag = st/units;
    }
    // Mehrere Aktiengattungen (Entscheidung des Nutzers, 15.11.2026): Zählt die Notierung nur ihre Gattung
    // (Henkel Vz. 151 Mio.), die Firma aber alle (414 Mio.), gilt die Gesamtzahl aller Gattungen, wenn sie zum
    // Jahresabschluss passt (± SHARE_CLASS_TOLERANCE, mit oder ohne Split-Bereinigung). Börsenwert = Kurs dieser
    // Gattung × alle Aktien; Kursunterschiede zwischen den Gattungen bleiben unberücksichtigt (gekennzeichnet).
    const impl=s.market?.fields?.implied_shares_out,ann=f.annual_shares;
    if (ann && positive(impl) && positive(f.shares_out) && impl/f.shares_out>1+SHARE_CLASS_TOLERANCE
        && [ann.value,ann.unadjusted].some((v:number)=>Math.abs(impl/v-1)<=SHARE_CLASS_TOLERANCE)) {
      f.shares_out_listed_class=f.shares_out;f.shares_out=impl;f.share_count_basis='alle_gattungen';
      f.share_count_note=`Aktienzahl aller Gattungen (${Math.round(impl/1e6)} Mio. statt ${Math.round(f.shares_out_listed_class/1e6)} Mio. dieser Gattung), Börsenwert zum Kurs dieser Gattung; Kursunterschiede zwischen den Gattungen unberücksichtigt`;
      const gz = s.market?.gesamtzahl_beleg;
      if (gz?.method === GESAMTZAHL_METHODE && positive(gz.quelle) && positive(gz.stichtag)) f.share_count_note += `. Gesamtzahl vom Bilanzstichtag ${String(gz.ende).split('-').reverse().join('.')}, weil die Quelle heute ${Math.round(gz.quelle/1e6)} Mio. nennt und der Jahresschnitt (${Math.round((w as number)/1e6)} Mio.) das nicht bestätigt`;
    }
  }
  if (s && s.schema===1 && (symbol==null || s.symbol===symbol) && f.share_count_basis!=='alle_gattungen') gattungenAusBelegen(f, s, now);
  // Hongkong (konzernaktien_hk_v1, P134): Yahoo zählt in shares_out nur die Hongkonger Gattung. Ohne Jahresabschluss griff bisher keine
  // Regel, BYD rechnete mit 3,68 statt 9,12 Mrd. Aktien. Die Gesamtzahl ist in konzernaktien.ts doppelt belegt.
  const ka = f.konzernaktien;
  if (ka?.methode === KONZERNAKTIEN_METHODE && positive(ka.aktien) && f.share_count_basis !== 'alle_gattungen') {
    if (!f.annual_shares) f.annual_shares = { value: ka.aktien, unadjusted: ka.aktien, split_factor: 1, splits: [], end: ka.ende, source: s?.per_share?.source ?? null };
    if (positive(f.shares_out) && ka.aktien/f.shares_out > 1+GATTUNG_ABSTAND) {
      const mio = (v: number) => Math.round(v/1e6).toLocaleString('de-DE');
      f.shares_out_listed_class = f.shares_out; f.shares_out = ka.aktien; f.share_count_basis = 'alle_gattungen';
      f.share_count_note = `Aktienzahl aller Gattungen (${mio(ka.aktien)} Mio. statt ${mio(f.shares_out_listed_class)} Mio. in Hongkong), belegt durch die Aktienzahl am Bilanzstichtag ${String(ka.ende).split('-').reverse().join('.')}; Börsenwert zum Hongkonger Kurs`;
    }
  }
  // Ohne Jahresabschluss ist die Aktienzahl am Bilanzstichtag der Vergleichswert (seit 02.01.2027, P135). Ein alter Börsenwert taugt dafür
  // nicht: Bei SMIC hat sich der Kurs seit dem Stichtag halbiert, die Aktienzahl passt (8,0 zu 8,6 Mrd.). Nach einem Split bleibt er der Maßstab.
  const e = !f.annual_shares && s?.schema===1 && !s.annual && (symbol==null || s.symbol===symbol) ? stichtagErsatz(s) : null, et = e ? Date.parse(e.end) : NaN;
  if (e && et<=now && now-et<=ANNUAL_SHARES_MAX_AGE_DAYS*86400000 && (baseCur(e.currency)===baseCur(s!.market?.currency) || ka?.status==='passt')
      && !(Array.isArray(s!.splits)?s!.splits:[]).some((x: Row) => Date.parse(x?.date)>et && positive(x.ratio) && x.ratio!==1))
    f.annual_shares = { value:e.wert, unadjusted:e.wert, split_factor:1, splits:[], end:e.end, source:e.source, stichtag:e.wert };
  if (!(positive(f.price) && positive(f.shares_out))) return;
  const rf = f.risk_financial;
  // Anbieterwert in Pfund, Kurs in Pence (pence_einheit_v1, P128): auf die Einheit des Kurses. Hat die Ergänzungsdatei den
  // Börsenwert schon aus Kurs × Aktien gesetzt (market_cap_kurseinheit), zählt nur der vorher gemeldete Wert; ohne ihn fehlt der Vergleich.
  const einheit = einheitFaktor(rf?.currency, f.currency) ?? 1, gemeldet = f.market_cap_kurseinheit ? f.market_cap_gemeldet : f.market_cap;
  delete f.market_cap_gemeldet;
  f.market_cap_provider = positive(gemeldet) ? { value: gemeldet*einheit, asof: rf?.asof ?? null, currency: einheit === 1 ? rf?.currency ?? null : f.currency,
    ...(rf?.currency && baseCur(rf.currency) !== baseCur(f.currency) ? { kurs: ezbKurs(s?.fx, rf.currency, f.currency, now) } : {}) } : null;
  f.market_cap = f.price * f.shares_out;
  f.market_cap_source = 'kurs_x_aktien';
}
export function valuationDataCheck(f: Row, raw?: Row) {
  const issues: string[] = [];
  const warnings: string[] = [];
  const income = raw ? latestRows(raw.income,true)[0] : null;
  const ev = raw ? latestRows(raw.enterprise_value)[0] : null;
  const incomeDate = f.annual_supplement_applied ? Date.parse(f.supplement_annual_end) : income ? period(income) : null;
  const evDate = !f.annual_supplement_applied && ev ? period(ev) : null;
  if (incomeDate !== null && evDate !== null && incomeDate - evDate > 120*86400000) {
    issues.push('Gewinnbericht ist neuer als der Cashflow-/Unternehmenswertblock. Perioden müssen vor der Bewertung abgeglichen werden.');
  }
  const metric = raw?.metric?.metric ?? raw?.metric;
  // Finnhub nennt den Gewinn je Aktie in der Berichtswährung (GSK 1,39 Pfund, wie ROIC), eps_trailing steht in Pence (P128).
  const ttm = Number(metric?.epsTTM)*(einheitFaktor(f.risk_financial?.currency, f.currency) ?? 1);
  if (positive(ttm) && positive(f.eps_trailing) && Math.max(ttm/f.eps_trailing,f.eps_trailing/ttm)>4) {
    (f.annual_supplement_applied ? warnings : issues).push('Jahres-EPS und Anbieter-TTM-EPS unterscheiden sich um mehr als Faktor 4. Berichtsperioden, Sondereffekte und Aktienbasis sind ungeklärt.');
  }
  // Kurse der Quellen widersprechen sich (vermutlich Aktiensplit, noch nicht in beiden Quellen), seit 19.11.2026.
  // Ersatzkurs von Yahoo (notierung_v1, P129): gekennzeichnet; abgelehnt und kein anderer Kurs → offen mit Grund.
  const ke = raw?.kurs_ersatz;
  if (ke?.method === 'notierung_v1') {
    if (ke.grund) { if (!positive(f.price)) issues.push('Kurs offen: ROIC liefert keinen, Ersatz verworfen ('+ke.grund+').'); }
    else warnings.push('Kurs von Yahoo ('+ke.kuerzel+', '+String(ke.datum??'').split('-').reverse().join('.')+'), weil ROIC keinen lieferte.');
  }
  const pc = f.price_source_conflict;
  if (pc && positive(pc.factor)) issues.push(`Kurs von ROIC (${pc.roic}) und Ergänzungsdatei (${pc.supplement}, Stand ${String(pc.quote_at??'').slice(0,10)}) weichen um Faktor ${pc.factor} ab, vermutlich Aktiensplit; Bewertung erst nach Abgleich beider Quellen.`);
  const hi = f['52w_high'];
  if (positive(f.price) && positive(hi) && f.price>hi*2) {
    issues.push('Aktueller Kurs liegt über dem Doppelten des gelieferten 52-Wochen-Hochs. Kursbasis oder Datenstand widersprüchlich.');
  }
  // Börsenwert = Kurs × Aktienzahl (normalizeMarketCap). Gegengeprüft wird die Aktienbasis, in dieser Reihenfolge:
  // 1. Anbieterwert, wenn Stichtag ≤ 120 Tage und gleiche Währung; 2. Aktienzahl im Jahresabschluss (≤ 550 Tage);
  // 3. älterer Anbieterwert, nur Größenordnung; 4. ohne jeden Vergleichswert nur Warnung.
  const neu = neueAktien(f); if (neu) issues.push(neu);
  // Aktienzahl von ROIC bei Hongkonger Notierungen (konzernaktien_hk_v1, seit 01.01.2027, P134).
  const ka = konzernaktienText(f.konzernaktien); if (ka.sperre) issues.push(ka.sperre); if (ka.hinweis) warnings.push(ka.hinweis);
  // Abschlüsse unter der früheren Notierung (boersenwechsel_v1, seit 02.01.2027, P109).
  const bw = boersenwechselText(f.fundament_notierung); if (bw) warnings.push(bw);
  // Großer Kauf oder Verkauf nach dem Stichtag (umbau_nach_abschluss_v1, seit 27.12.2026, P81).
  const umbau = umbauText(f.umbau); if (umbau) issues.push(umbau);
  // Marktdaten nach einem Split noch gemischt (split_markt_v1, seit 30.12.2026, P102).
  const split = splitMarktText(f.split_markt); if (split) issues.push(split);
  if (f.share_count_basis==='alle_gattungen'&&f.share_count_note) warnings.push(f.share_count_note+'.');
  if (positive(f.price) && positive(f.shares_out)) {
    const own = f.price*f.shares_out, prov = f.market_cap_provider, ann = f.annual_shares;
    const provOk = prov && positive(prov.value) && typeof prov.asof==='string' && Number.isFinite(Date.parse(prov.asof)) && Date.now()-Date.parse(prov.asof)<=MCAP_PROVIDER_MAX_AGE_DAYS*86400000 && prov.currency===f.currency;
    if (provOk) {
      // Bei allen Gattungen darf der Anbieterwert auch nur diese Gattung abbilden (ROIC-Börsenwert Henkel Vz.).
      const ratio = prov.value/own, ratioListed = positive(f.shares_out_listed_class) ? prov.value/(f.price*f.shares_out_listed_class) : null;
      if ((ratio<0.5 || ratio>2) && !(ratioListed!==null && ratioListed>=0.5 && ratioListed<=2)) issues.push('Börsenwert des Anbieters (Stichtag '+prov.asof+') passt nicht zu Kurs × Aktienzahl (Abweichung über Faktor 2). Aktienbasis ungeklärt.');
    } else if (ann && positive(ann.value) && decadeError(f.shares_out/(ann.unadjusted??ann.value))===null) {
      // Bestanden, wenn die Zahl mit oder ohne Split-Bereinigung passt (Yahoo bereinigt Abschlüsse teils rückwirkend).
      const ok=(v:number)=>positive(v)&&f.shares_out/v>=0.5&&f.shares_out/v<=2;
      if (!ok(ann.value)&&!ok(ann.unadjusted??ann.value)) issues.push('Aktienzahl passt nicht zum Jahresabschluss '+ann.end+' (Abweichung über Faktor 2'+(ann.split_factor&&ann.split_factor!==1?', auch nach Split-Bereinigung':'')+'). Aktienbasis ungeklärt.');
      else if (ann.split_factor&&ann.split_factor!==1&&ok(ann.value)&&!ok(ann.unadjusted??ann.value)) warnings.push('Jahresaktienzahl um Split nach dem Stichtag bereinigt (Faktor '+(+ann.split_factor.toPrecision(4))+').');
    } else if (prov && positive(prov.value)) {
      if (ann && positive(ann.value)) warnings.push('Jahresaktienzahl weicht um Faktor 10^'+decadeError(f.shares_out/(ann.unadjusted??ann.value))+' ab (Einheitenfehler der Quelle); Vergleich verworfen, geprüft gegen den Börsenwert des Anbieters.');
      // Kein belegter Jahresabschluss: dann bleibt der Anbieterwert der Prüfmaßstab, auch wenn er älter ist (offen statt falsch).
      // Steht der Börsenwert nachweislich in der Berichtswährung (PDD: 1.129 Mrd. Yuan), zählt er zum EZB-Kurs (seit 02.01.2027, P135).
      const roh = prov.value/own, um = positive(prov.kurs) ? roh*prov.kurs : null;
      const ratio = um!==null && um>=0.5 && um<=2 ? um : roh;
      // Die Währungskennung ist die Berichtswährung der ROIC-Zeile, nicht sicher die des Börsenwerts (Experian, Novartis:
      // Kennung USD, Wert passt zur Notierung). Deshalb nur Größenordnung (Faktor 2); Nordic-Werte in USD (~0,1) sperren weiter.
      if (ratio<0.5 || ratio>2) issues.push('Börsenwert des Anbieters (Stichtag '+(prov.asof??'unbekannt')+') passt nicht zu Kurs × Aktienzahl (Abweichung über Faktor 2), kein Jahresabschluss zur Gegenprüfung. Aktienbasis ungeklärt.');
      else warnings.push('Aktienzahl nur gegen älteren Anbieterwert geprüft (Stichtag '+(prov.asof??'unbekannt')+(prov.currency&&prov.currency!==f.currency?', Kennung '+prov.currency:'')+').');
    } else if (positive(f.market_cap) && f.market_cap_source!=='kurs_x_aktien') {
      const ratio = f.market_cap/own;
      if (ratio<0.5 || ratio>2) issues.push('Börsenwert passt nicht zu Kurs × Aktienzahl (Abweichung über Faktor 2). Stichtag/Aktienbasis ungeklärt.');
    } else warnings.push('Aktienzahl nicht gegengeprüft (kein aktueller Anbieterwert, kein passender Jahresabschluss).');
  }
  if (raw && incomeDate === null) issues.push('Berichtsperiode der Gewinnzahlen fehlt; Aktualität nicht belegt.');
  if(incomeDate!==null&&f.provider_latest_fiscal_end&&Date.parse(f.provider_latest_fiscal_end)-incomeDate>35*86400000)issues.push('Anbieter meldet ein neueres abgeschlossenes Geschäftsjahr als die verfügbaren Gewinnzahlen. Ersatzbericht noch ausstehend.');
  if (incomeDate !== null && Date.now()-incomeDate>460*86400000) issues.push('Jahresabschluss älter als 460 Tage; neuere Daten erforderlich.');
  const incomeCur = income ? (income.currency??income.reporting_currency) : null;
  if (f.report_fx_status) issues.push(f.report_fx_status+'.');
  else if (f.report_fx) {
    if (incomeCur && baseCur(incomeCur)!==baseCur(f.report_fx.from)) issues.push('Berichtswährung uneinheitlich: Gewinnbericht in '+incomeCur+', Finanzzeile in '+f.report_fx.from+'.');
    else warnings.push(f.report_fx_note+'.');
  } else if (f.report_einheit) {
    warnings.push('Abschluss in Pfund, Kurs in Pence: Einheit abgeglichen (1 Pfund = 100 Pence).');
    if (incomeCur && baseCur(incomeCur)!==baseCur(f.currency)) issues.push('Berichtswährung und Handelswährung unterscheiden sich; Umrechnung fehlt.');
  } else if (!f.annual_supplement_applied && incomeCur && baseCur(incomeCur)!==baseCur(f.currency)) issues.push('Berichtswährung und Handelswährung unterscheiden sich; Umrechnung fehlt.');
  if(f.annual_supplement_applied)warnings.push('Datierter Jahresblock ersetzt ältere Kennzahlen. Nicht belegter FCFF und Prognose-EPS bleiben leer.');
  return {blocked:issues.length>0, issues, warnings, income_period:incomeDate === null?null:new Date(incomeDate).toISOString().slice(0,10), enterprise_period:evDate === null?null:new Date(evDate).toISOString().slice(0,10)};
}

/** Bruttomarge über 100 % (bruttomarge_pruefung_v1, seit 23.12.2026, P54 Paket 4): Bruttogewinn über dem Umsatz ist rechnerisch
 *  unmöglich, meist weil Umsatz und Bruttogewinn verschieden abgegrenzt sind. Die Marge bleibt offen, kein Deckel bei 100 %.
 *  Negative Margen sind möglich (Herstellungskosten über dem Umsatz) und bleiben. Spielraum 0,01 Punkte für Rundung. */
export const BRUTTOMARGE_METHODE = 'bruttomarge_pruefung_v1', BRUTTOMARGE_MAX = 1.0001;
export function bruttomargePruefen(f: Record<string, any>): void {
  delete f.bruttomarge_offen;   // nur diese Prüfung setzt den Hinweis
  const v = f.gross_margin;
  if (typeof v !== 'number' || !Number.isFinite(v) || v <= BRUTTOMARGE_MAX) return;
  f.gross_margin = null;
  f.bruttomarge_offen = `Bruttomarge offen: Bruttogewinn über dem Umsatz (${(v * 100).toFixed(1).replace('.', ',')} %), rechnerisch unmöglich (${BRUTTOMARGE_METHODE})`;
}
