// Fair Value auf Basis der letzten vier Quartale (vier_quartale_v1, seit 24.12.2026, P60, Entscheidung des Nutzers, Variante D).
// Anlass: Am 23.12.2026 war der Abschluss bei 912 Titeln 273 bis 363 Tage alt; der Gewinn der letzten vier Quartale lag bei 587
// von 884 Titeln mehr als 10 % daneben. Umsatz, EBIT, EBITDA, Gewinn, EPS, Margen und ROE wechseln nur gemeinsam. Werden sie nicht
// alle geprüft, bleibt der Jahresabschluss: Nur den Umsatz umzustellen mischt Zeiträume (LNG +43 %). Bilanz, freier Cashflow
// und Wachstum bleiben Jahreswerte. Zykliker bleiben beim Jahresabschluss, ihre Quartale zeigen den Zyklus, nicht das Niveau.
import { laufendesJahr, quartaleErgaenzt, PLATZ_TOLERANZ_TAGE } from './laufendes-jahr';

export const VIER_QUARTALE_METHODE = 'vier_quartale_v1';
/** Summe der vier Vorjahresquartale gegen den Abschluss: Umsatz prüft laufendesJahr (3 %), EBIT und Gewinn 5 %. */
export const VQ_ABGLEICH = 0.05;
/** Ändert sich der Gewinn um mehr als 25 %, muss das EBIT ihn tragen (Abstand höchstens 25 Prozentpunkte): sonst Einmaleffekt. */
export const VQ_GEWINN_OHNE_EBIT = 0.25;
/** Kein Quartal mit negativer EBIT-Marge oder mehr als dem Doppelten des Medians der vier. */
export const VQ_MARGE_AUSREISSER = 2;
/** Fair Value gegen alle eigenen Methoden: ab 1 % bleibt der Jahresabschluss (beide Richtungen). */
export const VQ_GEGENLAUF = 0.01;

type Row = Record<string, any>;
const zahl = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const deTag = (s: string) => s.split('-').reverse().join('.');
export interface FvBasis {
  methode: typeof VIER_QUARTALE_METHODE; angewandt: boolean; grund: string | null;
  /** Stichtag des Abschlusses, des jüngsten Quartals und Zahl der neuen Quartale. */
  jahresabschluss: string | null; bis: string | null; neue_quartale: number | null;
  /** Veränderung der vier Quartale gegen den Abschluss (0,1 = +10 %). */
  umsatz: number | null; ebit: number | null; gewinn: number | null; ausRoic: boolean;
  /** Fair Value der anderen Grundlage, wenn beide gerechnet wurden (Handelswährung). */
  fv_jahresabschluss: number | null; fv_vier_quartale: number | null;
}

/** Geprüfte Werte der letzten vier Quartale oder ein Grund. f: Fund nach Abschluss und Währungsumrechnung; er bleibt unverändert.
 *  quelle: Ergänzungsdatei (annual, quartal_ist, quartal_guv, quartal_konsens, symbol, aktien_aktuell). epsBerichtet: EPS nicht bereinigt. */
