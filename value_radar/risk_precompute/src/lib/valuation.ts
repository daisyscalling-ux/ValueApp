import { valuationDataCheck } from './valuation-data';
import { PEER_PERCENTILE_MIN } from './peer-valuation';
import { FORWARD_METHOD } from './fundamental-supplement';
import type { GewinnKnick } from './cash-conversion';
import type { Finanzsparte } from './finanzsparte';
import { finanzsparte as finanzsparteVon } from './finanzsparte';
import { steuersatz, type Steuersatz } from './steuersatz';
import { laenderaufschlag } from './laenderaufschlag';
import { DA_ERSATZ_METHODE, ZYKLUS_OPERATIV_METHODE, type AbschreibungErsatz } from './ebitda-operativ';
import { FCF_CAPEX_METHOD } from './roic';
/**
 * valuation.ts - Portierung des Bewertungskerns aus valuation.py
 * Methode: Python lesen, 1:1 uebersetzen, gegen Python-Ausgabe testen.
 *
 * FORTSCHRITT:
 *   [x] classifyPlaybook  [x] wacc  [x] fcfBasis  [x] dcfTwoStage  [x] fairesKgv
 *   [ ] justifiedPe  [ ] multipleEvEbitda  [ ] epv  [ ] fairValue (Mischer)
 *   [ ] reverseDcf  [ ] kursziel12m  [ ] kursProjektion
 */

import { analysePhase, phaseWeights, paymentNetwork, type PhaseResult, type PhaseYear, type CapitalPeriod, type PeObservation } from './lifecycle';

export interface Fund {
  /** ISIN der Notierung; die ersten zwei Zeichen bestimmen den Steuersatz (steuersatz.ts). */
  isin?: string | null;
  valuation_data?: ReturnType<typeof valuationDataCheck>;
  phase_history?: PhaseYear[];
  /** EBITDA offen wegen Abschreibung auf eine aufgegebene Sparte (ebitda_sparte_v1, fundamental-supplement.ts). */
  ebitda_offen?: { methode: string; grund: string; [k: string]: unknown };
  /** Gemeldeter Substanzwert je Aktie einer Beteiligungsholding (substanzwert_bericht_v1, fundamental-supplement.ts, P84). */
  substanzwert?: Substanzwert | null;
  capital_return_period?: CapitalPeriod;
  pe_history?: PeObservation[];
  dividend_yield?: number | null;
  ticker?: string; name?: string; sector?: string; industry?: string; country?: string | null;
  price?: number | null; market_cap?: number | null; shares_out?: number | null;
  free_cashflow?: number | null; cash_conversion?: number | null;
  /** Operativer Cashflow (Berichtswährung umgerechnet wie die übrigen Beträge, valuation-data.ts); nur reit_kurs_cashflow_v1. */
  operating_cashflow?: number | null;
  /** Nur Peer-Zeilen: exportiertes Kurs/Cashflow der Zeile (kursCashflow), wird in reitCashflowAnker erneut geprüft. */
  kurs_cashflow?: unknown;
  /** Operativer Cashflow minus Investitionen des übernommenen Jahresabschlusses (kein FCFF; fundamental-supplement.ts). */
  reported_equity_fcf?: number | null;
  net_income?: number | null; ebitda?: number | null; ebit?: number | null;
  /** Abschreibungsanteil des letzten vollständigen Abschlusses und Hinweis auf fehlende Abschreibung (ebitda-operativ.ts, P75). */
  abschreibung_ersatz?: AbschreibungErsatz | null; ebitda_ohne_abschreibung?: unknown;
  revenue?: number | null; net_debt?: number | null; total_debt?: number | null;
  /** Gewinnknick im Conversion-Fenster (cash-conversion.ts, gesetzt in evaluateStock) und kuratierte Finanzsparte (finanzsparte.ts). */
  gewinn_knick?: GewinnKnick | null; finanzsparte?: Finanzsparte | null;
  total_assets?: number | null; eps_trailing?: number | null;
  eps_forward?: number | null; book_value_ps?: number | null;
  eps_forward_source?: string;
  eps_trailing_basis?: string;
  eps_trailing_comparable?: boolean;
  revenue_growth?: number | null; earnings_growth?: number | null;
  /** Geprüfte Umsatzerwartung (wachstum_erwartung_v1, P112), gesetzt in evaluateStock. */
  wachstum_erwartung?: WachstumErwartung | null;
  /** Grund aus fv_mindestgewicht_v1 (P116), nur von evaluateStock gesetzt. */
  _fv_mindestgewicht?: string | null;
  /** Länderaufschlag (P132), nur von evaluateStock gesetzt: Grund bei abgelaufener Prüfung; ohne Aufschlag, weil er den Fair Value sonst höbe. */
  _fv_laenderrisiko?: string | null; _laenderaufschlag_aus?: boolean;
  /** Nur im Szenario (szenarioFund): Verschiebung des Dreijahreswachstums, weil die Reihe selbst unverändert bleibt. */
  _wachstum_delta?: number;
  /** Nur im Szenario (szenarioFund): Faktor auf EBITDA, EBIT und Marge; die Zyklusmitte bestimmt ihre Verschiebung ohne ihn. */
  _szenario_op?: number;
  beta?: number | null; roe?: number | null; roic?: number | null;
  gross_margin?: number | null; operating_margin?: number | null;
  net_debt_ebitda?: number | null; current_ratio?: number | null;
  ev_ebitda?: number | null; pb?: number | null; target_mean?: number | null;
  analyst_count?: number | null; hist_pe_median?: number | null;
  pe_hist_min?: number | null; pe_hist_max?: number | null; pe_hist_median?: number | null;
  reihe_ebitda?: { jahr?: number | null; wert: number | null }[];
  analyst_buy?: number | null; analyst_hold?: number | null; analyst_sell?: number | null;
  surprise_median?: number | null; surprise_beat_quote?: number | null;
  '52w_high'?: number | null; '52w_low'?: number | null;
  _ist_zyklisch?: boolean; currency?: string;
  /** Datenbasierte Zyklik der Pipeline (cf_universum.json: cyclicality), Pruefung in dataCyclical. */
  _cyclicality?: { method?: string; margins?: number[]; cv?: number; cyclical?: boolean;
    /** Jahresreihe (zyklus_jahresreihe_v1, seit 11.12.2026), Basis der Zyklusmitte. */
    history?: { method?: string; rows?: { year: number; revenue?: number | null; ebitda?: number | null; ebitda_margin?: number | null; net_margin?: number | null }[];
      /** Operativ gerechnete frühere Jahre (zyklus_operativ_v1, ebitda-operativ.ts, P75). */ operativ_methode?: string; operativ_jahre?: number[];
      /** Jahre aus dem Originalbericht (jahr_bericht_v1). */ bericht_jahre?: number[] } | null } | null;
  /** Intern: Fair Value ohne Zyklusmitte (Schutzregel in fairValue). */
  _zyklus_roh?: boolean;
  /** Interner Vergleichslauf der Zykliker-Korrekturschutzregel (zyklus_korrektur_schutz_v1): KBV fest 1,8, ohne Abschreibungsfaktor. */
  _korrektur_roh?: boolean;
  /** Gepruefte Volatilitaet (letzte 252 Handelstage, annualisiert) aus der bereinigten Kurshistorie des Risikoscores. */
  _measured_vol?: { vol: number; last: string; observations: number; short: boolean } | null;
  /** Herkunft der Cash-Conversion (cash-conversion.ts), z. B. '5 Geschaeftsjahre bis 2025-12-31, ROIC'. */
  cash_conversion_source?: string | null;
}

export type Playbook = "quality" | "inflection" | "cyclical" | "financial";

export const V = {
  risk_free_rate: 0.042, equity_risk_premium: 0.05, default_beta: 1.1,
  tax_rate: 0.21, terminal_growth: 0.025, projection_years: 10,
};

const DEFENSIVE_SECTORS = new Set(["Utilities", "Consumer Defensive", "Healthcare"]);
const CYCLICAL_SECTORS = new Set(["Energy", "Basic Materials"]);
/** Zyklische Branchen (zyklik_regel_v2, seit 12.12.2026, Entscheidung des Nutzers): exakte Branchennamen der Daten
 *  (ROIC/FactSet, Kleinschreibung), keine Wortteile. Bis 12.12.2026 eine Stichwortliste im Yahoo-Format: 9 von 24
 *  Wörtern trafen nie („auto manufacturers“ statt „Motor vehicles“), „paper“ traf Zeitungsverlage, „gas“ Gasversorger.
 *  Autos, Lkw/Bau-/Landmaschinen, Reifen und Hotels liefen dadurch im Qualitätsmodell mit DCF. Halbleiter-Ausrüster
 *  lassen sich so nicht abgrenzen (FactSet: „Industrial machinery“ oder „Semiconductors“); sie bleiben der Margenregel
 *  überlassen. Identisch mit _CYCLICAL_INDUSTRIES in value_radar/valuation.py. */
export const CYCLICAL_INDUSTRIES = [
  "integrated oil", "oil refining/marketing", "oil & gas production", "oilfield services/equipment", "contract drilling", "coal",
  "steel", "aluminum", "other metals/minerals", "precious metals", "metal fabrication", "forest products", "pulp & paper",
  "chemicals: specialty", "chemicals: major diversified", "chemicals: agricultural", "construction materials",
  "motor vehicles", "auto parts: oem", "automotive aftermarket", "trucks/construction/farm machinery",
  "homebuilding", "building products", "airlines", "marine shipping", "hotels/resorts/cruise lines",
];

export const WEIGHTS: Record<Playbook, Record<string, number>> = {
  quality:    { dcf: 0.30, justified_pe: 0.30, ev_ebitda: 0.25, analyst: 0.15 },
  inflection: { fwd_pe: 0.30, fwd_composite: 0.25, dcf: 0.30, analyst: 0.15 },
  cyclical:   { ev_ebitda: 0.35, pb: 0.25, epv: 0.25, analyst: 0.15 },
  financial:  { pb: 0.35, justified_pe: 0.30, fwd_pe: 0.20, analyst: 0.15 },
};

// Sektor-Aliase, 1:1 aus sektor._SEKTOR_ALIAS. Vereinheitlicht roic/FactSet-
// Namen ("Technology services" -> "Technology"). Ohne das fallen viele Titel
// still auf _default (Audit-Befund SK1: Techwert bekam 11 statt 16).
const SEKTOR_ALIAS: Record<string, string> = {
  "electronic technology": "Technology",
  "technology services": "Technology",
  "producer manufacturing": "Industrials",
  "electronic technology services": "Technology",
  "health technology": "Healthcare",
  "health services": "Healthcare",
  "energy minerals": "Energy",
  // "industrial services" (FactSet) haengt von der Branche ab, siehe normalisierenSektor (seit 17.11.2026).
  "non-energy minerals": "Basic Materials",
  "process industries": "Basic Materials",
  "finance": "Financial Services",
  "consumer non-durables": "Consumer Defensive",
  "consumer services": "Consumer Cyclical",
  "consumer durables": "Consumer Cyclical",
  "retail trade": "Consumer Cyclical",
  "distribution services": "Industrials",
  "transportation": "Industrials",
  "commercial services": "Industrials",
  "communications": "Communication Services",
  "utilities": "Utilities",
  "miscellaneous": "Unknown",
};

// FactSet "Industrial services" mischt Energie-Dienstleister (Oelfeld, Bohrung, Pipelines) mit Bau/Ingenieurwesen und
// Entsorgung. Bis 17.11.2026 galt der ganze Sektor als "Energy": alle 41 Titel liefen im Zyklik-Modell (Waste Management
// Fair Value 0,32x Kurs, Ferrovial -57 %). Jetzt "Energy" nur bei Energie-Branchen, sonst "Industrials" (wie GICS).
export const ENERGY_SERVICE_INDUSTRY = /\b(oil\w*|gas|drilling|pipelines?)\b/i;
export function normalisierenSektor(name: string | null | undefined, industry?: string | null): string {
  if (!name) return "";
  const s = String(name).trim();
  if (s.toLowerCase() === "industrial services") return ENERGY_SERVICE_INDUSTRY.test(String(industry ?? "")) ? "Energy" : "Industrials";
  return SEKTOR_ALIAS[s.toLowerCase()] ?? s;
}


/** Datenbasierte Zyklik (seit 13.11.2026, Entscheidung des Nutzers): Variationskoeffizient der Nettomarge ueber
 *  mindestens vier Geschaeftsjahre > 0,40 (Pipeline valuation.zyklisch_aus_margen, ROIC-Historie). Beim Lesen aus der
 *  Margenreihe nachgerechnet. Nicht fuer Finanzwerte (Margen dort ohne Aussage) und defensive Sektoren (wie die
 *  Branchenregel). Ersetzt das ungepruefte Flag _ist_zyklisch. */
export const CYCLICALITY_METHOD = "margin_cv_v1", CYCLICALITY_THRESHOLD = 0.40;
/** zyklik_regel_v2 (seit 12.12.2026, Entscheidung des Nutzers): zwei Ausschlüsse für die Margenregel.
 *  - Mindestausschlag: Standardabweichung der Nettomarge mindestens 3 Prozentpunkte. Bei Margen nahe null (AEON 0–1 %,
 *    Cardinal Health, CVS) wird die relative Schwankung sonst groß, ohne dass sich das Geschäft stark bewegt.
 *  - Aufbau statt Zyklus: Steigt die Marge fast durchgehend (Trend ≥ 0,8, Anteil steigender minus fallender Jahrespaare)
 *    und war das älteste Jahr ein Verlust, ist das Aufbau aus dem Verlust (Palantir −34 % → +36 %), kein Zyklus.
 *  Die Margenreihe ist neuestes Jahr zuerst (wie zyklisch_aus_margen in der Pipeline). Erholungen nach Corona bei
 *  Airlines und Kreuzfahrt fallen hier heraus, bleiben aber über die Branche zyklisch. */
export const ZYKLIK_REGEL = "zyklik_regel_v2", ZYKLIK_MIN_STD = 0.03, ZYKLIK_AUFBAU_TREND = 0.8;
/** Trend der Reihe in zeitlicher Reihenfolge (Eingabe neuestes Jahr zuerst): (steigende − fallende Paare) / alle Paare. */
export function margenTrend(neuesteZuerst: number[]): number | null {
  const x = [...neuesteZuerst].reverse();let s = 0, t = 0;
  for (let i = 0; i < x.length; i++) for (let j = i + 1; j < x.length; j++) { s += Math.sign(x[j] - x[i]); t++; }
  return t ? s / t : null;
}
/** Aufbau aus dem Verlust: ältestes Jahr negativ und Trend ≥ ZYKLIK_AUFBAU_TREND. */
export function margenAufbau(neuesteZuerst: number[]): boolean {
  const tr = margenTrend(neuesteZuerst);
  return neuesteZuerst.length >= 4 && neuesteZuerst[neuesteZuerst.length - 1] < 0 && tr !== null && tr >= ZYKLIK_AUFBAU_TREND;
}
/** Variationskoeffizient ohne den Wert mit dem größten Abstand zum Median (null, wenn der Rest im Mittel ~0 ist). */
export function robustMarginCv(xs: number[]): number | null {
  if (xs.length < 4) return null;
  const sorted = [...xs].sort((a, b) => a - b), med = sorted.length % 2 ? sorted[(sorted.length - 1) / 2] : (sorted[sorted.length / 2 - 1] + sorted[sorted.length / 2]) / 2;
  let i = 0;
  xs.forEach((x, j) => { if (Math.abs(x - med) > Math.abs(xs[i] - med)) i = j; });
  const rest = xs.filter((_, j) => j !== i), mean = rest.reduce((a, b) => a + b, 0) / rest.length;
  if (Math.abs(mean) < 0.001) return null;
  return Math.sqrt(rest.reduce((a, m) => a + (m - mean) ** 2, 0) / rest.length) / Math.abs(mean);
}

/** Umsatzwachstum p. a. über drei aufeinanderfolgende Geschäftsjahre (reihe_umsatz, alle Werte > 0), sonst null. */
export function umsatzCagr3(fund: Fund): { cagr: number; von: number; bis: number } | null {
  const r = (fund as Record<string, any>).reihe_umsatz;
  if (!Array.isArray(r) || r.length < 3) return null;
  const x = r.slice(-3);
  const ok = x.every((z: any) => typeof z?.wert === "number" && Number.isFinite(z.wert) && z.wert > 0 && typeof z?.jahr === "number")
    && x[1].jahr === x[0].jahr + 1 && x[2].jahr === x[1].jahr + 1;
  return ok ? { cagr: Math.sqrt(x[2].wert / x[0].wert) - 1, von: x[0].jahr, bis: x[2].jahr } : null;
}

/** Wachstum für die erste DCF-Phase und die Wachstumsstufe des fairen KGV (seit 12.12.2026, Entscheidung des Nutzers nach
 *  Prüfung des Rechenwegs, Methode WACHSTUM_METHODE): Umsatzwachstum p. a. über drei Geschäftsjahre (umsatzCagr3), wie
 *  Modellwahl und Endwachstum. Vorher das letzte Jahr (revenue_growth): eine Übernahme oder ein Ausnahmejahr ging voll in
 *  zehn DCF-Jahre und in die KGV-Stufe ein. Ohne gültige Reihe wie bisher das letzte Jahr, dann Gewinnwachstum, dann der
 *  Standard des Aufrufers; die Quelle steht in `quelle`. Szenarien verschieben das Dreijahreswachstum um _wachstum_delta
 *  (die übrigen Quellen verschiebt szenarioFund direkt). */
export const WACHSTUM_METHODE = "umsatz_3j_v1";
export type WachstumQuelle = "umsatz_3j" | "erwartung" | "umsatz" | "gewinn" | "standard";
export interface WachstumBasis { g: number; quelle: WachstumQuelle; note: string;
  /** Jahrespfad (wachstum_pfad_v1): Wachstum der ersten zwei DCF-Jahre; g ist dann das zweite Jahr. */
  pfad?: [number, number] }
/** Kleinere Erwartung der Analysten statt des Dreijahreswachstums (seit 31.12.2026, P112): geprüft und gewählt in wachstum-erwartung.ts
 *  über evaluateStock. Hier zählt sie nur, wenn sie angewandt ist und unter dem Dreijahreswachstum liegt. */
export const WACHSTUM_ERWARTUNG_METHODE = "wachstum_erwartung_v1";
export interface WachstumErwartung { methode: typeof WACHSTUM_ERWARTUNG_METHODE; angewandt: boolean; g: number | null; bisher: number | null;
  /** Enden der zwei Geschäftsjahre der Erwartung und Abrufdatum. */
  jahre: [string, string] | null; stand: string | null; grund: string | null;
  /** Schutz: Der Fair Value wäre gestiegen (fv_mit); sonst fv_ohne = Fair Value mit dem Dreijahreswachstum (Handelswährung). */
  schutz?: boolean; fv_mit?: number | null; fv_ohne?: number | null;
  /** Wachstum der zwei Geschäftsjahre der Erwartung einzeln (nur mit geprüfter Erwartung). */
  einzeln?: [number, number] | null; pfad?: WachstumPfad | null;
  /** Vorjahresumsatz der Konsensquelle falsch (Yen-Abschlüsse): gerechnet gegen den geprüften Abschlussumsatz (seit 01.01.2027, P120). */
  basis?: typeof UMSATZBASIS_METHODE }
export const UMSATZBASIS_METHODE = "umsatzbasis_abschluss_v1";
/** Jahrespfad (seit 31.12.2026, P124, Entscheidung des Nutzers): Bremst das zweite erwartete Jahr unter das bisher genutzte Wachstum,
 *  rechnet der DCF Jahr für Jahr (erstes Jahr, zweites Jahr, dann linear zum Endwachstum) und das faire KGV mit dem zweiten Jahr.
 *  Wahl und Ausnahmen in wachstum-erwartung.ts (pfadWaehlen). werte: je Jahr höchstens das Dreijahreswachstum. */
export const WACHSTUM_PFAD_METHODE = "wachstum_pfad_v1";
export interface WachstumPfad { methode: typeof WACHSTUM_PFAD_METHODE; angewandt: boolean; werte: [number, number]; grund: string | null;
  /** Ausnahme oder Schutz, der den Pfad verhindert. */
  ausnahme?: "zykliker" | "finanzwert" | "umsatzsprung" | "schutz"; fv_mit?: number | null; fv_ohne?: number | null }
function gueltigerPfad(e: WachstumErwartung | null | undefined, cagr: number): [number, number] | null {
  const p = e?.methode === WACHSTUM_ERWARTUNG_METHODE ? e.pfad : null, w = p?.werte;
  if (p?.methode !== WACHSTUM_PFAD_METHODE || p.angewandt !== true || !Array.isArray(w) || w.length !== 2) return null;
  return w.every((v) => typeof v === "number" && Number.isFinite(v) && v > -1 && v <= cagr) && w[1] < cagr ? [w[0], w[1]] : null;
}
/** Wachstum im DCF-Jahr t (ab 1): mit Jahrespfad Jahr 1 und 2 einzeln, danach linear bis zum Endwachstum; sonst linear ab g1. */
export function dcfWachstumJahr(t: number, years: number, g1: number, gTerm: number, g2: number | null = null): number {
  if (g2 === null || years < 3) return g1 + ((gTerm - g1) * (t - 1)) / (years - 1);
  return t === 1 ? g1 : g2 + ((gTerm - g2) * (t - 2)) / (years - 2);
}
/** Gedeckeltes Wachstum der DCF-Jahre 1 und 2 (g2 nur mit Jahrespfad). */
function dcfStart(wb: WachstumBasis, preset: Playbook): { g1: number; g2: number | null } {
  const cap = preset === "inflection" ? 0.25 : 0.16, c = (g: number) => Math.max(Math.min(g, cap), -0.03);
  return wb.pfad ? { g1: c(wb.pfad[0]), g2: c(wb.pfad[1]) } : { g1: c(wb.g), g2: null };
}
export function wachstumBasis(fund: Fund, standard: number): WachstumBasis {
  const pz = (v: number) => `${(v * 100).toFixed(1).replace(".", ",")} %`;
  const u = umsatzCagr3(fund);
  if (u) {
    const d = typeof fund._wachstum_delta === "number" && Number.isFinite(fund._wachstum_delta) ? fund._wachstum_delta : 0;
    const e = fund.wachstum_erwartung, pfad = gueltigerPfad(e, u.cagr);
    if (pfad) return { g: pfad[1] + d, quelle: "erwartung", pfad: [pfad[0] + d, pfad[1] + d],
      note: `Erwartung der Analysten Jahr für Jahr: ${pz(pfad[0])}, dann ${pz(pfad[1])} (je Jahr höchstens Umsatz ${u.von}–${u.bis}: ${pz(u.cagr)} p. a.)` };
    if (e?.methode === WACHSTUM_ERWARTUNG_METHODE && e.angewandt === true && typeof e.g === "number" && Number.isFinite(e.g) && e.g > -1 && e.g < u.cagr)
      return { g: e.g + d, quelle: "erwartung", note: `Erwartung der Analysten für zwei Geschäftsjahre: ${pz(e.g)} p. a. (kleiner als Umsatz ${u.von}–${u.bis}: ${pz(u.cagr)} p. a.)` };
    return { g: u.cagr + d, quelle: "umsatz_3j", note: `Umsatz ${u.von}–${u.bis}: ${pz(u.cagr)} p. a.` };
  }
  const rg = fund.revenue_growth;
  if (typeof rg === "number" && Number.isFinite(rg))
    return { g: rg, quelle: "umsatz", note: `Umsatz letztes Jahr ${pz(rg)} (Ersatz: keine geprüfte Dreijahresreihe)` };
  const eg = fund.earnings_growth;
  if (typeof eg === "number" && Number.isFinite(eg))
    return { g: eg, quelle: "gewinn", note: `Gewinnwachstum ${pz(eg)} (Ersatz: kein Umsatzwachstum)` };
  return { g: standard, quelle: "standard", note: `Standard ${pz(standard)} (kein Wachstum bekannt)` };
}

export function dataCyclical(fund: Fund): boolean {
  const c = fund._cyclicality;
  if (!c || c.method !== CYCLICALITY_METHOD || !Array.isArray(c.margins)) return false;
  const xs = c.margins.filter((m): m is number => typeof m === "number" && Number.isFinite(m));
  if (xs.length < 4 || xs.length !== c.margins.length) return false;
  const mean = xs.reduce((a, b) => a + b, 0) / xs.length;
  if (Math.abs(mean) < 0.001) return false;
  const cv = Math.sqrt(xs.reduce((a, m) => a + (m - mean) ** 2, 0) / xs.length) / Math.abs(mean);
  if (typeof c.cv !== "number" || Math.abs(cv - c.cv) > 0.01 || !(cv > CYCLICALITY_THRESHOLD)) return false;
  // Robust (seit 19.11.2026, Entscheidung des Nutzers nach QA): auch ohne das am stärksten abweichende Jahr muss die
  // Schwankung über der Grenze liegen. Sonst macht ein einzelnes Verlust- oder Sonderjahr (Lufthansa, Umicore) bzw. eine
  // Rundung bei sehr kleinen Margen (Carrefour) die Firma zum Zykliker (am 19.11.: 235 von 509 Titeln).
  if (!((robustMarginCv(xs) ?? 0) > CYCLICALITY_THRESHOLD)) return false;
  // zyklik_regel_v2: Mindestausschlag und Aufbau aus dem Verlust
  if (!(cv * Math.abs(mean) >= ZYKLIK_MIN_STD) || margenAufbau(xs)) return false;
  const sector = normalisierenSektor(fund.sector, fund.industry);
  return sector !== "Financial Services" && !DEFENSIVE_SECTORS.has(sector);
}

/** Fair Value zur Zyklusmitte (zyklus_mitte_v1, seit 11.12.2026, Entscheidung des Nutzers). Bei Zyklikern rechneten
 *  EV/EBITDA und Ertragskraftwert mit dem aktuellen (Gipfel-)EBITDA; nur das Multiple war auf 8,5 begrenzt. Micron hatte
 *  so 81,7 % EBITDA-Marge gegen 46,8 % im Fünfjahresmittel. Jetzt wird EBITDA (und EBIT) um den Abstand der heutigen
 *  EBITDA-Marge zum Mittel der letzten bis zu ZM_JAHRE aufeinanderfolgenden Geschäftsjahre verschoben:
 *    EBITDA_mitte = EBITDA − (EBITDA-Marge heute − Schnitt) × Umsatz;  operative Marge entsprechend.
 *  Basis ist die EBITDA-Marge (zyklus_jahresreihe_v1), nicht die Nettomarge: Firmenwert-Abschreibungen und Sondergewinne
 *  verzerrten die Nettomarge (Probelauf: Take-Two +268 %). Abwärts bei jedem Zykliker mit prüfbarer Reihe; aufwärts nur bei
 *  nachgewiesener Margenschwankung (dataCyclical) und zyklischer Branche (branchenZyklisch), sonst würde struktureller
 *  Niedergang als Tal gelesen. Schutz in
 *  fairValue: Eine Absenkung darf den Fair Value nicht erhöhen (wegfallende Methoden), eine Anhebung ihn nicht senken. */
/** Regelstand des Fair Value für den Vorwärtstest (fv_regeln_kennung_v1, seit 14.12.2026, Entscheidung des Nutzers). Der Scanner
 *  schreibt ihn in jede Zeile; die Pipeline (forward_test.py, FV_REGELN) trennt Stände danach und mischt nie zwei Regelstände.
 *  Seit dem 29.11. landeten 31 Fair-Value-Änderungen in derselben Reihe, weil die Trennung nur über eine Zeitliste lief, die
 *  von Hand nachgezogen werden musste. Bei jeder Änderung an Fair Value oder 12M-Ziel neuen Namen vergeben und in FV_REGELN
 *  der Pipeline eintragen; ein Test der Pipeline prüft, dass beide übereinstimmen. */
