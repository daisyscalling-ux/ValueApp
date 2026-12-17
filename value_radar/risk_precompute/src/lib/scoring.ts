/**
 * scoring.ts - Kategorie-Scores, Composite und Quantum, portiert aus scoring.py
 *
 * score_stock: bewertet je Kennzahl per Perzentil (mit Peers) oder absoluter
 *   Heuristik, buendelt zu 6 Kategorien, gewichtet zum Composite, zieht den
 *   Value-Trap-Malus ab.
 * quantum_score: Meta-Score ueber Qualitaet/Bewertung/Analysten/Momentum mit
 *   Ueberbewertungs- und Value-Trap-Mali.
 *
 * Methode wie immer: 1:1 aus Python, gegen Python-Ausgabe getestet.
 */

import type { Fund } from "./valuation";
import { PEER_PERCENTILE_MIN } from "./peer-valuation";

export type Category = "valuation" | "quality" | "growth" | "health" | "momentum" | "catalyst";

// METRIC_MAP: Kennzahl -> [Kategorie, higher_is_better], exakt aus Python
const METRIC_MAP: Record<string, [Category, boolean]> = {
  ev_ebitda: ["valuation", false],
  pb: ["valuation", false],
  pe_forward: ["valuation", false],
  peg: ["valuation", false],
  fcf_yield: ["valuation", true],
  roe: ["quality", true],
  roa: ["quality", true],
  gross_margin: ["quality", true],
  operating_margin: ["quality", true],
  revenue_growth: ["growth", true],
  earnings_growth: ["growth", true],
  current_ratio: ["health", true],
  net_debt_ebitda: ["health", false],
};

const PATHOLOGICAL_IF_NEGATIVE = new Set(["pe_forward", "peg", "ev_ebitda", "pb"]);

/** Mindestabdeckung der Bewertungskategorie (value_mindestabdeckung_v1, seit 14.12.2026, Entscheidung des Nutzers).
 *  Befund 14.12. (1.341 Titel): Offene Kennzahlen fallen aus der Kategorie, der Rest wird neu gewichtet. Bei nur noch einer
 *  Kennzahl (22 Titel, meist KBV) lag der Value-Score im Median bei 100 (68 % ≥ 70); III.L war damit „kauf“. Mit weniger als
 *  VALUE_MIN_KENNZAHLEN der 5 Bewertungskennzahlen (eine schlechteste Note zählt als vorhanden) bleibt die Kategorie offen mit
 *  Grund und zählt nicht ins Composite; „kauf“ setzt sie voraus (kaufUrteil). Die Schwelle ist nicht kalibriert: 3 von 5 ist die
 *  Mehrheit der Kennzahlen. */
export const VALUE_ABDECKUNG_METHODE = "value_mindestabdeckung_v1", VALUE_MIN_KENNZAHLEN = 3;
export const VALUE_KENNZAHLEN = Object.entries(METRIC_MAP).filter(([, [c]]) => c === "valuation").map(([m]) => m);

// SCORE_PRESETS, exakt aus config
const SCORE_PRESETS: Record<string, Record<Category, number>> = {
  quality:    { valuation: 0.25, quality: 0.25, growth: 0.20, health: 0.15, momentum: 0.10, catalyst: 0.05 },
  cyclical:   { valuation: 0.30, quality: 0.15, growth: 0.15, health: 0.20, momentum: 0.15, catalyst: 0.05 },
  inflection: { valuation: 0.15, quality: 0.20, growth: 0.35, health: 0.10, momentum: 0.15, catalyst: 0.05 },
  financial:  { valuation: 0.30, quality: 0.30, growth: 0.10, health: 0.10, momentum: 0.15, catalyst: 0.05 },
};
const VALUE_TRAP_PENALTY = 20.0;

const FALLBACK_SCALES: Record<string, [number, number]> = {
  ev_ebitda: [5, 25], pb: [0.5, 6], pe_forward: [8, 40], peg: [0.5, 3],
  fcf_yield: [0.0, 0.12], roe: [0.0, 0.30], roa: [0.0, 0.15],
  gross_margin: [0.1, 0.7], operating_margin: [0.0, 0.35],
  revenue_growth: [-0.1, 0.4], earnings_growth: [-0.1, 0.5],
  current_ratio: [0.5, 3.0], net_debt_ebitda: [0.0, 5.0],
};

