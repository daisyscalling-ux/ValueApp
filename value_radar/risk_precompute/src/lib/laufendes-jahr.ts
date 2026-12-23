// Laufendes Geschäftsjahr für die eigene Schätzung (laufendes_jahr_ist_rest_v1, seit 22.12.2026, P28, Entscheidung des
// Nutzers „Ist fest, Rest schätzen“): berichtete Quartale seit dem Jahresabschluss und die Vorjahresquartale des Rests.
// Quellen: Yahoo-Quartals-GuV (quartal_ist); fehlende Werte ergänzt ROIC (quartal_guv), gekennzeichnet und nur, wenn die
// Gegenprobe an überlappenden Quartalen besteht. Vorberechnete Prüfungen der Pipeline werden nicht übernommen, sondern hier
// neu gerechnet. Fehlt etwas, bleibt der Teil offen mit Grund; dann rechnet die Schätzung mit dem ganzen Jahr.
export const LAUFEND_METHOD = 'laufendes_jahr_ist_rest_v1';
export const QUARTAL_IST_METHODE = 'yahoo_quarterly_actuals_v1', QUARTAL_GUV_METHODE = 'roic_quartal_guv_v1';
/** Quartal gehört zu einem Platz im Jahr, wenn sein Stichtag höchstens 20 Tage vom erwarteten abweicht (52/53-Wochen-Jahre). */
export const PLATZ_TOLERANZ_TAGE = 20;
/** Stichtage von Yahoo und ROIC gelten bis 7 Tage Abstand als dasselbe Quartal. */
export const STICHTAG_TOLERANZ_TAGE = 7;
/** Gegenprobe je Feld: mindestens 2 gemeinsame Quartale, höchstens 1 über 2 % (Messung 22.12.2026: EBIT-Ausreißer meist ein
 *  einzelner Sonderposten). Gleich wie roic_quartal_guv.py. */
export const GEGENPROBE_TOLERANZ = 0.02, GEGENPROBE_MIN = 2, GEGENPROBE_AUSREISSER = 1;
/** Summe der vier Vorjahresquartale gegen den Jahresumsatz (wie UMSATZ_ABGLEICH). */
export const JAHRESSUMME_TOLERANZ = 0.03;
/** Jüngstes Quartal höchstens 200 Tage alt (wie die Gewinnüberraschungen), sonst fehlt ein neueres. */
export const QUARTAL_MAX_ALTER_TAGE = 200;
/** Aktienzahl des Quartals gilt, wenn sie höchstens 10 % vom Jahresabschluss oder von der aktuellen Aktienzahl abweicht. */
export const AKTIEN_TOLERANZ = 0.10;
/** Normalfall kurz nach dem Jahresabschluss, keine Datenlücke. */
export const NOCH_KEIN_QUARTAL = 'seit dem Jahresabschluss liegt noch kein Quartal vor';

type Row = Record<string, any>;
const DAY = 86400000;
const zahl = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const tag = (s: unknown): number | null => { const m = typeof s === 'string' && /^\d{4}-\d{2}-\d{2}/.test(s) ? Date.parse(s.slice(0, 10)) : NaN; return Number.isFinite(m) ? m / DAY : null; };
const FELDER = ['umsatz', 'ebit', 'gewinn'] as const;
type Feld = typeof FELDER[number];

export interface Quartal { ende: string; umsatz: number | null; ebit: number | null; gewinn: number | null; aktien: number | null; ausRoic: Feld[] }
export interface Laufend {
  method: typeof LAUFEND_METHOD;
  /** berichtete Quartale des laufenden Jahres, ältestes zuerst (1 bis 3). */
  quartale: Quartal[]; rest: number;
  ist: { umsatz: number; ebit: number; gewinn: number };
  /** Umsatz der Vorjahresquartale, die im laufenden Jahr noch fehlen: Basis für das Wachstum des Rests. */
  restVorjahr: { umsatz: number; marge: number | null };
  /** operative Marge der letzten vier Quartale; null, wenn ein EBIT fehlt. */
  margeVier: number | null;
  /** Aktien: Durchschnitt der berichteten Quartale und letzter Stand; null mit Hinweis, wenn nicht belegt. */
  aktien: { berichtet: number; zuletzt: number; quelle: string } | null;
  hinweise: string[];
}

