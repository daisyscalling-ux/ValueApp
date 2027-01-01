// Fair Value auf Basis der letzten vier Quartale (vier_quartale_v1, seit 24.12.2026, P60, Entscheidung des Nutzers, Variante D).
// Anlass: Am 23.12.2026 war der Abschluss bei 912 Titeln 273 bis 363 Tage alt; der Gewinn der letzten vier Quartale lag bei 587
// von 884 Titeln mehr als 10 % daneben. Umsatz, EBIT, EBITDA, Gewinn, EPS, Margen und ROE wechseln nur gemeinsam. Werden sie nicht
// alle geprüft, bleibt der Jahresabschluss: Nur den Umsatz umzustellen mischt Zeiträume (LNG +43 %). Bilanz, freier Cashflow
// und Wachstum bleiben Jahreswerte. Zykliker bleiben beim Jahresabschluss, ihre Quartale zeigen den Zyklus, nicht das Niveau.
import { laufendesJahr, quartaleErgaenzt, roicQuartale, AKTIEN_TOLERANZ, JAHRESSUMME_TOLERANZ, NOCH_KEIN_QUARTAL, PLATZ_TOLERANZ_TAGE, QUARTAL_MAX_ALTER_TAGE } from './laufendes-jahr';

export const VIER_QUARTALE_METHODE = 'vier_quartale_v1';
/** Summe der vier Vorjahresquartale gegen den Abschluss: Umsatz prüft laufendesJahr (3 %), EBIT und Gewinn 5 %. */
export const VQ_ABGLEICH = 0.05;
/** Ändert sich der Gewinn um mehr als 25 %, muss das EBIT ihn tragen (Abstand höchstens 25 Prozentpunkte): sonst Einmaleffekt. */
export const VQ_GEWINN_OHNE_EBIT = 0.25;
/** Kein Quartal mit negativer EBIT-Marge oder mehr als dem Doppelten des Medians der vier. */
export const VQ_MARGE_AUSREISSER = 2;
/** Fair Value gegen alle eigenen Methoden: ab 1 % bleibt der Jahresabschluss (beide Richtungen). */
export const VQ_GEGENLAUF = 0.01;

/**
 * Einmalgewinne begrenzen (einmalgewinn_quartal_v1, seit 31.12.2026, P123, Entscheidung des Nutzers, Variante A mit Deckel, ohne
 * Versorger). Anlass: Netflix (Abbruchgebühr 2,8 Mrd. $), Meta (Steuergutschrift 8,0 Mrd. $) und Microsoft (OpenAI 7,6 Mrd. $)
 * hoben den Gewinn der vier Quartale; der Schutz VQ_GEWINN_OHNE_EBIT greift erst ab 25 %.
 * Liegt der Gewinn eines Quartals über dem EBIT, zählt er höchstens mit dem Median aus Gewinn/EBIT der übrigen Quartale (Vorjahr und
 * laufende, mindestens vier). Bleibt der Gewinn dauerhaft nahe am oder über dem EBIT (Median ab 0,9: Zinserträge, Beteiligungen),
 * greift die Regel nicht. Versorger sind ausgenommen: Ihr Gewinn schwankt mit Saison und Steuergutschriften. Der Fair Value darf
 * durch die Regel nie steigen (evaluation.ts). Einmalverluste bleiben unkorrigiert: Ihre Ursachen sind nicht belegt.
 * Schwellen gesetzt, nicht kalibriert. Finanzwerte ohne EBIT haben ihre eigene Regel.
 */
