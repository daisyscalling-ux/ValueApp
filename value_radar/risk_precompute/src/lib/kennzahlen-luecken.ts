// Lücken der Kennzahlen-Tabelle füllen (kennzahlen_luecken_v1, seit 27.12.2026, P85, Wunsch des Nutzers). Nur Anzeige: Fair Value,
// Score und Risikoscore lesen diese Werte nicht. Jeder Ersatz ist gekennzeichnet; vorhandene Werte werden nie überschrieben.
// 1. FCFF in Jahren mit Verlust vor Steuern oder Steuerertrag: ROIC liefert dort nichts, weil ein Steuersatz fehlt. ROICs Formel ist
//    operativer Cashflow + Zinsaufwand × (1 − Steuersatz) − Investitionen (gemessen am 27.12.2026: 2.936 von 2.938 Jahren ≤ 0,1 %).
//    Ohne Steuerlast gibt es keine Steuerersparnis aus Zinsen, der Steuersatz ist dort 0. Verzerrung: Wer Verluste später
//    verrechnet, hat einen etwas niedrigeren FCFF; der Fehler ist höchstens Zinsaufwand × Steuersatz.
// 2. Operativer CF − Capex: fehlende Jahre der SEC-Zeile aus der Yahoo-Jahresreihe, nur wenn beide Quellen in mindestens zwei
//    gemeinsamen Jahren übereinstimmen.
// 3. Spalte „Heute“: Umsatz, Gewinn und EPS der letzten vier Quartale, nur wenn die Quartale des Abschlussjahres den Abschluss treffen.
// 4. „Heute“ aus ROIC-Quartalen allein (heute_roic_v1, seit 28.12.2026, P96, Entscheidung des Nutzers): nur wenn 3. nichts ergibt und die
//    ROIC-Quartale des Abschlussjahres Umsatz und Gewinn des Abschlusses treffen. EPS = Summe der gemeldeten Quartals-EPS, nicht Gewinn ÷
//    Aktien: ROICs Gewinn enthält Vorzugsdividenden (Public Storage 11 %, Citigroup 6,5 % zu hoch).
import { quartaleErgaenzt, roicQuartale, QUARTAL_MAX_ALTER_TAGE } from './laufendes-jahr';

export const FCFF_ABGLEICH = 0.01;
export const OCF_ABGLEICH = 0.01;
export const OCF_MIN_JAHRE = 2;
/** Quartalssumme gegen Abschluss: Umsatz 3 %, Gewinn und gewichtete Aktien 5 % (Grenzen wie vier_quartale_v1). */
export const HEUTE_UMSATZ = 0.03;
export const HEUTE_GEWINN = 0.05;
export const HEUTE_ROIC_METHODE = 'heute_roic_v1';
/** Summe der vier Quartals-EPS gegen das EPS des Abschlusses. */
export const HEUTE_EPS = 0.05;
type Row = Record<string, any>;
const zahl = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const wert = (r: Row | undefined, k: string): number | null => { const x = r?.[k] ?? r?.fields?.[k]; const v = x && typeof x === 'object' ? x.value : x; return zahl(v) ? v : null; };
const zeilen = (b: unknown): Row[] => { const x = (b as Row)?.data ?? b; return Array.isArray(x) ? x.filter((r) => r && typeof r === 'object') : []; };
const tage = (a: string, b: string) => Math.abs(Date.parse(a) - Date.parse(b)) / 864e5;
const deTag = (s: string) => s.split('-').reverse().join('.');
const de = (v: number, d = 1) => v.toLocaleString('de-DE', { minimumFractionDigits: d, maximumFractionDigits: d });