const de = (v: number) => (Math.abs(v) >= 1e9 ? `${(v / 1e9).toLocaleString('de-DE', { maximumFractionDigits: 2 })} Mrd` : `${(v / 1e6).toLocaleString('de-DE', { maximumFractionDigits: 1 })} Mio`);
const deTag = (s: string) => s.split('-').reverse().join('.');

function yahooQuartale(b: Row | null | undefined, waehrung: string): (Quartal & { eps: number | null })[] {
  if (!b || b.method !== QUARTAL_IST_METHODE || !b.usable || b.currency !== waehrung || !Array.isArray(b.quartale)) return [];
  return b.quartale.filter((q: Row) => tag(q?.quarter_end) !== null).map((q: Row) => ({ ende: q.quarter_end.slice(0, 10), umsatz: zahl(q.revenue) && q.revenue > 0 ? q.revenue : null,
    ebit: zahl(q.ebit) ? q.ebit : null, gewinn: zahl(q.net_income_common) ? q.net_income_common : null, aktien: null, eps: zahl(q.eps_diluted) ? q.eps_diluted : null, ausRoic: [] }));
}

/** ROIC-Block prüfen: Methode, Notierung, ISIN, Währung, eindeutige Stichtage. */
export function roicQuartale(b: Row | null | undefined, symbol: unknown, waehrung: string): Quartal[] {
  const i = b?.inputIdentity;
  if (!b || b.method !== QUARTAL_GUV_METHODE || !b.usable || b.currency !== waehrung || !i || typeof symbol !== 'string' || i.listing_symbol !== symbol
    || !i.isin || i.isin !== i.roic_isin || i.currency !== waehrung || typeof b.sha256 !== 'string' || !Array.isArray(b.quartale)) return [];
  const q: Quartal[] = b.quartale.filter((x: Row) => tag(x?.quarter_end) !== null).map((x: Row) => ({ ende: x.quarter_end.slice(0, 10), umsatz: zahl(x.revenue) && x.revenue > 0 ? x.revenue : null,
    ebit: zahl(x.ebit) ? x.ebit : null, gewinn: zahl(x.net_income) ? x.net_income : null, aktien: zahl(x.weighted_shares) && x.weighted_shares > 0 ? x.weighted_shares : null, ausRoic: [] }));
  return new Set(q.map((x) => x.ende)).size === q.length ? q : [];
}

const gleich = (a: string, b: string) => Math.abs(tag(a)! - tag(b)!) <= STICHTAG_TOLERANZ_TAGE;

/** Yahoo-Quartale, fehlende Werte und ganze Quartale aus ROIC ergänzt. Vorhandene Yahoo-Werte bleiben immer. */
export function quartaleErgaenzt(quelle: Row, waehrung: string): (Quartal & { eps?: number | null })[] {
  const y = yahooQuartale(quelle.quartal_ist, waehrung), r = roicQuartale(quelle.quartal_guv, quelle.symbol, waehrung);
  const paare = r.flatMap((x) => { const t = y.filter((z) => gleich(z.ende, x.ende)); return t.length === 1 ? [[x, t[0]] as const] : []; });
  const ok = Object.fromEntries(FELDER.map((f) => {
    const abw = paare.flatMap(([x, z]) => (x[f] !== null && z[f] !== null && z[f] !== 0 ? [Math.abs(x[f]! / z[f]! - 1)] : []));
    return [f, abw.length >= GEGENPROBE_MIN && abw.filter((v) => v > GEGENPROBE_TOLERANZ).length <= GEGENPROBE_AUSREISSER];
  })) as Record<Feld, boolean>;
  const out: (Quartal & { eps?: number | null })[] = y.map((z) => {
    const x = paare.find(([, t]) => t === z)?.[0];
    if (!x) return z;
    const felder = FELDER.filter((f) => z[f] === null && x[f] !== null && ok[f]);
    return { ...z, ...Object.fromEntries(felder.map((f) => [f, x[f]])), aktien: x.aktien, ausRoic: felder };
  });
  // Ein ganzes Quartal kommt nur dazu, wenn alle drei Felder die Gegenprobe bestehen.
  if (FELDER.every((f) => ok[f])) for (const x of r) if (!y.some((z) => gleich(z.ende, x.ende))) out.push({ ...x, ausRoic: FELDER.filter((f) => x[f] !== null) });
  return out.sort((a, b) => a.ende.localeCompare(b.ende));
}