export const EINMALGEWINN_METHODE = 'einmalgewinn_quartal_v1';
export const EG_MEDIAN_MAX = 0.9, EG_ANTEIL_AB = 0.05, EG_MIN_VERGLEICH = 4;
export interface Einmalgewinn {
  methode: typeof EINMALGEWINN_METHODE; angewandt: boolean; grund: string | null; waehrung: string;
  /** Je Quartal: gemeldeter Gewinn, EBIT, übliches Verhältnis Gewinn/EBIT und abgezogener Teil (Berichtswährung). */
  quartale: { ende: string; gewinn: number; ebit: number; ueblich: number; abzug: number }[];
  /** Summe der Abzüge und Anteil am Gewinn der vier Quartale. */
  abzug: number; anteil: number;
  /** Fair Value ohne die Regel (Handelswährung). */
  fv_ohne: number | null;
}
/** Quartale mit Einmalgewinn unter den letzten vier; null ohne Fund. vergleich: Quartale des letzten Geschäftsjahrs. */
export function einmalgewinn(vergleich: Row[], vier: Row[], waehrung: string): Einmalgewinn | null {
  const summe = vier.reduce((s, q) => s + q.gewinn, 0);
  if (!(summe > 0)) return null;
  const alle = [...new Map([...vergleich, ...vier].map((q) => [q.ende, q])).values()], quartale: Einmalgewinn['quartale'] = [];
  for (const q of vier) {
    if (!(q.ebit > 0) || q.gewinn <= q.ebit) continue;
    const r = alle.filter((z) => z.ende !== q.ende && z.ebit > 0).map((z) => z.gewinn / z.ebit).sort((u, v) => u - v), n = r.length;
    if (n < EG_MIN_VERGLEICH) continue;
    const ueblich = n % 2 ? r[(n - 1) / 2] : (r[n / 2 - 1] + r[n / 2]) / 2, abzug = q.gewinn - ueblich * q.ebit;
    if (ueblich > 0 && ueblich < EG_MEDIAN_MAX && abzug > EG_ANTEIL_AB * summe) quartale.push({ ende: q.ende, gewinn: q.gewinn, ebit: q.ebit, ueblich, abzug });
  }
  if (!quartale.length) return null;
  const abzug = quartale.reduce((s, q) => s + q.abzug, 0);
  return { methode: EINMALGEWINN_METHODE, angewandt: false, grund: null, waehrung, quartale, abzug, anteil: abzug / summe, fv_ohne: null };
}
export const EG_VERSORGER = 'Versorger, der Gewinn schwankt mit Saison und Steuergutschriften';
export const EG_DECKEL = 'der Fair Value stiege dadurch';
export const EG_STAND = 'der Scannerstand rechnet ohne diese Begrenzung';
/** Wahl des Scannerstands; Zeilen von vor der Regel tragen das Feld nicht und bleiben ohne Begrenzung. */
export function einmalgewinnVorgabe(zeile: Row | null | undefined): { begrenzen: boolean; grund: string | null } {
  const e = zeile?.fv_basis?.einmalgewinn, an = e?.methode === EINMALGEWINN_METHODE && e.angewandt === true;
  return { begrenzen: an, grund: an ? null : e?.methode === EINMALGEWINN_METHODE && [EG_VERSORGER, EG_DECKEL].includes(e.grund) ? e.grund : EG_STAND };
}

/**
 * Einmalgewinn im Jahresabschluss (einmalgewinn_jahr_v1, seit 01.01.2027, P123, Entscheidung des Nutzers, Variante 2). Gilt nur, wenn
 * der Fair Value mit dem Jahresabschluss rechnet. Anlass: Qualcomm (Steuerertrag 5,32 $ je Aktie) und PTC (Firmenverkäufe).
 * Liegt der Jahresgewinn über dem EBIT, zählt er höchstens mit dem Median aus Gewinn/EBIT der Vorjahre (mindestens drei, Median unter
 * 0,9). Abgezogen wird aber nie mehr, als die Gewinnrechnung desselben Jahres als Einmalposten belegt: Steuerertrag, sonstiges
 * nicht operatives Ergebnis, aufgegebene Sparte. Ohne solchen Posten bleibt der Gewinn unverändert.
 * Nicht bei Versorgern, Zyklikern (Modell ohne Gewinn je Aktie) und Finanzwerten; der Fair Value darf nie steigen. Einmalverluste
 * bleiben unkorrigiert. Schwellen und Steuersatz gesetzt, nicht kalibriert.
 */