function percentileRank(
  value: number | null, peers: (number | null | undefined)[], hib: boolean,
): number {
  const vals = peers.filter((v): v is number => v !== null && v !== undefined);
  if (value === null || !vals.length) return 50.0;
  const below = vals.filter((v) => v < value).length;
  const equal = vals.filter((v) => v === value).length;
  const pct = ((below + 0.5 * equal) / vals.length) * 100;
  return hib ? pct : 100 - pct;
}

function absoluteFallback(metric: string, value: number | null, hib: boolean): number {
  if (value === null || value === undefined) return 50.0;
  const [lo, hi] = FALLBACK_SCALES[metric] ?? [0, 1];
  const x = Math.max(lo, Math.min(hi, value));
  const pct = ((x - lo) / (hi - lo)) * 100;
  return hib ? pct : 100 - pct;
}

function valueTrap(fund: Fund): boolean {
  const revG = fund.revenue_growth;
  const opM = fund.operating_margin;
  const nde = fund.net_debt_ebitda;
  const shrinking = revG !== null && revG !== undefined && revG < 0;
  const weakMargin = opM !== null && opM !== undefined && opM < 0.05;
  const levered = nde !== null && nde !== undefined && nde > 4;
  return !!(shrinking && weakMargin && levered);
}

export interface ScoreResult {
  ticker?: string; name?: string; sector?: string;
  category_scores: Record<string, number>;
  cat_neutral: Record<string, boolean>;
  composite: number | null;   // offen, wenn keine Kategorie eine Kennzahl hat (seit 20.11.2026; vorher Platzhalter 50)
  value_trap: boolean;
  breakdown: Record<string, number>;
  /** Je Kennzahl: "peers" = Perzentil gegen >= PEER_PERCENTILE_MIN Peers, "scale" = feste Ersatzskala. */
  metric_source: Record<string, "peers" | "scale" | "rule">;
  /** Offene Kennzahlen mit Grund; zählen nicht in ihre Kategorie (seit 17.11.2026). */
  metric_open: Record<string, string>;
  /** Offene Kategorien trotz vorhandener Kennzahlen, mit Grund (value_mindestabdeckung_v1, seit 14.12.2026). */
  category_open: Record<string, string>;
  _inputs?: Record<string, number | null>;
  peer_count: Record<string, number>;
}

type ScoreFund = Fund & {
  fcf_yield?: number | null; pe_forward?: number | null; peg?: number | null;
  roa?: number | null; "52w_high"?: number | null; "52w_low"?: number | null;
  _catalyst_score?: number | null;
};