export function laufendesJahr(quelle: Row, ist: { ende: string; umsatz: number; aktien: number }, waehrung: string, now = Date.now()): { laufend: Laufend | null; grund: string | null } {
  const nein = (grund: string) => ({ laufend: null, grund });
  const qs = quartaleErgaenzt(quelle, waehrung), fe = tag(ist.ende)!;
  if (!qs.length) return nein(quelle.quartal_ist?.usable && quelle.quartal_ist.currency !== waehrung ? `Währungskonflikt: Quartale in ${quelle.quartal_ist.currency ?? 'unbekannter Währung'}, Abschluss in ${waehrung}` : 'keine Quartalszahlen (z. B. Halbjahresberichter)');
  const neu = qs.filter((q) => tag(q.ende)! - fe > PLATZ_TOLERANZ_TAGE);
  if (!neu.length) return nein(NOCH_KEIN_QUARTAL);
  const platz = (i: number) => {
    const c = qs.map((q) => ({ q, d: Math.abs(tag(q.ende)! - fe - 91.31 * i) })).filter((x) => x.d <= PLATZ_TOLERANZ_TAGE).sort((a, b) => a.d - b.d);
    return c[0]?.q ?? null;
  };
  const n = neu.length, jahr = [1, 2, 3, 4].map(platz), vorjahr = [-3, -2, -1, 0].map(platz);
  if (n >= 4 && jahr[3]) return nein('alle vier Quartale sind berichtet, der Jahresabschluss fehlt noch');
  if (n > 3 || jahr.slice(0, n).some((q) => !q)) return nein('Quartale seit dem Jahresabschluss sind lückenhaft');
  const da = jahr.slice(0, n) as (Quartal & { eps?: number | null })[], alt = vorjahr.slice(n);
  if ((now / DAY) - tag(da[n - 1].ende)! > QUARTAL_MAX_ALTER_TAGE) return nein(`jüngstes Quartal zum ${deTag(da[n - 1].ende)} älter als ${QUARTAL_MAX_ALTER_TAGE} Tage`);
  if (da.some((q) => q.umsatz === null || q.ebit === null || q.gewinn === null)) return nein(`Umsatz, EBIT oder Gewinn fehlt für das Quartal zum ${deTag(da.find((q) => q.umsatz === null || q.ebit === null || q.gewinn === null)!.ende)}`);
  if (alt.some((q) => !q || q.umsatz === null)) return nein('Umsatz der Vorjahresquartale fehlt');
  const hinweise: string[] = [];
  if (vorjahr.every((q) => q && q.umsatz !== null)) {
    const abw = vorjahr.reduce((s, q) => s + q!.umsatz!, 0) / ist.umsatz - 1;
    if (Math.abs(abw) > JAHRESSUMME_TOLERANZ) return nein(`Vorjahresquartale passen nicht zum Jahresumsatz (${abw > 0 ? '+' : ''}${(abw * 100).toLocaleString('de-DE', { maximumFractionDigits: 1 })} %)`);
  } else hinweise.push('Summe der Vorjahresquartale gegen den Jahresumsatz nicht prüfbar (Quartal fehlt).');
  const rest = alt as Quartal[], vier = [...rest, ...da], summe = (l: Quartal[], f: Feld) => l.reduce((s, q) => s + q[f]!, 0);
  const marge = (l: Quartal[]) => (l.every((q) => q.ebit !== null) ? summe(l, 'ebit') / summe(l, 'umsatz') : null);
  if (vier.some((q) => q.ausRoic.length)) hinweise.push(`Aus ROIC ergänzt: ${vier.filter((q) => q.ausRoic.length).map((q) => `Quartal zum ${deTag(q.ende)} (${q.ausRoic.map((f) => ({ umsatz: 'Umsatz', ebit: 'EBIT', gewinn: 'Gewinn' }[f])).join(', ')})`).join('; ')}. Gleiche ISIN, Gegenprobe an gemeinsamen Quartalen bestanden.`);
  const gemeldet = tag(quelle.quartal_konsens?.last_quarter_end);
  if (gemeldet !== null && gemeldet - tag(da[n - 1].ende)! > 45) hinweise.push(`Laut Yahoo ist schon das Quartal zum ${deTag(quelle.quartal_konsens.last_quarter_end.slice(0, 10))} berichtet; die Zahlen fehlen noch und zählen hier zum Rest.`);
  // Aktienzahl je Quartal: ROIC, sonst Gewinn ÷ EPS (ab 0,20 je Aktie, darunter verzerrt die Rundung).
  const stueck = da.map((q) => q.aktien ?? (zahl(q.eps) && Math.abs(q.eps) >= 0.2 && q.gewinn! / q.eps > 0 ? q.gewinn! / q.eps : null));
  const zuletzt = stueck[n - 1], heute = quelle.aktien_aktuell, nah = (a: number, b: unknown) => zahl(b) && b > 0 && Math.abs(a / b - 1) <= AKTIEN_TOLERANZ;
  let aktien: Laufend['aktien'] = null;
  if (zuletzt === null) hinweise.push('Aktienzahl des letzten Quartals fehlt; es gilt die des Jahresabschlusses.');
  else if (nah(zuletzt, ist.aktien) || nah(zuletzt, heute)) {
    const berichtet = stueck.every((s) => s !== null && nah(s, zuletzt)) ? stueck.reduce<number>((s, v) => s + v!, 0) / n : zuletzt;
    aktien = { berichtet, zuletzt, quelle: da[n - 1].aktien !== null ? 'ROIC, verwässert' : 'Gewinn ÷ EPS' };
    if (!nah(zuletzt, ist.aktien)) hinweise.push(`Aktienzahl im letzten Quartal ${de(zuletzt)}, im Jahresabschluss ${de(ist.aktien)}. Es gilt die des Quartals, bestätigt durch die aktuelle Aktienzahl.`);
  } else hinweise.push(`Aktienzahl unklar: letztes Quartal ${de(zuletzt)}, Jahresabschluss ${de(ist.aktien)}${zahl(heute) ? `, aktuell ${de(heute)}` : ''}. Es gilt der Jahresabschluss; bei neuen Aktien wäre der Gewinn je Aktie zu hoch.`);
  return { grund: null, laufend: { method: LAUFEND_METHOD, quartale: da.map(({ ende, umsatz, ebit, gewinn, aktien: s, ausRoic }) => ({ ende, umsatz, ebit, gewinn, aktien: s, ausRoic })), rest: 4 - n,
    ist: { umsatz: summe(da, 'umsatz'), ebit: summe(da, 'ebit'), gewinn: summe(da, 'gewinn') }, restVorjahr: { umsatz: summe(rest, 'umsatz'), marge: marge(rest) }, margeVier: marge(vier), aktien, hinweise } };
}