// 15.12.2026: bewertung_15_12_2026 (quartal_eps_aus_gewinn_v1: abgeleitetes Quartals-EPS in der Prüfung der Konsensbasis).
// 20.12.2026: bewertung_20_12_2026. Nachgeholter Schnitt (eigenes Versäumnis): seit 15.12. ohne neue Kennung gemergt wurden
//   stichtag_5253_v1 (16.12.), yahoo_abschluss_bestaetigt_v1 (17.12.) und korrektur_schutz_kbv_ausfall_v2 (19.12.). Seitdem
//   erzwingt tests/fv-regeln-pruefsumme.test.mjs bei jeder Änderung der gebündelten Bewertungsdateien eine Entscheidung
//   (scripts/fv-pruefsumme.mjs, fv_regeln_pruefsumme_v1).
// 21.12.2026: bewertung_21_12_2026 (roic_quartal_eps_v1: ROIC füllt genau ein fehlendes Quartal in der Prüfung der Konsensbasis, P41).
// 22.12.2026: bewertung_22_12_2026 (jahrestausch_edinet_v1: vertauschte Geschäftsjahre bei 7011, 8697 und 8630, P47).
// 23.12.2026: bewertung_23_12_2026 (roic_abschluss_v1: ROIC-Abschluss für Geschäftsjahre, die Yahoo nicht liefert, P36).
// 23.12.2026: bewertung_29_12_2026 (buchwert_gattungen_v1, ROIC-Beträge bei Währungsumrechnung und Aktienbasis nachgetragen, P57).
// 23.12.2026: bewertung_30_12_2026 (ebitda_roic_v1: EBITDA einheitlich von ROIC, P58).
// 23.12.2026: bewertung_31_12_2026 (fv_nur_analyst_v1: Fair Value offen, wenn nur das Analystenziel trägt, P59).
// 24.12.2026: bewertung_01_01_2027 (vier_quartale_v1: Fair Value auf Basis der letzten vier Quartale, P60).
// 24.12.2026: bewertung_02_01_2027 (kurszeit_zeile_v1: Scanner rechnet mit dem neueren Kurs der Zeile, P64).
// 24.12.2026: bewertung_03_01_2027 (zins_letzter_wert_v1: letzter gültiger Zins bleibt bis zum Höchstalter, GBP 10 Tage, P65).
// 25.12.2026: bewertung_04_01_2027 (ebitda_operativ_v1: EBITDA unter dem operativen Ergebnis wird operativ gerechnet, P71).
// 25.12.2026: bewertung_05_01_2027 (zyklus_operativ_v1, abschreibung_vorabschluss_v1: Einmalposten früherer Jahre, fehlendes EBIT, P75).
// 26.12.2026: bewertung_06_01_2027 (yahoo_abschluss_bestaetigt_v1 erweitert: 42 gehaltene Abschlüsse gelten wieder, P79).
// 26.12.2026: bewertung_07_01_2027 (neue_aktien_nach_abschluss_v1: Fair Value offen bei neuer Aktienzahl nach dem Stichtag, P79).
// 26.12.2026: bewertung_08_01_2027 (buchwert_geschaeftsbericht_v1: Investec mit Buchwert laut Bericht, P79).
// 27.12.2026: bewertung_09_01_2027 (gewinn_stammaktionaere_v1: Buchwert-Methode der Finanzwerte ohne Vorzugs- und Nachranganteil, P82).
// 27.12.2026: bewertung_10_01_2027 (alle_gattungen_v2: Aktienzahl aller Gattungen ab 5 % Abstand, belegt durch Stichtag, Jahresschnitt oder Quartal, P80).
// 27.12.2026: bewertung_11_01_2027 (substanzwert_bericht_v1: Beteiligungsholding mit gemeldetem Substanzwert statt EV/EBITDA, Ertragswert und Buchwert, P84).
// 27.12.2026: bewertung_12_01_2027 (umbau_nach_abschluss_v1: Fair Value offen nach großem Kauf oder Verkauf mit anderem Umsatzwachstum, P81).
// 27.12.2026: bewertung_13_01_2027 (marktdaten_frist_v2: Aktienzahl, Band, Analystenziel und Beta gelten 7 statt 4 Tage ab Kurszeit, P86).
// 28.12.2026: bewertung_14_01_2027 (konsens_uebergang_v1: nach dem Jahresende zählt bis 120 Tage die Schätzung für das Folgejahr, P89; Pfund-Zins gilt 14 statt 10 Tage, P90).
// 28.12.2026: bewertung_15_01_2027 (eps_ohne_abschluss_v1: EPS des Anbieters offen, wenn die gemeldeten Quartale einen Verlust ergeben und kein eigener Jahresabschluss vorliegt, P79).
// 28.12.2026: bewertung_16_01_2027 (cash_edinet_v1: fehlendes Geschäftsjahr der Cash-Conversion aus EDINET, nur Japan, P91).
// 28.12.2026: bewertung_17_01_2027 (stammkapital_v1: Buchwert, KBV und Eigenkapitalrendite der Finanzwerte ohne Vorzugsaktien und Nachranganleihen, P82).
// 29.12.2026: bewertung_18_01_2027 (umsatz_roic_jahr_v1: Jahresumsatz aus ROIC bei US-Titeln, deren SEC-Umsatz nur ein Teil ist, P97).
// 30.12.2026: bewertung_19_01_2027 (eigenkapital_jahresreihe_v1: Eigenkapital bei 25 US-Titeln; eps_jahresreihe_v1: CaixaBank, P103).
// 30.12.2026: bewertung_20_01_2027 (capex_abgleich_v1: Cash-Conversion aus Yahoo, wenn die Investitionen von ROIC stark abweichen, P95).
// 30.12.2026: bewertung_21_01_2027 (vier_quartale_finanz_v1: Gewinn, EPS und Eigenkapitalrendite der Finanzwerte aus den letzten vier Quartalen, P105).
// 30.12.2026: bewertung_22_01_2027 (jahr_bericht_v1: fehlendes ältestes Jahr der Zyklusreihe aus dem Originalbericht, SanDisk).
// 30.12.2026: bewertung_23_01_2027 (fcff_abgleich_v1: freier Cashflow vor Zinsen mit den Investitionen aus Yahoo, P107).
// 31.12.2026: bewertung_24_01_2027 (wachstum_erwartung_v1: kleineres aus Dreijahreswachstum und Umsatzkonsens, P112).
// 31.12.2026: bewertung_25_01_2027 (schulden_bericht_v1: Gesamtschulden laut Konzernbilanz, wenn der Anbieter nur Leasing meldet, P118).
// 31.12.2026: bewertung_26_01_2027 (einmalgewinn_quartal_v1: Einmalgewinne in den letzten vier Quartalen begrenzt, P123).
// 31.12.2026: bewertung_27_01_2027 (wachstum_pfad_v1: erwartetes Umsatzwachstum Jahr für Jahr, wenn das zweite Jahr bremst, P124).
// 31.12.2026: bewertung_28_01_2027 (fv_mindestgewicht_v1: Fair Value offen, wenn die eigenen Methoden unter einem Drittel des Gewichts tragen, P116).
// 31.12.2026: bewertung_29_01_2027 (fcff_abgeleitet_v1: freier Cashflow bei Verlust oder Steuerertrag aus den Bestandteilen, P109).
// 01.01.2027: bewertung_30_01_2027 (einmalgewinn_jahr_v1: belegte Einmalgewinne im Jahresabschluss begrenzt, P123).
// 01.01.2027: bewertung_31_01_2027 (umsatzbasis_abschluss_v1: Umsatzerwartung auch bei Yen-Abschlüssen, gegen den geprüften Abschlussumsatz, P120).
// 01.01.2027: bewertung_01_02_2027 (capex_bericht_v1: Investitionen aus dem Geschäftsbericht, wenn beide Anbieter einen Teil auslassen, NextEra, P109).
// 01.01.2027: bewertung_02_02_2027 (Pfund-Zins gilt 30 statt 14 Tage, P90).
// 01.01.2027: bewertung_03_02_2027 (eigenkapital_geschaeftsbericht_v1: Eigenkapital von Münchener Rück und Belimo, P109).
// 02.01.2027: bewertung_04_02_2027 (Yen-Zins gilt 14 statt 7 Tage, P136).
// 02.01.2027: bewertung_05_02_2027 (laenderaufschlag_china_v1: 0,91 Prozentpunkte für chinesische Titel in Hongkong und PDD, P132).
// 02.01.2027: bewertung_06_02_2027 (zeile_wie_bewertung_v1: Vergleichsfirmen mit denselben Kennzahlen wie in ihrer eigenen Bewertung, P137).
// 02.01.2027: bewertung_07_02_2027 (alle_gattungen_v3, gesamtzahl_stichtag_v1: Aktienzahl ohne Abschluss oder bei falscher Gesamtzahl vom Bilanzstichtag, P135).
// 02.01.2027: bewertung_08_02_2027 (boersenwechsel_v1: Abschlüsse der früheren Notierung nach einem Börsenwechsel, GM und Kraft Heinz, P109).
export const FV_REGELN_VERSION = "bewertung_08_02_2027";
export const ZYKLUS_MITTE_METHODE = "zyklus_mitte_v1", ZYKLUS_REIHE_METHODE = "zyklus_jahresreihe_v1";
/** Höchstens so viele Jahre im Schnitt, mindestens ZM_MIN_JAHRE; jüngstes Jahr höchstens ZM_MAX_ALTER Jahre alt. */
export const ZM_JAHRE = 5, ZM_MIN_JAHRE = 4, ZM_MAX_ALTER = 2;
/** Verkürzte Historie im Tief (zyklus_tief_historie_v1, seit 13.12.2026, Entscheidung des Nutzers). Befund 13.12.: SanDisk hat
 *  4 Jahre (2023–2026), davon 3 mit negativer EBITDA-Marge im tiefsten Einbruch bei Flash-Speicher; Schnitt 3,9 % gegen 65 %
 *  heute. EV/EBITDA, Buchwert und Ertragswert lagen beim 0,07- bis 0,29-Fachen des Kurses, der Fair Value hing fast nur am
 *  Analystenziel (42 oder 90 je nach Kursanker). Ein kurzer Schnitt aus überwiegend Verlustjahren ist keine Zyklusmitte; das
 *  gemeldete Gipfel-EBITDA wäre ebenso falsch (Fair Value 113). Regel: Weniger als ZM_JAHRE Jahre und mehr als
 *  ZM_TIEF_MAX_VERLUSTJAHRE Jahre mit negativer EBITDA-Marge → EV/EBITDA und Ertragswert offen, Fair Value offen (beide tragen
 *  60 % des Zykliker-Gewichts, keine Neugewichtung aus Buchwert und Analystenziel). Am 13.12. betroffen: nur SanDisk (von 325
 *  Zyklikern haben 9 nur 4 Jahre, die übrigen 8 höchstens ein Verlustjahr). Mit 5 Jahren gilt der Schnitt wie bisher. */
export const ZM_TIEF_METHODE = "zyklus_tief_historie_v1", ZM_TIEF_MAX_VERLUSTJAHRE = 1;
export interface ZyklusMitte {
  methode: string; angewandt: boolean; grund: string | null;
  marge_heute: number | null; marge_schnitt: number | null; jahre: number | null; von: number | null; bis: number | null;
  verschiebung: number | null; richtung: "abwaerts" | "aufwaerts" | "keine" | null;
  ebitda_gemeldet: number | null; ebitda_mitte: number | null;
  /** fairValue: Fair Value ohne Zyklusmitte und ob der Schutz gegriffen hat. */
  fv_ohne?: number | null; geschuetzt?: boolean;
  /** Verkürzte Historie im Tief (ZM_TIEF_METHODE): EV/EBITDA, Ertragswert und Fair Value offen. */
  tief?: { methode: typeof ZM_TIEF_METHODE; verlustjahre: number } | null;
  /** Frühere Jahre des Schnitts, die operativ gerechnet sind (zyklus_operativ_v1). */ operativ_jahre?: number[];
  /** Jahre des Schnitts aus dem Originalbericht (jahr_bericht_v1). */ bericht_jahre?: number[];
}
function zmOffen(grund: string, extra: Partial<ZyklusMitte> = {}): ZyklusMitte {
  return { methode: ZYKLUS_MITTE_METHODE, angewandt: false, grund, marge_heute: null, marge_schnitt: null, jahre: null, von: null, bis: null,
    verschiebung: null, richtung: null, ebitda_gemeldet: null, ebitda_mitte: null, ...extra };
}
export function zyklusMitte(fund: Fund, preset: Playbook, heute = new Date()): ZyklusMitte | null {
  if (preset !== "cyclical" || fund._zyklus_roh) return null;
  const h = fund._cyclicality?.history;
  if (!h || h.method !== ZYKLUS_REIHE_METHODE || !Array.isArray(h.rows)) return zmOffen("EBITDA-Jahresreihe fehlt");
  // Jüngste aufeinanderfolgende Jahre mit EBITDA-Marge, neuestes zuerst; ein Loch beendet die Reihe.
  const rows = [...h.rows].filter((r) => r && Number.isInteger(r.year)).sort((a, b) => b.year - a.year);
  const xs: number[] = []; const jahre: number[] = [];
  for (const r of rows) {
    if (jahre.length && r.year !== jahre[jahre.length - 1] - 1) break;
    const m = r.ebitda_margin;
    if (typeof m !== "number" || !Number.isFinite(m)) break;
    if (Math.abs(m) > 1) return zmOffen(`EBITDA-Marge ${r.year} außerhalb von ±100 %`);
    xs.push(m); jahre.push(r.year);
    if (xs.length >= ZM_JAHRE) break;
  }
  if (xs.length < ZM_MIN_JAHRE) return zmOffen(`EBITDA-Marge für weniger als ${ZM_MIN_JAHRE} aufeinanderfolgende Jahre`);
  if (jahre[0] < heute.getUTCFullYear() - ZM_MAX_ALTER) return zmOffen(`jüngstes Geschäftsjahr der Reihe (${jahre[0]}) älter als ${ZM_MAX_ALTER} Jahre`);
  const schnitt = xs.reduce((a, b) => a + b, 0) / xs.length;
  // Operativ gerechnete frühere Jahre (zyklus_operativ_v1, P75), nur soweit sie im Schnitt stehen.
  const opJahre = h.operativ_methode === ZYKLUS_OPERATIV_METHODE && Array.isArray(h.operativ_jahre) ? h.operativ_jahre.filter((j: number) => jahre.includes(j)) : [];
  const berichtJahre = Array.isArray(h.bericht_jahre) ? h.bericht_jahre.filter((j: number) => jahre.includes(j)) : [];
  const periode = { marge_schnitt: schnitt, jahre: xs.length, von: jahre[jahre.length - 1], bis: jahre[0], ...(opJahre.length ? { operativ_jahre: opJahre } : {}), ...(berichtJahre.length ? { bericht_jahre: berichtJahre } : {}) };
  const verlustjahre = xs.filter((m) => m < 0).length;
  if (xs.length < ZM_JAHRE && verlustjahre > ZM_TIEF_MAX_VERLUSTJAHRE)
    return zmOffen(`verkürzte Historie im Tief: ${xs.length} Jahre (${periode.von}–${periode.bis}), davon ${verlustjahre} mit negativer EBITDA-Marge`,
      { ...periode, tief: { methode: ZM_TIEF_METHODE, verlustjahre } });
  const rev = fund.revenue, ebitda = fund.ebitda;
  if (!(typeof rev === "number" && rev > 0) || typeof ebitda !== "number" || !Number.isFinite(ebitda)) return zmOffen("Umsatz oder EBITDA fehlt", periode);
  // Szenario (szenario_zyklusmitte_v1, seit 23.12.2026, P54): Verschiebung aus dem unveränderten EBITDA, danach mit dem
  // Szenariofaktor skaliert, also EBITDA-Mitte × Faktor. Vorher wurde die Marge des Szenarios auf den Schnitt zurückgezogen;
  // das hob die Verschiebung auf, der Ertragswert stieg im Bear-Fall sogar (183 Titel mit vertauschten Methoden).
  const op = typeof fund._szenario_op === "number" && fund._szenario_op > 0 ? fund._szenario_op : 1;
  const heuteM = ebitda / op / rev;
  const basis = { ...periode, marge_heute: heuteM, ebitda_gemeldet: ebitda };
  if (Math.abs(heuteM) > 1) return zmOffen("EBITDA-Marge heute außerhalb von ±100 %", basis);
  let d = heuteM - schnitt;
  let richtung: ZyklusMitte["richtung"] = d > 0 ? "abwaerts" : d < 0 ? "aufwaerts" : "keine";
  let grund: string | null = null;
  // Anhebung nur bei nachgewiesener Margenschwankung UND zyklischer Branche: Probelauf 11.12.2026 hob sonst Werbeagentur,
  // Telekom und Spielwaren (WPP +45 %, Telefónica +28 %, Hasbro +24 %), deren Marge strukturell sinkt.
  if (d < 0 && !(dataCyclical(fund) && branchenZyklisch(fund))) { d = 0; richtung = "keine"; grund = "Marge unter dem Schnitt, aber nicht nachweislich zyklisch (Margenschwankung und zyklische Branche verlangt): keine Anhebung"; }
  return { methode: ZYKLUS_MITTE_METHODE, angewandt: true, grund, ...basis, verschiebung: d * op, richtung, ebitda_mitte: ebitda - d * op * rev };
}
/** Satz für „Berechnung und Datenqualität“; amber, wenn die Verschiebung den Wert senkt oder die Zyklusmitte offen ist. */
export function zyklusMitteText(z: ZyklusMitte | null): { text: string; amber: boolean } | null {
  if (!z) return null;
  const p = (x: number | null) => x === null ? "–" : (x * 100).toLocaleString("de-DE", { maximumFractionDigits: 1, minimumFractionDigits: 1 }) + " %";
  if (z.tief) return { text: `Zyklusmitte nicht bestimmbar (${z.tief.methode}): ${z.grund}. EV/EBITDA, Ertragskraftwert und Fair Value bleiben offen; weder der kurze Schnitt noch das gemeldete EBITDA taugen als Zyklusmitte.`, amber: true };
  if (!z.angewandt) return { text: `Zyklusmitte offen: ${z.grund}. EV/EBITDA und Ertragskraftwert rechnen mit dem gemeldeten EBITDA; ein Gipfel oder Tal ist nicht bereinigt.`, amber: true };
  const kopf = `Zyklusmitte (${z.methode}): EBITDA-Marge heute ${p(z.marge_heute)}, Schnitt ${z.von}–${z.bis} (${z.jahre} Jahre) ${p(z.marge_schnitt)}.${z.operativ_jahre?.length ? ` ${z.operativ_jahre.join(", ")} operativ gerechnet, weil die Quelle dort Einmalposten abzieht; Firmen mit früheren Wertminderungen sehen dadurch besser aus.` : ""}${z.bericht_jahre?.length ? ` ${z.bericht_jahre.join(", ")} stammt aus dem Originalbericht der Firma, die Datenquelle hat dieses Jahr nicht.` : ""}`;
  if (z.richtung === "keine" || !z.verschiebung) return { text: `${kopf} ${z.grund ?? "Keine Verschiebung."}`, amber: false };
  const pp = Math.abs(z.verschiebung * 100).toLocaleString("de-DE", { maximumFractionDigits: 1, minimumFractionDigits: 1 });
  const ab = z.richtung === "abwaerts";
  const ohne = !(typeof z.ebitda_mitte === "number" && z.ebitda_mitte > 0) ? " Zur Zyklusmitte bleibt kein positives EBITDA; EV/EBITDA und Ertragskraftwert entfallen." : "";
  const schutz = z.geschuetzt && z.fv_ohne ? ` Schutzregel: Ohne die wegfallenden Methoden läge der Wert ${ab ? "über" : "unter"} dem ungeglätteten Fair Value; es gilt dieser (${z.fv_ohne.toLocaleString("de-DE", { maximumFractionDigits: 2 })}).` : "";
  return { text: `${kopf} EV/EBITDA und Ertragskraftwert rechnen mit einer um ${pp} Prozentpunkte vom Umsatz ${ab ? "gesenkten" : "angehobenen"} Marge statt mit dem ${ab ? "Gipfel" : "Tal"}.${ohne}${schutz}`, amber: ab };
}
/** Fund mit EBITDA und operativer Marge zur Zyklusmitte (nur wenn angewandt), sonst unverändert. */
export function zyklusFund(fund: Fund, preset: Playbook): Fund {
  const z = zyklusMitte(fund, preset);
  if (!z?.angewandt || !z.verschiebung) return fund;
  const om = fund.operating_margin;
  return { ...fund, ebitda: z.ebitda_mitte, operating_margin: typeof om === "number" && Number.isFinite(om) ? om - z.verschiebung : om };
}

/** Zykliker nach Branche oder Sektor (dieselbe Regel wie im Playbook, ohne die Margenschwankung). */
export function branchenZyklisch(fund: Fund): boolean {
  const sector = normalisierenSektor(fund.sector, fund.industry);
  const industry = (fund.industry ?? "").toLowerCase();
  return !DEFENSIVE_SECTORS.has(sector) && sector !== "Financial Services" &&
    (CYCLICAL_SECTORS.has(sector) || CYCLICAL_INDUSTRIES.includes(industry.trim()));
}

export function classifyPlaybook(fund: Fund): Playbook {
  const sector = normalisierenSektor(fund.sector, fund.industry);
  const industry = (fund.industry ?? "").toLowerCase();
  if (dataCyclical(fund)) return "cyclical";
  if (sector === "Financial Services" && !paymentNetwork(fund)) return "financial";
  if (!DEFENSIVE_SECTORS.has(sector)) {
    if (CYCLICAL_SECTORS.has(sector) || CYCLICAL_INDUSTRIES.includes(industry.trim())) return "cyclical";
  }
  // Seit 19.11.2026 (Entscheidung des Nutzers nach QA): Wachstumsmodell nach dem Dreijahres-Umsatz, damit eine einzelne
  // Übernahme (Italgas +41,5 %) kein Wachstumstitel macht; ohne Reihe wie bisher nach dem letzten Jahr.
  let g = umsatzCagr3(fund)?.cagr ?? fund.revenue_growth;
  if (g === null || g === undefined) g = fund.earnings_growth ?? 0;
  if (g >= 0.25) return "inflection";
  return "quality";
}

/** Endwachstum des DCF je Titel (seit 19.11.2026, Entscheidung des Nutzers nach QA): durchschnittliches Umsatzwachstum p. a.
 *  über drei Geschäftsjahre (reihe_umsatz, drei aufeinanderfolgende Jahre, alle Werte > 0), begrenzt auf 0 bis
 *  V.terminal_growth (2,5 %). Vorher galt für alle 2,5 % ewiges Wachstum, auch bei stagnierendem oder schrumpfendem Umsatz
 *  (Comcast: DCF ~52 bei Kurs 25). Ohne gültige Reihe bleibt es bei 2,5 %, gekennzeichnet (source "standard"). */
export interface TerminalGrowth { value: number; source: "umsatz_3j" | "standard"; cagr: number | null; note: string }
export function terminalGrowth(fund: Fund): TerminalGrowth {
  const std: TerminalGrowth = { value: V.terminal_growth, source: "standard", cagr: null, note: `Endwachstum ${(V.terminal_growth * 100).toFixed(1)} % (Standard; keine geprüfte Dreijahres-Umsatzreihe)` };
  const u = umsatzCagr3(fund);
  if (!u) return std;
  const cagr = u.cagr, value = Math.max(0, Math.min(V.terminal_growth, cagr));
  return { value, source: "umsatz_3j", cagr, note: `Endwachstum ${(value * 100).toFixed(1)} % (Umsatz ${u.von}–${u.bis}: ${(cagr * 100).toFixed(1)} % p. a., begrenzt auf 0–${(V.terminal_growth * 100).toFixed(1)} %)` };
}

/** Risikoloser Zins je Währung (seit 17.11.2026, Entscheidung des Nutzers nach QA): Rendite 10-jähriger Staatsanleihen
 *  aus amtlichen Tagesquellen (Pipeline scripts/export_rates.py, cf_rates.json, Methode gov_10y_v1), beim Lesen geprüft:
 *  Methode, Währung der Notierung (bei Anzeige in EUR die Ursprungswährung), Stichtag höchstens RATES_MAX_AGE_DAYS alt und
 *  nicht in der Zukunft, Wert zwischen −1 % und 15 %. Die Untergrenze der Kapitalkosten ist dann relativ: Zins +
 *  WACC_FLOOR_SPREAD (vorher fest 8,5 %, die bei 182 von 301 EUR- und 172 von 225 JPY-Titeln griff). Ohne gültigen Wert
 *  bleibt alles wie bisher (4,2 % und Boden 8,5 %), gekennzeichnet als fallback_us_constant (CHF, DKK, PLN: keine Tagesquelle). */
export const RATES_MONTHLY_MAX_AGE_DAYS = 75;
export const RATES_METHOD = "gov_10y_v1", RATES_MAX_AGE_DAYS = 7, WACC_FLOOR_SPREAD = 0.04, WACC_FLOOR_FIXED = 0.085;
/** Höchstalter in Kalendertagen je Währung (P65, 24.12.2026; GBP seit 01.01.2027 30, vorher 14 und 10, P90): Die Bank of England
 *  pausiert über Weihnachten bis ins neue Jahr. In 30 Tagen bewegte sich der Zins seit 2016 in 95 % der Fälle um höchstens 0,48 Prozentpunkte;
 *  der US-Ersatz lag am 01.01.2027 um 0,84 daneben. JPY seit 02.01.2027 14 (P136): Das Finanzministerium
 *  pausiert über Neujahr; der US-Ersatz lag 1,44 daneben. Ältere Tageswerte als RATES_MAX_AGE_DAYS nennt der Hinweistext. */
export const RATES_MAX_AGE_BY_CURRENCY: Record<string, number> = { GBP: 30, JPY: 14 };
export interface RiskFree { value: number; floor: number; source: "gov_10y" | "fallback_us_constant"; currency: string; as_of: string | null; label: string; note: string | null; aufschlag?: number }
/** Zins der Notierung, bei chinesischen Titeln (Hongkong, PDD) mit Länderaufschlag auf Zins und Untergrenze (laenderaufschlag_china_v1, P132). */
export function riskFree(fund: Fund, now = Date.now()): RiskFree {
  const z = zinsDerWaehrung(fund, now), a = fund._laenderaufschlag_aus ? null : laenderaufschlag(fund as Record<string, any>, now);
  return a ? { ...z, value: z.value + a.wert, floor: z.floor + a.wert, aufschlag: a.wert, label: `${((z.value + a.wert) * 100).toFixed(2)} %, ${a.text}; Zins ohne Aufschlag ${z.label}` } : z;
}
function zinsDerWaehrung(fund: Fund, now: number): RiskFree {
  const f = fund as Record<string, any>;
  const raw = String(f._native_currency ?? fund.currency ?? "");
  const cur = raw === "GBp" || raw === "GBX" ? "GBP" : raw;
  const fallback = (note: string): RiskFree => ({ value: V.risk_free_rate, floor: WACC_FLOOR_FIXED, source: "fallback_us_constant", currency: cur, as_of: null,
    label: `${(V.risk_free_rate * 100).toFixed(1)} % (US-Konstante)`, note });
  const doc = f._rates;
  if (!doc || doc.schema !== 1 || doc.method !== RATES_METHOD) return fallback("Zinsdatei fehlt oder unbekanntes Format");
  const r = doc.rates?.[cur];
  if (!r) return fallback(`Kein amtlicher 10-Jahres-Zins für ${cur || "unbekannte Währung"}` + (doc.issues?.[cur] ? `: ${doc.issues[cur]}` : ""));
  const at = Date.parse(r.as_of), tage = Math.floor((now - at) / 86400000);
  if (!(typeof r.value === "number" && Number.isFinite(r.value) && r.value > -0.01 && r.value < 0.15)) return fallback(`Zins für ${cur} außerhalb des plausiblen Bereichs`);
  // Monatswerte (DKK, PLN aus der EZB-Reihe, seit 19.11.2026) dürfen bis RATES_MONTHLY_MAX_AGE_DAYS alt sein, gekennzeichnet.
  const monthly = r.frequency === "monthly", maxAge = monthly ? RATES_MONTHLY_MAX_AGE_DAYS : RATES_MAX_AGE_BY_CURRENCY[cur] ?? RATES_MAX_AGE_DAYS;
  if (!Number.isFinite(at) || at > now + 86400000 || tage > maxAge) return fallback(`Zins für ${cur} veraltet oder ungültig datiert`);
  return { value: r.value, floor: r.value + WACC_FLOOR_SPREAD, source: "gov_10y", currency: cur, as_of: r.as_of,
    label: `${(r.value * 100).toFixed(2)} % (${r.source}, ${monthly ? "Monatswert " : ""}Stand ${r.as_of}${r.uebernommen ? ", letzter gültiger Wert, neuer Abruf gescheitert" : !monthly && tage > RATES_MAX_AGE_DAYS ? `, ${tage} Tage alt, die Quelle nennt noch nichts Neueres` : ""})`, note: monthly ? `Monatswert (Höchstalter ${RATES_MONTHLY_MAX_AGE_DAYS} Tage)` : null };
}

export function wacc(beta: number | null | undefined,
  market_cap: number | null | undefined,
  total_debt: number | null | undefined, tax_rate?: number,
  rf: Pick<RiskFree, "value" | "floor"> = { value: V.risk_free_rate, floor: WACC_FLOOR_FIXED }): number {
  const tax = tax_rate ?? V.tax_rate;
  const re = rf.value + (beta ?? V.default_beta) * V.equity_risk_premium;
  const rd = rf.value + 0.015;
  const e = market_cap ?? 0.0;
  const d = total_debt ?? 0.0;
  const tot = e + d;
  const w = tot <= 0 ? re : (e / tot) * re + (d / tot) * rd * (1 - tax);
  return Math.max(w, rf.floor);
}

export interface FcfBasis {
  basis: number | null; gemeldet: number | null; normalisiert: number | null;
  conversion: number | null; quelle: "normalisiert" | "gemeldet";
  /** Faktor, mit dem der Jahresüberschuss wegen eines vermuteten Sondereffekts gekürzt wurde (epsBasis), sonst null. */
  sondereffekt_faktor?: number | null;
  /** Grund, aus dem der gemeldete freie Cashflow nicht zählt (fcf_capex_nachweis_v1), sonst null. */
  grund?: string | null;
}

/** Prüft den Investitionsnachweis beim Lesen erneut auf Methode und Form; ohne gültigen Nachweis zählt der gemeldete FCF nicht. */
export function fcfNachweis(fund: Fund): { ok: boolean; grund: string | null } {
  const n = (fund as Record<string, any>).fcf_investitionen;
  if (!n || typeof n !== "object" || n.method !== FCF_CAPEX_METHOD || typeof n.nachweis !== "boolean")
    return { ok: false, grund: "Investitionsnachweis für den gemeldeten freien Cashflow fehlt (ROIC-Cashflow-Rechnung nicht geprüft)" };
  if (n.nachweis) return { ok: true, grund: null };
  return { ok: false, grund: typeof n.grund === "string" && n.grund ? n.grund : "Freier Cashflow ohne Investitionsnachweis" };
}
export function fcfBasis(fund: Fund, conversion?: number | null): FcfBasis {
  const gemeldet = fund.free_cashflow ?? null;
  const conv = conversion ?? fund.cash_conversion ?? null;
  // Sondereffekt (seit 19.11.2026, Entscheidung des Nutzers): Rechnen die Kurs-Gewinn-Methoden mit dem Konsens-EPS
  // (epsBasis), wird auch der Jahresüberschuss der normalisierten Basis im selben Verhältnis gekürzt (Konsens ÷ berichtet).
  // Vorher enthielt der DCF den Sondereffekt weiter (Comcast: Fair Value 3x Kurs, "kauf").
  const eb = epsBasis(fund);
  const faktor = eb.source !== "reported" && fund.eps_trailing && fund.eps_trailing > 0 && eb.eps && eb.eps > 0 ? eb.eps / fund.eps_trailing : null;
  const ni = fund.net_income != null && faktor !== null ? fund.net_income * faktor : fund.net_income ?? null;
  // Gepruefte mehrjaehrige Conversion <= 0: freier Cashflow ueber 3-5 Jahre in Summe nicht positiv -> DCF offen,
  // kein Rueckfall auf einen einzelnen besseren Jahreswert (cash-conversion.ts, seit 13.11.2026).
  if (conv !== null && conv <= 0) return { basis: null, gemeldet, normalisiert: null, conversion: conv, quelle: "normalisiert", sondereffekt_faktor: faktor };
  // Investitionen von ROIC und Yahoo widersprechen sich, und Yahoo hat keinen Ersatz (capex_abgleich_v1, P95): Der gemeldete
  // freie Cashflow stammt aus derselben ROIC-Zeile und zählt deshalb auch nicht.
  if (conv === null && (fund as Record<string, any>).cash_conversion_origin === "capex_konflikt")
    return { basis: null, gemeldet, normalisiert: null, conversion: null, quelle: "gemeldet", sondereffekt_faktor: faktor, grund: "Investitionen von ROIC und Yahoo widersprechen sich, freier Cashflow offen" };
  const normal = conv && ni && ni > 0 ? ni * conv : null;
  let basis: number | null, quelle: "normalisiert" | "gemeldet";
  let grund: string | null = null;
  if (normal && normal > 0) { basis = normal; quelle = "normalisiert"; }
  else {
    // Investitionsnachweis (fcf_capex_nachweis_v1, seit 14.12.2026, Entscheidung des Nutzers): Der gemeldete freie Cashflow
    // zählt nur, wenn die Quelle Investitionen meldet oder ihr FCF vom operativen Cashflow abweicht (roic.ts). Sonst offen.
    const nw = fcfNachweis(fund);
    quelle = "gemeldet";
    if (gemeldet !== null && !nw.ok) { basis = null; grund = nw.grund; } else basis = gemeldet;
  }
  return { basis, gemeldet, normalisiert: normal, conversion: conv, quelle, sondereffekt_faktor: faktor, grund };
}

/** Cashflow-Basis für den Reverse DCF (Erwartungslücke), seit 16.11.2026 dieselbe wie im DCF (Entscheidung des Nutzers):
 *  Gewinn × geprüfte Cash-Conversion, sonst berichteter FCFF. Nach einem übernommenen Jahresblock gibt es keinen
 *  berichteten FCFF mehr (CFO − Capex ist kein FCFF); ohne beide bleibt die Lücke offen. */
export function reverseDcfInput(fund: Fund): { fund: Fund; quelle: "normalisiert" | "gemeldet"; ebene: DcfEbene } | null {
  const b = fcfBasis(fund);
  if (!(b.basis && b.basis > 0)) return null;
  return { fund: { ...fund, free_cashflow: b.basis }, quelle: b.quelle, ebene: dcfEbene(b.quelle) };
}

