/**
 * value-inputs.ts - Forward-KGV, PEG und FCF-Rendite für die Kategorie Bewertung (seit 17.11.2026, Entscheidung des Nutzers).
 *
 * Vorher rechnete die Einzelanalyse diese drei Kennzahlen nie aus (sie zählten neutral mit 50), der Screener nahm Yahoo
 * forwardPE/pegRatio und die ROIC-FCF-Rendite. Jetzt rechnen beide Wege dieselbe Funktion aus denselben geprüften Feldern:
 *
 *  - pe_forward = Kurs / geprüftes 12M-Prognose-EPS (eps_forward mit FORWARD_METHOD aus applyForwardEstimate).
 *  - peg        = pe_forward / erwartetes EPS-Wachstum pro Jahr in % (Prognose-EPS gegenüber berichtetem EPS, gleiche Basis
 *                 geprüft; peg_pro_jahr_v1, seit 28.12.2026, P92, Entscheidung des Nutzers). Zwischen Jahresabschluss und
 *                 Prognose liegen ein bis zwei Jahre; vorher zählte das ganze Wachstum als eines, das PEG war im Median halb
 *                 so hoch. Abstand = Zielende der Prognose (eps_forward_estimate.ziel_ende) minus Abschluss
 *                 (supplement_annual_end). Fehlt einer der Stichtage oder ist der Abstand unplausibel, bleibt PEG offen.
 *                 offen, wenn die Prognose nur über die Quartalsbasis gilt (Jahres-EPS durch Einmaleffekt verzerrt).
 *  - fcf_yield  = freier Cashflow des Unternehmens (FCFF, ROIC ttm_free_cash_flow_firm) / Unternehmenswert
 *                 (Börsenwert + Nettoschulden). FCFF ist der Cashflow vor Zinsen; geteilt durch den Börsenwert würde er
 *                 verschuldete Firmen systematisch billig erscheinen lassen.
 *
 * Fehlt ein Eingang, bleibt die Kennzahl offen und nennt den Grund (zählt nicht in die Kategorie, siehe scoring.ts).
 * Gegen Verzerrung (Grundsatz 8): Erwartet der geprüfte Konsens keinen Gewinn, erhalten Forward-KGV und PEG die schlechteste
 * Note; erwartet er positiven, aber nicht wachsenden Gewinn, erhält PEG die schlechteste Note. Sonst stünden Verlust- und
 * Schrumpffirmen durch die fehlende Kennzahl besser da als Firmen mit hohem, aber positivem KGV.
 *
 * Identische Kopie unter ValueApp/value_radar/risk_precompute/src/lib.
 */
import {FORWARD_METHOD} from './fundamental-supplement';

export const VALUE_INPUTS_METHOD = 'value_inputs_v1';
export const PEG_METHODE = 'peg_pro_jahr_v1';
/** Zulässiger Abstand in Jahren: mindestens rund ein Jahr (52-Wochen-Jahre), höchstens Abschluss 550 Tage alt plus 12 Monate. */
export const PEG_JAHRE_MIN = 0.9, PEG_JAHRE_MAX = 2.6;
export interface PegWachstum { jahre: number; pro_jahr: number; von: string; bis: string }
export type ValueMetric = 'pe_forward' | 'peg' | 'fcf_yield';
export interface ValueInputs {
  method: typeof VALUE_INPUTS_METHOD;
  pe_forward: number | null;
  peg: number | null;
  /** Methode des PEG; Zeilen ohne sie (vor dem 28.12.2026) zählen nicht als PEG-Vergleich. */
  peg_methode: typeof PEG_METHODE;
  peg_wachstum: PegWachstum | null;
  fcf_yield: number | null;
  /** Offen: zählt nicht in die Kategorie. */
  open: Partial<Record<ValueMetric, string>>;
  /** Schlechteste Note (0) mit Grund, ohne Zahlenwert. */
  worst: Partial<Record<ValueMetric, string>>;
}
type Row = Record<string, any>;
const pos = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && v > 0;
/** Jahre zwischen dem Abschluss der Gewinnbasis und dem Zielende der Prognose; null = nicht bestimmbar oder unplausibel. */
export function pegJahre(f: Row): {jahre: number; von: string; bis: string} | null {
  const von = f.supplement_annual_end, bis = f.eps_forward_estimate?.ziel_ende;
  if (typeof von !== 'string' || typeof bis !== 'string') return null;
  const jahre = (Date.parse(bis) - Date.parse(von)) / (365.25 * 86400000);
  return jahre >= PEG_JAHRE_MIN && jahre <= PEG_JAHRE_MAX ? {jahre, von: von.slice(0, 10), bis: bis.slice(0, 10)} : null;
}
const fin = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);