export interface FcffJahr { jahr: number; ende: string; waehrung: string; wert: number; grund: 'verlust' | 'steuerertrag'; }
/** Abgeleiteter FCFF je Geschäftsjahr aus ROIC-GuV und -Cashflow (Berichtswährung). ev: Jahreszeilen mit ROICs eigenem FCFF als Gegenprobe. */
export function fcffAbleiten(raw: { enterprise_value?: unknown; income?: unknown; cashflow?: unknown }): FcffJahr[] {
  const nachEnde = (b: unknown) => new Map(zeilen(b).filter((r) => (r.period_type ?? 'annual') === 'annual' && /^\d{4}-\d{2}-\d{2}/.test(String(r.period_end_date))).map((r) => [String(r.period_end_date).slice(0, 10), r]));
  const guv = nachEnde(raw.income), cf = nachEnde(raw.cashflow), out: FcffJahr[] = [];
  for (const [ende, e] of nachEnde(raw.enterprise_value)) {
    const g = guv.get(ende), c = cf.get(ende);
    if (!g || !c || !zahl(e.fiscal_year) || !e.currency || g.currency !== e.currency || c.currency !== e.currency) continue;
    const ocf = wert(c, 'cf_cash_from_oper'), capex = wert(c, 'cf_cap_expenditures'), zins = wert(g, 'is_int_expense'), vorSteuer = wert(g, 'is_pretax_income'), steuer = wert(g, 'is_inc_tax_exp');
    // Capex 0 heißt bei ROIC meist: unter „sonstige Investitionen“ gebucht (fcf_capex_nachweis_v1), also offen.
    if (ocf === null || capex === null || capex >= 0 || zins === null || zins < 0 || vorSteuer === null) continue;
    const roic = wert(e, 'ttm_free_cash_flow_firm');
    if (roic !== null) {
      // Trifft die Formel ein von ROIC geliefertes Jahr nicht, gilt sie für diesen Titel nicht.
      if (vorSteuer > 0 && steuer !== null && steuer >= 0 && steuer <= vorSteuer && Math.abs(ocf + zins * (1 - steuer / vorSteuer) + capex - roic) > FCFF_ABGLEICH * Math.max(Math.abs(roic), Math.abs(ocf))) return [];
      continue;
    }
    if (vorSteuer <= 0 || (steuer !== null && steuer < 0)) out.push({ jahr: e.fiscal_year, ende, waehrung: e.currency, wert: ocf + zins + capex, grund: vorSteuer <= 0 ? 'verlust' : 'steuerertrag' });
  }
  return out.sort((a, b) => a.jahr - b.jahr);
}
/** Jahre ohne FCFF, für die GuV oder Cashflow gar nicht geladen sind (das Bundle holt nur drei Jahre). */
export function abschlussFehlt(raw: { enterprise_value?: unknown; income?: unknown; cashflow?: unknown }, ab: number): boolean {
  const da = (b: unknown) => new Set(zeilen(b).map((r) => String(r.period_end_date).slice(0, 10))), g = da(raw.income), c = da(raw.cashflow);
  return zeilen(raw.enterprise_value).some((e) => (e.period_type ?? 'annual') === 'annual' && zahl(e.fiscal_year) && e.fiscal_year >= ab && wert(e, 'ttm_free_cash_flow_firm') === null
    && !(g.has(String(e.period_end_date).slice(0, 10)) && c.has(String(e.period_end_date).slice(0, 10))));
}

/** Fehlende Jahre der Zeile „Operativer CF − Capex“ aus Yahoo. ocf: Zeile in Anzeigewährung, faktor: Berichts- → Anzeigewährung. */
export function ocfErgaenzen(jahre: { jahr: number; ende: string }[], ocf: (number | null)[], quelle: Row | null | undefined, waehrung: string, faktor: number): Map<number, number> {
  const h = quelle?.cash_history, out = new Map<number, number>();
  if (h?.method !== 'yahoo_annual_cash_history_v1' || !Array.isArray(h.annuals)) return out;
  const y = (ende: string) => { const r = h.annuals.find((a: Row) => typeof a?.end === 'string' && tage(a.end, ende) <= 35), f = r?.fields;
    return r?.currency === waehrung && (r.capex_derivation === 'reported_total' || r.capex_derivation === 'capex_bericht_v1') && zahl(f?.operating_cashflow) && zahl(f?.capex) && f.capex > 0 ? (f.operating_cashflow - f.capex) * faktor : null; };
  let gleich = 0;
  for (const [i, j] of jahre.entries()) { const a = ocf[i], b = j.ende ? y(j.ende) : null; if (a === null || b === null) continue;
    if (Math.abs(a - b) > OCF_ABGLEICH * Math.max(Math.abs(a), Math.abs(b))) return new Map(); gleich++; }
  if (gleich < OCF_MIN_JAHRE) return out;
  for (const [i, j] of jahre.entries()) if (ocf[i] === null && j.ende) { const b = y(j.ende); if (b !== null) out.set(j.jahr, b); }
  return out;
}