/** Zerlegung des zweistufigen DCF (seit 22.11.2026, Messung US-Abstand): gleiche Rechnung wie bisher, nur mit offengelegten
 *  Eingängen und Teilwerten. grund nennt, warum kein Wert entsteht. Die Kapitalkosten-Bestandteile stehen einzeln da
 *  (Zins, Beta, Eigenkapitalkosten, Untergrenze, Mindestabstand zum Endwachstum), damit der Regionsvergleich sie trennen kann. */
export type DcfZerlegung = {
  wert: number | null; grund: string | null;
  fcf_basis: number | null; fcf_quelle: FcfBasis["quelle"] | null; conversion: number | null;
  g1: number | null; /** Zweites Jahr, nur mit Jahrespfad (wachstum_pfad_v1). */ g2: number | null; g1_quelle: WachstumQuelle | null; g_term: number; g_term_quelle: TerminalGrowth["source"];
  rf: number; rf_quelle: RiskFree["source"]; beta: number; re: number; wacc_roh: number; untergrenze: number;
  r: number; r_bindung: "eigenkapitalkosten" | "wacc" | "untergrenze" | "abstand_endwachstum"; methode: typeof DCF_METHODE | typeof DCF_METHODE_FCFF;
  fremdanteil: number | null; pv_explizit: number | null; pv_endwert: number | null; nettoschulden: number | null; aktien: number | null;
};
/** Gründe, aus denen der DCF trotz vorhandener Eingänge offen bleibt (seit 22.11.2026, Entscheidung des Nutzers nach Prüfung
 *  der 64 Titel mit „Nettoschulden über Unternehmenswert“):
 *  - Finanzmodell: Banken, Versicherer, Immobilien und Leasing rechnen ohne DCF (Gewicht 0); vorher stand dort irreführend
 *    „Nettoschulden über Unternehmenswert“ (24 Titel), weil Bank- und Objektschulden als Nettoschulden zählen.
 *  - Finanzsparte (finanzsparte.ts): Nettoschulden enthalten das Finanzierungsgeschäft, der Cashflow nicht dessen Ertrag.
 *  - Gewinnknick (cash-conversion.ts): nur wenn die Basis „Gewinn × Conversion“ wäre; ein Gewinn unter 50 % des
 *    Mehrjahresschnitts macht sie unbrauchbar. Der berichtete freie Cashflow (Rückfall ohne Conversion) ist nicht betroffen.
 *  Nur der DCF; Reverse DCF und Erwartungslücke bleiben unverändert (eigene Entscheidung, Risikoscore). */
export function dcfSperre(fund: Fund, preset: Playbook = "quality"): string | null {
  if (preset === "financial") return "Finanzmodell ohne DCF";
  const fs = fund.finanzsparte;
  if (fs) return `Konzern mit Finanzsparte (${fs.sparte}): Nettoschulden enthalten das Finanzierungsgeschäft, DCF nicht aussagekräftig`;
  const k = fund.gewinn_knick, fb = fcfBasis(fund);
  if (k && fb.quelle === "normalisiert" && fb.basis && fb.basis > 0)
    return `Gewinn eingebrochen: Geschäftsjahr bis ${k.bis} bei ${Math.round(k.quote * 100)} % des Schnitts über ${k.jahre} Jahre, normalisierter Cashflow nicht belastbar`;
  return null;
}
/** DCF als Eigenkapital-Rechnung (dcf_fcfe_v1, seit 13.12.2026, Entscheidung des Nutzers). Die Cashflow-Basis (Gewinn ×
 *  Cash-Conversion bzw. berichteter freier Cashflow) liegt nach Zinsen, ist also ein Eigenkapital-Cashflow. Bis 13.12. wurde
 *  sie mit dem WACC abgezinst und danach noch die Nettoschulden abgezogen: Schulden zählten doppelt (niedrigerer Zins im
 *  Nenner und Abzug), Zins und Cashflow passten nicht zusammen. Jetzt: Abzinsung mit den Eigenkapitalkosten
 *  (rf + Beta × Risikoprämie, Untergrenze rf + WACC_FLOOR_SPREAD, Abstand zum Endwachstum ≥ DCF_ABSTAND_MIN), Ergebnis ist
 *  direkt der Eigenkapitalwert, ohne Abzug der Nettoschulden. Messung 13.12. (1.342 Titel): DCF-Wert im Median × 1,09,
 *  bei Nettoschulden > 25 % des Unternehmenswerts × 1,62, bei Nettokasse × 0,94. Siehe BEWERTUNG-DCF.md. */
export const DCF_METHODE = "dcf_fcfe_v1", DCF_ABSTAND_MIN = 0.045;
/** Unternehmens-DCF für den gemeldeten freien Cashflow (dcf_fcff_v1, seit 14.12.2026, Entscheidung des Nutzers). Der
 *  gemeldete Wert (ROIC ttm_free_cash_flow_firm) ist ein FCFF vor Zinsen. Auf Eigenkapitalebene fehlte ihm die Schuldenlast
 *  (16 Titel, GIS mit Nettoschulden 73 % des Börsenwerts). Jetzt passt der Zins zum Cashflow: Abzinsung mit dem WACC
 *  (Eigenkapitalkosten und Fremdkapitalkosten Zins + 1,5 Pp. nach Steuern, gewichtet mit Börsenwert und Bruttoschulden,
 *  Untergrenze Zins + WACC_FLOOR_SPREAD, Abstand zum Endwachstum ≥ DCF_ABSTAND_MIN), dann Abzug der Nettoschulden. Die
 *  normalisierte Basis (Gewinn × Cash-Conversion) liegt nach Zinsen und bleibt bei dcf_fcfe_v1. Grenze: Die
 *  Fremdkapitalkosten sind pauschal, nicht gemessen. */
export const DCF_METHODE_FCFF = "dcf_fcff_v1";
export type DcfEbene = "eigenkapital" | "unternehmen";
/** Ebene der Cashflow-Basis: gemeldeter FCF = Unternehmens-Cashflow (vor Zinsen), Gewinn × Conversion = Eigenkapital-Cashflow. */
export const dcfEbene = (quelle: FcfBasis["quelle"] | null | undefined): DcfEbene => quelle === "gemeldet" ? "unternehmen" : "eigenkapital";
/** Kapitalkosten des Unternehmens-DCF: WACC mit Untergrenze und Mindestabstand zum Endwachstum (wie dcfZins). */
export function dcfWacc(fund: Fund, rfx: Pick<RiskFree, "value" | "floor"> = riskFree(fund), gTerm: number = terminalGrowth(fund).value):
  { r: number; wacc_roh: number; bindung: DcfZerlegung["r_bindung"] } {
  const re = rfx.value + (fund.beta ?? V.default_beta) * V.equity_risk_premium, tax = steuersatz(fund.isin).wert;
  const e = fund.market_cap ?? 0, d = fund.total_debt ?? 0, tot = e + d;
  const w = tot <= 0 ? re : (e / tot) * re + (d / tot) * (rfx.value + 0.015) * (1 - tax);
  let r = Math.max(w, rfx.floor), bindung: DcfZerlegung["r_bindung"] = r > w + 1e-12 ? "untergrenze" : "wacc";
  if (r - gTerm < DCF_ABSTAND_MIN) { r = gTerm + DCF_ABSTAND_MIN; bindung = "abstand_endwachstum"; }
  return { r, wacc_roh: w, bindung };
}
export function dcfZins(fund: Fund, rfx: Pick<RiskFree, "value" | "floor"> = riskFree(fund), gTerm: number = terminalGrowth(fund).value):
  { r: number; re: number; bindung: DcfZerlegung["r_bindung"] } {
  const re = rfx.value + (fund.beta ?? V.default_beta) * V.equity_risk_premium;
  let r = Math.max(re, rfx.floor), bindung: DcfZerlegung["r_bindung"] = r > re + 1e-12 ? "untergrenze" : "eigenkapitalkosten";
  if (r - gTerm < DCF_ABSTAND_MIN) { r = gTerm + DCF_ABSTAND_MIN; bindung = "abstand_endwachstum"; }
  return { r, re, bindung };
}
export function dcfZerlegung(fund: Fund, preset: Playbook = "quality", conversion?: number | null): DcfZerlegung {
  const fb = fcfBasis(fund, conversion), rfx = riskFree(fund), tg = terminalGrowth(fund);
  const beta = fund.beta ?? V.default_beta;
  const e = fund.market_cap ?? 0, d = fund.total_debt ?? 0, tot = e + d;
  const tax = steuersatz(fund.isin).wert;
  const gTerm = tg.value;
  // Eigenkapital-Basis: Eigenkapitalkosten (dcf_fcfe_v1), WACC nur als Kontext. Gemeldeter FCF (vor Zinsen): WACC und Abzug
  // der Nettoschulden (dcf_fcff_v1, seit 14.12.2026).
  const ebene = dcfEbene(fb.basis ? fb.quelle : null);
  const ek = dcfZins(fund, rfx, gTerm), re = ek.re;
  const wRoh = tot <= 0 ? re : (e / tot) * re + (d / tot) * (rfx.value + 0.015) * (1 - tax);
  const uw = ebene === "unternehmen" ? dcfWacc(fund, rfx, gTerm) : null;
  const r = uw ? uw.r : ek.r, bindung = uw ? uw.bindung : ek.bindung;
  const wb = wachstumBasis(fund, 0.06);
  const { g1, g2 } = dcfStart(wb, preset), g1q = wb.quelle;
  const out: DcfZerlegung = { wert: null, grund: null, fcf_basis: fb.basis, fcf_quelle: fb.basis ? fb.quelle : null, conversion: fb.conversion,
    g1, g2, g1_quelle: g1q, g_term: gTerm, g_term_quelle: tg.source, rf: rfx.value, rf_quelle: rfx.source, beta, re, wacc_roh: wRoh, untergrenze: rfx.floor,
    r, r_bindung: bindung, methode: uw ? DCF_METHODE_FCFF : DCF_METHODE, fremdanteil: tot > 0 ? d / tot : null, pv_explizit: null, pv_endwert: null, nettoschulden: fund.net_debt ?? null, aktien: fund.shares_out ?? null };
  if (preset === "cyclical") return { ...out, grund: "Zyklisches Modell ohne DCF" };
  const sperre = dcfSperre(fund, preset);
  if (sperre) return { ...out, grund: sperre };
  const shares = fund.shares_out, fcf = fb.basis;
  if (fund.net_debt == null) return { ...out, grund: "Nettoschulden fehlen" };
  if (!fcf || !shares || fcf <= 0) return { ...out, grund: !shares ? "Aktienzahl fehlt" : fb.grund ?? "Freier Cashflow fehlt oder ≤ 0" };
  const years = Math.max(Math.floor(V.projection_years), 2);
  let pv = 0.0, cf = fcf;
  for (let t = 1; t <= years; t++) {
    const gT = dcfWachstumJahr(t, years, g1, gTerm, g2);
    cf *= 1 + gT;
    pv += cf / Math.pow(1 + r, t);
  }
  const terminal = (cf * (1 + gTerm)) / (r - gTerm) / Math.pow(1 + r, years);
  // Eigenkapital-Cashflow abgezinst = Eigenkapitalwert; die Nettoschulden stecken schon in den Zinsen der Basis.
  // Unternehmens-Cashflow abgezinst = Unternehmenswert; Eigenkapitalwert = Unternehmenswert − Nettoschulden (dcf_fcff_v1).
  const equity = uw ? pv + terminal - fund.net_debt : pv + terminal;
  // Schuldensperre bleibt (konservativ): Unternehmenswert = Eigenkapitalwert + Nettoschulden. Bei sehr hoher Verschuldung
  // hängt der Eigenkapital-Cashflow an Zinsen und Refinanzierung, die das zweistufige Modell nicht abbildet.
  const ev = equity + (fund.net_debt ?? 0), hebel = ev > 0 ? (fund.net_debt ?? 0) / ev : null;
  if (hebel !== null && hebel > DCF_HEBEL_MAX && equity > 0)
    return { ...out, pv_explizit: pv, pv_endwert: terminal, wert: null, grund: `Nettoschulden ${Math.round(hebel * 100)} % des Unternehmenswerts (über ${Math.round(DCF_HEBEL_MAX * 100)} %): Eigenkapital-Cashflow hängt an Zinsen und Refinanzierung` };
  return { ...out, pv_explizit: pv, pv_endwert: terminal, wert: equity > 0 ? equity / shares : null, grund: equity > 0 ? null : "Eigenkapitalwert ≤ 0 (Nettoschulden über Unternehmenswert)" };
}

export function dcfTwoStage(fund: Fund, preset: Playbook = "quality",
  conversion?: number | null): number | null {
  return dcfZerlegung(fund, preset, conversion).wert;
}

/**
 * ungehebelteEkr - Schmidlins ungehebelte Eigenkapitalrendite.
 * 1:1 aus valuation.ungehebelte_ekr. Normalisiert ROE auf eine angemessene
 * EK-Basis, damit hohe Verschuldung nicht falsche Profitabilitaet vortaeuscht.
 */
/** Investitionsanteil der ungehebelten EKR (seit 22.11.2026, Entscheidung des Nutzers nach QA K1): Investitionen ÷ operativer
 *  Cashflow aus demselben geprüften Jahresabschluss der Ergänzungsdatei (applySupplement, Methode CAPEX_SHARE_METHOD).
 *  Fehlt er, gekennzeichnet der Standard 35 %. Vorher: operativer Cashflow minus FCFF, der operative Cashflow in der App nie
 *  vorhanden (immer 35 %), im Screener ungeprüft von Yahoo; das kippte bei 317 von 1.340 Titeln die Profitabilitätsstufe. */
export const CAPEX_SHARE_METHOD = "capex_share_annual_v1";
export const CAPEX_SHARE_DEFAULT = 0.35;
export const CAPEX_SHARE_MIN = 0.25, CAPEX_SHARE_MAX = 0.80;
export type Investitionsanteil = { wert: number; quelle: "abschluss" | "standard"; periode: string | null; note: string };
export function investitionsanteil(fund: Fund): Investitionsanteil {
  const x = (fund as Record<string, unknown>).investitionsanteil as Record<string, unknown> | undefined;
  const roh = x && x.method === CAPEX_SHARE_METHOD && typeof x.wert === "number" && Number.isFinite(x.wert) && x.wert >= 0 && x.wert <= 5 ? x.wert : null;
  if (roh !== null) {
    const w = Math.min(Math.max(roh, CAPEX_SHARE_MIN), CAPEX_SHARE_MAX);
    const per = typeof x!.periode === "string" ? x!.periode : null;
    return { wert: w, quelle: "abschluss", periode: per,
      note: `Investitionsanteil der bereinigten EKR ${(roh * 100).toFixed(0)} % aus dem Jahresabschluss${per ? " " + per : ""}` + (w !== roh ? ` (auf ${(w * 100).toFixed(0)} % begrenzt)` : "") };
  }
  return { wert: CAPEX_SHARE_DEFAULT, quelle: "standard", periode: null,
    note: `Investitionsanteil der bereinigten EKR: Standard ${(CAPEX_SHARE_DEFAULT * 100).toFixed(0)} %, kein geprüfter Jahresabschluss mit operativem Cashflow und Investitionen` };
}
export function ungehebelteEkr(fund: Fund): number | null {
  const ni = fund.net_income;
  let assets = fund.total_assets ?? null;
  if (!assets) {
    const bvps = fund.book_value_ps, shares = fund.shares_out;
    const eq = bvps && shares ? bvps * shares : null;
    const debt = fund.total_debt ?? 0;
    if (eq) assets = eq + (debt ?? 0);
  }
  if (!ni || !assets || assets <= 0) return null;
  const fiktivesEk = assets * investitionsanteil(fund).wert;
  if (fiktivesEk <= 0) return null;
  return ni / fiktivesEk;
}

/**
 * fairesKgv - die KGV-Leiter, ECHTE Portierung (gestufte Punkte).
 * 1:1 aus valuation.faires_kgv. Nutzt ungehebelte ROE, gestufte Rentabilitaets-
 * und Margenpunkte, differenziertes Wachstum. Cap je Playbook.
 */
/** Bestandteile des fairen KGV (seit 22.11.2026, für den QA-Abgleich K1): gleiche Rechnung wie bisher, nur mit offengelegten Stufen. */
/** Wachstumspunkte an die Rendite gekoppelt (wachstum_rendite_v1, seit 13.12.2026, Entscheidung des Nutzers). Wachstum schafft nur
 *  Wert, wenn die Rendite auf das eingesetzte Kapital über den Kapitalkosten liegt (Wert des Wachstums ∝ 1 − Kapitalkosten ÷
 *  Rendite). Vorher gab es 0–9 Wachstumspunkte unabhängig von der Rendite; 294 Titel bekamen sie bei einer Rendite unter den
 *  Kapitalkosten. Jetzt: Wachstumspunkte × Faktor, voll ab Rendite ≥ Hürde, linear auf 0 bei halber Hürde (stetig, keine Kante).
 *  Rendite wie im Profitabilitätsteil: ungehebelte Eigenkapitalrendite, bei Finanzwerten die berichtete. Hürde passend dazu:
 *  WACC für die ungehebelte Rendite, Eigenkapitalkosten (mit Untergrenze) für die berichtete. Ohne Rendite Faktor 1 mit Grund. */
export const WACHSTUM_RENDITE_METHODE = "wachstum_rendite_v1";
export function wachstumHuerde(fund: Fund, ungehebelt: boolean): number {
  if (typeof (fund as Record<string, unknown>)._wachstum_huerde === "number") return (fund as Record<string, unknown>)._wachstum_huerde as number;
  const rf = riskFree(fund);
  if (ungehebelt) return wacc(fund.beta, fund.market_cap, fund.total_debt, steuersatz(fund.isin).wert, rf);
  return Math.max(rf.value + (fund.beta ?? V.default_beta) * V.equity_risk_premium, rf.floor);
}
export function wachstumFaktor(rendite: number | null, huerde: number): number {
  if (rendite === null || !Number.isFinite(rendite) || !(huerde > 0)) return 1;
  return Math.max(0, Math.min(1, (rendite - huerde / 2) / (huerde / 2)));
}
export type FairesKgvTeile = { stab: number; prof: number; pos: number; moat: number; gp: number; gp_roh: number; wachstum_faktor: number;
  huerde: number; rendite: number | null; g: number; g_quelle: WachstumQuelle; uroe: number | null; faires_kgv: number };
export function fairesKgvTeile(fund: Fund, preset: Playbook = "quality"): FairesKgvTeile {
  const base = 7.0;
  let stab = 0.0;
  if ((fund.free_cashflow ?? 0) > 0) stab += 1;
  const nde = fund.net_debt_ebitda;
  if (nde !== null && nde !== undefined) {
    stab += nde < 2 ? 1 : nde < 3 ? 0.5 : 0;
  }
  const cr = fund.current_ratio;
  if (cr && cr > 1.2) stab += 1;
  stab = Math.min(stab, 3);

  // Finanzwerte (seit 13.12.2026, kgv_roe_finanz_v1, Entscheidung des Nutzers): berichtete ROE statt ungehebelter. Die ungehebelte
  // Rendite teilt den Gewinn durch Bilanzsumme × Investitionsanteil; bei Banken bläht der Einlagenbestand die Bilanz auf
  // (Audit 13.12.: 76 von 107 Banken null Profitabilitätspunkte, 63 davon mit berichteter ROE ≥ 8 %; faires KGV Median 10).
  const uroe = preset === "financial" && !fund._korrektur_roh ? null : ungehebelteEkr(fund);
  const roe = fund.roe ?? null;
  const basisRoe = uroe !== null ? uroe : roe;
  let prof: number;
  if (basisRoe === null) prof = 1.5;
  else prof = basisRoe < 0.05 ? 0 : basisRoe < 0.10 ? 1 : basisRoe < 0.15 ? 2
            : basisRoe < 0.20 ? 3 : 4;

  const gm = fund.gross_margin;
  const pos = (gm === null || gm === undefined || gm < 0.30) ? 1
            : gm < 0.40 ? 1.5 : gm < 0.50 ? 2 : gm < 0.65 ? 2.8 : 3.5;
  const moat = Math.min(prof * pos, 14);

  const wb = wachstumBasis(fund, 0), g = wb.g;
  const gp = g < 0 ? 0 : g < 0.03 ? 0.5 : g < 0.05 ? 1 : g < 0.07 ? 2
           : g < 0.10 ? 3 : g < 0.15 ? 4 : g < 0.20 ? 5 : g < 0.25 ? 6
           : g < 0.35 ? 7.5 : 9;

  const huerde = wachstumHuerde(fund, uroe !== null), wf = wachstumFaktor(basisRoe, huerde), gpEff = gp * wf;
  let fairPe = base + stab + moat + gpEff;
  if (preset === "inflection") fairPe *= 1.1;
  const cap = preset === "inflection" ? 50 : preset === "quality" ? 42
            : preset === "financial" ? 18 : 16;
  return { stab, prof, pos, moat, gp: gpEff, gp_roh: gp, wachstum_faktor: wf, huerde, rendite: basisRoe, g, g_quelle: wb.quelle, uroe, faires_kgv: Math.max(6.0, Math.min(fairPe, cap)) };
}

export function fairesKgv(fund: Fund, preset: Playbook = "quality"): number | null {
  return fairesKgvTeile(fund, preset).faires_kgv;
}

// --- Sektor-Multiples, exakt aus config ------------------------------------
export const SECTOR_EV_EBITDA: Record<string, number> = {
  "Technology": 16, "Communication Services": 9, "Consumer Cyclical": 10,
  "Consumer Defensive": 12, "Healthcare": 13, "Financial Services": 10,
  "Industrials": 12, "Energy": 6, "Basic Materials": 7, "Utilities": 10,
  "Real Estate": 16, "_default": 11,
};
export const SECTOR_PB: Record<string, number> = {
  "Technology": 6, "Communication Services": 3, "Consumer Cyclical": 4,
  "Consumer Defensive": 5, "Healthcare": 4, "Financial Services": 1.3,
  "Industrials": 4, "Energy": 1.6, "Basic Materials": 1.8, "Utilities": 1.6,
  "Real Estate": 1.8, "_default": 2.5,
};

function median(xs: number[]): number | null {
  const s = [...xs].sort((a, b) => a - b);
  const n = s.length;
  if (n === 0) return null;
  return n % 2 ? s[Math.floor(n / 2)] : (s[n / 2 - 1] + s[n / 2]) / 2;
}

/** Sektoranker aus einer Tabelle, mit vereinheitlichtem Namen (Audit SK1). */
function sectorAnchor(fund: Fund, table: Record<string, number>): number {
  const sek = normalisierenSektor(fund.sector, fund.industry);
  return table[sek] ?? table["_default"];
}

/** Gewinnbasis der Kurs-Gewinn-Methoden (seit 17.11.2026, Entscheidung des Nutzers nach QA): Liegt das berichtete EPS
 *  mehr als ONE_OFF_EPS_FACTOR über dem geprüften 12M-Konsens, gilt ein Sondereffekt als vermutet (Comcast 5,39 berichtet,
 *  3,52 Konsens; Fair Value 2,4x Kurs) und die Methoden rechnen mit dem kleineren Konsens-EPS. Ohne geprüften Konsens bleibt
 *  das berichtete EPS. Gekennzeichnet über epsBasis().source. */
export const ONE_OFF_EPS_FACTOR = 1.4;
/** Zweiter Nachweis (sondereffekt_vorjahr_v1, seit 23.12.2026, P51, Entscheidung des Nutzers): Das berichtete EPS liegt mehr als
 *  ONE_OFF_EPS_FACTOR über dem bereinigten Ist der Analysten für dasselbe Geschäftsjahr (Solventum 8,88 gegen 6,11: Gewinn aus
 *  Spartenverkauf). Der Vergleich mit dem Konsens allein übersah das, weil dieser schon das Wachstum enthält. Der Konsens muss ebenfalls
 *  unter dem berichteten EPS liegen, sonst ist eher das Vorjahr der Quelle falsch (Ciena). Es gilt der kleinere Wert. */
export const SONDEREFFEKT_VORJAHR_METHOD = "sondereffekt_vorjahr_v1";
export function epsBasis(fund: Fund): { eps: number | null; source: "reported" | "consensus" | "adjusted"; note: string | null } {
  const t = fund.eps_trailing ?? null, f = fund.eps_forward ?? null;
  const verified = (fund as Record<string, unknown>).eps_forward_method === FORWARD_METHOD;
  if (t !== null && t > 0 && verified && f !== null && f > 0 && t > ONE_OFF_EPS_FACTOR * f) {
    return { eps: f, source: "consensus", note: `Sondereffekt vermutet: berichtetes EPS ${t.toFixed(2)} liegt mehr als ${ONE_OFF_EPS_FACTOR.toLocaleString("de-DE")}-fach über dem geprüften Konsens ${f.toFixed(2)}; Kurs-Gewinn-Methoden und die Gewinnbasis des DCF rechnen mit dem Konsens.` };
  }
  const est = (fund as Record<string, any>).eps_forward_estimate, q = est?.ist_verhaeltnis;
  if (t !== null && t > 0 && verified && f !== null && f > 0 && f < t && typeof q === "number" && Number.isFinite(q) && q > 0 && q * ONE_OFF_EPS_FACTOR < 1) {
    const ist = t * q, eps = Math.min(ist, f), z = (x: number) => x.toFixed(2).replace(".", ",");
    return { eps, source: "adjusted", note: `Sondereffekt vermutet: berichtetes EPS ${z(t)} liegt mehr als ${ONE_OFF_EPS_FACTOR.toLocaleString("de-DE")}-fach über dem bereinigten Ist der Analysten ${z(ist)} für dasselbe Geschäftsjahr (bis ${est.ist_periode}); Kurs-Gewinn-Methoden und die Gewinnbasis des DCF rechnen mit ${eps < ist ? `dem kleineren Konsens ${z(eps)}` : "dem bereinigten Ist"}.` };
  }
  return { eps: t, source: "reported", note: null };
}
function epsIst(fund: Fund): number | null {
  return epsBasis(fund).eps;   // Audit V1: laufendes Ergebnis, nicht Prognose (außer Sondereffekt, siehe epsBasis)
}

function ebitEstimate(fund: Fund & { ps?: number | null }): number | null {
  const om = fund.operating_margin;
  let rev = fund.revenue ?? null;
  const mc = fund.market_cap, ps = fund.ps ?? null;
  if (!(rev && rev > 0) && mc && ps && ps > 0) {
    const derived = mc / ps;
    if (0.01 * mc <= derived && derived <= 100 * mc) rev = derived;
  }
  if (om && om > 0 && rev && rev > 0) return om * rev;
  const ebitda = fund.ebitda;
  return ebitda && ebitda > 0 ? 0.8 * ebitda : null;
}

/** justifiedPeNumber - faires KGV, nur bei positivem laufendem Ergebnis. */
export function justifiedPeNumber(fund: Fund, preset: Playbook = "quality"): number | null {
  const eps = epsIst(fund);
  if (!eps || eps <= 0) return null;
  return fairesKgv(fund, preset);
}

/** Ausreißer-Regeln (methoden_ausreisser_v1, seit 29.11.2026, Entscheidung des Nutzers). Gemessen am 29.11.: Bei 212 von
 *  1.337 Titeln lag der höchste Methodenwert beim 4-Fachen des niedrigsten oder mehr, meist weil eine Methode weit nach unten
 *  fiel. Begründetes KGV bei eingebrochenem Gewinn (KGV 226 bis 4.240: Swatch, Kering, STMicro) und DCF bei hohem Hebel
 *  (Nettoschulden 70–100 % des Unternehmenswerts: Kroger, Grifols) bleiben offen. Ein KBV aus der Eigenkapitalrendite wurde
 *  gemessen und verworfen: Er rückte den KBV im Schnitt weiter von den übrigen Methoden weg (Zykliker über Faktor 3: 36 → 74). */
export const KGV_GEWINNEINBRUCH = 60, DCF_HEBEL_MAX = 0.7;
/** Stetige KGV-Kante (methodenkanten_glatt_v1, seit 08.12.2026, Entscheidung des Nutzers): Das begründete KGV zählt bis
 *  KGV_GEWINNEINBRUCH voll, darüber mit abnehmendem Gewicht (fvRampe, logarithmisch) und ab KGV_GEWINNEINBRUCH_NULL nicht mehr.
 *  Vorher fiel es bei 60 ganz heraus: GLW (KGV 58,5) verlor so bei 3 % Kursplus bis zu 40 % Fair Value; 8 Titel lagen am
 *  08.12. zwischen KGV 54 und 60 (Sprung im Median 22 %). Die Rampe liegt oberhalb von 60, damit kein Titel bis KGV 60
 *  besser aussieht (eine Rampe 45–75 hätte 25 von 41 Titeln mit KGV 45–60 einen höheren Fair Value gegeben, keinem einen
 *  niedrigeren). */
export const KGV_GEWINNEINBRUCH_NULL = 90;
export function kgvIst(fund: Fund): number | null {
  const eps = epsIst(fund), p = fund.price;
  return eps && eps > 0 && p && p > 0 ? p / eps : null;
}
/** Grund, warum das begründete KGV nicht zählt (heutiges KGV ab KGV_GEWINNEINBRUCH_NULL), sonst null. */
export function kgvSperre(fund: Fund): string | null {
  const kgv = kgvIst(fund);
  return kgv !== null && kgv >= KGV_GEWINNEINBRUCH_NULL ? `Gewinn eingebrochen: KGV ${Math.round(kgv)} ab ${KGV_GEWINNEINBRUCH_NULL}, Gewinn × faires KGV wäre keine Bewertungsbasis` : null;
}
/** Gewichtsfaktor des begründeten KGV (0–1): 1 bis KGV_GEWINNEINBRUCH, 0 ab KGV_GEWINNEINBRUCH_NULL. */
export function kgvFaktor(fund: Fund): number {
  const kgv = kgvIst(fund);
  return kgv === null ? 1 : fvRampe(kgv, KGV_GEWINNEINBRUCH, KGV_GEWINNEINBRUCH_NULL);
}

/** justifiedPe = faires KGV x laufendes EPS. 1:1 aus valuation.justified_pe; offen bei Gewinneinbruch (kgvSperre). */
export function justifiedPe(fund: Fund, preset: Playbook = "quality"): number | null {
  if (kgvSperre(fund)) return null;
  const pe = justifiedPeNumber(fund, preset);
  const eps = epsIst(fund);
  return pe && eps && eps > 0 ? pe * eps : null;
}

/** fwdPe = erwartetes EPS x faires KGV. 1:1 aus valuation.fwd_pe. */
export function fwdPe(fund: Fund, preset: Playbook = "quality"): number | null {
  const eps1 = fund.eps_forward;
  if (!eps1 || eps1 <= 0) return null;
  const kgv = fairesKgv(fund, preset);
  return kgv ? eps1 * kgv : null;
}

/** Ausgangs-Multiple fuer EV/EBITDA (seit 13.11.2026, Entscheidung des Nutzers): Mittel aus Peer-Median und
 *  Sektortabelle, sobald PEER_PERCENTILE_MIN gueltige Peer-Multiples (0-60x) vorliegen; sonst nur die Sektortabelle.
 *  Der Peer-Median lag am 13.11.2026 im Median 36 % ueber der Tabelle; das Mittel daempft, dass ein teurer Markt
 *  sich selbst als fair bestaetigt. Vorher genuegte ein einziger Peer fuer den reinen Peer-Median. */