export function vierQuartale(f: Row, quelle: Row | null | undefined, epsBerichtet: boolean, now = Date.now()): { basis: FvBasis; werte: Row | null } {
  const a = quelle?.annual, x = a?.fields;
  const basis: FvBasis = { methode: VIER_QUARTALE_METHODE, angewandt: false, grund: null, jahresabschluss: typeof a?.end === 'string' ? a.end : null, bis: null, neue_quartale: null,
    umsatz: null, ebit: null, gewinn: null, ausRoic: false, fv_jahresabschluss: null, fv_vier_quartale: null };
  const nein = (grund: string) => ({ basis: { ...basis, grund }, werte: null });
  if (!quelle || !f.annual_supplement_applied || !x || f.supplement_annual_end !== a.end) return nein('kein geprüfter Jahresabschluss als Grundlage');
  if (!zahl(x.revenue) || x.revenue <= 0 || !zahl(x.weighted_shares) || x.weighted_shares <= 0) return nein('Umsatz oder Aktienzahl des Abschlusses fehlt');
  const { laufend: l, grund } = laufendesJahr(quelle, { ende: a.end, umsatz: x.revenue, aktien: x.weighted_shares }, a.currency, now);
  if (!l) return nein(grund!);
  const n = l.quartale.length, qs = quartaleErgaenzt(quelle, a.currency) as Row[], fe = Date.parse(a.end) / 864e5;
  const platz = (i: number): Row | undefined => qs.map((q) => ({ q, d: Math.abs(Date.parse(q.ende) / 864e5 - fe - 91.31 * i) })).filter((z) => z.d <= PLATZ_TOLERANZ_TAGE).sort((u, v) => u.d - v.d)[0]?.q;
  const vorjahr = [-3, -2, -1, 0].map(platz), vier = [...vorjahr.slice(n), ...Array.from({ length: n }, (_, i) => platz(i + 1))];
  basis.bis = l.quartale[n - 1].ende; basis.neue_quartale = n;
  if ([...vorjahr, ...vier].some((q) => !q || !zahl(q.umsatz) || !zahl(q.ebit) || !zahl(q.gewinn))) return nein('Umsatz, EBIT oder Gewinn fehlt in einem der Vorjahresquartale');
  basis.ausRoic = vier.some((q) => q!.ausRoic?.length > 0);
  const summe = (qq: (Row | undefined)[], k: string) => qq.reduce((s, q) => s + q![k], 0);
  for (const [k, jahr, name] of [['ebit', x.ebit, 'EBIT'], ['gewinn', x.net_income, 'Gewinn']] as const)
    if (!zahl(jahr) || jahr === 0 || Math.abs(summe(vorjahr, k) / jahr - 1) > VQ_ABGLEICH) return nein(`${name} der Vorjahresquartale passt nicht zum Jahresabschluss`);
  if (!l.aktien) return nein('Aktienzahl des letzten Quartals nicht belegt');
  const rel = (neu: number, alt: number) => (neu - alt) / Math.abs(alt);
  const rev = summe(vier, 'umsatz'), ebit = summe(vier, 'ebit'), ni = summe(vier, 'gewinn');
  basis.umsatz = rel(rev, x.revenue); basis.ebit = rel(ebit, x.ebit); basis.gewinn = rel(ni, x.net_income);
  if (Math.abs(basis.gewinn) > VQ_GEWINN_OHNE_EBIT && Math.abs(basis.gewinn - basis.ebit) > VQ_GEWINN_OHNE_EBIT) return nein('Gewinnänderung nicht vom EBIT getragen (möglicher Einmaleffekt)');
  const m = vier.map((q) => q!.ebit / q!.umsatz).sort((u, v) => u - v), mitte = (m[1] + m[2]) / 2;
  if (mitte > 0 && (m[3] > VQ_MARGE_AUSREISSER * mitte || m[0] < 0)) return nein('ein Quartal sticht bei der EBIT-Marge heraus (möglicher Einmaleffekt)');
  if (!epsBerichtet) return nein('Gewinn je Aktie des Abschlusses ist schon bereinigt');
  const kR = rev / x.revenue, kE = ebit / x.ebit, kN = ni / x.net_income, w: Row = {};
  if (zahl(f.revenue)) w.revenue = f.revenue * kR;
  // EBITDA: neues EBIT plus Abschreibungen des Abschlusses.
  if (zahl(f.ebitda) && zahl(f.ebit)) w.ebitda = f.ebitda + f.ebit * (kE - 1);
  if (zahl(f.ebit)) w.ebit = f.ebit * kE;
  if (zahl(f.net_income)) w.net_income = f.net_income * kN;
  if (zahl(f.operating_margin)) w.operating_margin = f.operating_margin * kE / kR;
  if (zahl(f.profit_margin)) w.profit_margin = f.profit_margin * kN / kR;
  if (zahl(f.roe)) w.roe = f.roe * kN;
  if (zahl(f.eps_trailing)) w.eps_trailing = f.eps_trailing * kN * x.weighted_shares / l.aktien.zuletzt;
  const ebitda = w.ebitda ?? f.ebitda;
  if (zahl(f.net_debt) && zahl(ebitda) && ebitda > 0) w.net_debt_ebitda = f.net_debt / ebitda;
  w.eps_trailing_basis = `Letzte vier Quartale bis ${deTag(basis.bis!)}, aus dem Jahresabschluss ${deTag(a.end)} fortgeschrieben`;
  return { basis: { ...basis, angewandt: true }, werte: w };
}

/** Läuft der Fair Value gegen alle eigenen Methoden? Ursache ist die Gewichtung von Ausreißern (bekannte Grenze, P63): Eine Methode
 *  zählt wieder oder nicht mehr, sobald sie sich dem Kurs nähert. Verglichen werden die in beiden Rechnungen vorhandenen Methoden. */
export function gegenlauf(jahr: { fair_value: number | null; method_values?: Record<string, number> | null }, neu: { fair_value: number | null; method_values?: Record<string, number> | null }): boolean {
  const a = jahr.fair_value, b = neu.fair_value;
  const va = jahr.method_values ?? {}, vb = neu.method_values ?? {}, ks = Object.keys(va).filter((k) => k !== 'analyst' && zahl(va[k]) && zahl(vb[k]));
  const nieTiefer = ks.every((k) => vb[k] >= va[k] * 0.999), nieHoeher = ks.every((k) => vb[k] <= va[k] * 1.001);
  // Offen gegen vorhanden: Ein Fair Value darf nicht erst durch fallende Methoden entstehen (ZEAL.CO: Gewinn −52 %, danach „kauf“).
  if (!zahl(a) || !zahl(b)) return ks.length > 0 && (zahl(b) ? nieHoeher : zahl(a) ? nieTiefer : false);
  return b / a < 1 - VQ_GEGENLAUF && nieTiefer || b / a > 1 + VQ_GEGENLAUF && nieHoeher;
}

/** Satz für „Berechnung und Datenqualität“; null ohne Angabe. */
export function vierQuartaleSatz(b: FvBasis | null | undefined): string | null {
  if (!b || b.methode !== VIER_QUARTALE_METHODE) return null;
  const p = (v: number | null) => (v === null ? 'offen' : `${v > 0 ? '+' : ''}${Math.round(v * 100)} %`);
  if (!b.angewandt) return b.grund ? `Fair Value auf Basis des Jahresabschlusses${b.jahresabschluss ? ` ${deTag(b.jahresabschluss)}` : ''}, nicht der letzten vier Quartale: ${b.grund}.` : null;
  return `Fair Value auf Basis der letzten vier Quartale bis ${deTag(b.bis!)} statt des Jahresabschlusses ${deTag(b.jahresabschluss!)}: Umsatz ${p(b.umsatz)}, EBIT ${p(b.ebit)}, Gewinn ${p(b.gewinn)}. `
    + `Abschreibungen, Bilanz, freier Cashflow und Wachstum stammen weiter aus dem Abschluss.${b.ausRoic ? ' Fehlende Quartalswerte aus ROIC ergänzt.' : ''}`;
}