/** quelle: nur bei Ersatz gesetzt; epsGrund: warum das EPS offen ist. */
export interface Heute { bis: string; waehrung: string; umsatz: number; gewinn: number; eps: number | null; quelle?: typeof HEUTE_ROIC_METHODE; epsGrund?: string }
/** Umsatz, Gewinn und EPS der letzten vier Quartale (Berichtswährung) oder ein Grund. quelle: geprüfte Ergänzungsdatei. */
export function heuteWerte(quelle: Row | null | undefined, now = Date.now()): { heute: Heute | null; grund: string } {
  const eigen = heuteAus(quelle, false, now);
  if (eigen.heute || !quelle?.quartal_guv) return eigen;
  const roic = heuteAus(quelle, true, now);
  return roic.heute ? roic : eigen;   // der Grund bleibt der des Hauptwegs
}
function heuteAus(quelle: Row | null | undefined, nurRoic: boolean, now: number): { heute: Heute | null; grund: string } {
  const nein = (grund: string) => ({ heute: null, grund }), a = quelle?.annual, f = a?.fields;
  if (!quelle || typeof a?.end !== 'string' || !a.currency || !zahl(f?.revenue) || f.revenue <= 0 || !zahl(f.net_income)) return nein('geprüfter Jahresabschluss fehlt');
  const qs = nurRoic ? roicQuartale(quelle.quartal_guv, quelle.symbol, a.currency).sort((x, y) => x.ende.localeCompare(y.ende)) : quartaleErgaenzt(quelle, a.currency), letzte = qs.at(-1);
  if (!letzte) return nein('keine Quartalszahlen');
  const kette = (bis: string) => { const i = qs.findIndex((q) => tage(q.ende, bis) <= 20); if (i < 3) return null; const v = qs.slice(i - 3, i + 1);
    return v.every((q, k) => q.umsatz !== null && q.gewinn !== null && (!k || (tage(q.ende, v[k - 1].ende) >= 75 && tage(q.ende, v[k - 1].ende) <= 110))) ? v : null; };
  if ((now - Date.parse(letzte.ende)) / 864e5 > QUARTAL_MAX_ALTER_TAGE) return nein(`jüngstes Quartal zum ${deTag(letzte.ende)} zu alt`);
  if (Date.parse(letzte.ende) - Date.parse(a.end) < 20 * 864e5) return nein('seit dem Jahresabschluss ist kein Quartal berichtet');
  const vier = kette(letzte.ende), jahr = kette(a.end);
  if (!vier || !jahr) return nein('Quartale lückenhaft');
  const summe = (v: typeof vier, k: 'umsatz' | 'gewinn') => v.reduce((s, q) => s + q[k]!, 0);
  if (Math.abs(summe(jahr, 'umsatz') / f.revenue - 1) > HEUTE_UMSATZ) return nein('Quartale passen nicht zum Jahresumsatz');
  if (Math.abs(summe(jahr, 'gewinn') - f.net_income) > HEUTE_GEWINN * Math.abs(f.net_income)) return nein('Quartale passen nicht zum Jahresgewinn');
  const schnitt = (v: typeof vier) => v.every((q) => zahl(q.aktien) && q.aktien > 0) ? v.reduce((s, q) => s + q.aktien!, 0) / 4 : null;
  const n = schnitt(vier), n0 = schnitt(jahr), gewinn = summe(vier, 'gewinn');
  // Gemeldete Quartals-EPS von ROIC (nur aus dem geprüften Block).
  const geprueft = roicQuartale(quelle.quartal_guv, quelle.symbol, a.currency).length ? (quelle.quartal_guv.quartale as Row[]) : [];
  const je = (ende: string) => geprueft.find((q) => typeof q?.quarter_end === 'string' && tage(q.quarter_end.slice(0, 10), ende) <= 7)?.eps_diluted;
  const epsSumme = (v: typeof vier) => v.every((q) => zahl(je(q.ende))) ? v.reduce((s, q) => s + je(q.ende), 0) : null;
  if (nurRoic) {
    const e = epsSumme(vier), e0 = epsSumme(jahr), passt = e !== null && e0 !== null && zahl(f.eps_trailing) && f.eps_trailing !== 0 && Math.abs(e0 / f.eps_trailing - 1) <= HEUTE_EPS;
    return { heute: { bis: letzte.ende, waehrung: a.currency, umsatz: summe(vier, 'umsatz'), gewinn, eps: passt ? e : null, quelle: HEUTE_ROIC_METHODE,
      ...(passt ? {} : { epsGrund: e === null || e0 === null ? 'Gewinn je Aktie der Quartale fehlt bei ROIC' : !zahl(f.eps_trailing) || f.eps_trailing === 0 ? 'Gewinn je Aktie des Abschlusses fehlt' : 'Quartale passen nicht zum Gewinn je Aktie des Abschlusses' }) }, grund: '' };
  }
  // Aktienbasis nur mit Beleg: Die Quartale des Abschlussjahres müssen die gewichtete Aktienzahl des Abschlusses treffen (Split, ADR).
  const eps = n !== null && n0 !== null && zahl(f.weighted_shares) && f.weighted_shares > 0 && Math.abs(n0 / f.weighted_shares - 1) <= HEUTE_GEWINN ? gewinn / n : null;
  // Seit 28.12.2026 (P96): widersprechen die gemeldeten Quartals-EPS (Vorzugsdividenden, falsche Aktienzahl), bleibt das EPS offen.
  const e = epsSumme(vier), streit = eps !== null && e !== null && Math.abs(eps - e) > HEUTE_EPS * Math.abs(e);
  return { heute: { bis: letzte.ende, waehrung: a.currency, umsatz: summe(vier, 'umsatz'), gewinn, eps: streit ? null : eps,
    ...(streit ? { epsGrund: 'Gewinn ÷ Aktien widerspricht den gemeldeten Quartalswerten' } : {}) }, grund: '' };
}