export const EV_EBITDA_PEER_SHARE = 0.5;
/** Peer-Anker bei Finanzsparte (anker_ohne_finanzsparte_v1, seit 13.12.2026, Entscheidung des Nutzers): Rechnet ein Konzern mit
 *  Segmentwerten (Industriegeschäft), zählen Peers mit kuratierter Finanzsparte nicht für den Median, weil deren
 *  Konzern-EV/EBITDA die Schulden der Finanzierung enthält (Ford 51,7×, Probelauf 12.12.). Ohne genug übrige Peers gilt die
 *  Sektortabelle. `ausgeschlossen`: Zahl der entfernten Peers. */
export const ANKER_FINANZSPARTE_METHOD = "anker_ohne_finanzsparte_v1";
export function evEbitdaAnchor(fund: Fund, peerFunds: Fund[] | null, bereinigen = false): { source: "peers" | "sector"; value: number; n: number; peer_median: number | null; sector: number; ausgeschlossen: number } {
  const alle = peerFunds ?? [];
  const peers = bereinigen ? alle.filter((p) => !finanzsparteVon(p.isin)) : alle;
  const ausgeschlossen = alle.length - peers.length;
  const ms = peers.map((p) => p.ev_ebitda).filter((v): v is number => typeof v === "number" && Number.isFinite(v) && v > 0 && v < 60);
  const med = ms.length >= PEER_PERCENTILE_MIN ? median(ms) : null;
  const sector = sectorAnchor(fund, SECTOR_EV_EBITDA);
  return med !== null
    ? { source: "peers", value: EV_EBITDA_PEER_SHARE * med + (1 - EV_EBITDA_PEER_SHARE) * sector, n: ms.length, peer_median: med, sector, ausgeschlossen }
    : { source: "sector", value: sector, n: ms.length, peer_median: null, sector, ausgeschlossen };
}

/** Abschreibungskorrektur des EV/EBITDA-Ankers (ev_ebitda_abschreibung_v1, seit 13.12.2026, Entscheidung des Nutzers).
 *  Befund 13.12.: Im Quality-Modell lag der EV/EBITDA-Wert umso höher über den übrigen Methoden, je größer der Anteil der
 *  Abschreibungen am EBITDA war (Median 1,21× bei unter 15 %, 1,94× über 50 %); EBITDA überzeichnet bei hoher
 *  Kapitalintensität die Ertragskraft, der Anker (Peers und Sektortabelle) sieht das nicht. Regel: Ankermultiple ×
 *  (1 − eigener Anteil) ÷ (1 − Sektoranteil), begrenzt auf EV_DA_FAKTOR_MIN–MAX; das entspricht EV/EBIT gegen dieselbe
 *  Vergleichsbasis. Sektoranteile = Median 1 − EBIT/EBITDA im Universum (Eingaben 12.12.2026, 1.143 Titel mit
 *  0 < EBIT ≤ EBITDA); die Universumszeilen tragen kein EBIT, daher keine Peer-Anteile. Ohne EBIT kein Faktor (gekennzeichnet);
 *  EBIT ≤ 0 ergibt den Mindestfaktor. Höchstfaktor 1,0 (nur Abschlag): EV/EBITDA lag im Probelauf vom 12.12. auch bei
 *  Abschreibungsanteil < 15 % im Median 21 % über den übrigen Methoden; ein Aufschlag hätte anlagenarme Firmen zusätzlich
 *  geschönt (Streuung 77 von 93 schlechter).
 *  Zykliker seit 13.12.2026 (ev_abschreibung_zykliker_v1, Entscheidung des Nutzers): derselbe Faktor auf das gedeckelte
 *  Multiple (min(Anker, 8,5) × Faktor) zur Zyklusmitte; Anteil aus dem gemeldeten EBIT/EBITDA. Befund: EV/EBITDA ÷ Ertragswert
 *  1,17 bei Anteil < 20 %, 1,81 über 50 % (325 Zykliker, Eingaben 12.12.). */
export const EV_DA_ZYKLIKER_METHOD = "ev_abschreibung_zykliker_v1";
export const EV_DA_METHOD = "ev_ebitda_abschreibung_v1", EV_DA_FAKTOR_MIN = 0.5, EV_DA_FAKTOR_MAX = 1.0;
export const DA_ANTEIL_SEKTOR: Record<string, number> = {
  "Basic Materials": 0.344, "Communication Services": 0.472, "Consumer Cyclical": 0.251, "Consumer Defensive": 0.218,
  "Energy": 0.436, "Financial Services": 0.055, "Healthcare": 0.240, "Industrials": 0.273, "Technology": 0.207,
  "Utilities": 0.397, "_default": 0.261,
};
export type EvAbschreibung = { methode: typeof EV_DA_METHOD; faktor: number; anteil: number | null; referenz: number; sektor: string; grund: string | null;
  /** Gesetzt, wenn der Anteil aus einem früheren Abschluss stammt (abschreibung_vorabschluss_v1). */ ersatz?: AbschreibungErsatz };
export function evAbschreibung(fund: Fund): EvAbschreibung {
  const sektor = normalisierenSektor(fund.sector, fund.industry), referenz = DA_ANTEIL_SEKTOR[sektor] ?? DA_ANTEIL_SEKTOR["_default"];
  const ebit = fund.ebit, ebitda = fund.ebitda, basis = { methode: EV_DA_METHOD, referenz, sektor } as const;
  // Seit 25.12.2026 (P75): Fehlt das EBIT, gilt der Abschreibungsanteil des letzten vollständigen Abschlusses.
  const fehlt = typeof ebit !== "number" || !Number.isFinite(ebit), x = fund.abschreibung_ersatz;
  const ersatz = fehlt && x?.methode === DA_ERSATZ_METHODE && x.anteil > 0 && x.anteil < 1 ? x : null;
  if (!ebitda || ebitda <= 0 || (fehlt && !ersatz)) return { ...basis, faktor: 1, anteil: null, grund: "EBIT fehlt, Anker ohne Abschreibungskorrektur" };
  if (!ersatz && fund.ebitda_ohne_abschreibung) return { ...basis, faktor: 1, anteil: null, grund: "Abschreibung fehlt in der Quelle, Anker ohne Abschreibungskorrektur" };
  if (!ersatz && ebit! <= 0) return { ...basis, faktor: EV_DA_FAKTOR_MIN, anteil: null, grund: "EBIT ≤ 0: Mindestfaktor" };
  const anteil = ersatz ? ersatz.anteil : Math.max(0, 1 - Math.min(ebit!, ebitda) / ebitda);
  const roh = (1 - anteil) / (1 - referenz);
  return { ...basis, faktor: Math.round(Math.max(EV_DA_FAKTOR_MIN, Math.min(EV_DA_FAKTOR_MAX, roh)) * 1000) / 1000, anteil: Math.round(anteil * 1000) / 1000,
    grund: roh < EV_DA_FAKTOR_MIN ? "unter Mindestfaktor begrenzt" : roh > EV_DA_FAKTOR_MAX ? "nur Abschlag: unterdurchschnittliche Abschreibungen ohne Aufschlag" : null, ...(ersatz ? { ersatz } : {}) };
}

/** Industriegeschäft bei Konzernen mit Finanzsparte (captive_finance_segment_v1, seit 13.12.2026, Entscheidung des Nutzers).
 *  EV/EBITDA, Ertragswert und der EV-Teil des Forward-Composite rechnen mit den geprüften Segmentwerten (finanzsparte.ts):
 *  EBITDA bzw. EBIT × Anteil des Industriegeschäfts aus demselben Bericht (die Zyklusmitte bleibt die des Konzerns),
 *  abzüglich Nettoschulden des Industriegeschäfts, zuzüglich Eigenkapital der Finanzsparte zum Buchwert. Der Ertragswert
 *  zinst mit einem WACC, der nur die Nettoschulden des Industriegeschäfts als Fremdkapital zählt (Bruttoschulden ohne
 *  Finanzsparte sind nicht erhoben). Fehlen die Segmentwerte oder sind sie ungültig, bleiben diese Methoden offen.
 *  Plausibilität: Konzern-EBITDA des Berichts zwischen SEGMENT_EBITDA_ABGLEICH_MIN und _MAX des Kennzahlen-EBITDA
 *  (fängt Einheiten- und Zuordnungsfehler). */
export const SEGMENT_EBITDA_ABGLEICH_MIN = 0.5, SEGMENT_EBITDA_ABGLEICH_MAX = 2.0;
export type IndustrieWerte =
  | { ok: true; method: string; ebitda_faktor: number; ebit_faktor: number | null; nettoschulden: number; ek_finanzsparte: number;
      abzug: number; ebit_industrie: number; ebitda_industrie: number; periode_ende: string; monate: number; source_url: string; fundstelle: string;
      nettoschulden_abgeleitet: string | null; grund_epv: string | null }
  | { ok: false; grund: string };
/** null: kein Konzern mit Finanzsparte. */
export function industrieWerte(fund: Fund): IndustrieWerte | null {
  const fs = fund.finanzsparte;
  if (!fs) return null;
  const sg = fs.segment;
  if (!sg) return { ok: false, grund: `${fs.segment_grund ?? "Segmentwerte der Finanzsparte fehlen"}; Nettoschulden enthalten das Finanzierungsgeschäft (${fs.sparte})` };
  const eb = fund.ebitda;
  if (!eb || eb <= 0) return { ok: false, grund: "Kennzahlen-EBITDA fehlt oder ≤ 0: Segmentwerte nicht mit den Kennzahlen abgleichbar" };
  const q = sg.ebitda_konzern * (12 / (sg.monate ?? 12)) / eb;
  if (q < SEGMENT_EBITDA_ABGLEICH_MIN || q > SEGMENT_EBITDA_ABGLEICH_MAX)
    return { ok: false, grund: `Segmentwerte passen nicht zu den Kennzahlen: Konzern-EBITDA im Bericht (auf 12 Monate) ${q.toFixed(2)} × Kennzahlen-EBITDA (erlaubt ${SEGMENT_EBITDA_ABGLEICH_MIN}–${SEGMENT_EBITDA_ABGLEICH_MAX})` };
  return { ok: true, method: sg.method, ebitda_faktor: sg.anteil_ebitda, ebit_faktor: sg.anteil_ebit, nettoschulden: sg.nettoschulden_industrie,
    ek_finanzsparte: sg.ek_finanzsparte, abzug: sg.nettoschulden_industrie - sg.ek_finanzsparte, ebit_industrie: sg.ebit_industrie,
    ebitda_industrie: sg.ebitda_industrie, periode_ende: sg.periode_ende, monate: sg.monate ?? 12, source_url: sg.source_url, fundstelle: sg.fundstelle,
    nettoschulden_abgeleitet: sg.nettoschulden_abgeleitet ?? null,
    grund_epv: sg.anteil_ebit === null ? "EBIT-Anteil des Industriegeschäfts nicht bestimmbar (EBIT ≤ 0 oder außerhalb der Grenzen)" : null };
}

/** Kontext statt Fair Value (Entscheidung des Nutzers, 13.12.2026): Probelauf 12.12. mit Segmentwerten hob BMW 1,01 → 3,0 ×
 *  Kurs, VW 1,48 → 2,73, Mercedes 1,31 → 2,2, weil Netto-Liquidität plus Eigenkapital der Finanzsparte dort über dem
 *  Börsenwert liegen; ein Beleg aus realisierten Kursen fehlt. Die Industrie-Bewertung wird daher gezeigt, zählt aber nicht
 *  (scoreContribution 0); EV/EBITDA und Ertragswert im Fair Value rechnen weiter mit den Konzern-Nettoschulden und sind in der
 *  Einzelanalyse als „enthält die Schulden der Finanzsparte" gekennzeichnet. */
export type IndustrieKontext = IndustrieWerte & { scoreContribution: 0; ev_ebitda_industrie: number | null; epv_industrie: number | null };
export function industrieKontext(fund: Fund, peerFunds: Fund[] | null, preset: Playbook): IndustrieKontext | null {
  const iw = industrieWerte(fund);
  if (!iw) return null;
  return { ...iw, scoreContribution: 0, ev_ebitda_industrie: iw.ok ? multipleEvEbitda(fund, peerFunds, preset, true) : null,
    epv_industrie: iw.ok ? epv(fund, preset, true) : null };
}

/** Kurs/Cashflow für REITs (reit_kurs_cashflow_v1, seit 13.12.2026, Entscheidung des Nutzers).
 *  Befund 13.12. (40 REITs, Eingaben 12.12.): Begründetes und Forward-KGV rechnen mit dem Gewinn nach Gebäudeabschreibungen;
 *  KGV oft 35–200, begründetes KGV im Median 0,51 × Kurs, Forward-KGV 0,63 ×; bei 5 Titeln Gewinneinbruch-Sperre (CCI, IRM,
 *  DOC, VTR, WELL). Fair Value der US-REITs im Median 0,72 × Kurs. Gewinn + Abschreibungen (FFO-Näherung) taugt nicht: unter
 *  IFRS enthält der Gewinn Neubewertungen (SHC.L 11 × operativer Cashflow, ARE negativ). Der operative Cashflow enthält weder
 *  Neubewertungen noch Verkaufsgewinne und ist bei 38 von 40 REITs vorhanden.
 *  Regel: Wert = operativer Cashflow je Aktie × Median Kurs/Cashflow der REIT-Peers (mindestens PEER_PERCENTILE_MIN geprüfte
 *  Peer-Werte), ersetzt im Finanzmodell begründetes und Forward-KGV (Gewicht 0,50). Offen, wenn Cashflow ≤ 0, EBITDA ≤ 0,
 *  Cashflow/EBITDA außerhalb REIT_CF_ABGLEICH_MIN–MAX (Datenfehler oder Sondereffekt) oder zu wenige Peers. Gekennzeichnet als
 *  Cashflow-Näherung, kein FFO: Erhaltungsinvestitionen und Working Capital sind nicht bereinigt, ein Jahr ohne Glättung.
 *  Verzerrung (Grundsatz 8): Kurs/Cashflow ist ein Eigenkapital-Multiple; hoch verschuldete REITs wirken gegenüber den Peers
 *  günstiger (Probelauf COV.PA, URW.PA, GFC.PA bis etwa 2 × Kurs). Der Peer-Median verschiebt das Niveau zur Branche hin; ist
 *  die ganze Branche teuer, erscheint das nicht. Entwickler (Real estate development) bleiben im bisherigen Finanzmodell. */
export const REIT_CF_METHOD = "reit_kurs_cashflow_v1", REIT_INDUSTRIE = "real estate investment trusts";
export const REIT_CF_ABGLEICH_MIN = 0.3, REIT_CF_ABGLEICH_MAX = 1.5, REIT_CF_MULT_MIN = 3, REIT_CF_MULT_MAX = 60;
export const REIT_WEIGHTS: Record<string, number> = { pb: 0.35, kurs_cashflow: 0.50, analyst: 0.15 };
export const REIT_CF_HINWEIS = "Cashflow-Näherung, kein FFO: operativer Cashflow ohne Abzug der Erhaltungsinvestitionen, ein Geschäftsjahr";
export function istReit(fund: Fund): boolean { return (fund.industry ?? "").trim().toLowerCase() === REIT_INDUSTRIE; }
/** Grundgewichte des Playbooks; REITs im Finanzmodell mit Kurs/Cashflow statt der KGV-Methoden. */
/** Beteiligungsholding mit gemeldetem Substanzwert (substanzwert_bericht_v1, seit 27.12.2026, P84, Entscheidung des Nutzers, bisher
 *  nur Porsche SE): Der Substanzwert ersetzt alle eigenen Methoden (EV/EBITDA, Ertragswert, Buchwert) und trägt ihr Gewicht 0,85.
 *  Der Buchwert entfällt, weil er dieselben Beteiligungen enthält, aber zum höheren Nutzungswert. Kein Holding-Abschlag: Er wäre
 *  gesetzt, nicht gemessen, und steht als Hinweis im Text. Ohne gültigen Substanzwert bleibt der Fair Value offen. */
export type Substanzwert = { methode: string; je_aktie: number | null; marktwert_je_aktie: number | null; schulden_je_aktie: number | null;
  stichtag: string | null; quelle: string | null; geprueft: string | null; grund: string };
export const SUBSTANZWERT_WEIGHTS: Record<string, number> = { nav: 0.85, analyst: 0.15 };
/** Szenario Bär/Bulle: Marktwert der Beteiligungen ∓ bewDelta, Schulden unverändert. Gesetzt wie die Bewertungsspanne, nicht kalibriert. */
function substanzwertSzenario(s: Substanzwert, faktor: number): Substanzwert {
  if (s.je_aktie === null || s.marktwert_je_aktie === null || s.schulden_je_aktie === null) return s;
  const mw = s.marktwert_je_aktie * faktor;
  return { ...s, marktwert_je_aktie: mw, je_aktie: mw - s.schulden_je_aktie };
}
/** Methodengewichte des Titels: Substanzwert vor Playbook und Phase. */
function methodenGewichte(fund: Fund, preset: Playbook, phase: PhaseResult): Record<string, number> {
  return fund.substanzwert ? { ...SUBSTANZWERT_WEIGHTS } : phaseWeights(fund, preset, basisGewichte(fund, preset), phase);
}
export function basisGewichte(fund: Fund, preset: Playbook): Record<string, number> {
  return preset === "financial" && istReit(fund) ? REIT_WEIGHTS : (WEIGHTS[preset] ?? WEIGHTS.quality);
}
export type KursCashflow = { methode: typeof REIT_CF_METHOD; wert: number | null; ocf_ebitda: number | null; grund: string | null };
/** Eigenes Kurs/Cashflow eines REIT (Börsenwert ÷ operativer Cashflow) mit allen Prüfungen; Peer-Wert der Universumszeile. */
export function kursCashflow(fund: Fund): KursCashflow {
  const offen = (grund: string, ocf_ebitda: number | null = null): KursCashflow => ({ methode: REIT_CF_METHOD, wert: null, ocf_ebitda, grund });
  if (!istReit(fund)) return offen("kein REIT");
  if ((fund.valuation_data ?? valuationDataCheck(fund)).blocked) return offen("Datenprüfung gesperrt");
  const price = fund.price, sh = fund.shares_out, ocf = fund.operating_cashflow, ebitda = fund.ebitda;
  if (!(typeof price === "number" && price > 0) || !(typeof sh === "number" && sh > 0)) return offen("Kurs oder Aktienzahl fehlt");
  if (typeof ocf !== "number" || !Number.isFinite(ocf)) return offen("Operativer Cashflow fehlt");
  if (ocf <= 0) return offen("Operativer Cashflow ≤ 0");
  if (!(typeof ebitda === "number" && Number.isFinite(ebitda) && ebitda > 0)) return offen("EBITDA fehlt oder ≤ 0, Cashflow nicht abgleichbar");
  const q = Math.round((ocf / ebitda) * 1000) / 1000;
  if (q < REIT_CF_ABGLEICH_MIN || q > REIT_CF_ABGLEICH_MAX)
    return offen(`Cashflow/EBITDA ${q.toLocaleString("de-DE")} außerhalb von ${REIT_CF_ABGLEICH_MIN.toLocaleString("de-DE")}–${REIT_CF_ABGLEICH_MAX.toLocaleString("de-DE")}`, q);
  const m = (price * sh) / ocf;
  if (m < REIT_CF_MULT_MIN || m > REIT_CF_MULT_MAX) return offen(`Kurs/Cashflow ${m.toFixed(1)} außerhalb von ${REIT_CF_MULT_MIN}–${REIT_CF_MULT_MAX}`, q);
  return { methode: REIT_CF_METHOD, wert: Math.round(m * 100) / 100, ocf_ebitda: q, grund: null };
}
/** Peer-Wert einer Zeile erneut prüfen (Methode, Wertebereich); ungeprüfte Zeilen zählen nicht. */
export function peerKursCashflow(x: unknown): number | null {
  const k = x as Partial<KursCashflow> | null;
  if (!k || typeof k !== "object" || k.methode !== REIT_CF_METHOD) return null;
  const w = k.wert;
  return typeof w === "number" && Number.isFinite(w) && w >= REIT_CF_MULT_MIN && w <= REIT_CF_MULT_MAX ? w : null;
}
export type ReitCashflow = KursCashflow & { peer_median: number | null; n_peers: number; wert_je_aktie: number | null; hinweis: string };
export function reitCashflow(fund: Fund, peerFunds: Fund[] | null): ReitCashflow {
  const eigen = kursCashflow(fund);
  const ms = (peerFunds ?? []).map((p) => peerKursCashflow(p.kurs_cashflow)).filter((v): v is number => v !== null);
  const med = ms.length >= PEER_PERCENTILE_MIN ? median(ms) : null;
  const basis = { ...eigen, peer_median: med !== null ? Math.round(med * 100) / 100 : null, n_peers: ms.length, hinweis: REIT_CF_HINWEIS };
  if (eigen.wert === null) return { ...basis, wert_je_aktie: null };
  if (med === null) return { ...basis, grund: `nur ${ms.length} REIT-Peers mit geprüftem Kurs/Cashflow (mindestens ${PEER_PERCENTILE_MIN})`, wert_je_aktie: null };
  return { ...basis, wert_je_aktie: ((fund.operating_cashflow as number) / (fund.shares_out as number)) * med };
}
/** EV/Umsatz für wachsende Verlustbringer (ev_umsatz_kontext_v1, seit 16.12.2026, Entscheidung des Nutzers: zunächst nur
 *  Kontext, scoreContribution 0; Aufnahme in den Fair Value erst nach Messung). Befund 15.12. (Universum 18:47 UTC): 79 Titel
 *  mit EPS ≤ 0, alle mit Fair Value aus EV/EBITDA, KBV, Ertragswert oder DCF; bei Verlust sagen diese wenig. Nur 10 davon
 *  wachsen ≥ 15 % p. a. (ANT, CRWV, ABVX.PA, RKLB, LITE, SPCX, CRWD, BE, IP, DHER.DE); die übrigen 69 sind Zykliker im Tief,
 *  Sonderabschreibungen oder schrumpfende Firmen, bei denen die Marge das Problem ist, nicht das frühe Wachstum. Für sie
 *  erscheint kein Umsatz-Multiple.
 *  Regel: eigenes EV/Umsatz = (Kurs × Aktien + Nettoschulden) ÷ Umsatz (evUmsatz, auf jeder Universumszeile für die Peers);
 *  Vergleichswert = (Median der geprüften Peer-Werte × Umsatz − Nettoschulden) ÷ Aktien, mindestens PEER_PERCENTILE_MIN Peers.
 *  Keine Sektortabelle: Gemessene Branchen-Multiples liegen nicht vor, eine erfundene Tabelle wäre eine ungeprüfte Kalibrierung.
 *  Bedingungen: EPS ≤ 0, geprüfte Dreijahresreihe des Umsatzes (umsatzCagr3, kein Ersatz) mit ≥ EV_UMSATZ_WACHSTUM_MIN p. a.,
 *  kein Finanzmodell.
 *  Verzerrung (Grundsatz 8): Ein Umsatz-Multiple übersieht die Marge. Die Peers sind meist profitable Firmen derselben Branche;
 *  ihr Multiple setzt deren Marge voraus, ein Verlustbringer sieht daran gemessen zu gut aus. Deshalb steht die Bruttomarge
 *  neben dem Median der Peers. In Hype-Phasen sind Umsatz-Multiples der ganzen Branche überhöht; der Peer-Median zeigt das nicht. */
export const EV_UMSATZ_METHOD = "ev_umsatz_v1", EV_UMSATZ_KONTEXT_METHOD = "ev_umsatz_kontext_v1";
export const EV_UMSATZ_WACHSTUM_MIN = 0.15, EV_UMSATZ_MULT_MIN = 0.05, EV_UMSATZ_MULT_MAX = 100;
export const EV_UMSATZ_HINWEIS = "Nur Kontext: zählt nicht im Fair Value, im Urteil oder in den Scores. Ein Umsatz-Multiple übersieht die Marge; die Peers sind meist profitabel.";
export type EvUmsatz = { methode: typeof EV_UMSATZ_METHOD; wert: number | null; grund: string | null };
/** Eigenes EV/Umsatz mit Prüfungen; Peer-Wert der Universumszeile. */
export function evUmsatz(fund: Fund): EvUmsatz {
  const offen = (grund: string): EvUmsatz => ({ methode: EV_UMSATZ_METHOD, wert: null, grund });
  if ((fund.valuation_data ?? valuationDataCheck(fund)).blocked) return offen("Datenprüfung gesperrt");
  const price = fund.price, sh = fund.shares_out, rev = fund.revenue, nd = fund.net_debt;
  if (!(typeof price === "number" && price > 0) || !(typeof sh === "number" && sh > 0)) return offen("Kurs oder Aktienzahl fehlt");
  if (!(typeof rev === "number" && Number.isFinite(rev) && rev > 0)) return offen("Umsatz fehlt oder ≤ 0");
  if (typeof nd !== "number" || !Number.isFinite(nd)) return offen("Nettoschulden fehlen");
  const ev = price * sh + nd;
  if (ev <= 0) return offen("Unternehmenswert ≤ 0 (Nettoliquidität über dem Börsenwert)");
  const m = ev / rev;
  if (m < EV_UMSATZ_MULT_MIN || m > EV_UMSATZ_MULT_MAX) return offen(`EV/Umsatz ${m.toFixed(2)} außerhalb von ${EV_UMSATZ_MULT_MIN}–${EV_UMSATZ_MULT_MAX}`);
  return { methode: EV_UMSATZ_METHOD, wert: Math.round(m * 100) / 100, grund: null };
}
/** Peer-Wert einer Zeile erneut prüfen (Methode, Wertebereich); ungeprüfte Zeilen zählen nicht. */
export function peerEvUmsatz(x: unknown): number | null {
  const k = x as Partial<EvUmsatz> | null;
  if (!k || typeof k !== "object" || k.methode !== EV_UMSATZ_METHOD) return null;
  const w = k.wert;
  return typeof w === "number" && Number.isFinite(w) && w >= EV_UMSATZ_MULT_MIN && w <= EV_UMSATZ_MULT_MAX ? w : null;
}
export type UmsatzKontext = {
  methode: typeof EV_UMSATZ_KONTEXT_METHOD; scoreContribution: 0; wachstum: number; wachstum_von: number; wachstum_bis: number;
  eigen: number | null; peer_median: number | null; n_peers: number; wert_je_aktie: number | null; zum_kurs_pct: number | null;
  bruttomarge: number | null; peer_bruttomarge: number | null; grund: string | null; hinweis: string;
};
/** null: kein wachsender Verlustbringer (EPS > 0 oder fehlt, Finanzmodell, Wachstum < Schwelle oder Dreijahresreihe fehlt). */
export function umsatzKontext(fund: Fund, peerFunds: Fund[] | null, preset: Playbook): UmsatzKontext | null {
  const eps = fund.eps_trailing;
  if (preset === "financial" || !(typeof eps === "number" && Number.isFinite(eps) && eps <= 0)) return null;
  const u = umsatzCagr3(fund);
  if (!u || !(u.cagr >= EV_UMSATZ_WACHSTUM_MIN)) return null;
  const peers = peerFunds ?? [];
  const ms = peers.map((p) => peerEvUmsatz((p as Record<string, unknown>).ev_umsatz)).filter((v): v is number => v !== null);
  const gms = peers.map((p) => p.gross_margin).filter((v): v is number => typeof v === "number" && Number.isFinite(v) && v > -1 && v <= 1);
  const gm = fund.gross_margin;
  const eigen = evUmsatz(fund), med = ms.length >= PEER_PERCENTILE_MIN ? median(ms) : null;
  const basis = { methode: EV_UMSATZ_KONTEXT_METHOD as typeof EV_UMSATZ_KONTEXT_METHOD, scoreContribution: 0 as const, wachstum: u.cagr, wachstum_von: u.von, wachstum_bis: u.bis,
    eigen: eigen.wert, peer_median: med !== null ? Math.round(med * 100) / 100 : null, n_peers: ms.length,
    bruttomarge: typeof gm === "number" && Number.isFinite(gm) ? gm : null, peer_bruttomarge: gms.length >= PEER_PERCENTILE_MIN ? median(gms) : null,
    hinweis: EV_UMSATZ_HINWEIS };
  if (eigen.wert === null) return { ...basis, wert_je_aktie: null, zum_kurs_pct: null, grund: eigen.grund };
  if (med === null) return { ...basis, wert_je_aktie: null, zum_kurs_pct: null, grund: `nur ${ms.length} Peers mit geprüftem EV/Umsatz (mindestens ${PEER_PERCENTILE_MIN})` };
  const w = (med * (fund.revenue as number) - (fund.net_debt as number)) / (fund.shares_out as number);
  if (!(w > 0)) return { ...basis, wert_je_aktie: null, zum_kurs_pct: null, grund: "Nettoschulden über dem Unternehmenswert zum Peer-Median" };
  return { ...basis, wert_je_aktie: Math.round(w * 100) / 100, zum_kurs_pct: Math.round((w / (fund.price as number) - 1) * 1000) / 10, grund: null };
}

/** Methode kurs_cashflow: nur REITs im Finanzmodell. */
export function multipleKursCashflow(fund: Fund, peerFunds: Fund[] | null, preset: Playbook): number | null {
  return preset === "financial" && istReit(fund) ? reitCashflow(fund, peerFunds).wert_je_aktie : null;
}

/** multipleEvEbitda - EV/EBITDA-Verfahren mit Sektor-Multiple, Wachstums-
 *  aufschlag und Teil-Reversion. 1:1 aus valuation.multiple_ev_ebitda. */
export function multipleEvEbitda(
  fund: Fund, peerFunds: Fund[] | null, preset: Playbook = "quality", industrie = false,
): number | null {
  const cyclical = preset === "cyclical";
  // Seit 13.12.2026 (ev_abschreibung_zykliker_v1): Abschreibungsanteil aus den gemeldeten Werten (EBIT/EBITDA desselben
  // Abschlusses), vor der Zyklusmitte; zyklusFund ersetzt nur das EBITDA, EBIT ÷ EBITDA-Mitte wäre eine Mischung.
  // industrie = true: Bewertung des Industriegeschäfts (captive_finance_segment_v1), nur Kontext (scoreContribution 0).
  const iwx = industrie ? industrieWerte(fund) : null;
  if (industrie && !iwx?.ok) return null;
  const iw = iwx && iwx.ok ? iwx : null;
  const daFaktor = cyclical && fund._korrektur_roh ? 1 : evAbschreibung(iw ? { ...fund, ebit: iw.ebit_industrie, ebitda: iw.ebitda_industrie, abschreibung_ersatz: null, ebitda_ohne_abschreibung: null } : fund).faktor;
  if (cyclical) fund = zyklusFund(fund, preset);
  const shares = fund.shares_out, ebitda = fund.ebitda ? fund.ebitda * (iw ? iw.ebitda_faktor : 1) : fund.ebitda;
  if (fund.net_debt == null && !iw) return null;
  if (!shares || !ebitda || ebitda <= 0) return null;
  let target = evEbitdaAnchor(fund, peerFunds, !!iw).value;
  if (!cyclical) {
    target *= daFaktor;
    const g = fund.revenue_growth ?? 0;
    if (g > 0.10) target *= 1 + Math.min((g - 0.10) * 2.0, 0.6);
    const cur = iw ? null : fund.ev_ebitda; // Konzern-Multiple enthält die Schulden der Finanzsparte
    if (cur && cur > 0) target = 0.6 * target + 0.4 * Math.min(cur, 2.5 * target);
  } else {
    target = Math.min(target, 8.5) * daFaktor;
  }
  const equity = target * ebitda - (iw ? iw.abzug : (fund.net_debt ?? 0.0));
  return equity > 0 ? equity / shares : null;
}