export function scoreStock(
  fund: ScoreFund, peerFunds: ScoreFund[] | null, preset: string = "quality",
): ScoreResult {
  const weights = SCORE_PRESETS[preset] ?? SCORE_PRESETS.quality;
  const catValues: Record<string, number[]> = {};
  for (const k of Object.keys(weights)) catValues[k] = [];
  const breakdown: Record<string, number> = {};
  const metricSource: Record<string, "peers" | "scale" | "rule"> = {};
  const peerCount: Record<string, number> = {};

  const metricOpen: Record<string, string> = {};
  const vi = (fund as { value_inputs?: { worst?: Record<string, string>; open?: Record<string, string> } }).value_inputs;
  for (const [metric, [cat, hib]] of Object.entries(METRIC_MAP)) {
    const raw = (fund as Record<string, unknown>)[metric];
    const val = typeof raw === "number" && Number.isFinite(raw) ? raw : null;
    let s: number;
    if (vi?.worst?.[metric]) {
      // Schlechteste Note mit Grund (value-inputs.ts), z. B. Konsens erwartet keinen Gewinn.
      s = 0.0; metricSource[metric] = "rule";
    } else if (val === null) {
      // Seit 17.11.2026 (Entscheidung des Nutzers): fehlende Kennzahl zählt nicht, statt neutral 50.
      metricOpen[metric] = vi?.open?.[metric] ?? "Keine Daten";
      breakdown[metric] = null as unknown as number;
      continue;
    } else if (PATHOLOGICAL_IF_NEGATIVE.has(metric) && val <= 0) {
      s = 0.0;
    } else {
      // Peer-Perzentil nur mit mindestens PEER_PERCENTILE_MIN gueltigen Peer-Werten (negative Multiples sind nicht vergleichbar).
      const peerVals = (peerFunds ?? [])
        .map((p) => (p as Record<string, number | null>)[metric])
        .filter((v): v is number => typeof v === "number" && Number.isFinite(v) && (!PATHOLOGICAL_IF_NEGATIVE.has(metric) || v > 0));
      if (val !== null && peerVals.length >= PEER_PERCENTILE_MIN) {
        s = percentileRank(val, peerVals, hib); metricSource[metric] = "peers";
      } else {
        s = absoluteFallback(metric, val, hib); metricSource[metric] = "scale";
      }
      peerCount[metric] = peerVals.length;
    }
    breakdown[metric] = Math.round(s * 10) / 10;
    catValues[cat].push(s);
  }

  // Kategorie ohne vorhandene Kennzahl bleibt offen (null) und zählt nicht ins Composite (seit 17.11.2026).
  const catScores: Record<string, number | null> = {};
  const catNeutral: Record<string, boolean> = {};
  const categoryOpen: Record<string, string> = {};
  for (const cat of Object.keys(weights)) {
    const vals = catValues[cat] ?? [];
    if (cat === "valuation" && vals.length > 0 && vals.length < VALUE_MIN_KENNZAHLEN) {
      const offen = VALUE_KENNZAHLEN.filter((m) => m in metricOpen);
      categoryOpen.valuation = `Nur ${vals.length} von ${VALUE_KENNZAHLEN.length} Bewertungskennzahlen vorhanden (mindestens ${VALUE_MIN_KENNZAHLEN}); offen: ${offen.join(", ")}`;
      catScores[cat] = null; catNeutral[cat] = true;
      continue;
    }
    catScores[cat] = vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
    catNeutral[cat] = !vals.length;
  }

  const price = fund.price;
  const hi = fund["52w_high"], lo = fund["52w_low"];
  if (price && hi && lo && hi > lo) {
    let pos = ((price - lo) / (hi - lo)) * 100;
    pos = Math.max(0.0, Math.min(100.0, pos));
    catScores.momentum = pos;
    breakdown.price_position_52w = Math.round(pos * 10) / 10;
  } else {
    catScores.momentum = null;   // ohne 52-Wochen-Spanne offen statt 50 (seit 17.11.2026)
  }
  if (!("catalyst" in catScores)) catScores.catalyst = typeof fund._catalyst_score === "number" ? fund._catalyst_score : null;

  let num = 0, den = 0;
  for (const [c, w] of Object.entries(weights)) { const v = catScores[c]; if (typeof v === "number") { num += v * w; den += w; } }
  const vt = valueTrap(fund);
  // Ohne jede Kennzahl kein Composite (vorher 50 als Platzhalter, z. B. Anthropic am Börsentag mit leerem ROIC-Block).
  let composite: number | null = den > 0 ? num / den : null;
  if (composite !== null) { if (vt) composite -= VALUE_TRAP_PENALTY; composite = Math.max(0.0, Math.min(100.0, composite)); }

  const roundCats: Record<string, number> = {};
  for (const [k, v] of Object.entries(catScores)) roundCats[k] = (typeof v === "number" ? Math.round(v * 10) / 10 : null) as number;

  return {
    ticker: fund.ticker, name: fund.name, sector: fund.sector,
    category_scores: roundCats,
    cat_neutral: catNeutral,
    composite: composite === null ? null : Math.round(composite * 10) / 10,
    value_trap: vt,
    breakdown,
    metric_source: metricSource,
    metric_open: metricOpen,
    category_open: categoryOpen,
    peer_count: peerCount,
    _inputs: Object.fromEntries(Object.keys(METRIC_MAP).map((m) => [m, (fund as Record<string, number | null>)[m] ?? null])),
  };
}

export interface QuantumInput {
  upside_pct?: number | null;
  confidence?: "hoch" | "mittel" | "niedrig" | null;
  spread_pct?: number | null;
}
export interface QuantumAnalyst { buy?: number; hold?: number; sell?: number; }
export interface QuantumResult {
  score: number | null;
  parts: Record<string, number>;
  n: number;
  value_trap_warnung?: string[];
  /** Rechenweg (quantum_momentum_einmal_v1). */
  methode?: string;
  /** Grund, warum score offen ist (quantum_fv_offen_v1: Fair Value offen). */
  offen?: string;
}