/** Sätze unter der Tabelle: warum Zellen je Aktie offen bleiben. jahre: gezeigte Geschäftsjahre. */
export function offeneGruende(jahre: { jahr: number; eps: number | null; kgv: number | null; kbv: number | null; kurs: number | null }[]): string[] {
  const liste = (f: (j: (typeof jahre)[number]) => boolean) => jahre.filter(f).map((j) => j.jahr).join(', '), out: string[] = [];
  const verlust = liste((j) => j.kgv === null && j.eps !== null && j.eps <= 0), kurs = liste((j) => j.kurs === null);
  if (verlust) out.push(`KGV und Graham-Zahl GJ ${verlust} offen: Verlust, ein KGV ist dann nicht sinnvoll.`);
  if (kurs) out.push(`KBV und Dividendenrendite GJ ${kurs} offen: Für das Geschäftsjahresende liegt kein Kurs vor (z. B. vor der Erstnotierung).`);
  return out;
}
/** Hinweis, wenn das KGV aus dem Abschluss deutlich vom KGV der letzten vier Quartale abweicht. */
export function kgvHinweis(h: Heute | null, kgv: number | null, kurs: number | null): string {
  if (!h?.eps || h.eps <= 0 || !zahl(kgv) || !zahl(kurs) || kurs <= 0) return '';
  const neu = kurs / h.eps; return Math.abs(neu / kgv - 1) > 0.1 ? `KGV heute (${de(kgv)}) rechnet mit dem letzten Jahresabschluss. Mit dem Gewinn der letzten vier Quartale wäre es ${de(neu)}.` : '';
}
