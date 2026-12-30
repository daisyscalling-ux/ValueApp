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