/** Quantum mit Momentum nur einmal (seit 17.12.2026, P19): Der Composite-Teil kommt ohne Momentum-Kategorie. */
export const QUANTUM_METHODE = "quantum_momentum_einmal_v1", QUANTUM_PROFIL_TEIL = "Firmenprofil ohne Momentum";
export function quantumScore(
  composite: number | null,
  valu: QuantumInput | null,
  analyst: QuantumAnalyst | null = null,
  momentum: number | null = null,
  radar: number | null = null,
  analystSkepsis: number | null = null,
  analystTrend: { richtung?: string; target_delta_pct?: number | null } | null = null,
): QuantumResult {
  const comps: number[] = [], wts: number[] = [];
  const parts: Record<string, number> = {};

  // Seit 17.12.2026 (quantum_momentum_einmal_v1, P19): composite ist das Firmenprofil ohne Momentum (evaluation.ts);
  // Momentum zählt nur einmal, unten mit 15 %.
  if (composite !== null && composite !== undefined) {
    comps.push(composite); wts.push(0.30);
    parts[QUANTUM_PROFIL_TEIL] = Math.round(composite);
  }

  const up = valu?.upside_pct ?? null;
  if (up !== null && up !== undefined) {
    const conf = valu?.confidence;
    const pull = ({ hoch: 1.0, mittel: 0.75, niedrig: 0.45 } as Record<string, number>)[conf ?? ""] ?? 0.6;
    const qVal = 50.0 + Math.max(Math.min(up, 40.0), -40.0) * 0.8 * pull;
    comps.push(qVal); wts.push(0.40);
    parts["Bewertung"] = Math.round(qVal);
  }

  const a = analyst ?? {};
  const b = a.buy ?? 0, h = a.hold ?? 0, se = a.sell ?? 0;
  const tot = b + h + se;
  if (tot >= 3) {
    const net = (b - se) / tot;
    const qAnl = 50.0 + net * 45.0;
    comps.push(qAnl); wts.push(0.15);
    parts["Analysten"] = Math.round(qAnl);
  }

  let qMom = radar !== null ? radar : momentum;
  if (qMom !== null && qMom !== undefined) {
    qMom = Math.max(0.0, Math.min(100.0, qMom));
    comps.push(qMom); wts.push(0.15);
    parts["Momentum" + (radar !== null ? "/Radar" : "")] = Math.round(qMom);
  }

  if (!comps.length) return { score: null, parts: {}, n: 0 };
  const wsum = wts.reduce((a, b) => a + b, 0);
  let score = comps.reduce((s, c, i) => s + c * wts[i], 0) / wsum;

  // Ueberbewertungs-Malus
  if (up !== null && up < -5) {
    const malus = Math.min((Math.abs(up) - 5) * 0.3, 11.0);
    score -= malus;
    if (malus >= 1) parts["\u00dcberbewertungs-Malus"] = -Math.round(malus);
  }

  // Value-Trap-Mali
  const vtSignale: string[] = [];
  let vtMalus = 0.0;
  const spread = valu?.spread_pct ?? null;
  if (up !== null && up > 80) {
    vtMalus += Math.min((up - 80) * 0.15, 8.0);
    vtSignale.push(`extrem hoher Upside (${up.toFixed(0)} %) - Fair Value pruefen`);
  }
  if (up !== null && up > 25 && momentum !== null && momentum < 40) {
    vtMalus += 5.0;
    vtSignale.push("guenstig, aber fallender Kurs (moegliches fallendes Messer)");
  }
  if (up !== null && up > 40 && spread !== null && spread > 60) {
    vtMalus += 4.0;
    vtSignale.push(`hoher Upside auf unsicherer Bewertungsbasis: Methoden weichen um ${spread.toFixed(0)} % ab`);
  }
  if (analystSkepsis !== null && up !== null && up > 25 && analystSkepsis < -20) {
    vtMalus += 4.0;
    vtSignale.push("Analysten deutlich vorsichtiger als unser Fair Value");
  }
  if (analystTrend && analystTrend.richtung === "fallend") {
    vtMalus += 6.0;
    const d = analystTrend.target_delta_pct;
    let txt = "Analysten SENKEN ihre Kursziele";
    if (d !== null && d !== undefined) txt += ` (${d.toFixed(0)} % seit Beobachtungsbeginn)`;
    vtSignale.push(txt);
  }
  if (vtMalus > 0) {
    vtMalus = Math.min(vtMalus, 12.0);
    score -= vtMalus;
    parts["Value-Trap-Malus"] = -Math.round(vtMalus);
  }

  return {
    score: Math.round(Math.max(0.0, Math.min(100.0, score)) * 10) / 10,
    parts, n: comps.length, methode: QUANTUM_METHODE,
    value_trap_warnung: vtSignale,
  };
}