/** epv - Earnings Power Value (Greenwald). 1:1 aus valuation.epv. */
export function epv(fund: Fund, _preset: Playbook = "quality", industrie = false): number | null {
  const iwx = industrie ? industrieWerte(fund) : null;
  if (industrie && (!iwx?.ok || iwx.ebit_faktor === null)) return null;
  const iw = iwx && iwx.ok ? iwx : null;
  if (_preset === "cyclical") fund = zyklusFund(fund, _preset);
  if (fund.net_debt == null && !iw) return null;
  const ebitK = ebitEstimate(fund);
  const ebit = ebitK && iw ? ebitK * iw.ebit_faktor! : ebitK;
  const shares = fund.shares_out;
  if (!ebit || !shares || ebit <= 0) return null;
  const tax = steuersatz(fund.isin).wert;
  const nopat = ebit * (1 - tax);
  const w = wacc(fund.beta, fund.market_cap, iw ? Math.max(iw.nettoschulden, 0) : fund.total_debt, tax, riskFree(fund));
  const evEpv = nopat / w;
  const equity = evEpv - (iw ? iw.abzug : (fund.net_debt ?? 0.0));
  return equity > 0 ? equity / shares : null;
}

/** multiplePb - Kurs-Buchwert-Verfahren. 1:1 aus valuation.multiple_pb. */
/** Begründetes KBV für Zykliker (kbv_zyklus_v1, seit 13.12.2026, Entscheidung des Nutzers). Vorher fest 1,8 × Buchwert,
 *  unabhängig von der Rendite: KBV-Wert ÷ übrige Methoden 1,96 bei EKR < 5 %, 0,72 bei EKR > 20 % (325 Zykliker, 12.12.).
 *  Jetzt Ziel-KBV = EKR zur Zyklusmitte ÷ Eigenkapitalkosten (Gordon ohne Wachstum), begrenzt auf KBV_ZYKLUS_MIN–MAX.
 *  EKR zur Zyklusmitte = Ø Jahresgewinn (Nettomarge × Umsatz) der jüngsten ZM_MIN_JAHRE–ZM_JAHRE aufeinanderfolgenden
 *  Geschäftsjahre der geprüften Jahresreihe (zyklus_jahresreihe_v1) ÷ aktuelles Eigenkapital (Buchwert je Aktie × Aktien).
 *  Abgeleitet und gekennzeichnet: Das Eigenkapital früherer Jahre fehlt, ein seither gewachsenes Eigenkapital senkt die EKR.
 *  Eigenkapitalkosten = risikoloser Zins (riskFree) + Beta × Marktprämie, mindestens Zins + WACC_FLOOR_SPREAD wie im DCF.
 *  Ohne Reihe bleibt das KBV offen. */
export const KBV_ZYKLUS_METHOD = "kbv_zyklus_v1", KBV_ZYKLUS_MIN = 0.5, KBV_ZYKLUS_MAX = 3.0, KBV_ZYKLUS_ALT = 1.8;
export type KbvZyklus = { methode: typeof KBV_ZYKLUS_METHOD; kbv: number | null; ekr_mitte: number | null; ek_kosten: number | null;
  jahre: number | null; von: number | null; bis: number | null; grund: string | null };
/** Eigenkapitalkosten für die begründeten KBV: Zins + Beta × Risikoprämie, mindestens Zins + WACC_FLOOR_SPREAD (wie im DCF). */
export function ekKostenKbv(fund: Fund): number {
  const rfx = riskFree(fund);
  return Math.max(rfx.value + (fund.beta ?? V.default_beta) * V.equity_risk_premium, rfx.floor);
}

/** Begründetes KBV für Finanzwerte (kbv_finanz_v1, seit 13.12.2026, Entscheidung des Nutzers). Vorher fest 1,3 × Buchwert
 *  (Sektortabelle). Audit 13.12. (275 Finanzwerte): Buchwert-Methode ÷ übrige Methoden fiel mit der Eigenkapitalrendite von 1,76
 *  (ROE < 5 %) auf 0,28 (ROE > 20 %); der Markt zahlt dagegen umso mehr, je höher ROE ÷ Eigenkapitalkosten (Median-KBV 1,0 → 3,3).
 *  Jetzt Ziel-KBV = laufende ROE ÷ Eigenkapitalkosten (Gordon ohne Wachstum), begrenzt auf KBV_FINANZ_MIN–MAX.
 *  Ohne prüfbare ROE offen, kein Rückfall auf 1,3. Ein Durchschnitt mehrerer Jahre wie bei den Zyklikern half hier nicht
 *  (Abstand 0,41 → 0,43; Nettomargen über 100 %, weil der Umsatz bei Banken uneinheitlich definiert ist). */
export const KBV_FINANZ_METHOD = "kbv_finanz_v1", KBV_FINANZ_MIN = 0.5, KBV_FINANZ_MAX = 3.0;
export type KbvFinanz = { methode: typeof KBV_FINANZ_METHOD; kbv: number | null; roe: number | null; ek_kosten: number | null; grund: string | null; ausgenommen: boolean ; immobilien_nav?: typeof KBV_IMMOBILIEN_NAV_METHOD;
  /** Gewinnanteil der Stammaktionäre (gewinn_stammaktionaere_v1, seit 27.12.2026, P82); die roe ist dann bereits gekürzt. */
  stammanteil?: { method: string; anteil: number; grund: string | null } };
/** Eigenkapitalrendite auf den Gewinn der Stammaktionäre; ohne belegte Lücke die berichtete. */
export function roeStamm(fund: Fund): number | null | undefined {
  const s = (fund as Record<string, any>).gewinn_stammanteil, r = fund.roe;
  return typeof r === "number" && s && typeof s.anteil === "number" && s.anteil > 0 && s.anteil <= 1 ? r * s.anteil : r;
}
/** Ausgenommene Branchen (Entscheidungen des Nutzers 13.12.2026): bisheriges Sektor-KBV, gekennzeichnet mit Grund.
 *  Immobilienwerte: ROE ÷ Kosten erklärt ihr Markt-KBV kaum (Rangkorrelation 0,28; Banken 0,62, Versicherer 0,57), die ROE ist
 *  durch Abschreibungen und Neubewertungen verzerrt, FFO fehlt.
 *  Vermögensverwalter und Beteiligungsholdings: Die Rendite stammt vor allem aus Erfolgsbeteiligungen oder Neubewertungen, bei
 *  Holdings ist der Buchwert ein Marktwert; mit dem begründeten KBV stieg der Abstand zu den übrigen Methoden (0,65 → 0,78 bzw.
 *  0,43 → 0,65, Probelauf 13.12.). */
export const KBV_FINANZ_AUSGENOMMEN: Record<string, string> = {
  "real estate investment trusts": "Immobilienwert: Eigenkapitalrendite durch Abschreibungen und Neubewertungen verzerrt, FFO fehlt",
  "real estate development": "Immobilienwert: Eigenkapitalrendite durch Abschreibungen und Neubewertungen verzerrt, FFO fehlt",
  "investment managers": "Vermögensverwalter: Eigenkapitalrendite vor allem aus Erfolgsbeteiligungen und Neubewertungen",
  "financial conglomerates": "Beteiligungsholding: Eigenkapitalrendite vor allem aus Neubewertungen, Buchwert ist ein Marktwert",
};
/** Immobilienwerte mit Zeitwertbilanzierung (kbv_immobilien_nav_v1, seit 14.12.2026, Entscheidung des Nutzers).
 *  Befund 14.12. (59 REITs und Immobilienentwickler im Finanzmodell): Das Sektor-KBV 1,8 passt nur zur Kostenbilanzierung
 *  (US-GAAP, J-GAAP: Gebäude zu fortgeführten Anschaffungskosten, Markt-KBV USA im Median 2,31). Nach IFRS (IAS 40) und
 *  Swiss GAAP FER stehen die Immobilien zum Zeitwert in der Bilanz, der Buchwert entspricht etwa dem Nettovermögenswert
 *  (NAV); Markt-KBV dieser 30 Titel im Median 0,91, die Buchwert-Methode lag bei 1,98 × Kurs.
 *  Regel: Zeitwert-Länder Ziel-KBV 1,0 (Buchwert = NAV); Kostenländer weiter Sektor-KBV; jedes andere oder fehlende Land
 *  offen, weil die Bilanzierung nicht belegt ist. Das Land ist eine Näherung für den Standard (Grenzen in RISIKOSCORE.md). */
export const KBV_IMMOBILIEN_NAV_METHOD = "kbv_immobilien_nav_v1", KBV_IMMOBILIEN_NAV = 1.0;
export const IMMOBILIEN_ZEITWERT_LAENDER = ["GB", "FR", "DE", "CH", "SE", "BE", "ES", "NL", "IT", "FI", "NO", "DK", "AT", "IE", "AU", "SG", "HK", "CA"];
export const IMMOBILIEN_KOSTEN_LAENDER = ["US", "JP"];
const IMMOBILIEN_BRANCHEN = ["real estate investment trusts", "real estate development"];
export function kbvFinanz(fund: Fund): KbvFinanz {
  const offen = (grund: string, ausgenommen = false): KbvFinanz => ({ methode: KBV_FINANZ_METHOD, kbv: null, roe: null, ek_kosten: null, grund, ausgenommen });
  const branche = (fund.industry ?? "").trim().toLowerCase(), ausnahme = KBV_FINANZ_AUSGENOMMEN[branche];
  if (IMMOBILIEN_BRANCHEN.includes(branche)) {
    const land = typeof fund.country === "string" ? fund.country.trim().toUpperCase() : "";
    if (IMMOBILIEN_ZEITWERT_LAENDER.includes(land))
      return { methode: KBV_FINANZ_METHOD, kbv: KBV_IMMOBILIEN_NAV, roe: null, ek_kosten: null, ausgenommen: false, immobilien_nav: KBV_IMMOBILIEN_NAV_METHOD,
        grund: `Immobilienwert mit Zeitwertbilanzierung (Land ${land}): Buchwert ≈ Nettovermögenswert, Ziel-KBV ${KBV_IMMOBILIEN_NAV.toLocaleString("de-DE", { minimumFractionDigits: 1 })}` };
    if (!IMMOBILIEN_KOSTEN_LAENDER.includes(land))
      return offen(land ? `Immobilienwert: Bilanzierung im Land ${land} nicht belegt (Zeitwert oder Anschaffungskosten), Buchwert-Methode offen` : "Immobilienwert: Land fehlt, Bilanzierung nicht belegt, Buchwert-Methode offen");
  }
  if (ausnahme) return offen(`bisheriges Sektor-KBV (${ausnahme})`, true);
  const roe = roeStamm(fund), sa = (fund as Record<string, any>).gewinn_stammanteil;
  if (typeof roe !== "number" || !Number.isFinite(roe)) return offen("Eigenkapitalrendite fehlt");
  if (Math.abs(roe) > 1) return offen(`Eigenkapitalrendite ${Math.round(roe * 100)} % außerhalb von ±100 %`);
  const coe = ekKostenKbv(fund), r3 = (x: number) => Math.round(x * 1000) / 1000;
  const roh = roe / coe, kbv = Math.max(KBV_FINANZ_MIN, Math.min(KBV_FINANZ_MAX, roh));
  return { methode: KBV_FINANZ_METHOD, kbv: r3(kbv), roe: r3(roe), ek_kosten: r3(coe),
    grund: roh < KBV_FINANZ_MIN ? "unter Mindest-KBV begrenzt" : roh > KBV_FINANZ_MAX ? "über Höchst-KBV begrenzt" : null, ausgenommen: false,
    ...(sa ? { stammanteil: { method: sa.method, anteil: r3(sa.anteil), grund: sa.grund ?? null } } : {}) };
}

export function kbvZyklus(fund: Fund, heute = new Date()): KbvZyklus {
  const offen = (grund: string, x: Partial<KbvZyklus> = {}): KbvZyklus => ({ methode: KBV_ZYKLUS_METHOD, kbv: null, ekr_mitte: null, ek_kosten: null, jahre: null, von: null, bis: null, grund, ...x });
  const bvps = fund.book_value_ps, sh = fund.shares_out;
  if (!(typeof bvps === "number" && bvps > 0) || !(typeof sh === "number" && sh > 0)) return offen("Buchwert oder Aktienzahl fehlt");
  const h = fund._cyclicality?.history;
  if (!h || h.method !== ZYKLUS_REIHE_METHODE || !Array.isArray(h.rows)) return offen("Gewinnreihe fehlt");
  const rows = [...h.rows].filter((r) => r && Number.isInteger(r.year)).sort((a, b) => b.year - a.year);
  const ni: number[] = [], jahre: number[] = [];
  for (const r of rows) {
    if (jahre.length && r.year !== jahre[jahre.length - 1] - 1) break;
    const m = r.net_margin, u = r.revenue;
    if (typeof m !== "number" || !Number.isFinite(m) || typeof u !== "number" || !(u > 0)) break;
    if (Math.abs(m) > 1) return offen(`Nettomarge ${r.year} außerhalb von ±100 %`);
    ni.push(m * u); jahre.push(r.year);
    if (ni.length >= ZM_JAHRE) break;
  }
  if (ni.length < ZM_MIN_JAHRE) return offen(`Jahresgewinn für weniger als ${ZM_MIN_JAHRE} aufeinanderfolgende Jahre`);
  if (jahre[0] < heute.getUTCFullYear() - ZM_MAX_ALTER) return offen(`jüngstes Geschäftsjahr der Reihe (${jahre[0]}) älter als ${ZM_MAX_ALTER} Jahre`);
  const ekr = ni.reduce((a, b) => a + b, 0) / ni.length / (bvps * sh);
  // Untergrenze wie im DCF (Zins + WACC_FLOOR_SPREAD): ohne sie ergaben niedrige Zinsen und Betas 3 % (Oji) und ein
  // Ziel-KBV 1,8 bei 5 % Rendite (Probelauf 13.12.).
  const coe = ekKostenKbv(fund);
  const r3 = (x: number) => Math.round(x * 1000) / 1000;
  const roh = ekr / coe, kbv = Math.max(KBV_ZYKLUS_MIN, Math.min(KBV_ZYKLUS_MAX, roh));
  return { methode: KBV_ZYKLUS_METHOD, kbv: r3(kbv), ekr_mitte: r3(ekr), ek_kosten: r3(coe), jahre: ni.length, von: jahre[jahre.length - 1], bis: jahre[0],
    grund: roh < KBV_ZYKLUS_MIN ? "unter Mindest-KBV begrenzt" : roh > KBV_ZYKLUS_MAX ? "über Höchst-KBV begrenzt" : null };
}

/** Schutzregel der Zykliker-Korrekturen (zyklus_korrektur_schutz_v1, seit 13.12.2026, Entscheidung des Nutzers).
 *  Begründetes KBV (kbv_zyklus_v1) und Abschreibungsfaktor (ev_abschreibung_zykliker_v1) verschieben einzelne Methoden.
 *  Fällt eine gesenkte Methode dadurch aus dem Kursband, stieg der Fair Value (Probelauf 13.12.: 15 von 29 Anstiegen über 15 %,
 *  Shin-Etsu × 2,35, Micron 517 → 650 $). Wie bei der Zyklusmitte: Senken die Korrekturen nur, gilt höchstens der Fair Value
 *  ohne sie (KBV fest 1,8, Faktor 1); heben sie nur an, mindestens dieser. Bei gemischter Richtung kein Schutz (gekennzeichnet). */
export const KORREKTUR_SCHUTZ_METHOD = "zyklus_korrektur_schutz_v1", KORREKTUR_SCHUTZ_FINANZ_METHOD = "finanz_korrektur_schutz_v1";
/** Ausnahme bei ausgefallenem Buchwert (korrektur_schutz_kbv_ausfall_v1, seit 14.12.2026, Entscheidung des Nutzers). Befund
 *  14.12.: Micron 515 $ statt 648 $, weil das begründete KBV 0,82 den Buchwert aus dem Kern warf und die Schutzregel deshalb
 *  den Vergleichswert mit dem festen KBV 1,8 festhielt, das kbv_zyklus_v1 gerade als zu hoch verworfen hat. Jetzt entfällt der
 *  Schutz bei Zyklikern, wenn (1) nur der Buchwert gesenkt wurde, (2) er im Kern fehlt und (3) mindestens
 *  KBV_AUSFALL_MIN_TRAGEND eigene Methoden (ohne Analystenziel) mit mindestens halbem Gewicht tragen. Bedingung 3 hält den
 *  Bandeffekt vom 13.12. fern: Bleibt fast nur das Analystenziel, gilt der Schutz weiter (Probelauf 14.12.: LITE +167 %,
 *  ECHO +49 % ohne sie). Wurde auch EV/EBITDA (Abschreibungsfaktor) gesenkt, gilt der Schutz unverändert.
 *  v2 (seit 19.12.2026, Entscheidung des Nutzers): Bedingung 3 schaltet nicht mehr hart bei Faktor 0,5. Maßgeblich ist der
 *  Faktor der zweitstärksten eigenen Kernmethode f2; der Anteil der Ausnahme steigt linear von 0 bei KBV_AUSFALL_RAMPE[0] auf 1
 *  bei KBV_AUSFALL_RAMPE[1], der Fair Value ist fv_ohne + Anteil × (fv − fv_ohne). Befund 19.12.: Micron 658,81 → 503,99 $
 *  (−23,5 %), weil der Faktor des Ertragswerts ohne neue Daten von 0,500 auf 0,479 sank. */
export const KBV_AUSFALL_METHOD = "korrektur_schutz_kbv_ausfall_v2", KBV_AUSFALL_MIN_TRAGEND = 2;
export const KBV_AUSFALL_RAMPE: readonly [number, number] = [0.4, 0.6];
/** Anteil der Ausnahme aus dem Faktor der zweitstärksten eigenen Kernmethode (0 bis 1, linear). */
export function kbvAusfallAnteil(f2: number): number {
  const [a, b] = KBV_AUSFALL_RAMPE;
  return !(f2 > a) ? 0 : f2 >= b ? 1 : Math.round(((f2 - a) / (b - a)) * 1000) / 1000;
}
export type KorrekturSchutz = { methode: typeof KORREKTUR_SCHUTZ_METHOD | typeof KORREKTUR_SCHUTZ_FINANZ_METHOD; richtung: "senkt" | "hebt" | "gemischt" | "keine";
  fv_ohne: number | null; geschuetzt: boolean; gesenkt: string[]; angehoben: string[];
  /** Ausnahme KBV_AUSFALL_METHOD: Schutz ganz (anteil 1) oder anteilig ausgesetzt; tragend = die zwei stärksten eigenen
   *  Kernmethoden, faktor = Faktor der zweitstärksten. */
  kbv_ausfall?: { methode: typeof KBV_AUSFALL_METHOD; tragend: string[]; faktor: number; anteil: number } | null };

export function multiplePb(fund: Fund, preset: Playbook = "quality"): number | null {
  let bvps = fund.book_value_ps;
  if ((!bvps || bvps <= 0) && preset === "financial") {
    const price = fund.price, pb = fund.pb;
    if (price && pb && pb > 0) bvps = price / pb;
  }
  if (!bvps || bvps <= 0) return null;
  if (preset === "cyclical") { if (fund._korrektur_roh) return KBV_ZYKLUS_ALT * bvps; const k = kbvZyklus(fund).kbv; return k === null ? null : k * bvps; }
  if (preset === "financial" && !fund._korrektur_roh) { const k = kbvFinanz(fund); if (!k.ausgenommen) return k.kbv === null ? null : k.kbv * bvps; }
  return sectorAnchor(fund, SECTOR_PB) * bvps;
}

/** analystTarget - Analysten-Konsensziel, plausibilitaetsgeprueft (0.3-3.5x Kurs). */
export function analystTarget(fund: Fund): number | null {
  const tgt = fund.target_mean, price = fund.price;
  if (!tgt || !price || price <= 0) return null;
  if (!(0.3 * price <= tgt && tgt <= 3.5 * price)) return null;
  return tgt;
}

/** histPe - Forward-EPS x historischer Median-KGV (gedeckelt 60). */
export function histPe(fund: Fund, _preset: Playbook = "quality"): number | null {
  const eps1 = fund.eps_forward ?? fund.eps_trailing;
  let med = fund.hist_pe_median;
  if (!eps1 || eps1 <= 0 || !med || med <= 0) return null;
  med = Math.min(med, 60.0);
  return eps1 * med;
}

/** fwdComposite - Mittel aus fwdPe und Forward-EV/EBITDA. */
export function fwdComposite(fund: Fund, preset: Playbook = "quality"): number | null {
  const parts: number[] = [];
  const a = fwdPe(fund, preset);
  if (a) parts.push(a);
  if (preset === "cyclical") fund = zyklusFund(fund, preset);
  const ebitda = fund.ebitda, shares = fund.shares_out;
  if (ebitda && ebitda > 0 && shares) {
    let g = fund.revenue_growth;
    g = Math.max(Math.min(g ?? 0.0, 0.30), -0.10);
    const ebitdaFwd = ebitda * (1 + g);
    let target = sectorAnchor(fund, SECTOR_EV_EBITDA);
    if (preset === "cyclical") target = Math.min(target, 8.5);
    const equity = ebitdaFwd * target - (fund.net_debt ?? 0.0);
    if (equity > 0) parts.push(equity / shares);
  }
  if (!parts.length) return null;
  return parts.reduce((s, x) => s + x, 0) / parts.length;
}

// --- config-Konstanten fuer fairValue --------------------------------------
/** Stetige Methodengewichtung (fv_stetig_v1, seit 29.11.2026, Entscheidung des Nutzers). Vorher fiel eine Methode an harten
 *  Kanten ganz heraus (unter 0,25 × bzw. über 4 × Kurs, mehr als Faktor 2 vom Median); Mondelez sprang so ohne neue Daten
 *  61 → 42 → 61 $ (27.–29.11.2026), 86 von 107 Sprüngen ≥ 10 % in 9 Tagen kamen nur aus solchen Wechseln.
 *  Jetzt: Kursband mit vollem Gewicht ab 1,4 × Untergrenze bis Obergrenze ÷ 1,4, linear (logarithmisch) auf 0 an der alten
 *  Kante; Abstand zum Median aller Methoden mit vollem Gewicht bis Faktor 1,5, auf 0 bei Faktor 3. Simuliert über 9 Tage:
 *  Sprünge ≥ 10 % ohne neue Daten 30 → 5. */
export const FV_BAND_VOLL = 1.4, FV_MEDIAN_VOLL = 1.5, FV_MEDIAN_NULL = 3.0;
/** Stetiger Kursanker (methodenkanten_glatt_v1, seit 08.12.2026): Median der Methoden ÷ Kurs, ab dem das Kursband voll bzw.
 *  nicht mehr wirkt (vorher harte Kante bei 0,30). */
export const KURSANKER_VOLL = 0.35, KURSANKER_NULL = 0.25;
/** Stetiger Übergang im 12M-Ziel (methodenkanten_glatt_v1, seit 08.12.2026): Spanne der eigenen Methoden in %, bis zu der der
 *  fundamentale Teil voll den Weg zum Fair Value nimmt bzw. ab der nur noch Gewinn × KGV zählt. */
export const KZ_FV_SPANNE_VOLL = 90, KZ_FV_SPANNE_NULL = 200;
/** Ab diesem Verhältnis höchster ÷ niedrigster Methodenwert (ohne Analystenziel) widersprechen sich die Methoden: Hinweis,
 *  Urteil höchstens „beobachten“ (Entscheidung des Nutzers 29.11.2026; gemessen: 212 von 1.337 Titeln). */
export const FV_STREUUNG_WARNUNG = 4;
/** Hinweis, wenn das Analystenziel das 2-Fache (oder die Hälfte) der eigenen Methoden beträgt. */
export const ANALYST_ABSTAND_HINWEIS = 2;
/** Phasen, in denen die Verlässlichkeit höchstens „mittel“ ist (Hinweis in der Einzelanalyse). */
export const PHASE_HOECHSTENS_MITTEL: string[] = ['startup', 'hypergrowth', 'decline'];
/** 1 bis „voll“, linear in log(x) auf 0 bei „null“ (x ≥ 1). */
export function fvRampe(x: number, voll: number, nullp: number): number {
  if (!(x > voll)) return 1;
  if (x >= nullp) return 0;
  return (Math.log(nullp) - Math.log(x)) / (Math.log(nullp) - Math.log(voll));
}
/** Wirksames Gewicht einer Kernmethode (Grundgewicht × Faktor); ältere Ergebnisse ohne Feld: Grundgewicht. */
export function wirksamesGewicht(fv: { wirksame_gewichte?: Record<string, number>; method_weights?: Record<string, number> }, k: string): number {
  return fv.wirksame_gewichte?.[k] ?? fv.method_weights?.[k] ?? 0.15;
}

export const FAIR_VALUE_MAX_MULT = 3.0;
export const FAIR_VALUE_MIN_MULT = 0.3;
export const TERMINAL_ANTEIL_WARN = 0.75;
export const METHODEN_HERKUNFT: Record<string, string> = {
  justified_pe: "multiple", fwd_pe: "multiple", fwd_composite: "multiple",
  hist_pe: "multiple", ev_ebitda: "multiple", kurs_cashflow: "multiple", pb: "substanz", nav: "substanz",
  epv: "ertragskraft", dcf: "cashflow", analyst: "markt", fallback: "notbehelf",
};

const MARGIN_OF_SAFETY: Record<Playbook, number> = {
  quality: 0.18, cyclical: 0.25, inflection: 0.25, financial: 0.20,
};

/** Kernmethoden-Ausfall (fv_kernausfall_v1, seit 03.12.2026, Entscheidung des Nutzers): Fehlt das berichtete EPS (Datenlücke, nicht
 *  Verlust), fallen die Kurs-Gewinn-Methoden aus. Tragen sie im Playbook mehr als KERN_AUSFALL_ANTEIL des Gewichts, bleibt der
 *  Fair Value offen statt aus den übrigen Methoden neu gewichtet. Anlass: Yahoo lieferte ab 01.12.2026 kein EPS für Titel außerhalb
 *  der USA; der FV sprang bei 239 Titeln um mehr als 15 % (Median +21 %, Henkel 67,84 → 175,85 EUR). */
export const KERN_AUSFALL_ANTEIL = 1 / 3, KERN_AUSFALL_METHODE = "fv_kernausfall_v1";
export const EPS_METHODEN = ["justified_pe", "hist_pe", "fwd_pe", "fwd_composite"] as const;
export function kernAusfall(fund: Fund, weights: Record<string, number>, methods: Record<string, number | null>): { methoden: string[]; anteil: number; offen: boolean; grund: string } | null {
  const eps = fund.eps_trailing;
  if (eps !== null && eps !== undefined && Number.isFinite(eps)) return null;
  const summe = Object.values(weights).reduce((a, b) => a + b, 0);
  const methoden = EPS_METHODEN.filter((k) => k in weights && !((methods[k] ?? 0) > 0));
  if (!methoden.length || !(summe > 0)) return null;
  const anteil = methoden.reduce((a, k) => a + weights[k], 0) / summe;
  const offen = anteil > KERN_AUSFALL_ANTEIL;
  const pct = Math.round(anteil * 100);
  return { methoden, anteil: Math.round(anteil * 1000) / 1000, offen,
    grund: offen ? `Fair Value offen: berichtetes EPS fehlt, die Kurs-Gewinn-Methoden (${methoden.join(", ")}) tragen ${pct} % des Gewichts; keine Neugewichtung aus den übrigen Methoden`
      : `Berichtetes EPS fehlt: Kurs-Gewinn-Methoden (${methoden.join(", ")}, ${pct} % des Gewichts) fehlen; Fair Value aus den übrigen Methoden` };
}