export const EINMALGEWINN_JAHR_METHODE = 'einmalgewinn_jahr_v1';
/** Vergleichsjahre; üblicher Steuersatz, wenn der eigene (Steuern/Vorsteuergewinn) außerhalb der Spanne liegt; Toleranz beim Abgleich der Nettomarge. */
export const EJ_MIN_JAHRE = 3, EJ_STEUER = 0.25, EJ_STEUER_MIN = 0.1, EJ_STEUER_MAX = 0.35, EJ_MARGE_ABS = 0.005, EJ_MARGE_REL = 0.03, EJ_STICHTAG_TAGE = 10;
export interface EinmalgewinnJahr {
  methode: typeof EINMALGEWINN_JAHR_METHODE; angewandt: boolean; grund: string | null; ende: string; waehrung: string;
  /** Berichtswährung aus der Gewinnrechnung. */
  gewinn: number; ebit: number;
  /** Median Gewinn/EBIT der Vorjahre und ihre Zahl. */
  ueblich: number; jahre: number;
  /** Belegte Einmalposten nach Steuern (Berichtswährung). */
  posten: { steuerertrag: number; sonstiges: number; aufgegeben: number };
  abzug: number; anteil: number;
  /** Gemeldeter Gewinn je Aktie und Fair Value ohne die Regel (Handelswährung). */
  eps_gemeldet: number | null; fv_ohne: number | null;
}
/** Einmalgewinn im Abschluss oder null. f: Fund nach Abschluss und Umrechnung; f.guv_jahr aus historyFromRoicRaw (roic.ts). */
export function einmalgewinnJahr(f: Row): EinmalgewinnJahr | null {
  const g = f.guv_jahr, rows = f._cyclicality?.history?.rows;
  if (!g || !Array.isArray(rows) || !zahl(f.net_income) || !zahl(f.revenue) || !(f.revenue > 0)) return null;
  if (![g.umsatz, g.ebit, g.gewinn, g.vor_steuern, g.steuern].every(zahl) || !(g.umsatz > 0) || !(g.ebit > 0) || !(g.gewinn > g.ebit) || !(g.vor_steuern > 0)) return null;
  if (typeof g.ende !== 'string' || typeof g.waehrung !== 'string') return null;
  // Gewinnrechnung, Bewertung und jüngstes Jahr der Reihe müssen derselbe Abschluss sein.
  if (typeof f.supplement_annual_end === 'string' && Math.abs(Date.parse(f.supplement_annual_end) - Date.parse(g.ende)) > EJ_STICHTAG_TAGE * 864e5) return null;
  const reihe = rows.filter((z: Row) => zahl(z?.year)).sort((u: Row, v: Row) => v.year - u.year), marge = g.gewinn / g.umsatz;
  const gleich = (m: unknown) => zahl(m) && Math.abs(m - marge) <= Math.max(EJ_MARGE_ABS, EJ_MARGE_REL * marge);
  if (!gleich(f.net_income / f.revenue) || !gleich(reihe[0]?.net_margin)) return null;
  const r = reihe.slice(1).filter((z: Row) => zahl(z.net_margin) && zahl(z.operating_margin) && z.operating_margin > 0).map((z: Row) => z.net_margin / z.operating_margin).sort((u: number, v: number) => u - v), n = r.length;
  if (n < EJ_MIN_JAHRE) return null;
  const ueblich = n % 2 ? r[(n - 1) / 2] : (r[n / 2 - 1] + r[n / 2]) / 2;
  if (!(ueblich > 0 && ueblich < EG_MEDIAN_MAX)) return null;
  // ROIC: negatives „sonstiges Ergebnis“ ist ein Ertrag. Steuerertrag: Abstand zum üblichen Satz auf den ganzen Vorsteuergewinn.
  const ertrag = zahl(g.sonstiges) ? Math.max(0, -g.sonstiges) : 0, satz = g.steuern / g.vor_steuern, t = satz >= EJ_STEUER_MIN && satz <= EJ_STEUER_MAX ? satz : EJ_STEUER;
  const posten = { steuerertrag: g.steuern <= 0 ? Math.max(0, g.vor_steuern * EJ_STEUER - g.steuern) : 0, sonstiges: ertrag * (1 - t), aufgegeben: zahl(g.aufgegeben) ? Math.max(0, g.aufgegeben) : 0 };
  const abzug = Math.min(g.gewinn - ueblich * g.ebit, posten.steuerertrag + posten.sonstiges + posten.aufgegeben), anteil = abzug / g.gewinn;
  if (!(anteil > EG_ANTEIL_AB)) return null;
  return { methode: EINMALGEWINN_JAHR_METHODE, angewandt: false, grund: null, ende: g.ende, waehrung: g.waehrung, gewinn: g.gewinn, ebit: g.ebit, ueblich, jahre: n, posten, abzug, anteil, eps_gemeldet: zahl(f.eps_trailing) ? f.eps_trailing : null, fv_ohne: null };
}
/** Felder des Funds ohne den Einmalgewinn. Das PEG rechnet weiter mit dem gemeldeten Gewinn je Aktie (eps_gemeldet, value-inputs.ts). */
export function ohneEinmalgewinnJahr(f: Row, e: EinmalgewinnJahr): Row {
  const w: Row = {}, k = 1 - e.anteil;
  for (const s of ['net_income', 'eps_trailing', 'profit_margin', 'roe']) if (zahl(f[s])) w[s] = f[s] * k;
  if (zahl(f.eps_trailing)) { w.eps_gemeldet = f.eps_trailing; w.eps_trailing_basis = `Jahresabschluss ${deTag(e.ende)}, um einen Einmalgewinn von ${Math.round(e.anteil * 100)} % gekürzt`; }
  return w;
}
export const EJ_ZYKLIKER = 'das Zykliker-Modell rechnet nicht mit dem Gewinn je Aktie', EJ_FINANZ = 'Finanzwert', EJ_EPS = 'der Gewinn je Aktie ist schon bereinigt', EJ_OFFEN = 'der Fair Value ist offen';
/** Wahl des Scannerstands; Zeilen ohne das Feld bleiben ohne Begrenzung. */
export function einmalgewinnJahrVorgabe(zeile: Row | null | undefined): { begrenzen: boolean; grund: string | null } {
  const e = zeile?.fv_basis?.einmalgewinn_jahr, gut = e?.methode === EINMALGEWINN_JAHR_METHODE, an = gut && e.angewandt === true;
  return { begrenzen: an, grund: an ? null : gut && [EG_VERSORGER, EG_DECKEL, EJ_ZYKLIKER, EJ_FINANZ, EJ_EPS, EJ_OFFEN].includes(e.grund) ? e.grund : EG_STAND };
}
/** Hinweis für „Berechnung und Datenqualität“; null ohne Fund. */
export function einmalgewinnJahrSatz(b: FvBasis | null | undefined): string | null {
  const e = b?.einmalgewinn_jahr;
  if (!b || b.angewandt || !e || e.methode !== EINMALGEWINN_JAHR_METHODE) return null;
  const mio = (v: number) => `${Math.round(v / 1e6).toLocaleString('de-DE')} Mio. ${e.waehrung}`;
  const namen = ([['steuerertrag', 'Steuerertrag'], ['sonstiges', 'sonstiger Ertrag'], ['aufgegeben', 'aufgegebene Sparte']] as const).filter(([k]) => e.posten[k] > 0).map(([k, n]) => `${n} ${mio(e.posten[k])}`).join(', ');
  const fall = `Jahresabschluss ${deTag(e.ende)}: Gewinn ${mio(e.gewinn)} bei ${mio(e.ebit)} operativem Ergebnis, üblich sind ${Math.round(e.ueblich * 100)} % davon (Median aus ${e.jahre} Vorjahren); in der Gewinnrechnung nach Steuern: ${namen}`;
  return e.angewandt ? `Einmalgewinn im Jahresabschluss begrenzt (${fall}). Der Fair Value rechnet mit ${mio(e.abzug)} weniger Gewinn, das sind ${Math.round(e.anteil * 100)} %. Das PEG nutzt weiter den gemeldeten Gewinn. Ob der Posten wiederkehrt, ist nicht einzeln geprüft.`
    : `Möglicher Einmalgewinn im Jahresabschluss, nicht begrenzt: ${e.grund} (${fall}).`;
}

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
  /** Finanzwerte ohne EBIT: eigene Regel (VQ_FINANZ_METHODE), sonst nicht gesetzt. */
  finanz?: typeof VQ_FINANZ_METHODE;
  /** Einmalgewinn in den vier Quartalen (einmalgewinn_quartal_v1, P123); gewinn ist dann schon begrenzt. */
  einmalgewinn?: Einmalgewinn;
  /** Einmalgewinn im Jahresabschluss (einmalgewinn_jahr_v1, P123), nur wenn der Abschluss die Grundlage ist. */
  einmalgewinn_jahr?: EinmalgewinnJahr;
}