/** Firma seit dem Abschluss umgebaut (seit 22.12.2026, P46): Aktienzahl des jüngsten ROIC-Quartals und die aktuelle liegen
 *  beide in dieselbe Richtung mehr als 25 % neben dem Abschluss und passen zueinander (±15 %). Zwei Belege sind nötig, weil
 *  eine Zahl allein auch eine einzelne Aktiengattung (Porsche SE) oder ein veraltetes Quartal sein kann. */
export const UMBAU_ABWEICHUNG = 0.25, UMBAU_EINIG = 0.15;
export function aktienbasisUeberholt(quelle: Row, ist: { ende: string; aktien: number }, waehrung: string): string | null {
  const q = roicQuartale(quelle.quartal_guv, quelle.symbol, waehrung).filter((x) => x.aktien !== null && tag(x.ende)! > tag(ist.ende)!).sort((a, b) => b.ende.localeCompare(a.ende))[0];
  const heute = quelle.aktien_aktuell, weit = (v: number) => v / ist.aktien > 1 + UMBAU_ABWEICHUNG || v / ist.aktien < 1 / (1 + UMBAU_ABWEICHUNG);
  if (!q || !zahl(heute) || heute <= 0 || !weit(q.aktien!) || !weit(heute) || Math.abs(q.aktien! / heute - 1) > UMBAU_EINIG) return null;
  return `Aktienbasis hat sich seit dem Jahresabschluss geändert: ${de(ist.aktien)} im Abschluss, ${de(q.aktien!)} im Quartal zum ${deTag(q.ende)}, ${de(heute)} heute (z. B. Abspaltung, Fusion oder Aktienzusammenlegung). Der Abschluss beschreibt die heutige Firma nicht`;
}