export interface FairValueResult {
  /** Kernmethoden-Ausfall (kernAusfall); bei offen=true ist fair_value null. */
  kern_ausfall: ReturnType<typeof kernAusfall>;
  /** Grund, warum der Fair Value offen ist (Kernmethoden-Ausfall oder zyklus_tief_historie_v1); null, wenn er gerechnet ist
   *  oder die Datenprüfung sperrt. */
  offen_grund: string | null;
  /** Zyklusmitte (zyklus_mitte_v1): nur bei Zyklikern, sonst null. */
  zyklus_mitte: ZyklusMitte | null;
  /** Gemeldeter Substanzwert einer Beteiligungsholding (substanzwert_bericht_v1), sonst null. */
  substanzwert: Substanzwert | null;
  /** Begründetes KBV der Zykliker (kbv_zyklus_v1), sonst null. */
  kbv_zyklus: KbvZyklus | null;
  /** Begründetes KBV der Finanzwerte (kbv_finanz_v1), sonst null. */
  kbv_finanz: KbvFinanz | null;
  /** Schutzregel der Zykliker-Korrekturen (zyklus_korrektur_schutz_v1), sonst null. */
  korrektur_schutz: KorrekturSchutz | null;
  lifecycle: PhaseResult;
  method_weights: Record<string, number>;
  core_methods: Record<string, number>;
  used_fallback: boolean;
  fair_value: number | null;
  upside_pct: number | null;
  entry_price: number | null;
  target_12m: number | null;
  methods: Record<string, number>;
  /** Alle positiven Methodenwerte des Playbooks vor Plausibilitäts- und Medianfilter (seit 17.11.2026). Szenarien rechnen
   *  damit dieselben Kernmethoden wie der Fair Value; `methods` ist nur die Anzeige der drei nächsten. */
  method_values: Record<string, number>;
  /** Endwachstum des DCF (terminalGrowth). */
  terminal_growth: TerminalGrowth;
  /** Gewinnsteuersatz für DCF und EPV (steuersatz.ts, Methode oecd_cit_isin_v1). */
  steuersatz?: Steuersatz;
  /** Wachstum der ersten DCF-Phase und der KGV-Stufe (wachstumBasis, Methode WACHSTUM_METHODE), vor Deckelung. */
  wachstum?: WachstumBasis & { methode: string };
  /** Risikoloser Zins der Kapitalkosten (riskFree). */
  risk_free: RiskFree;
  /** Gewinnbasis der Kurs-Gewinn-Methoden (epsBasis). */
  eps_basis: { source: "reported" | "consensus" | "adjusted"; note: string | null };
  /** Investitionsanteil der bereinigten EKR (investitionsanteil, seit 22.11.2026). */
  capex_share: Investitionsanteil;
  verworfen: Record<string, { wert: number; vs_kurs: number | null; grund: string }>;
  /** Grundgewicht × Faktor je Kernmethode (fv_stetig_v1); daraus der gewichtete Schnitt. */
  wirksame_gewichte: Record<string, number>;
  /** Faktor 0–1 je Methode aus Kursband und Abstand zum Median (1 = volles Gewicht). */
  methoden_faktoren: Record<string, number>;
  /** höchster ÷ niedrigster Methodenwert ohne Analystenziel; ab FV_STREUUNG_WARNUNG widersprechen sich die Methoden. */
  methoden_streuung: number | null;
  streuung_warnung: boolean;
  /** Analystenziel ÷ Median der eigenen tragenden Methoden (seit 29.11.2026); ab ANALYST_ABSTAND_HINWEIS (oder darunter
   *  als Kehrwert) ein eigener Hinweis. Zählt nicht gegen die Verlässlichkeit. */
  analyst_abstand: number | null;
  confidence: "hoch" | "mittel" | "niedrig";
  reliable: boolean;
  /** Grund der Verlässlichkeitsstufe (fv_verlaesslichkeit_grund_v1, seit 13.12.2026): Ursache, treibende Methode, fehlende Methoden. */
  verlaesslichkeit_grund: VerlaesslichkeitGrund;
  /** Gewicht des Fair Value im fundamentalen Teil des 12M-Ziels (0–1; methodenkanten_glatt_v1). 1 bei verlässlichem Fair Value. */
  ziel_fv_gewicht: number;
  /** Spanne der eigenen tragenden Methoden in % des Medians (ohne Analystenziel); null bei weniger als zwei. */
  eigene_spanne: number | null;
  spread_pct: number | null;
  n_methods: number;
  capped: boolean;
  margin_of_safety: number;
  playbook: Playbook;
  nach_herkunft: Record<string, number>;
  ev_ebitda_anchor: ReturnType<typeof evEbitdaAnchor>;
  /** Abschreibungskorrektur des Ankers (ev_ebitda_abschreibung_v1); null im Zykliker-Modell. */
  ev_abschreibung: EvAbschreibung | null;
  /** Industriegeschäft bei Finanzsparte (captive_finance_segment_v1), nur Kontext; null ohne Finanzsparte. */
  industrie: IndustrieKontext | null;
  /** Kurs/Cashflow der REITs im Finanzmodell (reit_kurs_cashflow_v1); sonst null. */
  reit_cashflow: ReitCashflow | null;
  /** EV/Umsatz für wachsende Verlustbringer (ev_umsatz_kontext_v1), nur Kontext; sonst null. */
  umsatz_kontext: UmsatzKontext | null;
  /** Schutzregel der Phase „Rückgang“ (rueckgang_schutz_v1); null in anderen Phasen, bei Zyklikern und Finanzwerten. */
  rueckgang_schutz: RueckgangSchutz | null;
  /** Fair Value ohne Kursanker (fv_ohne_kursanker_v1), nur Kontext; null bei offenem Fair Value oder Rückfall. */
  ohne_kursanker: FvOhneKursanker | null;
}
/** Fair Value ohne Kursanker (fv_ohne_kursanker_v1, seit 13.12.2026, Entscheidung des Nutzers), reiner Kontext
 *  (scoreContribution 0). Der Fair Value schwächt Methoden weit vom Kurs (Kursband 0,25–4 × Kurs, Zykliker 0,12–5 ×) und weit
 *  vom Median ab (fv_stetig_v1). Das stabilisiert, zieht den Wert aber zum Kurs: Ohne Anker läge er im Median 4 % tiefer, bei 416
 *  von 1.332 Titeln mehr als 10 % tiefer, bei 139 mehr als 10 % höher (Messung 13.12.). Hier dieselben Methoden mit ihren
 *  Grundgewichten und den Zusatzfaktoren, die nicht vom Kurs abhängen (Gewinneinbruch beim begründeten KGV), ohne Kursband,
 *  Medianabstand und Deckel. Ändert weder Fair Value noch Urteil. */
export const RUECKGANG_SCHUTZ_METHOD = "rueckgang_schutz_v1";
export type RueckgangSchutz = { methode: typeof RUECKGANG_SCHUTZ_METHOD; angewandt: boolean; fv_rueckgang: number | null; fv_ohne: number | null; phase_ohne: string };
export const FV_OHNE_KURSANKER_METHODE = "fv_ohne_kursanker_v1";
export type FvOhneKursanker = { methode: typeof FV_OHNE_KURSANKER_METHODE; wert: number; zum_fair_value_pct: number | null; zum_kurs_pct: number | null;
  methoden: string[]; scoreContribution: 0 };
export function fvOhneKursanker(raw: Record<string, number>, weights: Record<string, number>, zusatz: Record<string, number>,
  fairValueWert: number | null, price: number | null): FvOhneKursanker | null {
  if (fairValueWert === null) return null;
  const keys = Object.keys(raw).filter((k) => raw[k] > 0 && Number.isFinite(raw[k]) && (weights[k] ?? 0) * (zusatz[k] ?? 1) > 0);
  if (!keys.length) return null;
  const w = (k: string) => (weights[k] ?? 0) * Math.max(0, Math.min(1, zusatz[k] ?? 1));
  const sw = keys.reduce((a, k) => a + w(k), 0);
  if (!(sw > 0)) return null;
  const wert = keys.reduce((a, k) => a + raw[k] * w(k), 0) / sw;
  const pct = (b: number | null) => b && b > 0 ? Math.round((wert / b - 1) * 1000) / 10 : null;
  return { methode: FV_OHNE_KURSANKER_METHODE, wert: Math.round(wert * 100) / 100, zum_fair_value_pct: pct(fairValueWert), zum_kurs_pct: pct(price),
    methoden: keys, scoreContribution: 0 };
}

/** Verlässlichkeit des Fair Value aus den eigenen tragenden Methoden (Werte) und dem Analystenziel als Anker (seit
 *  29.11.2026: Spanne ohne Analystenziel). Schwellen wie bisher: ≥ 3 Methoden und Spanne ≤ 35 % hoch; ≥ 2 und ≤ 60 % oder
 *  ≤ 90 % mittel; eine eigene Methode mit Anker mittel; sonst niedrig. Gedeckelt höchstens mittel. */
/** Grund der Verlässlichkeitsstufe (fv_verlaesslichkeit_grund_v1, seit 13.12.2026, Entscheidung des Nutzers): reine Erklärung,
 *  ändert weder Stufe noch Fair Value. Ursachen in Prüfreihenfolge: gesperrt (Datenprüfung oder Kernausfall), Rückfall,
 *  zu wenige tragende Methoden (unter 3 inkl. Analystenziel), Spanne der eigenen Methoden über 35 %, Methoden einig, aber
 *  begrenzt (Deckel oder Phase). Treiber der Spanne ist die Methode, ohne die die Spanne am kleinsten wäre (ab 3 eigenen
 *  Methoden; bei zwei die von der Mitte weiter entfernte). Gemessen am 12.12.: Spanne bei 595, zu wenige Methoden bei 264 Titeln. */
export const FV_GRUND_METHOD = "fv_verlaesslichkeit_grund_v1";
export const METHODEN_NAMEN: Record<string, string> = {
  justified_pe: "begründetes KGV", ev_ebitda: "EV/EBITDA", dcf: "DCF", pb: "Buchwert (KBV)", epv: "Ertragswert",
  fwd_pe: "Forward-KGV", fwd_composite: "Forward-Mischung", hist_pe: "historisches KGV", kurs_cashflow: "Kurs/Cashflow (REIT-Peers)", nav: "Substanzwert laut Bericht", analyst: "Analystenziel", fallback: "Rückfall",
};
/** Methodenfamilien (methodenfamilien_v1, seit 13.12.2026, Entscheidung des Nutzers): Methoden auf derselben Datenbasis sind
 *  keine unabhängige Bestätigung. Forward-KGV, begründetes KGV, historisches KGV und Forward-Mischung beruhen alle auf dem
 *  Gewinn je Aktie (die Forward-Mischung enthält das Forward-KGV zur Hälfte); DCF und Ertragswert sind beide Barwerte des
 *  Gewinns bzw. EBIT. Für „hoch“ zählen deshalb mindestens 3 Familien einschließlich Analystenziel, nicht nur 3 Methoden.
 *  Messung 13.12. (1.342 Titel): 216 Titel mit doppelter Familie (181 Finanzwerte), 14 davon fallen von „hoch“ auf „mittel“.
 *  Die Spanne bleibt über alle Methoden (Familien-Mediane würden widersprüchliche KGV-Werte glätten, 42 Banken stiegen). */
export const FAMILIEN_METHODE = "methodenfamilien_v1";
export const METHODEN_FAMILIE: Record<string, string> = {
  justified_pe: "gewinn_multiple", hist_pe: "gewinn_multiple", fwd_pe: "gewinn_multiple", fwd_composite: "gewinn_multiple",
  ev_ebitda: "ev_multiple", dcf: "barwert", epv: "barwert", pb: "buchwert", kurs_cashflow: "cashflow_multiple", nav: "substanzwert",
};
export const FAMILIEN_NAMEN: Record<string, string> = {
  gewinn_multiple: "Gewinn-Multiple", ev_multiple: "EV-Multiple", barwert: "Barwert", buchwert: "Buchwert", substanzwert: "Substanzwert", cashflow_multiple: "Cashflow-Multiple",
};
export function methodenFamilien(keys: string[]): string[] {
  return [...new Set(keys.filter((k) => k !== "analyst" && k !== "fallback").map((k) => METHODEN_FAMILIE[k] ?? k))];
}
export type VerlaesslichkeitGrund = {
  methode: typeof FV_GRUND_METHOD;
  ursache: "gesperrt" | "rueckfall" | "eigene_methoden" | "zu_wenige" | "familien" | "spanne" | "begrenzt" | "einig";
  text: string; n_methoden: number; n_familien: number; spanne_pct: number | null;
  treiber: string | null; treiber_seite: "tief" | "hoch" | null; spanne_ohne_treiber: number | null; fehlend: string[];
};
function spannePct(w: number[]): number | null {
  const m = w.length >= 2 ? median(w) : null;
  return m ? ((Math.max(...w) - Math.min(...w)) / m) * 100 : null;
}
export function verlaesslichkeitGrund(x: { kern?: string[]; eigene: Record<string, number>; hasAnchor: boolean; usedFallback: boolean; capped: boolean;
  gesperrt: string | null; phaseBegrenzt: string | null; streuungBegrenzt?: number | null; fehlend: string[]; confidence: "hoch" | "mittel" | "niedrig" }): VerlaesslichkeitGrund {
  const keys = Object.keys(x.eigene), werte = keys.map((k) => x.eigene[k]), n = keys.length + (x.hasAnchor ? 1 : 0);
  const sp = spannePct(werte), r1 = (v: number | null) => v === null ? null : Math.round(v * 10) / 10;
  const name = (k: string) => METHODEN_NAMEN[k] ?? k, fehltText = x.fehlend.length ? `; offen oder gedämpft: ${x.fehlend.map(name).join(", ")}` : "";
  const fam = methodenFamilien(keys), nFam = fam.length + (x.hasAnchor ? 1 : 0);
  const basis = { methode: FV_GRUND_METHOD, n_methoden: n, n_familien: nFam, spanne_pct: r1(sp), treiber: null, treiber_seite: null, spanne_ohne_treiber: null, fehlend: x.fehlend } as const;
  if (x.gesperrt) return { ...basis, ursache: "gesperrt", text: x.gesperrt.startsWith("Fair Value offen") ? `${x.gesperrt}.` : `Fair Value gesperrt: ${x.gesperrt}.` };
  if (x.usedFallback) return { ...basis, ursache: "rueckfall", text: `Keine Methode trägt, Rückfall auf Analystenziel oder Median${fehltText}.` };
  if (x.kern && x.kern.length < FV_EIGENE_METHODEN_MIN) return { ...basis, ursache: "eigene_methoden",
    text: `${x.kern.length ? `Nur eine eigene Methode zählt (${name(x.kern[0])})` : "Keine eigene Methode zählt, nur das Analystenziel"}; für „mittel“ sind mindestens ${FV_EIGENE_METHODEN_MIN} nötig${fehltText}.` };
  let treiber: string | null = null, ohne: number | null = null, seite: "tief" | "hoch" | null = null;
  if (sp !== null && sp > 35 && keys.length >= 2) {
    const med = median(werte)!;
    if (keys.length >= 3) {
      for (const k of keys) { const s2 = spannePct(keys.filter((j) => j !== k).map((j) => x.eigene[j])); if (s2 !== null && (ohne === null || s2 < ohne)) { ohne = s2; treiber = k; } }
    } else treiber = keys.reduce((a, b) => Math.abs(Math.log(x.eigene[a] / med)) >= Math.abs(Math.log(x.eigene[b] / med)) ? a : b);
    seite = treiber !== null && x.eigene[treiber] < med ? "tief" : "hoch";
  }
  const treiberText = treiber ? `; treibend: ${name(treiber)} (${seite === "tief" ? "am unteren Ende" : "am oberen Ende"})${ohne !== null ? `, ohne sie ${Math.round(ohne)} %` : ""}` : "";
  if (n < 3 && x.confidence !== "hoch") return { ...basis, ursache: "zu_wenige", treiber, treiber_seite: seite, spanne_ohne_treiber: r1(ohne),
    text: `Nur ${n} tragende ${n === 1 ? "Methode" : "Methoden"} (für „hoch“ mindestens 3 einschließlich Analystenziel)${fehltText}${sp !== null ? `; Spanne ${Math.round(sp)} %` : ""}${treiberText}.` };
  if (nFam < 3 && n >= 3 && x.confidence !== "hoch" && !(sp !== null && sp > 35)) {
    const doppelt = fam.filter((f) => keys.filter((k) => (METHODEN_FAMILIE[k] ?? k) === f).length > 1)
      .map((f) => `${keys.filter((k) => (METHODEN_FAMILIE[k] ?? k) === f).map(name).join(" und ")} beruhen beide auf derselben Basis (${FAMILIEN_NAMEN[f] ?? f})`);
    return { ...basis, ursache: "familien",
      text: `${n} tragende Methoden, aber nur ${nFam} unabhängige Datenbasen${x.hasAnchor ? " einschließlich Analystenziel" : ""} (für „hoch“ mindestens 3)${doppelt.length ? `: ${doppelt.join("; ")}` : ""}${sp !== null ? `; Spanne ${Math.round(sp)} %` : ""}.` };
  }
  if (sp !== null && sp > 35) return { ...basis, ursache: "spanne", treiber, treiber_seite: seite, spanne_ohne_treiber: r1(ohne),
    text: `Spanne der eigenen Methoden ${Math.round(sp)} % (für „hoch“ höchstens 35 %, für „mittel“ höchstens 90 %)${treiberText}.` };
  if (x.confidence !== "hoch" && x.streuungBegrenzt) return { ...basis, ursache: "begrenzt",
    text: `Tragende Methoden einig${sp !== null ? ` (Spanne ${Math.round(sp)} %)` : ""}, aber alle eigenen Methoden zusammen liegen um das ${x.streuungBegrenzt.toLocaleString("de-DE", { maximumFractionDigits: 1 })}-Fache auseinander (ab ${FV_STREUUNG_WARNUNG} höchstens „mittel“)${fehltText}.` };
  if (x.confidence !== "hoch") return { ...basis, ursache: "begrenzt",
    text: `Methoden einig${sp !== null ? ` (Spanne ${Math.round(sp)} %)` : ""}, begrenzt durch ${x.capped ? "den Deckel des Fair Value (Abstand zum Kurs)" : x.phaseBegrenzt ? `die Unternehmensphase „${x.phaseBegrenzt}“` : "die Regeln der Stufe"}.` };
  return { ...basis, ursache: "einig", text: `${n} tragende Methoden, Spanne ${sp !== null ? Math.round(sp) : 0} %.` };
}

/** Mindestens zwei eigene Methoden mit Gewicht (fv_eigene_methoden_v1, seit 23.12.2026, Entscheidung des Nutzers, P49): Zählt im
 *  Fair Value höchstens eine eigene Methode (ohne Analystenziel), ist die Stufe „niedrig“. Vorher galt eine Methode mit Anker als
 *  „mittel“, weil eine einzelne Methode keine Spanne hat (OHB: Fair Value 224,97 mit, 94,64 ohne Kursgrenze). Anteilig gewichtete
 *  Methoden zählen mit. Fair Value, Urteil und 12M-Ziel ändern sich nicht. Die Schwelle ist gesetzt, nicht kalibriert. */
export const FV_EIGENE_METHODEN_METHOD = "fv_eigene_methoden_v1";
export const FV_EIGENE_METHODEN_MIN = 2;
export const eigeneKernmethoden = (core: Record<string, number>): string[] => Object.keys(core).filter((k) => k !== "analyst" && k !== "fallback" && core[k] > 0);

/** Fair Value offen, wenn keine eigene Methode trägt (fv_nur_analyst_v1, seit 23.12.2026, Entscheidung des Nutzers, P59): Das
 *  Analystenziel allein ist keine eigene Bewertung und ließe Firmen zu gut aussehen (Nebius: 218,27 USD, +135 %, nur Analysten). */
export const FV_NUR_ANALYST_METHOD = "fv_nur_analyst_v1";
export function nurAnalystText(mitWert: string[]): string {
  const ursache = mitWert.some((k) => k !== "analyst") ? "die eigenen Werte liegen zu weit vom Kurs oder voneinander entfernt" : "keine eigene Methode liefert einen Wert";
  return `Fair Value offen: keine eigene Bewertungsmethode trägt (${ursache})${mitWert.includes("analyst") ? "; das Analystenziel allein genügt nicht" : ""}`;
}

/** Mindestgewicht der eigenen Methoden (fv_mindestgewicht_v1, seit 31.12.2026, P116, Entscheidung des Nutzers): fv_nur_analyst_v1 griff
 *  nur bei Gewicht null. Mit einem Restgewicht (Mercedes 0,023 gegen 0,15) blieb ein Fair Value, der fast nur am Analystenziel hing
 *  und mit dem Kurs stieg. Tragen die eigenen Methoden weniger als FV_EIGEN_MIN_OFFEN des Gewichts, bleibt er offen; unter
 *  FV_EIGEN_MIN_KAUF gibt es kein „kauf“ (kaufUrteil). Gesetzt, nicht kalibriert. Die Prüfung läuft in evaluateStock auf dem
 *  Endergebnis; hier gilt der gesetzte Grund, Vergleichsläufe rechnen ohne ihn. */
export const FV_MINDESTGEWICHT_METHODE = "fv_mindestgewicht_v1", FV_EIGEN_MIN_OFFEN = 1 / 3, FV_EIGEN_MIN_KAUF = 0.5;
/** Anteil der eigenen Methoden am Gewicht im Kern (0–1); null ohne Analystenziel im Kern oder bei Rückfall. */
export function eigenerAnteil(core: Record<string, number> | null | undefined, gewichte: Record<string, number> | null | undefined): number | null {
  if (!core || !(core.analyst > 0) || "fallback" in core) return null;
  const g = (k: string) => { const v = gewichte?.[k]; return typeof v === "number" && Number.isFinite(v) && v >= 0 ? v : 0.15; };
  const e = eigeneKernmethoden(core).reduce((s, k) => s + g(k), 0), a = g("analyst");
  return e + a > 0 ? e / (e + a) : null;
}
export function mindestgewichtText(anteil: number | null): string | null {
  if (anteil === null || anteil >= FV_EIGEN_MIN_OFFEN) return null;
  const pz = (v: number) => `${(v * 100).toFixed(1).replace(".", ",")} %`;
  return `Fair Value offen: Die eigenen Methoden tragen nur ${pz(anteil)} des Gewichts, das Analystenziel ${pz(1 - anteil)}; nötig ist mindestens ein Drittel`;
}

export function fvVerlaesslichkeit(eigeneWerte: number[], hasAnchor: boolean, usedFallback: boolean, capped: boolean, familien?: number): { confidence: "hoch" | "mittel" | "niedrig"; reliable: boolean } {
  const nCore = eigeneWerte.length + (hasAnchor ? 1 : 0);
  // methodenfamilien_v1: ohne Angabe zählt jede Methode als eigene Familie (Verhalten bis 13.12.2026).
  const nFam = (familien ?? eigeneWerte.length) + (hasAnchor ? 1 : 0);
  const m = eigeneWerte.length ? median(eigeneWerte) : null;
  const sp = eigeneWerte.length >= 2 && m ? ((Math.max(...eigeneWerte) - Math.min(...eigeneWerte)) / m) * 100 : eigeneWerte.length === 1 ? 0 : 999;
  let confidence: "hoch" | "mittel" | "niedrig", reliable: boolean;
  if (usedFallback || nCore === 0) { confidence = "niedrig"; reliable = false; }
  else if (nCore >= 3 && nFam >= 3 && sp <= 35) { confidence = "hoch"; reliable = true; }
  else if (nCore >= 2 && sp <= 90) { confidence = "mittel"; reliable = true; }
  else if (nCore === 1 && hasAnchor) { confidence = "mittel"; reliable = true; }
  else { confidence = "niedrig"; reliable = false; }
  if (capped && confidence === "hoch") confidence = "mittel";
  return { confidence, reliable };
}

/** Faktoren je Methode aus Kursband und Abstand zum Median aller Methoden (fv_stetig_v1); rein, für fairValue und Tests. */
export function methodenFaktoren(raw: Record<string, number>, price: number | null, preset: Playbook,
  zusatz: Record<string, number> = {}): {
  faktoren: Record<string, number>; verworfen: FairValueResult["verworfen"]; median: number | null } {
  const untergrenze = preset === "cyclical" ? 0.12 : 0.25;
  const obergrenze = preset === "cyclical" ? 5.0 : 4.0;
  // Methoden mit Zusatzfaktor unter 1 (heute nur das begründete KGV bei KGV 60–90) zählen in beiden Medianen nur anteilig
  // (zusatz_anteilig_median_v1, seit 08.12.2026, Entscheidung des Nutzers): Wirkung = ohne sie + z × (mit ihnen − ohne sie),
  // z = kleinster Zusatzfaktor. Vorher bestimmte eine Methode mit z. B. 36 % Gewicht voll, ob der Kurs als Anker taugt und
  // welche anderen Methoden als Ausreißer gelten (ARES im Probelauf: Fair Value −63 % statt −31 %).
  const teil = Object.keys(raw).filter((k) => (zusatz[k] ?? 1) < 1);
  const z = teil.length ? Math.max(0, Math.min(...teil.map((k) => zusatz[k]))) : 1;
  const ohne = Object.fromEntries(Object.entries(raw).filter(([k]) => !teil.includes(k)));
  const hatOhne = teil.length > 0 && Object.keys(ohne).length > 0;
  const oberMedian = (x: Record<string, number>): number | null => {
    const w = Object.values(x).filter((v) => isFinite(v) && v > 0).sort((a, b) => a - b);
    return w.length ? w[Math.floor(w.length / 2)] : null;
  };
  // Stetiger Kursanker (methodenkanten_glatt_v1, seit 08.12.2026, Entscheidung des Nutzers): Das Kursband wirkt voll, wenn
  // der Median der Methoden mindestens KURSANKER_VOLL × Kurs beträgt, gar nicht ab KURSANKER_NULL × Kurs, dazwischen anteilig.
  // Vorher schaltete es bei 0,30 × Kurs hart um (P am 08.12.: Median 0,302 × Kurs, ±2 % Kurs änderten den Fair Value um 38 %).
  const anker = (m: number | null): number => price && m ? fvRampe(price / m, 1 / KURSANKER_VOLL, 1 / KURSANKER_NULL) : 1;
  const ankerMit = anker(oberMedian(raw));
  const ankerStaerke = hatOhne ? anker(oberMedian(ohne)) + z * (ankerMit - anker(oberMedian(ohne))) : ankerMit;
  const bandFaktor = (v: number): number => {
    if (!price || ankerStaerke <= 0) return 1;
    const lo = untergrenze * price, hi = obergrenze * price;
    const b = v <= lo || v >= hi ? 0
      : Math.min(fvRampe((lo * FV_BAND_VOLL) / v, 1, FV_BAND_VOLL), fvRampe(v / (hi / FV_BAND_VOLL), 1, FV_BAND_VOLL));
    return 1 - ankerStaerke * (1 - b);
  };
  const verworfen: FairValueResult["verworfen"] = {};
  const faktoren: Record<string, number> = {};
  const med0 = median(Object.values(raw));
  const abstand = (v: number, m: number | null): number => !m ? 1 : fvRampe(Math.max(v / m, m / v), FV_MEDIAN_VOLL, FV_MEDIAN_NULL);
  // Medianabstand nach Bandanteil (median_bandanteil_v1, seit 13.12.2026, Entscheidung des Nutzers): Jede andere Methode zählt
  // im Median nur mit ihrem Anteil p = Zusatzfaktor × Bandfaktor; der Abstand ist der Erwartungswert über alle Teilmengen der
  // anteiligen Methoden (Gewicht Π p bzw. 1 − p), die beurteilte Methode zählt immer voll. Für eine einzige anteilige Methode ist
  // das genau zusatz_anteilig_median_v1 (ohne + z × (mit − ohne)). Vorher zählten Methoden mit Bandfaktor 0 voll im Median:
  // Ein Ertragswert knapp über null verschob ohne eigenes Gewicht die Faktoren der übrigen Methoden (Neste, Nippon Steel am
  // 12.12.: Fair Value −25 % bzw. +37 % bei 1 bzw. 9 Prozentpunkten Steuersatz). Der Kursanker (oberer Median) bleibt unverändert,
  // weil der Bandfaktor von ihm abhängt.
  const anteil: Record<string, number> = {};
  for (const [k, v] of Object.entries(raw)) anteil[k] = Math.max(0, Math.min(1, zusatz[k] ?? 1)) * bandFaktor(v);
  const abstandAnteilig = (k: string, v: number): number => {
    const fest = Object.keys(raw).filter((j) => j === k || anteil[j] >= 1).map((j) => raw[j]);
    const offen = Object.keys(raw).filter((j) => j !== k && anteil[j] > 0 && anteil[j] < 1);
    let summe = 0;
    for (let maske = 0; maske < 1 << offen.length; maske++) {
      let gew = 1;
      const werte = [...fest];
      offen.forEach((j, i) => { if (maske & (1 << i)) { gew *= anteil[j]; werte.push(raw[j]); } else gew *= 1 - anteil[j]; });
      if (gew > 0) summe += gew * abstand(v, median(werte));
    }
    return summe;
  };
  for (const [k, v] of Object.entries(raw)) {
    const b = bandFaktor(v);
    const m = k === "analyst" ? 1 : abstandAnteilig(k, v);
    faktoren[k] = Math.round(b * m * Math.max(0, Math.min(1, zusatz[k] ?? 1)) * 1000) / 1000 || 0;
    if (faktoren[k] <= 0) verworfen[k] = {
      wert: Math.round(v * 100) / 100,
      vs_kurs: price ? Math.round((v / price - 1) * 1000) / 10 : null,
      grund: (zusatz[k] ?? 1) <= 0 ? 'Gewicht null (Zusatzfaktor)' : b <= 0 ? (price && v <= untergrenze * price ? `unter ${untergrenze.toFixed(2)}x Kurs` : `ueber ${obergrenze.toFixed(0)}x Kurs`)
        : `mehr als Faktor ${FV_MEDIAN_NULL} vom Median (${med0?.toFixed(0)}) entfernt`,
    };
  }
  return { faktoren, verworfen, median: med0 };
}

/**
 * fairValue - bestehender Modellmischer, erweitert um Unternehmensphasen.
 * Methodenauswahl -> Kursband und Abstand zum Median als stetige Faktoren (fv_stetig_v1) -> Analysten-Anker
 * -> gewichteter Schnitt mit wirksamen Gewichten -> Deckel -> Verlaesslichkeit.
 */