export function valueInputs(f: Row): ValueInputs {
  const out: ValueInputs = {method: VALUE_INPUTS_METHOD, pe_forward: null, peg: null, peg_methode: PEG_METHODE, peg_wachstum: null, fcf_yield: null, open: {}, worst: {}};
  const price = f.price, epsF = f.eps_forward, // Ist der Gewinn um einen Einmalgewinn gekürzt (einmalgewinn_jahr_v1, P123), rechnet das PEG weiter mit dem gemeldeten: Sonst
  // ergäbe die kleinere Basis Scheinwachstum (PTC: PEG 6,98 auf 0,46) und der Score stiege durch einen gestrichenen Gewinn.
  epsT = pos(f.eps_gemeldet) ? f.eps_gemeldet : f.eps_trailing;
  const verified = f.eps_forward_method === FORWARD_METHOD && pos(epsF);

  if (!pos(price)) {
    out.open.pe_forward = 'Kurs fehlt';
    out.open.peg = 'Kurs fehlt';
  } else if (f.eps_forward_no_profit === true) {
    out.worst.pe_forward = 'Geprüfter Konsens erwartet keinen Gewinn';
    out.worst.peg = 'Geprüfter Konsens erwartet keinen Gewinn';
  } else if (!verified) {
    const why = 'Kein geprüftes Prognose-EPS' + (typeof f.eps_forward_status === 'string' && f.eps_forward_status ? ': ' + f.eps_forward_status : '');
    out.open.pe_forward = why;
    out.open.peg = why;
  } else {
    out.pe_forward = price / epsF;
    if (!pos(epsT)) out.open.peg = 'Berichtetes EPS fehlt oder ≤ 0';
    // Seit 14.12.2026 (konsens_quartalsbasis_v1): Prognose nur über die Quartalsbasis geprüft, das Jahres-EPS ist durch einen
    // Einmaleffekt verzerrt (Abweichung über Faktor 2). Ein Wachstum dagegen wäre Scheinwachstum (OMV: PEG 0,04), deshalb offen.
    else if (f.eps_forward_check === 'quartale_gleiche_basis') out.open.peg = 'Wachstum nicht messbar: Jahres-EPS durch Einmaleffekt verzerrt, Prognose nur über die letzten vier Quartale geprüft';
    else {
      const zeit = pegJahre(f);
      // Ohne Wachstum ist der Abstand egal: schlechteste Note wie bisher.
      if (epsF <= epsT) out.worst.peg = 'Kein erwartetes Gewinnwachstum (Prognose-EPS ≤ berichtetes EPS)';
      else if (!zeit) out.open.peg = 'Zeitraum des Gewinnwachstums nicht bestimmbar (Stichtag des Abschlusses oder der Prognose fehlt)';
      else {
        const proJahr = Math.pow(epsF / epsT, 1 / zeit.jahre) - 1;
        out.peg = out.pe_forward / (proJahr * 100);
        out.peg_wachstum = {jahre: Math.round(zeit.jahre * 100) / 100, pro_jahr: Math.round(proJahr * 10000) / 10000, von: zeit.von, bis: zeit.bis};
      }
    }
  }

  const fcf = f.free_cashflow, mc = f.market_cap, nd = f.net_debt;
  if (typeof f.report_fx_status === 'string' && f.report_fx_status) out.open.fcf_yield = 'Abschlusswährung nicht umgerechnet';
  else if (!fin(fcf)) out.open.fcf_yield = typeof (f as Record<string, any>).fcff_offen === 'string' ? (f as Record<string, any>).fcff_offen : 'Freier Cashflow fehlt';
  else if (!pos(mc)) out.open.fcf_yield = 'Börsenwert fehlt';
  else if (!fin(nd)) out.open.fcf_yield = 'Nettoschulden fehlen (Unternehmenswert nicht bestimmbar)';
  else if (!(mc + nd > 0)) out.open.fcf_yield = 'Unternehmenswert ≤ 0 (Nettokasse größer als Börsenwert)';
  else out.fcf_yield = fcf / (mc + nd);
  return out;
}

/** Setzt die drei Kennzahlen auf dem Fund und überschreibt mitgelieferte Fremdwerte (Yahoo forwardPE/pegRatio, ROIC-Rendite). */
export function applyValueInputs(f: Row): ValueInputs {
  const v = valueInputs(f);
  f.pe_forward = v.pe_forward; f.peg = v.peg; f.fcf_yield = v.fcf_yield;
  f.value_inputs = v;
  return v;
}
