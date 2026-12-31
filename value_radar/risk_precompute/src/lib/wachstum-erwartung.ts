/**
 * wachstum-erwartung.ts - Vorsicht beim Wachstum im Fair Value (wachstum_erwartung_v1, seit 31.12.2026, P112, Entscheidung des
 * Nutzers, Variante A): Es gilt das kleinere aus Umsatzwachstum über drei Geschäftsjahre (umsatz_3j_v1) und Erwartung der
 * Analysten für die zwei kommenden Geschäftsjahre, je Jahr. Anlass: Der Fair Value schrieb die Vergangenheit fort, auch wenn
 * Analysten deutlich weniger erwarten (First Solar 25 % gegen 5 %, PDD 32 % gegen 6 %).
 *
 * Regeln:
 * - Nur prüfbar: umsatz_prognose_v1 (Methode, höchstens 7 Tage alt, Währung des Abschlusses, anschließende Geschäftsjahre,
 *   Vorjahresumsatz der Quelle höchstens 3 % neben dem Abschluss). Die Yen-Ausnahme der Anzeige gilt hier nicht: Dort ist der
 *   Vorjahreswert der Quelle falsch, die Erwartung also nicht belegt. Sonst bleibt es beim Dreijahreswachstum, mit Grund.
 * - Nur senken: Die Erwartung ersetzt das Dreijahreswachstum nie nach oben, und nie einen Ersatzwert (letztes Jahr, Gewinn).
 * - Schutz (wie rueckgang_schutz_v1): Der Fair Value darf dadurch nicht steigen. Bei 17 Titeln fiel eine Methode aus dem Kursband,
 *   verlor Gewicht, und das höhere Analystenziel hob den Wert (Tyson 40,22 auf 47,77). Dort gilt das Dreijahreswachstum.
 * Endwachstum, Modellwahl und Phase nutzen weiter nur die Dreijahresreihe.
 */
import { umsatzCagr3, WACHSTUM_ERWARTUNG_METHODE, type Fund, type WachstumErwartung } from './valuation';
import { umsatzPrognose } from './umsatz-prognose';

type Row = Record<string, any>;
const zahl = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

/** quelle: Ergänzungsdatei derselben Notierung (annual, revenue_estimates). Ergebnis immer angewandt: false; die Wahl trifft wachstumWaehlen. */
export function wachstumErwartung(fund: Row, quelle: Row | null | undefined, now = Date.now()): WachstumErwartung {
  const nein = (grund: string): WachstumErwartung => ({ methode: WACHSTUM_ERWARTUNG_METHODE, angewandt: false, g: null, bisher: null, jahre: null, stand: null, grund });
  const c = umsatzCagr3(fund as Fund);
  if (!c) return nein('keine geprüfte Umsatzreihe über drei Geschäftsjahre');
  const a = quelle?.annual, u = a?.fields?.revenue, r = quelle?.revenue_estimates;
  const p = umsatzPrognose(r, { ende: String(a?.end ?? ''), umsatz: zahl(u) ? u : null, waehrung: String(a?.currency ?? '') }, fund, now);
  if (p.grund !== null || p.jahre.length !== 2 || !zahl(u)) return { ...nein(p.grund ?? 'Umsatzkonsens fehlt'), bisher: c.cagr };
  if (p.vorjahrFalsch) return { ...nein('Vorjahreswert der Konsensquelle falsch, Erwartung nicht prüfbar'), bisher: c.cagr };
  const g = Math.sqrt(p.jahre[1].wert / u) - 1;
  return { methode: WACHSTUM_ERWARTUNG_METHODE, angewandt: false, g, bisher: c.cagr, stand: p.stand,
    jahre: [String(r!.periods['0y'].fiscal_end).slice(0, 10), String(r!.periods['+1y'].fiscal_end).slice(0, 10)],
    grund: g < c.cagr ? null : 'Analysten erwarten nicht weniger als das bisherige Wachstum' };
}

export type WachstumVorgabe = 'angewandt' | 'schutz' | 'bisher';
const SCHUTZ_GRUND = 'der Fair Value stiege trotz weniger Wachstum, weil eine Methode ihr Gewicht verliert';
/** Wahl des Scannerstands. Zeilen von vor der Regel tragen das Feld nicht: bisheriges Wachstum. */
export function wachstumVorgabe(zeile: Row | null | undefined): WachstumVorgabe {
  const x = zeile?.fv_wachstum_erwartung;
  return x?.methode !== WACHSTUM_ERWARTUNG_METHODE ? 'bisher' : x.angewandt === true ? 'angewandt' : x.schutz === true ? 'schutz' : 'bisher';
}
/** Rechnet mit und ohne Erwartung und wählt. vorgabe: Wahl des Scannerstands (App), sonst null. rechne darf den Fund nicht ändern. */
export function wachstumWaehlen<T extends { fair_value: number | null }>(e: WachstumErwartung, vorgabe: WachstumVorgabe | null, rechne: (e: WachstumErwartung) => T): { erwartung: WachstumErwartung; wert: T } {
  if (e.grund !== null || e.g === null) return { erwartung: e, wert: rechne(e) };
  const aus = (grund: string, x: Partial<WachstumErwartung> = {}): WachstumErwartung => ({ ...e, ...x, angewandt: false, grund });
  if (vorgabe === 'bisher' || vorgabe === 'schutz') { const n = vorgabe === 'schutz' ? aus(SCHUTZ_GRUND, { schutz: true, fv_mit: null }) : aus('der Scannerstand rechnet mit dem bisherigen Wachstum'); return { erwartung: n, wert: rechne(n) }; }
  const ohne = rechne(aus('Vergleichslauf')), an: WachstumErwartung = { ...e, angewandt: true }, mit = rechne(an);
  const steigt = mit.fair_value !== null && (ohne.fair_value === null || mit.fair_value > ohne.fair_value);
  if (vorgabe === null && steigt) {
    const n = aus(SCHUTZ_GRUND, { schutz: true, fv_mit: mit.fair_value });
    return { erwartung: n, wert: rechne(n) };
  }
  return { erwartung: { ...an, fv_ohne: ohne.fair_value }, wert: mit };
}