export function fairValue(
  fund: Fund, peerFunds: Fund[] | null = null, preset: Playbook = "quality",
  phase: PhaseResult = analysePhase(fund), vergleich = false,
): FairValueResult {
  // Rückgang darf nie anheben (rueckgang_schutz_v1, seit 23.12.2026, P48, Entscheidung des Nutzers): Vergleich mit den Gewichten der
  // Phase, die ohne die Rückgangsregel gälte. Gilt deren Wert, stammen auch Methoden und Gewichte von dort (nachrechenbar).
  if (phase.id === "decline" && !phase.gewichtsphase && phase.ohneRueckgang && !fund.substanzwert && preset !== "financial" && preset !== "cyclical") {
    const eigen = fairValue(fund, peerFunds, preset, { ...phase, gewichtsphase: "decline" }, true);
    const ohne = fairValue(fund, peerFunds, preset, { ...phase, gewichtsphase: phase.ohneRueckgang }, true);
    const angewandt = eigen.fair_value !== null && ohne.fair_value !== null && eigen.fair_value > ohne.fair_value;
    // Die Regel fv_nur_analyst_v1 gilt erst für den gewählten Lauf, nicht für die beiden Vergleichsläufe.
    const wahl = vergleich ? (angewandt ? ohne : eigen) : fairValue(fund, peerFunds, preset, { ...phase, gewichtsphase: angewandt ? phase.ohneRueckgang : "decline" });
    return { ...wahl, rueckgang_schutz: { methode: RUECKGANG_SCHUTZ_METHOD, angewandt, fv_rueckgang: eigen.fair_value, fv_ohne: ohne.fair_value, phase_ohne: phase.ohneRueckgang } };
  }
  const dataCheck = fund.valuation_data ?? valuationDataCheck(fund);
  const methods: Record<string, number | null> = {
    justified_pe: justifiedPe(fund, preset),
    ev_ebitda: multipleEvEbitda(fund, peerFunds, preset),
    dcf: dcfTwoStage(fund, preset),
    pb: multiplePb(fund, preset),
    epv: epv(fund, preset),
    fwd_pe: fwdPe(fund, preset),
    fwd_composite: fwdComposite(fund, preset),
    hist_pe: histPe(fund, preset),
    kurs_cashflow: multipleKursCashflow(fund, peerFunds, preset),
    analyst: analystTarget(fund),
  };
  // Beteiligungsholding (substanzwert_bericht_v1): nur gemeldeter Substanzwert und Analystenziel, keine operative Methode.
  const substanz = fund.substanzwert ?? null;
  if (substanz) { for (const k of Object.keys(methods)) if (k !== "analyst") methods[k] = null; methods.nav = substanz.je_aktie; }
  // Verkürzte Historie im Tief (zyklus_tief_historie_v1): EV/EBITDA und Ertragswert offen, Fair Value offen (unten).
  const zmTief = substanz ? null : zyklusMitte(fund, preset)?.tief ?? null;
  if (zmTief) { methods.ev_ebitda = null; methods.epv = null; methods.fwd_composite = null; }
  const weights = methodenGewichte(fund, preset, phase);
  const price = fund.price ?? null;

  // 1) verfuegbare positive Methoden im Playbook
  const raw: Record<string, number> = {};
  for (const [k, v] of Object.entries(methods)) {
    if (v && v > 0 && k in weights) raw[k] = v;
  }

  // 2)+3) Kursband und Abstand zum Median als stetige Faktoren (methodenFaktoren, fv_stetig_v1).
  const { faktoren, verworfen } = methodenFaktoren(raw, price, preset, { justified_pe: kgvFaktor(fund) });
  let core: Record<string, number> = {};
  const gewicht: Record<string, number> = {};
  for (const [k, v] of Object.entries(raw)) if (faktoren[k] > 0) { core[k] = v; gewicht[k] = (weights[k] ?? 0.15) * faktoren[k]; }
  const anlRaw = methods.analyst;

  // 5) Rueckfall
  let usedFallback = false;
  if (!Object.keys(core).length) {
    let fb = anlRaw && anlRaw > 0 ? anlRaw : median(Object.values(raw));
    if (fb && price) fb = Math.max(Math.min(fb, 2.0 * price), 0.5 * price);
    if (fb) { core = { fallback: fb }; gewicht.fallback = 0.15; usedFallback = true; }
  }

  // gewichteter Schnitt + Deckel
  let fv: number | null = null, capped = false, spread: number | null = null;
  // Verlässlichkeit zählt nur Methoden mit mindestens halbem Gewicht (vergleichbar mit dem bisherigen Kern).
  const tragend = Object.keys(core).filter((k) => k === "fallback" || faktoren[k] >= 0.5);
  if (Object.keys(core).length) {
    const vals = tragend.map((k) => core[k]);
    const lo = Math.min(...vals), hi = Math.max(...vals);
    const med = median(vals);
    spread = med ? Math.round(((hi - lo) / med) * 100) : null;
    const wsum = Object.keys(core).reduce((s, k) => s + gewicht[k], 0);
    fv = wsum ? Object.keys(core).reduce((s, k) => s + core[k] * gewicht[k], 0) / wsum : median(Object.values(core));
    if (fv && price) {
      if (fv > price * FAIR_VALUE_MAX_MULT) { fv = price * FAIR_VALUE_MAX_MULT; capped = true; }
      else if (fv < price * FAIR_VALUE_MIN_MULT) { fv = price * FAIR_VALUE_MIN_MULT; capped = true; }
    }
  }
  // Zyklusmitte-Schutz (zyklus_mitte_v1): Fallen EV/EBITDA oder Ertragskraftwert durch die Absenkung weg, dürfen die
  // übrigen Methoden (Analystenziel, Buchwert) den Wert nicht über den ungeglätteten Fair Value heben; umgekehrt bei Anhebung.
  const zm = substanz ? null : zyklusMitte(fund, preset);
  if (zm?.angewandt && zm.verschiebung) {
    const ohne = fairValue({ ...fund, _zyklus_roh: true }, peerFunds, preset, phase, true).fair_value;
    zm.fv_ohne = ohne; zm.geschuetzt = false;
    if (fv !== null && ohne !== null && ((zm.richtung === "abwaerts" && fv > ohne) || (zm.richtung === "aufwaerts" && fv < ohne))) { fv = ohne; zm.geschuetzt = true; }
  }
  // Korrektur-Schutz (zyklus_korrektur_schutz_v1): Vergleichslauf ohne begründetes KBV und ohne Abschreibungsfaktor.
  let korrekturSchutz: KorrekturSchutz | null = null;
  // Seit 13.12.2026 auch für Finanzwerte (begründetes KBV kbv_finanz_v1, KGV mit berichteter ROE; Entscheidung des Nutzers):
  // Vergleichslauf mit Sektor-KBV und ungehebelter ROE; betroffen sind Buchwert, begründetes und Forward-KGV.
  if ((preset === "cyclical" || preset === "financial") && !fund._korrektur_roh && !substanz) {
    const rohFund = { ...fund, _korrektur_roh: true };
    const roh = fairValue(rohFund, peerFunds, preset, phase, true);
    const betroffen = preset === "cyclical" ? ["pb", "ev_ebitda"] : ["pb", "justified_pe", "fwd_pe"];
    const alt: Record<string, number | null> = preset === "cyclical"
      ? { pb: multiplePb(rohFund, preset), ev_ebitda: multipleEvEbitda(rohFund, peerFunds, preset) }
      : { pb: multiplePb(rohFund, preset), justified_pe: justifiedPe(rohFund, preset), fwd_pe: fwdPe(rohFund, preset) };
    const gesenkt: string[] = [], angehoben: string[] = [];
    for (const k of betroffen) {
      const a = alt[k] !== null && (alt[k] as number) > 0 ? alt[k] : null, b = methods[k] !== null && (methods[k] as number) > 0 ? methods[k] : null;
      const va = typeof a === "number" && Number.isFinite(a) ? a : null, vb = typeof b === "number" && Number.isFinite(b) ? b : null;
      if (va === null && vb === null) continue;
      if (vb === null || (va !== null && vb < va * (1 - 1e-9))) gesenkt.push(k); else if (va === null || vb > va * (1 + 1e-9)) angehoben.push(k);
    }
    const richtung: KorrekturSchutz["richtung"] = gesenkt.length && angehoben.length ? "gemischt" : gesenkt.length ? "senkt" : angehoben.length ? "hebt" : "keine";
    const ohne = roh.fair_value;
    let geschuetzt = false;
    const verletzt = fv !== null && ohne !== null && ((richtung === "senkt" && fv > ohne) || (richtung === "hebt" && fv < ohne));
    // Ausnahme korrektur_schutz_kbv_ausfall_v2: nur der Buchwert gesenkt, aus dem Kern gefallen, eigene Methoden tragen;
    // Anteil gleitend nach dem Faktor der zweitstärksten eigenen Kernmethode.
    const eigen = Object.keys(core).filter((k) => k !== "analyst" && k !== "fallback").sort((x, y) => faktoren[y] - faktoren[x]);
    const f2 = eigen.length >= KBV_AUSFALL_MIN_TRAGEND ? faktoren[eigen[KBV_AUSFALL_MIN_TRAGEND - 1]] : 0;
    const anteilAusfall = verletzt && preset === "cyclical" && richtung === "senkt" && gesenkt.length === 1 && gesenkt[0] === "pb"
      && !("pb" in core) ? kbvAusfallAnteil(f2) : 0;
    const kbvAusfall = anteilAusfall > 0
      ? { methode: KBV_AUSFALL_METHOD as typeof KBV_AUSFALL_METHOD, tragend: eigen.slice(0, KBV_AUSFALL_MIN_TRAGEND), faktor: f2, anteil: anteilAusfall } : null;
    if (verletzt && !kbvAusfall) { fv = ohne; geschuetzt = true; }
    else if (verletzt && kbvAusfall && anteilAusfall < 1 && fv !== null && ohne !== null) fv = ohne + anteilAusfall * (fv - ohne);
    korrekturSchutz = { methode: preset === "financial" ? KORREKTUR_SCHUTZ_FINANZ_METHOD : KORREKTUR_SCHUTZ_METHOD, richtung, fv_ohne: ohne, geschuetzt, gesenkt, angehoben, kbv_ausfall: kbvAusfall };
  }
  const ohneAnalyst = Object.entries(raw).filter(([k]) => k !== "analyst").map(([, v]) => v);
  const streuung = ohneAnalyst.length >= 2 ? Math.max(...ohneAnalyst) / Math.min(...ohneAnalyst) : null;

  // Herkunftszerlegung: welcher Anteil des FV stammt aus Multiple/Cashflow/...
  const nachHerkunft: Record<string, number> = {};
  if (fv && Object.keys(core).length) {
    const wsum = Object.keys(core).reduce((s, k) => s + gewicht[k], 0);
    // Anteile am gewichteten Schnitt (Summe 1, seit 23.12.2026), auch wenn Deckel oder Schutzregel einen anderen Fair Value ergeben.
    const schnitt = Object.keys(core).reduce((s, k) => s + core[k] * gewicht[k], 0) / wsum;
    for (const k of Object.keys(core)) {
      const beitrag = core[k] * gewicht[k] / wsum;
      const h = METHODEN_HERKUNFT[k] ?? "unbekannt";
      nachHerkunft[h] = (nachHerkunft[h] ?? 0) + beitrag / schnitt;
    }
  }

  // Anzeige auf 3 naechste Methoden
  let avail: Record<string, number> = { ...core };
  if (fv && Object.keys(avail).length > 3) {
    const near = Object.entries(avail).sort((a, b) => Math.abs(a[1] - fv!) - Math.abs(b[1] - fv!)).slice(0, 3);
    avail = Object.fromEntries(near);
  }

  // Inconsistent inputs cannot become a valuation recommendation.
  if (dataCheck.blocked) { fv = null; avail = {}; core = {}; capped = false; for (const k of Object.keys(gewicht)) delete gewicht[k]; }
  const ausfall = kernAusfall(fund, weights, methods);
  if (ausfall?.offen && !dataCheck.blocked) { fv = null; avail = {}; core = {}; capped = false; for (const k of Object.keys(gewicht)) delete gewicht[k]; }
  const tiefGrund = zmTief && !dataCheck.blocked && !ausfall?.offen ? `Fair Value offen: Zyklusmitte nicht bestimmbar (verkürzte Historie im Tief, ${zmTief.verlustjahre} Verlustjahre); EV/EBITDA und Ertragswert offen, keine Neugewichtung aus Buchwert und Analystenziel` : null;
  // Trägt nach offenem EBITDA (ebitda_sparte_v1) keine eigene Methode mehr, bleibt der Fair Value offen: Das Analystenziel allein ist
  // keine eigene Bewertung und ließe die Firma zu gut aussehen (seit 23.12.2026, P50).
  const sparteGrund = fund.ebitda_offen && !dataCheck.blocked && !ausfall?.offen && !tiefGrund && !eigeneKernmethoden(core).length
    ? `Fair Value offen: ${fund.ebitda_offen.grund}; keine eigene Methode trägt, das Analystenziel allein genügt nicht` : null;
  // Dieselbe Regel für alle Titel (fv_nur_analyst_v1, seit 23.12.2026, P59, Entscheidung des Nutzers). Vergleichsläufe der Schutzregeln
  // und die Szenarien Bär/Bulle rechnen ohne sie (vergleich), damit die Regel nur das Endergebnis betrifft.
  // Substanzwert offen (P84): kein Rückfall auf EV/EBITDA oder Ertragswert, auch nicht in den Szenarien.
  const substanzGrund = substanz && substanz.je_aktie === null && !dataCheck.blocked
    ? `Fair Value offen: Beteiligungsholding ohne gültigen Substanzwert (${substanz.grund}); EV/EBITDA und Ertragswert rechnen dort mit dem Ergebnis der Beteiligungen und gelten nicht` : null;
  const nurAnalystGrund = !vergleich && !dataCheck.blocked && !ausfall?.offen && !tiefGrund && !sparteGrund && !eigeneKernmethoden(core).length
    ? nurAnalystText(Object.keys(raw)) : null;
  // Restgewicht der eigenen Methoden zu klein (fv_mindestgewicht_v1, P116): von evaluateStock auf dem Endergebnis festgestellt.
  const gewichtGrund = !vergleich && !dataCheck.blocked && !ausfall?.offen ? fund._fv_mindestgewicht ?? null : null;
  const landGrund = !vergleich && !dataCheck.blocked && !ausfall?.offen ? fund._fv_laenderrisiko ?? null : null;
  const offenGrund = landGrund ?? substanzGrund ?? tiefGrund ?? sparteGrund ?? nurAnalystGrund ?? gewichtGrund;
  if (offenGrund) { fv = null; avail = {}; core = {}; capped = false; for (const k of Object.keys(gewicht)) delete gewicht[k]; }

  // Margin of Safety mit Risikoaufschlag
  let mos = MARGIN_OF_SAFETY[preset] ?? 0.20;
  let riskAdd = 0.0;
  const nde = fund.net_debt_ebitda;
  if (nde !== null && nde !== undefined && nde > 3) riskAdd += nde <= 4 ? 0.04 : 0.08;
  if ((fund.free_cashflow ?? 0) < 0) riskAdd += 0.04;
  const cr = fund.current_ratio;
  if (cr !== null && cr !== undefined && cr < 1.0) riskAdd += 0.03;
  if (dataCyclical(fund)) riskAdd += 0.03;
  mos = Math.min(mos + riskAdd, 0.55);
  const entry = fv ? fv * (1 - mos) : null;

  let g1 = fund.revenue_growth;
  if (g1 === null || g1 === undefined) g1 = V.terminal_growth;
  g1 = Math.max(Math.min(g1, 0.12), 0.0);
  const target12m = fv ? fv * (1 + g1) : null;
  const upside = fv && price ? (fv / price - 1) * 100 : null;

  // Verlaesslichkeit (seit 29.11.2026, Entscheidung des Nutzers): Spanne nur über die eigenen tragenden Methoden; das
  // Analystenziel zählt als Anker für die Anzahl, aber nicht für die Spanne. Vorher stand bei rund 225 von 291 Titeln mit
  // „Spanne über 90 %“ nur deshalb „niedrig“, weil das Analystenziel im Median das 2,9-Fache der eigenen Methoden betrug;
  // dieser Abstand ist jetzt ein eigener Hinweis (analyst_abstand). spread_pct bleibt unverändert (Quantum-Score).
  const eigene = tragend.filter((k) => k !== "fallback" && k !== "analyst");
  const hasAnchor = tragend.includes("analyst");
  const eigeneWerte = eigene.map((k) => core[k]);
  const eigenMed = eigeneWerte.length ? median(eigeneWerte) : null;
  const analystAbstand = hasAnchor && eigenMed && core.analyst ? Math.round((core.analyst / eigenMed) * 100) / 100 : null;
  let { confidence, reliable } = fvVerlaesslichkeit(eigeneWerte, hasAnchor, usedFallback, capped, methodenFamilien(eigene).length);
  // fv_eigene_methoden_v1: zu wenige eigene Methoden. Nur dieser Grund lässt das Gewicht im 12M-Ziel unverändert (unten).
  const eigeneKern = eigeneKernmethoden(core), zuWenigEigene = !usedFallback && eigeneKern.length < FV_EIGENE_METHODEN_MIN;
  const ohneEigeneRegel = reliable;
  if (zuWenigEigene) { confidence = "niedrig"; reliable = false; }
  if (dataCheck.blocked) { confidence = "niedrig"; reliable = false; }
  if (ausfall?.offen) { confidence = "niedrig"; reliable = false; }
  if (offenGrund) { confidence = "niedrig"; reliable = false; }
  // Gewicht des Fair Value im fundamentalen Teil des 12M-Ziels (methodenkanten_glatt_v1, seit 08.12.2026, Entscheidung des
  // Nutzers): 1 bei verlässlichem Fair Value; ist er nur wegen der Spanne der eigenen Methoden (über KZ_FV_SPANNE_VOLL) nicht
  // verlässlich, stetig abnehmend bis 0 bei KZ_FV_SPANNE_NULL; sonst 0. Vorher sprang der Teil bei 90 % Spanne zwischen
  // „Drittel-Weg zum Fair Value“ und Gewinn × KGV (67 Titel mit 81–99 % Spanne, Sprung im Median 24,5 % vom Kurs).
  const eigeneSpanne = eigeneWerte.length >= 2 && eigenMed ? ((Math.max(...eigeneWerte) - Math.min(...eigeneWerte)) / eigenMed) * 100 : null;
  let zielFvGewicht = reliable || (zuWenigEigene && ohneEigeneRegel && !dataCheck.blocked && !ausfall?.offen && !offenGrund) ? 1 : 0;
  if (!reliable && !zuWenigEigene && !usedFallback && !dataCheck.blocked && !ausfall?.offen && !offenGrund && eigeneSpanne !== null && eigeneSpanne > KZ_FV_SPANNE_VOLL)
    zielFvGewicht = Math.round(fvRampe(eigeneSpanne, KZ_FV_SPANNE_VOLL, KZ_FV_SPANNE_NULL) * 1000) / 1000;

  // Phasenregel nicht im Finanzmodell (seit 17.11.2026, Entscheidung des Nutzers): Bei Banken und Versicherern spiegelt
  // "Umsatz" Zins- und Bilanzeffekte (KeyCorp +66 %); das Finanzmodell nutzt die Phase sonst nirgends (phaseWeights).
  // Seit 29.11.2026 (Entscheidung des Nutzers): Verlustjahr, Hyperwachstum und Rückgang begrenzen die Verlässlichkeit auf
  // höchstens „mittel“ statt pauschal „niedrig“. Uneinige Methoden bleiben „niedrig“ (fvVerlaesslichkeit). Vorher waren 137
  // Titel nur wegen der Phase „niedrig“; bei 100 davon stimmen die eigenen Methoden überein.
  const phaseBegrenzt = preset !== 'financial' && PHASE_HOECHSTENS_MITTEL.includes(phase.id) && confidence === 'hoch' ? phase.label : null;
  if (phaseBegrenzt) confidence = 'mittel';
  // fv_widerspruch_v1 (seit 23.12.2026, Entscheidung des Nutzers, P54 Paket 5 C4): Widersprechen sich die eigenen Methoden (dieselbe Schwelle
  // wie streuung_warnung), höchstens „mittel“. Die Spanne oben sieht nur tragende Methoden; bei 17 Titeln stand „hoch“ neben der Warnung.
  // reliable, Fair Value, Einstieg, 12M-Ziel und Urteil bleiben unverändert.
  const streuungBegrenzt = confidence === 'hoch' && streuung !== null && streuung >= FV_STREUUNG_WARNUNG ? streuung : null;
  if (streuungBegrenzt !== null) confidence = 'mittel';
  const verlaesslichkeitGrundWert = verlaesslichkeitGrund({ kern: eigeneKern, eigene: Object.fromEntries(eigene.map((k) => [k, core[k]])), hasAnchor, usedFallback, capped,
    gesperrt: dataCheck.blocked ? (dataCheck.issues ?? []).join("; ") || "Datenprüfung" : ausfall?.offen ? ausfall.grund : offenGrund, phaseBegrenzt, streuungBegrenzt,
    fehlend: Object.keys(weights).filter((k) => k !== "analyst" && !eigene.includes(k)), confidence });
  return {
    kern_ausfall: ausfall,
    offen_grund: dataCheck.blocked ? null : ausfall?.offen ? ausfall.grund : offenGrund,
    zyklus_mitte: zm,
    substanzwert: substanz,
    kbv_zyklus: preset === "cyclical" && !substanz ? kbvZyklus(fund) : null,
    kbv_finanz: preset === "financial" && !substanz ? kbvFinanz(fund) : null,
    korrektur_schutz: korrekturSchutz,
    lifecycle: phase, method_weights: weights, core_methods: core, used_fallback: usedFallback,
    fair_value: fv ? Math.round(fv * 100) / 100 : null,
    upside_pct: upside !== null ? Math.round(upside * 10) / 10 : null,
    entry_price: entry ? Math.round(entry * 100) / 100 : null,
    target_12m: target12m ? Math.round(target12m * 100) / 100 : null,
    methods: Object.fromEntries(Object.entries(avail).map(([k, v]) => [k, Math.round(v * 100) / 100])),
    eps_basis: (({ source, note }) => ({ source, note }))(epsBasis(fund)),
    capex_share: investitionsanteil(fund),
    risk_free: riskFree(fund),
    terminal_growth: terminalGrowth(fund),
    steuersatz: steuersatz(fund.isin),
    wachstum: ((w) => ({ ...w, methode: w.pfad ? WACHSTUM_PFAD_METHODE : w.quelle === "erwartung" ? WACHSTUM_ERWARTUNG_METHODE : WACHSTUM_METHODE }))(wachstumBasis(fund, 0.06)),
    method_values: dataCheck.blocked ? {} : Object.fromEntries(Object.entries(raw).map(([k, v]) => [k, Math.round(v * 100) / 100])),
    verworfen,
    wirksame_gewichte: Object.fromEntries(Object.keys(core).map((k) => [k, Math.round(gewicht[k] * 10000) / 10000])),
    methoden_faktoren: faktoren,
    methoden_streuung: streuung !== null ? Math.round(streuung * 100) / 100 : null,
    analyst_abstand: analystAbstand,
    streuung_warnung: streuung !== null && streuung >= FV_STREUUNG_WARNUNG,
    confidence, reliable,
    verlaesslichkeit_grund: verlaesslichkeitGrundWert,
    ziel_fv_gewicht: zielFvGewicht,
    eigene_spanne: eigeneSpanne !== null ? Math.round(eigeneSpanne * 10) / 10 : null,
    spread_pct: spread,
    n_methods: Object.keys(avail).length,
    capped,
    margin_of_safety: Math.round(mos * 1000) / 1000,
    playbook: preset,
    ev_ebitda_anchor: evEbitdaAnchor(fund, peerFunds),
    ev_abschreibung: evAbschreibung(fund),
    industrie: industrieKontext(fund, peerFunds, preset),
    reit_cashflow: preset === "financial" && istReit(fund) ? reitCashflow(fund, peerFunds) : null,
    // EV/Umsatz für wachsende Verlustbringer (ev_umsatz_kontext_v1, seit 16.12.2026): nur Kontext, scoreContribution 0.
    umsatz_kontext: umsatzKontext(fund, peerFunds, preset),
    rueckgang_schutz: null,
    ohne_kursanker: usedFallback ? null : fvOhneKursanker(raw, weights, { justified_pe: kgvFaktor(fund) }, fv, price),
    nach_herkunft: Object.fromEntries(
      Object.entries(nachHerkunft).sort((a, b) => b[1] - a[1])
        .map(([k, v]) => [k, Math.round(v * 10000) / 10000])),
  };
}

/**
 * reverseDcfImpliedGrowth - welches Anfangswachstum rechtfertigt den heutigen
 * Kurs? Bisektion ueber dasselbe zweistufige DCF. 1:1 aus Python.
 */
export function reverseDcfImpliedGrowth(fund: Fund, years?: number, ebene: DcfEbene = "eigenkapital"): number | null {
  const price = fund.price, fcf = fund.free_cashflow, shares = fund.shares_out;
  if (![price,fcf,shares].every(x=>typeof x==='number'&&Number.isFinite(x)&&x>0)) return null;
  if (price == null || fcf == null || shares == null) return null;
  // Reverse DCF als Eigenkapital-Rechnung (reverse_dcf_fcfe_v1, seit 13.12.2026, Entscheidung des Nutzers), wie der DCF
  // (dcf_fcfe_v1): Die Basis (Gewinn × Cash-Conversion bzw. berichteter freier Cashflow) liegt nach Zinsen. Bis 13.12. war das
  // Ziel Börsenwert + Nettoschulden und der Zins der WACC: Schulden zählten doppelt, verschuldete Firmen mussten zu stark
  // wachsen (Verschuldung > 25 %: vorausgesetztes Wachstum im Median 5,4 Pp. zu hoch). Jetzt Ziel = Börsenwert, Abzinsung mit
  // den Eigenkapitalkosten (Untergrenze Zins + WACC_FLOOR_SPREAD). Seit 14.12.2026 (reverse_dcf_abstand_v1, Entscheidung des
  // Nutzers) derselbe Zins wie der DCF (dcfZins, Mindestabstand zum Endwachstum DCF_ABSTAND_MIN = 4,5 Pp. statt 4 Pp.).
  // Wirkt nur bei niedrigen Zinsen (Messung: 88 von 1.342 Titeln, 78 Japan, 10 Schweden; vorausgesetztes Wachstum +0,9 Pp.).
  // Seit 14.12.2026 (reverse_dcf_fcff_v1, wie dcf_fcff_v1): Für den gemeldeten FCF (vor Zinsen) ist das Ziel Börsenwert +
  // Nettoschulden und der Zins der WACC; ohne Nettoschulden kein Wert.
  const gTerm = terminalGrowth(fund).value;
  if (ebene === "unternehmen" && !(typeof fund.net_debt === "number" && Number.isFinite(fund.net_debt))) return null;
  const targetEquity = price * shares + (ebene === "unternehmen" ? fund.net_debt as number : 0);
  const r = ebene === "unternehmen" ? dcfWacc(fund, riskFree(fund), gTerm).r : dcfZins(fund, riskFree(fund), gTerm).r;
  const yrs = years ?? V.projection_years;
  if(!Number.isInteger(yrs)||yrs<2||yrs>50||!Number.isFinite(targetEquity)||targetEquity<=0)return null;

  const equityForG = (g: number): number => {
    let pv = 0.0, cf = fcf;
    for (let t = 1; t <= yrs; t++) {
      cf *= 1 + g;
      pv += cf / Math.pow(1 + r, t);
    }
    pv += (cf * (1 + gTerm)) / (r - gTerm) / Math.pow(1 + r, yrs);
    return pv;
  };

  let lo = -0.20, hi = 0.60;
  if(targetEquity<equityForG(lo)||targetEquity>equityForG(hi))return null;
  for (let i = 0; i < 60; i++) {
    const mid = (lo + hi) / 2;
    if (equityForG(mid) < targetEquity) lo = mid;
    else hi = mid;
  }
  return Math.round(((lo + hi) / 2) * 10000) / 10000;
}

/** Gepruefte gemessene Volatilitaet als Anteil (0,05-2,5), sonst null. Pruefung der Historie: historyStatistics (risk-statistics.ts). */
export function measuredVol(fund: Fund): number | null {
  const m = fund._measured_vol;
  return m && typeof m.vol === "number" && Number.isFinite(m.vol) && m.vol >= 0.05 && m.vol <= 2.5 ? m.vol : null;
}

export interface Kursziel12m {
  ziel: number;
  upside_pct: number;
  eps_annahme: number;
  kgv_annahme: number;
  kgv_heute: number | null;
  kgv_hist: number | null;
  analyst_target: number | null;
  vs_analyst: number | null;
  herleitung: string[];
  extrem: boolean;
  ziel_fundamental: number | null;
  ziel_analyst: number | null;
  ziel_momentum: number | null;
  spanne_tief: number;
  spanne_hoch: number;
  konfidenz: string;
  /** Gründe, warum die Konfidenz nicht „hoch“ ist (seit 27.11.2026); leer bei „hoch“. Nur Anzeige, ändert die Regel nicht. */
  konfidenz_gruende: string[];
  /** Spanne aus Schaetzungsstreuung; seit 13.11.2026 mindestens +/- 1 gemessene Jahresvolatilitaet. */
  spanne_basis: "schaetzungen" | "gemessene_volatilitaet";
  vola_pct: number | null;
  /** Zyklusmitte im 12M-Ziel (ziel_zyklusmitte_v1): Faktor auf den Prognosegewinn, null ohne Absenkung. */
  zyklus_faktor: number | null;
}

/**
 * kursziel12m - MEHRFAKTORIELLES 12-Monats-Kursziel. Drei unabhaengige
 * Schaetzungen (Fundamental mit Guidance-Proxy, Analystenkonsens, Momentum)
 * werden adaptiv gewichtet gemischt; ihre Streuung ergibt Spanne + Konfidenz.
 */
