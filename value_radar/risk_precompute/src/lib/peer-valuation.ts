/**
 * peer-valuation.ts - Peers fuer Composite-Perzentile und EV/EBITDA-Multiple (seit 13.11.2026).
 * Peers = selectPeers (dieselbe Auswahl wie Peer-Vergleich und Risikoscore) aus cf_universum.json.
 * Eine Kennzahl wird nur gegen Peers bewertet, wenn mindestens PEER_PERCENTILE_MIN Peers einen gueltigen
 * Wert haben (Entscheidung des Nutzers); sonst gilt die feste Ersatzskala, gekennzeichnet.
 * Identische Kopie unter ValueApp/value_radar/risk_precompute/src/lib.
 */
import type {Fund} from './valuation';
import {PEG_METHODE,VALUE_INPUTS_METHOD} from './value-inputs';
export const PEER_PERCENTILE_MIN=5;
type Row=Record<string,unknown>;
const n=(v:unknown)=>typeof v==='number'&&Number.isFinite(v)?v:null;
const pct=(v:unknown)=>{const x=n(v);return x===null?null:x/100};
/** Universumszeile -> Kennzahlen in Fund-Skala. Prozentfelder des Exports (roe, gross_margin, revenue_growth) werden zu Anteilen. */
export function peerFundFromRow(r:Row):Fund&Row{
 // Forward-KGV der Peers nur aus geprüftem Konsens (eps_forward_method, seit 14.11.2026); ältere Zeilen bleiben offen.
 const price=n(r.price),epsF=r.eps_forward_method==='consensus_ntm_blend_v1'?n(r.eps_forward):null;
 // Seit 17.11.2026: Forward-KGV, PEG und FCF-Rendite so, wie die Zeile sie mit value-inputs.ts gerechnet hat (gleiche
 // Methode wie der bewertete Titel). Zeilen ohne diese Methode: Forward-KGV wie bisher, PEG und FCF-Rendite offen.
 // PEG der Peers seit 28.12.2026 nur mit Wachstum pro Jahr (peg_pro_jahr_v1, P92), sonst stünden zwei Rechenarten nebeneinander.
 const vi=r.value_inputs&&typeof r.value_inputs==='object'&&(r.value_inputs as Row).method===VALUE_INPUTS_METHOD?r.value_inputs as Row:null;
 return {ticker:String(r.listing_symbol??r.ticker??''),ev_ebitda:n(r.ev_ebitda),pb:n(r.pb),
  pe_forward:vi?n(vi.pe_forward):price&&price>0&&epsF&&epsF>0?price/epsF:null,peg:vi&&vi.peg_methode===PEG_METHODE?n(vi.peg):null,fcf_yield:vi?n(vi.fcf_yield):null,
  roe:pct(r.roe),gross_margin:pct(r.gross_margin),
  revenue_growth:pct(r.revenue_growth),net_debt_ebitda:n(r.net_debt_ebitda),
  // ISIN seit 13.12.2026: Peers mit Finanzsparte zählen nicht für den EV/EBITDA-Anker (anker_ohne_finanzsparte_v1).
  isin:typeof r.isin==='string'?r.isin:null,
  // Kurs/Cashflow der REIT-Zeile (reit_kurs_cashflow_v1, seit 13.12.2026); reitCashflowAnker prüft Methode und Bereich erneut.
  kurs_cashflow:r.kurs_cashflow&&typeof r.kurs_cashflow==='object'?r.kurs_cashflow:null,
  // EV/Umsatz der Zeile (ev_umsatz_v1, seit 16.12.2026); umsatzKontext prüft Methode und Bereich erneut.
  ev_umsatz:r.ev_umsatz&&typeof r.ev_umsatz==='object'?r.ev_umsatz:null};
}
export function peerFundsFromRows(rows:Row[]|null|undefined):(Fund&Row)[]{return Array.isArray(rows)?rows.filter(r=>r&&typeof r==='object').map(peerFundFromRow):[]}