/** Geprüfte Werte der letzten vier Quartale oder ein Grund. f: Fund nach Abschluss und Währungsumrechnung; er bleibt unverändert.
 *  quelle: Ergänzungsdatei (annual, quartal_ist, quartal_guv, quartal_konsens, symbol, aktien_aktuell). epsBerichtet: EPS nicht bereinigt.
 *  ohneBegrenzung: Grund, aus dem ein Einmalgewinn nur genannt und nicht begrenzt wird; null begrenzt ihn. */
export function vierQuartale(f: Row, quelle: Row | null | undefined, epsBerichtet: boolean, now = Date.now(), ohneBegrenzung: string | null = null): { basis: FvBasis; werte: Row | null } {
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
  const rev = summe(vier, 'umsatz'), ebit = summe(vier, 'ebit');
  let ni = summe(vier, 'gewinn');
  basis.umsatz = rel(rev, x.revenue); basis.ebit = rel(ebit, x.ebit); basis.gewinn = rel(ni, x.net_income);
  if (Math.abs(basis.gewinn) > VQ_GEWINN_OHNE_EBIT && Math.abs(basis.gewinn - basis.ebit) > VQ_GEWINN_OHNE_EBIT) return nein('Gewinnänderung nicht vom EBIT getragen (möglicher Einmaleffekt)');
  const m = vier.map((q) => q!.ebit / q!.umsatz).sort((u, v) => u - v), mitte = (m[1] + m[2]) / 2;
  if (mitte > 0 && (m[3] > VQ_MARGE_AUSREISSER * mitte || m[0] < 0)) return nein('ein Quartal sticht bei der EBIT-Marge heraus (möglicher Einmaleffekt)');
  if (!epsBerichtet) return nein('Gewinn je Aktie des Abschlusses ist schon bereinigt');
  // Einmalgewinne erst nach den Prüfungen der gemeldeten Werte begrenzen.
  const eg = einmalgewinn(vorjahr as Row[], vier as Row[], a.currency);
  if (eg) {
    basis.einmalgewinn = { ...eg, angewandt: ohneBegrenzung === null, grund: ohneBegrenzung };
    if (ohneBegrenzung === null) { ni -= eg.abzug; basis.gewinn = rel(ni, x.net_income); }
  }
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

/**
 * Finanzwerte ohne EBIT (vier_quartale_finanz_v1, seit 30.12.2026, P105, Entscheidung des Nutzers „Mit Schutz bauen“).
 * Banken und Versicherer melden kein EBIT, die allgemeine Regel konnte sie deshalb nicht prüfen. Hier wechseln Gewinn, Gewinn je
 * Aktie und Eigenkapitalrendite; Umsatz und Nettomarge nur, wenn die Vorjahresquartale den Jahresumsatz treffen. Buchwert und
 * Bilanz bleiben beim Abschluss. Das Verhältnis kommt aus einer Quelle (ROIC, sonst Yahoo mit ROIC-Ergänzung), damit eine andere
 * Abgrenzung (Vorzugsdividenden) sich kürzt. Schutz statt der EBIT-Prüfung: kein Verlustquartal, keines über dem Doppelten des
 * Medians, und ab 25 % Gewinnänderung muss der neue Gewinn je Aktie näher am geprüften Konsens liegen als der alte.
 * Immobilien-REITs bleiben beim Abschluss: Ihr Gewinn enthält Verkaufserlöse. Schwellen gesetzt, nicht kalibriert.
 */
export const VQ_FINANZ_METHODE = 'vier_quartale_finanz_v1';
export const VQ_FINANZ_AUSREISSER = 2, VQ_FINANZ_KONSENS_AB = 0.25;
/** Von der allgemeinen Regel als Einmaleffekt erkannt: Die Finanzregel gibt keine zweite Chance. */
export const vqEinmaleffekt = (b: FvBasis) => /Einmaleffekt/.test(b.grund ?? '');
/** konsens: geprüftes Prognose-EPS in derselben Währung wie f.eps_trailing, sonst null. */
export function vierQuartaleFinanz(f: Row, quelle: Row | null | undefined, epsBerichtet: boolean, reit: boolean, konsens: number | null, now = Date.now()): { basis: FvBasis; werte: Row | null } {
  const a = quelle?.annual, x = a?.fields;
  const basis: FvBasis = { methode: VIER_QUARTALE_METHODE, finanz: VQ_FINANZ_METHODE, angewandt: false, grund: null, jahresabschluss: typeof a?.end === 'string' ? a.end : null, bis: null, neue_quartale: null,
    umsatz: null, ebit: null, gewinn: null, ausRoic: false, fv_jahresabschluss: null, fv_vier_quartale: null };
  const nein = (grund: string) => ({ basis: { ...basis, grund }, werte: null });
  if (!quelle || !f.annual_supplement_applied || !x || f.supplement_annual_end !== a.end) return nein('kein geprüfter Jahresabschluss als Grundlage');
  if (reit) return nein('Immobilien-REIT, der Gewinn enthält Verkaufserlöse und Bewertungseffekte');
  if (!zahl(x.net_income) || x.net_income <= 0 || !zahl(x.weighted_shares) || x.weighted_shares <= 0) return nein('Gewinn des Abschlusses nicht positiv oder Aktienzahl fehlt');
  if (!epsBerichtet) return nein('Gewinn je Aktie des Abschlusses ist schon bereinigt');
  const fe = Date.parse(a.end) / 864e5, summe = (l: Row[], k: string) => l.reduce((s, q) => s + q[k], 0);
  let grund = 'keine Quartalszahlen (z. B. Halbjahresberichter)';
  for (const [qs, roic] of [[roicQuartale(quelle.quartal_guv, quelle.symbol, a.currency), true], [quartaleErgaenzt(quelle, a.currency), false]] as [Row[], boolean][]) {
    if (!qs.length) continue;
    const platz = (i: number): Row | undefined => qs.map((q) => ({ q, d: Math.abs(Date.parse(q.ende) / 864e5 - fe - 91.31 * i) })).filter((z) => z.d <= PLATZ_TOLERANZ_TAGE).sort((u, v) => u.d - v.d)[0]?.q;
    const n = qs.filter((q) => Date.parse(q.ende) / 864e5 - fe > PLATZ_TOLERANZ_TAGE).length;
    if (!n) { grund = NOCH_KEIN_QUARTAL; continue; }
    if (n > 3) { grund = 'alle vier Quartale sind berichtet, der Jahresabschluss fehlt noch'; continue; }
    const vor = [-3, -2, -1, 0].map(platz), vier = [...vor.slice(n), ...Array.from({ length: n }, (_, i) => platz(i + 1))];
    if ([...vor, ...vier].some((q) => !q || !zahl(q.gewinn))) { grund = 'Gewinn fehlt in einem der Quartale seit Beginn des Vorjahres'; continue; }
    const v = vor as Row[], l = vier as Row[], letztes = l[3];
    if (now / 864e5 - Date.parse(letztes.ende) / 864e5 > QUARTAL_MAX_ALTER_TAGE) { grund = `jüngstes Quartal zum ${deTag(letztes.ende)} älter als ${QUARTAL_MAX_ALTER_TAGE} Tage`; continue; }
    const alt = summe(v, 'gewinn'), neu = summe(l, 'gewinn');
    if (Math.abs(alt / x.net_income - 1) > VQ_ABGLEICH) { grund = 'Gewinn der Vorjahresquartale passt nicht zum Jahresabschluss'; continue; }
    const nah = (z: unknown) => zahl(z) && z > 0 && Math.abs(letztes.aktien / z - 1) <= AKTIEN_TOLERANZ;
    if (!zahl(letztes.aktien) || !(nah(x.weighted_shares) || nah(quelle.aktien_aktuell))) { grund = 'Aktienzahl des letzten Quartals nicht belegt'; continue; }
    const kN = neu / alt;
    Object.assign(basis, { bis: letztes.ende, neue_quartale: n, gewinn: kN - 1, ausRoic: roic || l.some((q) => q.ausRoic?.length > 0) });
    const g = l.map((q) => q.gewinn as number).sort((u, w) => u - w), mitte = (g[1] + g[2]) / 2;
    if (g[0] <= 0 || g[3] > VQ_FINANZ_AUSREISSER * mitte) return nein('ein Quartal sticht beim Gewinn heraus (möglicher Einmaleffekt)');
    const w: Row = {};
    if (zahl(f.eps_trailing)) w.eps_trailing = f.eps_trailing * kN * x.weighted_shares / letztes.aktien;
    if (Math.abs(kN - 1) > VQ_FINANZ_KONSENS_AB) {
      if (!zahl(konsens) || konsens <= 0 || !zahl(w.eps_trailing) || f.eps_trailing <= 0) return nein('Gewinnänderung über 25 % ohne geprüften Konsens als Gegenprobe');
      if (Math.abs(Math.log(w.eps_trailing / konsens)) > Math.abs(Math.log(f.eps_trailing / konsens))) return nein('Gewinnänderung über 25 % wird vom Konsens nicht gestützt (möglicher Einmaleffekt)');
    }
    if (zahl(f.net_income)) w.net_income = f.net_income * kN;
    if (zahl(f.roe)) w.roe = f.roe * kN;
    if ([...v, ...l].every((q) => zahl(q.umsatz)) && zahl(x.revenue) && x.revenue > 0 && Math.abs(summe(v, 'umsatz') / x.revenue - 1) <= JAHRESSUMME_TOLERANZ) {
      const kR = summe(l, 'umsatz') / summe(v, 'umsatz'); basis.umsatz = kR - 1;
      if (zahl(f.revenue)) w.revenue = f.revenue * kR;
      if (zahl(f.profit_margin)) w.profit_margin = f.profit_margin * kN / kR;
    }
    w.eps_trailing_basis = `Letzte vier Quartale bis ${deTag(letztes.ende)}, aus dem Jahresabschluss ${deTag(a.end)} fortgeschrieben`;
    return { basis: { ...basis, angewandt: true }, werte: w };
  }
  return nein(grund);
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

/** Hinweis zum Einmalgewinn; null ohne Fund oder wenn die vier Quartale nicht zählen. */
export function einmalgewinnSatz(b: FvBasis | null | undefined): string | null {
  const e = b?.einmalgewinn;
  if (!b?.angewandt || !e || e.methode !== EINMALGEWINN_METHODE || !e.quartale?.length) return null;
  const mio = (v: number) => `${Math.round(v / 1e6).toLocaleString('de-DE')} Mio. ${e.waehrung}`;
  const q = e.quartale.map((z) => `Quartal bis ${deTag(z.ende)}: Gewinn ${mio(z.gewinn)} bei ${mio(z.ebit)} operativem Ergebnis, üblich sind ${Math.round(z.ueblich * 100)} % davon`).join('; ');
  return e.angewandt ? `Möglicher Einmalgewinn begrenzt (${q}). Der Fair Value rechnet mit ${mio(e.abzug)} weniger Gewinn, das sind ${Math.round(e.anteil * 100)} % der letzten vier Quartale. Die Ursache ist nicht einzeln geprüft.`
    : `Möglicher Einmalgewinn, nicht begrenzt: ${e.grund} (${q}).`;
}

/** Satz für „Berechnung und Datenqualität“; null ohne Angabe. */
export function vierQuartaleSatz(b: FvBasis | null | undefined): string | null {
  if (!b || b.methode !== VIER_QUARTALE_METHODE) return null;
  const p = (v: number | null) => (v === null ? 'offen' : `${v > 0 ? '+' : ''}${Math.round(v * 100)} %`);
  if (!b.angewandt) return b.grund ? `Fair Value auf Basis des Jahresabschlusses${b.jahresabschluss ? ` ${deTag(b.jahresabschluss)}` : ''}, nicht der letzten vier Quartale: ${b.grund}.` : null;
  if (b.finanz === VQ_FINANZ_METHODE)
    return `Gewinn, Gewinn je Aktie und Eigenkapitalrendite auf Basis der letzten vier Quartale bis ${deTag(b.bis!)} statt des Jahresabschlusses ${deTag(b.jahresabschluss!)}: Gewinn ${p(b.gewinn)}${b.umsatz === null ? '' : `, Umsatz ${p(b.umsatz)}`}. `
      + `Regel für Finanzwerte ohne EBIT. Buchwert und Bilanz stammen weiter aus dem Abschluss.${b.ausRoic ? ' Quartalswerte aus ROIC.' : ''}`;
  return `Fair Value auf Basis der letzten vier Quartale bis ${deTag(b.bis!)} statt des Jahresabschlusses ${deTag(b.jahresabschluss!)}: Umsatz ${p(b.umsatz)}, EBIT ${p(b.ebit)}, Gewinn ${p(b.gewinn)}. `
    + `Abschreibungen, Bilanz, freier Cashflow und Wachstum stammen weiter aus dem Abschluss.${b.ausRoic ? ' Fehlende Quartalswerte aus ROIC ergänzt.' : ''}`;
}