export const KURSZIEL_FV_ANTEIL = 1 / 3;
export function kursziel12m(fund: Fund, _preset: Playbook = "quality"): Kursziel12m | null {
  if ((fund.valuation_data ?? valuationDataCheck(fund)).blocked) return null;
  const kurs = fund.price;
  if (!kurs || kurs <= 0) return null;
  const basis = epsBasis(fund), epsTtm = basis.eps;
  const epsFwd = fund.eps_forward;
  const herleitung: string[] = [];

  // A) FUNDAMENTAL
  let zielFund: number | null = null;
  let epsAnnahme = 0, kgvAnnahme = 0;
  const kgvHeute = epsTtm && epsTtm > 0 ? kurs / epsTtm : null;
  const kgvHist = (fund.pe_hist_median as number | null) ?? null;
  let eps = epsFwd && epsFwd > 0 ? epsFwd : null;
  let epsQuelle = fund.eps_forward_source ?? "Forward-EPS (Quelle nicht ausgewiesen)";
  if (!eps) {
    const g = (fund.earnings_growth as number | null) ?? (fund.revenue_growth as number | null) ?? null;
    if (epsTtm && epsTtm > 0 && g !== null) {
      eps = epsTtm * (1 + Math.max(Math.min(g, 0.30), -0.20));
      epsQuelle = "Realisierter Gewinn x Wachstum (kein Konsens)";
    }
  }
  // Zyklusmitte im 12M-Ziel (ziel_zyklusmitte_v1, seit 12.12.2026, Entscheidung des Nutzers). Senkt die Zyklusmitte die
  // Marge (Gipfel), wird auch der Prognosegewinn im Teil „Gewinn × KGV“ um denselben Anteil gekürzt (EBITDA zur Mitte /
  // gemeldetes EBITDA). Sonst schob die gesunkene Verlässlichkeit des Fair Value das Ziel auf den Gipfelgewinn (Micron:
  // Fair Value 818 -> 518, Ziel 1010 -> 1136). Nur abwärts, wie die Prüfung am 12.12.2026 es zeigte; ein Tal hebt das Ziel nicht an.
  let zyklusFaktor: number | null = null;
  const zm = zyklusMitte(fund, _preset);
  if (eps && eps > 0 && zm?.angewandt && zm.richtung === "abwaerts" && typeof zm.verschiebung === "number" && zm.verschiebung > 0
      && typeof zm.ebitda_gemeldet === "number" && zm.ebitda_gemeldet > 0 && typeof zm.ebitda_mitte === "number") {
    zyklusFaktor = Math.max(0, Math.min(1, zm.ebitda_mitte / zm.ebitda_gemeldet));
    if (zyklusFaktor > 0) {
      herleitung.push(`Zyklusmitte: Prognosegewinn ${eps.toFixed(2)} × ${zyklusFaktor.toFixed(2)} (EBITDA zur Zyklusmitte statt Gipfel) = ${(eps * zyklusFaktor).toFixed(2)}`);
      eps = eps * zyklusFaktor;
    } else {
      herleitung.push("Zyklusmitte: Zur Zyklusmitte bleibt kein positiver Gewinn; Gewinn × KGV entfällt.");
      eps = null;
    }
  }
  if (eps && eps > 0) {
    let guidanceFaktor = 1.0;
    const begruendung: string[] = [];

    // (1) Gewinntrend aus 3-Jahres-EBITDA-Reihe (beschleunigt/verlangsamt)
    const reihe = fund.reihe_ebitda as { wert: number | null }[] | undefined;
    let beschleunigt = 0;
    if (reihe && reihe.length >= 3) {
      const w = reihe.map((r) => r.wert ?? 0);
      const g1 = w[0] ? w[1] / w[0] - 1 : 0;
      const g2 = w[1] ? w[2] / w[1] - 1 : 0;
      if (g2 > g1 + 0.03) { beschleunigt = 1; begruendung.push("Gewinntrend beschleunigt"); }
      else if (g2 < g1 - 0.03) { beschleunigt = -1; begruendung.push("Gewinntrend verlangsamt"); }
    }

    // (2) Analystensentiment (buy vs sell)
    const buy = (fund.analyst_buy as number) ?? 0;
    const hold = (fund.analyst_hold as number) ?? 0;
    const sell = (fund.analyst_sell as number) ?? 0;
    const gesamt = buy + hold + sell;
    const sentiment = gesamt >= 3 ? (buy - sell) / gesamt : 0;
    if (sentiment > 0.2) begruendung.push("Analysten optimistisch");
    else if (sentiment < -0.2) begruendung.push("Analysten vorsichtig");

    // (3) Earnings-Surprise (Finnhub): schlaegt die Firma ihre Schaetzungen?
    // Die einzige echte Forward-nahe Datenquelle, die der Tarif liefert.
    const surpMed = (fund.surprise_median as number | null) ?? null;   // in %
    const beatQ = (fund.surprise_beat_quote as number | null) ?? null; // 0..1
    let surpFaktor = 0;
    if (surpMed !== null && beatQ !== null) {
      // konstante Uebertreffer (>60% Quote, positiver Median) -> leicht hoch
      if (beatQ >= 0.6 && surpMed > 1) { surpFaktor = 0.02; begruendung.push(`schlaegt Schaetzungen meist (${(beatQ * 100).toFixed(0)}%)`); }
      else if (beatQ <= 0.4 && surpMed < -1) { surpFaktor = -0.02; begruendung.push(`verfehlt Schaetzungen oft`); }
    }

    // Guidance-Faktor: drei Signale, gedeckelt auf +/-7%
    guidanceFaktor = 1.0 + Math.max(Math.min(beschleunigt * 0.025 + sentiment * 0.025 + surpFaktor, 0.07), -0.07);
    eps = eps * guidanceFaktor;
    if (Math.abs(guidanceFaktor - 1) >= 0.01 && begruendung.length) {
      herleitung.push(`Guidance-Proxy (${begruendung.join(", ")}) -> EPS ${guidanceFaktor >= 1 ? "+" : ""}${((guidanceFaktor - 1) * 100).toFixed(0)}% auf ${eps.toFixed(2)}`);
    } else {
      herleitung.push(`Erwarteter Gewinn: ${eps.toFixed(2)} je Aktie (${epsQuelle})`);
    }
    epsAnnahme = eps;
    let kgvZiel: number;
    if (kgvHist && kgvHist > 0 && kgvHeute && kgvHeute > 0) {
      const peMin = fund.pe_hist_min as number | null;
      const peMax = fund.pe_hist_max as number | null;
      let bandPos = 0.5;
      if (peMin && peMax && peMax > peMin) bandPos = Math.max(0, Math.min(1, (kgvHeute - peMin) / (peMax - peMin)));
      const teuer = kgvHeute > kgvHist;
      const anteil = teuer ? 0.40 + bandPos * 0.25 : 0.20 + (1 - bandPos) * 0.15;
      const abstand = kgvHist - kgvHeute;
      let schritt = abstand * anteil;
      const grenzeAuf = kgvHeute * 0.15;
      const grenzeAb = teuer ? kgvHeute * 0.45 : kgvHeute * 0.20;
      schritt = Math.max(Math.min(schritt, grenzeAuf), -grenzeAb);
      kgvZiel = kgvHeute + schritt;
      herleitung.push(`Multiple: ${kgvHeute.toFixed(0)}x heute -> ${kgvZiel.toFixed(0)}x (Richtung Median ${kgvHist.toFixed(0)}x, Position im 5J-Band ${(bandPos * 100).toFixed(0)}%)`);
    } else if (kgvHeute && kgvHeute > 0) {
      kgvZiel = kgvHeute;
      herleitung.push(`Multiple: ${kgvHeute.toFixed(0)}x gehalten (keine KGV-Historie)`);
    } else kgvZiel = kgvHist ?? 15;
    kgvAnnahme = kgvZiel;
    zielFund = eps * kgvZiel;
  }

  // A') Seit 17.11.2026 (Entscheidung des Nutzers nach QA): Bei verlässlichem Fair Value schließt das fundamentale
  // Teilziel ein Drittel (KURSZIEL_FV_ANTEIL) der Lücke zwischen Kurs und Fair Value, statt das heutige KGV zu halten.
  // Vorher zeigten Fair Value (Median −9 %) und 12M-Ziel (Median +13 %) bei 29 von 100 Titeln in verschiedene Richtungen.
  // Ohne verlässlichen Fair Value bleibt die KGV-Rechnung oben. Der Anker kommt aus evaluateStock (_fv_anker).
  // Seit 08.12.2026 (methodenkanten_glatt_v1, Entscheidung des Nutzers) stetig: Gewicht g des Fair Value (_fv_anker.gewicht,
  // ziel_fv_gewicht). Teil = g × Drittel-Weg + (1 − g) × Gewinn × KGV. Fehlt Gewinn × KGV, zählt der Drittel-Weg in der Mischung
  // mit g × 50 % statt 50 %, damit auch hier nichts springt. Ältere Anker ohne Gewicht: 1 bei verlässlich, sonst 0 (wie bisher).
  const anker = (fund as Record<string, unknown>)._fv_anker as { value?: number | null; reliable?: boolean; gewicht?: number | null } | undefined;
  const ankerG = !(anker && typeof anker.value === "number" && anker.value > 0) ? 0
    : typeof anker.gewicht === "number" && Number.isFinite(anker.gewicht) ? Math.max(0, Math.min(1, anker.gewicht))
    : anker.reliable === true ? 1 : 0;
  let fundGewicht = 0.50;
  if (ankerG > 0 && anker && typeof anker.value === "number") {
    const zielFv = kurs + (anker.value - kurs) * KURSZIEL_FV_ANTEIL;
    if (ankerG >= 1 || zielFund === null) {
      if (ankerG < 1) fundGewicht = 0.50 * ankerG;
      zielFund = zielFv;
      herleitung.push(`Fundamental: ein Drittel des Wegs zum Fair Value ${anker.value.toFixed(2)} -> ${zielFund.toFixed(2)}` +
        (ankerG < 1 ? ` (Gewicht ${Math.round(fundGewicht * 100)} % statt 50 %: Fair Value nur eingeschränkt verlässlich, kein Gewinn × KGV)` : ""));
    } else {
      const kgvTeil = zielFund;
      zielFund = ankerG * zielFv + (1 - ankerG) * kgvTeil;
      herleitung.push(`Fundamental: ${Math.round(ankerG * 100)} % Weg zum Fair Value (${zielFv.toFixed(2)}) + ${Math.round((1 - ankerG) * 100)} % Gewinn × KGV (${kgvTeil.toFixed(2)}) -> ${zielFund.toFixed(2)}`);
    }
  }

  // B) ANALYSTEN
  let zielAnalyst: number | null = null;
  const target = fund.target_mean as number | null;
  const nAnalyst = (fund.analyst_count as number) ?? 0;
  if (target && target > 0 && target >= 0.3 * kurs && target <= 3.5 * kurs) {
    zielAnalyst = target;
    herleitung.push(`Analysten-Konsensziel: ${target.toFixed(0)} (${nAnalyst} Analysten)`);
  }

  // C) MOMENTUM
  let zielMom: number | null = null;
  const hi = fund["52w_high"] as number | null;
  const lo = fund["52w_low"] as number | null;
  if (hi && lo && hi > lo) {
    const pos = Math.max(0, Math.min(1, (kurs - lo) / (hi - lo)));
    const mitte = (hi + lo) / 2;
    zielMom = kurs + (mitte - kurs) * 0.35 + (hi - kurs) * 0.15 * (1 - pos);
    herleitung.push(`Marktlage: Kurs bei ${(pos * 100).toFixed(0)}% im 52W-Band (${lo.toFixed(0)}-${hi.toFixed(0)})`);
  }

  if (basis.note) herleitung.push(basis.note);
  // MISCHUNG
  const schaetzungen: { wert: number; gewicht: number }[] = [];
  if (zielFund && fundGewicht > 0) schaetzungen.push({ wert: zielFund, gewicht: fundGewicht });
  if (zielAnalyst) schaetzungen.push({ wert: zielAnalyst, gewicht: Math.min(0.40, 0.20 + nAnalyst * 0.012) });
  if (zielMom) schaetzungen.push({ wert: zielMom, gewicht: 0.15 });
  if (!schaetzungen.length) return null;
  const gSum = schaetzungen.reduce((a, x) => a + x.gewicht, 0);
  let ziel = schaetzungen.reduce((a, x) => a + x.wert * x.gewicht, 0) / gSum;
  ziel = Math.max(Math.min(ziel, kurs * 1.60), kurs * 0.60);
  const werte = schaetzungen.map((x) => x.wert);
  // Gemessene Volatilitaet (Risikoscore): Spanne mindestens +/- 1 Standardabweichung ueber 12 Monate (rund zwei Drittel der Faelle).
  const mv = measuredVol(fund);
  const spanneTief = Math.min(ziel * 0.92, mv !== null ? ziel * Math.max(0, 1 - mv) : Infinity, ...werte);
  const spanneHoch = Math.max(ziel * 1.08, mv !== null ? ziel * (1 + mv) : -Infinity, ...werte);
  const streuung = werte.length > 1 ? (Math.max(...werte) - Math.min(...werte)) / ziel : 0.5;
  let konfidenz = "mittel";
  if (schaetzungen.length >= 3 && streuung < 0.15) konfidenz = "hoch";
  else if (schaetzungen.length === 1 || streuung > 0.40) konfidenz = "niedrig";
  // Gründe für mittel/niedrig (seit 27.11.2026, Wunsch des Nutzers nach Messung: 147 von 1.340 Titeln niedrig, 136 davon
  // durch Streuung über 40 %; 83 von 100 Analystenzielen > +60 % stehen bei Titeln, die > 40 % unter dem 52W-Hoch liegen).
  const konfidenzGruende: string[] = [];
  if (konfidenz !== "hoch") {
    const pz = (v: number) => `${v >= kurs ? "+" : "−"}${Math.abs(Math.round((v / kurs - 1) * 100))} %`;
    const teile: [string, number | null][] = [["Fundamental", zielFund], ["Analysten", zielAnalyst], ["Marktlage", zielMom]];
    const fehlend = teile.filter(([, v]) => v === null).map(([n]) => n);
    if (schaetzungen.length === 1) konfidenzGruende.push(`Nur eine Schätzung (${teile.find(([, v]) => v !== null)![0]}).`);
    else if (fehlend.length) {
      const warum = (n: string) => n === "Analysten" ? (target && target > 0 ? `Konsensziel beträgt das ${(target / kurs).toLocaleString("de-DE", { maximumFractionDigits: 1 })}-fache des Kurses (verwendet nur 0,3- bis 3,5-fach)` : "kein Konsensziel")
        : n === "Fundamental" ? "kein positiver erwarteter Gewinn" : "kein 52-Wochen-Band";
      konfidenzGruende.push(fehlend.map((n) => `${n} fehlt: ${warum(n)}.`).join(" "));
    }
    if (werte.length > 1) {
      const da = teile.filter((t): t is [string, number] => t[1] !== null);
      const hoch = da.reduce((a, b) => b[1] > a[1] ? b : a), tief = da.reduce((a, b) => b[1] < a[1] ? b : a);
      if (streuung >= 0.15) konfidenzGruende.push(`Schätzungen liegen ${Math.round(streuung * 100)} % des Ziels auseinander (hoch ab unter 15 %, niedrig ab über 40 %): ${hoch[0]} ${pz(hoch[1])}, ${tief[0]} ${pz(tief[1])} zum Kurs.`);
    }
    if (target && target > kurs * 1.6 && hi && kurs < hi * 0.6)
      konfidenzGruende.push(`Analystenziel ${pz(target)} zum Kurs, der Kurs liegt ${Math.round((1 - kurs / hi) * 100)} % unter dem 52-Wochen-Hoch: Das Ziel ist vermutlich noch nicht an den Kursrückgang angepasst (die Quelle nennt kein Datum).`);
    if (ankerG <= 0 && zielFund !== null) konfidenzGruende.push("Fair Value nicht verlässlich: Die fundamentale Schätzung rechnet über Gewinn × KGV statt über den Fair Value.");
    else if (ankerG < 1 && zielFund !== null) konfidenzGruende.push(`Fair Value eingeschränkt verlässlich (Methoden uneinig): Die fundamentale Schätzung stützt sich zu ${Math.round(ankerG * 100)} % auf den Weg zum Fair Value.`);
    else if (anker?.reliable === false && zielFund !== null) konfidenzGruende.push("Der Fair Value hat höchstens eine eigene Methode und ist wenig verlässlich; die fundamentale Schätzung stützt sich trotzdem darauf.");
  }
  const upside = (ziel / kurs - 1) * 100;
  const vsAnalyst = target && target > 0 ? (ziel / target - 1) * 100 : null;
  const extrem = Math.abs(upside) > 45;
  if (extrem) herleitung.push(`! ${upside >= 0 ? "+" : ""}${upside.toFixed(0)}% in 12 Monaten ist viel - als Richtung lesen, nicht als Punktziel.`);

  return {
    ziel: Math.round(ziel * 100) / 100,
    upside_pct: Math.round(upside * 10) / 10,
    eps_annahme: Math.round(epsAnnahme * 100) / 100,
    kgv_annahme: Math.round(kgvAnnahme * 10) / 10,
    kgv_heute: kgvHeute ? Math.round(kgvHeute * 10) / 10 : null,
    kgv_hist: kgvHist,
    analyst_target: target ?? null,
    vs_analyst: vsAnalyst !== null ? Math.round(vsAnalyst * 10) / 10 : null,
    herleitung, extrem,
    ziel_fundamental: zielFund ? Math.round(zielFund * 100) / 100 : null,
    ziel_analyst: zielAnalyst ? Math.round(zielAnalyst * 100) / 100 : null,
    ziel_momentum: zielMom ? Math.round(zielMom * 100) / 100 : null,
    spanne_tief: Math.round(spanneTief * 100) / 100,
    spanne_hoch: Math.round(spanneHoch * 100) / 100,
    konfidenz_gruende: konfidenzGruende,
    konfidenz,
    spanne_basis: mv !== null ? "gemessene_volatilitaet" : "schaetzungen",
    vola_pct: mv !== null ? Math.round(mv * 1000) / 10 : null,
    zyklus_faktor: zyklusFaktor !== null ? Math.round(zyklusFaktor * 1000) / 1000 : null,
  };
}

export interface Projektionspunkt {
  horizont: string; monate: number; mitte: number;
  tief: number; hoch: number; spanne_pct: number;
}
export interface KursProjektion {
  kurs: number; ziel_12m: number | null; vola_pct: number;
  /** gemessen = Risikoscore-Kurshistorie; beta_naeherung = 18 % x Beta (bisher immer). */
  vola_quelle: "gemessen" | "beta_naeherung" | "vorgegeben";
  punkte: Projektionspunkt[]; warnung: string;
}

/**
 * kursProjektion - Kursband 1/3/6 Monate. Trichter, der sich oeffnet.
 * 1:1 aus valuation.kurs_projektion. Spanne = Vola x sqrt(t).
 */
export function kursProjektion(
  fund: Fund, kursziel12mWert?: number | null, volaPct?: number | null,
  preset: Playbook = "quality",
): KursProjektion | null {
  const kurs = fund.price;
  if (!kurs || kurs <= 0) return null;

  let ziel = kursziel12mWert ?? null;
  if (ziel === null || ziel === undefined) {
    const kz = kursziel12m(fund, preset);
    ziel = kz ? kz.ziel : null;
  }
  const jahresRendite = ziel ? ziel / kurs - 1 : 0.0;

  let vp = volaPct ?? null;
  let volaQuelle: KursProjektion["vola_quelle"] = "vorgegeben";
  if (vp === null || vp === undefined) {
    const mv = measuredVol(fund);
    if (mv !== null) { vp = mv * 100; volaQuelle = "gemessen"; }
    else {
      const beta = fund.beta ?? 1.0;
      vp = 18.0 * Math.max(0.5, Math.min(beta, 2.5)); volaQuelle = "beta_naeherung";
    }
  }
  const vola = vp / 100.0;

  const horizonte: [string, number][] = [
    ["1 Monat", 1 / 12], ["3 Monate", 3 / 12], ["6 Monate", 6 / 12],
  ];
  const punkte: Projektionspunkt[] = horizonte.map(([name, t]) => {
    const mitte = kurs * (1 + jahresRendite * t);
    const band = kurs * vola * Math.sqrt(t);
    return {
      horizont: name,
      monate: Math.round(t * 12),
      mitte: Math.round(mitte * 100) / 100,
      tief: Math.round((mitte - band) * 100) / 100,
      hoch: Math.round((mitte + band) * 100) / 100,
      spanne_pct: Math.round((band / kurs) * 1000) / 10,
    };
  });

  return {
    kurs: Math.round(kurs * 100) / 100,
    ziel_12m: ziel ? Math.round(ziel * 100) / 100 : null,
    vola_pct: Math.round(vp * 10) / 10,
    vola_quelle: volaQuelle,
    punkte,
    warnung: "Mechanische Fortschreibung, keine Vorhersage. Die Spanne ist die eigentliche Aussage - sie zeigt, wie gross die Unsicherheit auf kurze Sicht ist.",
  };
}

// --- DCF-Diagnose: Terminalwert-Anteil und Multiple-Ampel ------------------
interface DcfTeile {
  barwert_explizit: number; terminal_roh: number; terminal_barwert: number;
  terminal_anteil: number | null; fcf_endjahr: number;
  equity: number; wert_je_aktie: number | null;
}
function dcfTeile(
  fcf: number, shares: number, netDebt: number,
  g1: number, gTerm: number, r: number, years: number, g2: number | null = null,
): DcfTeile {
  let pv = 0.0, cf = fcf;
  for (let t = 1; t <= years; t++) {
    const gT = dcfWachstumJahr(t, years, g1, gTerm, g2);
    cf *= 1 + gT;
    pv += cf / Math.pow(1 + r, t);
  }
  const terminalRoh = (cf * (1 + gTerm)) / (r - gTerm);
  const terminalBw = terminalRoh / Math.pow(1 + r, years);
  const equity = pv + terminalBw - (netDebt ?? 0.0);
  const gesamt = pv + terminalBw;
  return {
    barwert_explizit: pv, terminal_roh: terminalRoh, terminal_barwert: terminalBw,
    terminal_anteil: gesamt ? terminalBw / gesamt : null,
    fcf_endjahr: cf, equity,
    wert_je_aktie: shares && equity > 0 ? equity / shares : null,
  };
}

export interface DcfDiagnose {
  terminal_anteil: number | null;
  terminal_lastig: boolean;
  multiple_genutzt: number;
  multiple_impliziert: number | null;
  multiple_heute: number | null;
  wacc: number;
  zins_dcf: number;
  jahre: number;
  hinweise: string[];
}

/** dcfDiagnose - Terminalwert-Anteil + impliziertes vs. genutztes vs. heutiges
 *  Multiple ("Woher der Wert kommt"). 1:1 aus valuation.dcf_diagnose. */
export function dcfDiagnose(fund: Fund, preset: Playbook = "quality"): DcfDiagnose | null {
  if (preset === "cyclical") return null;
  const basis = fcfBasis(fund);
  const fcf = basis.basis, shares = fund.shares_out;
  if (!fcf || !shares || fcf <= 0) return null;

  const years = Math.max(Math.floor(V.projection_years), 2);
  const gTerm = terminalGrowth(fund).value;
  const { g1, g2 } = dcfStart(wachstumBasis(fund, 0.06), preset);
  // Gleiche Abzinsung wie der DCF: Eigenkapitalkosten ohne Abzug der Nettoschulden (dcf_fcfe_v1), beim gemeldeten FCF
  // WACC und Abzug der Nettoschulden (dcf_fcff_v1, seit 14.12.2026).
  const unternehmen = dcfEbene(basis.quelle) === "unternehmen";
  const r = unternehmen ? dcfWacc(fund, riskFree(fund), gTerm).r : dcfZins(fund, riskFree(fund), gTerm).r;
  const waccWert = wacc(fund.beta, fund.market_cap, fund.total_debt, steuersatz(fund.isin).wert, riskFree(fund));

  const netDebt = unternehmen ? fund.net_debt ?? 0.0 : 0.0;
  const teile = dcfTeile(fcf, shares, netDebt, g1, gTerm, r, years, g2);

  const multGenutzt = (1 + gTerm) / (r - gTerm);
  const price = fund.price;
  let multImpliziert: number | null = null;
  if (price && price > 0) {
    const zielEquity = price * shares + netDebt;
    const rest = zielEquity - teile.barwert_explizit;
    if (rest > 0 && teile.fcf_endjahr) {
      multImpliziert = (rest * Math.pow(1 + r, years)) / teile.fcf_endjahr;
    }
  }
  const mcap = fund.market_cap ?? (price ? price * shares : null);
  // Beim Unternehmens-Cashflow (dcf_fcff_v1) Unternehmenswert je Cashflow, sonst Börsenwert je Cashflow.
  const multHeute = mcap && fcf ? (mcap + netDebt) / fcf : null;

  const hinweise: string[] = [];
  const ta = teile.terminal_anteil;
  if (ta && ta > TERMINAL_ANTEIL_WARN) {
    hinweise.push(`${Math.round(ta * 100)}% des DCF-Werts stecken im Terminalwert. Das Modell ist im Kern eine Wette auf das Endmultiple, nicht auf die naechsten ${years} Jahre.`);
  }
  if (multImpliziert && multGenutzt && multImpliziert > multGenutzt * 1.25) {
    hinweise.push(`Der Kurs verlangt ein Terminal-Multiple von ${multImpliziert.toFixed(1)}x auf den Endjahres-Cashflow; das Modell unterstellt ${multGenutzt.toFixed(1)}x.`);
  }
  if (basis.quelle === "normalisiert" && basis.normalisiert && basis.gemeldet) {
    const abw = basis.normalisiert / basis.gemeldet - 1.0;
    hinweise.push(`DCF rechnet mit normalisiertem Cashflow: Nettogewinn x ${Math.round((basis.conversion ?? 0) * 100)}% Conversion = ${(basis.normalisiert / 1e9).toFixed(1)} Mrd statt gemeldeter ${(basis.gemeldet / 1e9).toFixed(1)} Mrd (${abw >= 0 ? "+" : ""}${Math.round(abw * 100)}%)${fund.cash_conversion_source ? `; Conversion aus ${fund.cash_conversion_source}` : ""}.`);
  }

  return {
    terminal_anteil: ta ? Math.round(ta * 10000) / 10000 : null,
    terminal_lastig: !!(ta && ta > TERMINAL_ANTEIL_WARN),
    multiple_genutzt: Math.round(multGenutzt * 10) / 10,
    multiple_impliziert: multImpliziert !== null ? Math.round(multImpliziert * 10) / 10 : null,
    multiple_heute: multHeute ? Math.round(multHeute * 10) / 10 : null,
    // wacc bleibt der WACC (Checkliste: ROIC > WACC); zins_dcf ist der Abzinsungssatz des DCF.
    wacc: Math.round(waccWert * 10000) / 10000,
    zins_dcf: Math.round(r * 10000) / 10000,
    jahre: years,
    hinweise,
  };
}

// --- Szenarien: Bear / Base / Bull -----------------------------------------
const SEKUNDAER_DAEMPFUNG = 0.5;
const SZENARIEN: ("bear" | "base" | "bull")[] = ["bear", "base", "bull"];

function playbookGewicht(preset: Playbook, methode: string): number {
  const w = WEIGHTS[preset] ?? WEIGHTS.quality;
  return w[methode] ?? 0.15;
}

/** Kopie des Fund mit verschobenen PRIMITIVEN Treibern. 1:1 aus _szenario_fund.
 *  Nicht die Methodenergebnisse verschieben, sondern die Eingangsgroessen -
 *  dann rechnen alle Methoden das Szenario selbst durch. */
function szenarioFund(
  fund: Fund, szenario: string, gDelta: number, opDelta: number,
  bewDelta: number, betaDelta: number,
): Fund {
  if (szenario === "base") return { ...fund };
  const vz = szenario === "bear" ? -1.0 : 1.0;
  const d = SEKUNDAER_DAEMPFUNG;
  const f: Record<string, unknown> = { ...fund };

  for (const k of ["revenue_growth", "earnings_growth"]) {
    if (f[k] !== null && f[k] !== undefined) f[k] = (f[k] as number) + vz * gDelta;
  }
  f._wachstum_delta = vz * gDelta;
  const op = 1.0 + vz * opDelta;
  f._szenario_op = op;
  // EBIT seit 23.12.2026 (P54) mit demselben Faktor: Blieb es stehen, wirkte der Abschreibungsanteil im Bear-Fall kleiner.
  for (const k of ["free_cashflow", "ebitda", "eps_forward", "eps_trailing", "net_income", "operating_cashflow", "ebit"]) {
    if (f[k] !== null && f[k] !== undefined) f[k] = (f[k] as number) * op;
  }
  if (f.operating_margin !== null && f.operating_margin !== undefined) {
    f.operating_margin = (f.operating_margin as number) * op;
  }
  const bw = 1.0 + vz * bewDelta * d;
  for (const k of ["hist_pe_median", "ev_ebitda"]) {
    if (f[k] !== null && f[k] !== undefined) f[k] = (f[k] as number) * bw;
  }
  if (f.beta !== null && f.beta !== undefined) {
    f.beta = Math.max(0.3, (f.beta as number) - vz * betaDelta * d);
  }
  if (fund.substanzwert) f.substanzwert = substanzwertSzenario(fund.substanzwert, 1.0 + vz * bewDelta);
  return f as Fund;
}

/** Spanne Bear · Base · Bull (szenario_spanne_v1, seit 23.12.2026, P54). Vorher zeigte die App je Szenario den vollen Fair Value;
 *  Methodenfaktoren und Schutzregeln änderten sich dabei, und die Spanne war bei 317 von 1.342 Titeln vertauscht. Jetzt gelten
 *  in allen Szenarien die wirksamen Gewichte des Base-Laufs, Base ist der Fair Value. Trägt keine eigene Methode oder fehlt eine
 *  eigene Kernmethode in einem Szenario, bleibt der Wert offen: Ohne die ausgefallene Methode sähe Bear zu gut aus. */
export const SZENARIO_SPANNE_METHOD = "szenario_spanne_v1";
export interface SzenarioSpanne { method: typeof SZENARIO_SPANNE_METHOD; bear: number | null; base: number | null; bull: number | null; grund: string | null }
export function szenarioSpanne(fv: number | null, methoden: Record<string, Record<string, number | null>>, gewicht: (k: string) => number): SzenarioSpanne {
  const aus = (bear: number | null, bull: number | null, grund: string | null): SzenarioSpanne => ({ method: SZENARIO_SPANNE_METHOD, bear, base: fv, bull, grund });
  const pos = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v) && v > 0;
  if (!pos(fv)) return aus(null, null, "Fair Value offen");
  const ks = Object.keys(methoden).filter((k) => k !== "fallback" && gewicht(k) > 0 && pos(methoden[k].base));
  const eigen = ks.filter((k) => k !== "analyst");
  if (!eigen.length) return aus(null, null, "Keine eigene Methode trägt; das Analystenziel ändert sich in den Szenarien nicht.");
  const summe = (sz: string) => ks.reduce((s, k) => s + (methoden[k][sz] as number) * gewicht(k), 0);
  const fehlt = (sz: string) => ks.filter((k) => !pos(methoden[k][sz]));
  const wert = (sz: string) => fehlt(sz).length ? null : Math.round(fv * summe(sz) / summe("base") * 100) / 100;
  const luecken = [["Bear", "bear"], ["Bull", "bull"]].filter(([, sz]) => fehlt(sz).length).map(([n, sz]) => `${n} offen: ohne positiven Wert für ${fehlt(sz).map((k) => METHODEN_NAMEN[k] ?? k).join(", ")}`);
  return aus(wert("bear"), wert("bull"), luecken.length ? luecken.join("; ") + "." : null);
}

export interface SzenarioMatrix {
  methoden: Record<string, Record<string, number | null>>;
  blend: Record<string, number | null>;
  upside: Record<string, number | null>;
  blend_konsistent: Record<string, number | null>;
  /** Anzeige der Spanne (szenario_spanne_v1): Fair Value × Verhältnis der Szenariosummen mit den Gewichten des Base-Laufs. */
  spanne: SzenarioSpanne;
  warnungen: string[];
  preis: number;
}

/** szenarioMatrix - Bear/Base/Bull je Methode. Ruft fairValue dreimal mit
 *  verschobenen Eingangsgroessen und derselben Ausgangsphase. */
export function szenarioMatrix(
  fund: Fund, peerFunds: Fund[] | null = null, preset: Playbook = "quality",
): SzenarioMatrix | null {
  const price = fund.price;
  if (!price) return null;

  // Seit 12.12.2026 (umsatz_3j_v1): Spreizung aus demselben Wachstum wie DCF und faires KGV.
  const g = wachstumBasis(fund, 0.06).g;
  const gDelta = Math.max(0.03, Math.abs(g) * 0.5);
  const opDelta = preset !== "inflection" ? 0.12 : 0.18;
  const bewDelta = 0.20, betaDelta = 0.25;

  const methoden: Record<string, Record<string, number | null>> = {};
  const blend: Record<string, number | null> = {};
  const upside: Record<string, number | null> = {};

  // Bei „Rückgang“ gelten in allen Szenarien die Gewichte des Base-Fair-Value (rueckgang_schutz_v1).
  const phase0 = analysePhase(fund), phase = phase0.id === "decline" ? fairValue(fund, peerFunds, preset, phase0).lifecycle : phase0;
  const weights = methodenGewichte(fund, preset, phase);
  // Seit 17.11.2026: je Szenario dieselben Kernmethoden wie im Base-Fair-Value (core_methods ohne Rückfall), Werte aus
  // method_values. Vorher kamen sie aus `methods` (Anzeige der drei nächsten Methoden); bei vier Kernmethoden fehlte eine
  // in allen Szenarien, und das Bewertungsrisiko blieb offen (META, MSFT).
  const runs: Partial<Record<string, FairValueResult>> = {};
  for (const sz of SZENARIEN) {
    const fSz = szenarioFund(fund, sz, gDelta, opDelta, bewDelta, betaDelta);
    let v: FairValueResult | null = null;
    try { v = fairValue(fSz, peerFunds, preset, phase, sz !== "base"); } catch { v = null; }
    if (!v) { blend[sz] = null; upside[sz] = null; continue; }
    runs[sz] = v;
    blend[sz] = v.fair_value;
    upside[sz] = v.upside_pct;
  }
  const kern = Object.keys(runs.base?.core_methods ?? {}).filter((k) => k !== "fallback");
  for (const sz of SZENARIEN) {
    const v = runs[sz];
    if (!v) continue;
    for (const k of kern) (methoden[k] ??= {})[sz] = v.method_values?.[k] ?? null;
  }

  // Methoden ohne Base-Wert entfernen
  const cleaned: Record<string, Record<string, number | null>> = {};
  for (const [k, dd] of Object.entries(methoden)) {
    if (dd.base !== null && dd.base !== undefined) {
      cleaned[k] = { bear: dd.bear ?? null, base: dd.base ?? null, bull: dd.bull ?? null };
    }
  }
  if (blend.base === null || blend.base === undefined) return null;

  const gemeinsam = Object.entries(cleaned)
    .filter(([, dd]) => SZENARIEN.every((sz) => dd[sz] !== null && dd[sz] !== undefined))
    .map(([k]) => k);
  const blendKonsistent: Record<string, number | null> = {};
  if (gemeinsam.length) {
    const wGes = gemeinsam.reduce((s, k) => s + (weights[k] ?? 0.15), 0);
    for (const sz of SZENARIEN) {
      blendKonsistent[sz] = wGes
        ? Math.round((gemeinsam.reduce((s, k) => s + (cleaned[k][sz] ?? 0) * (weights[k] ?? 0.15), 0) / wGes) * 100) / 100
        : null;
    }
  }

  const warnungen: string[] = [];
  const spanne = szenarioSpanne(blend.base, cleaned, (k) => runs.base ? wirksamesGewicht(runs.base, k) : 0);
  if (spanne.grund) warnungen.push(spanne.grund);

  return {
    methoden: cleaned, blend, upside,
    blend_konsistent: blendKonsistent, spanne, warnungen, preis: price,
  };
}

