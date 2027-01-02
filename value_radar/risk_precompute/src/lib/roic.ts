import { mitRoicAbschluss } from './roic-abschluss';
import { applySupplement, epsOhneAbschlussPruefen, applyForwardEstimate, applyAnalystRatings, applyEarningsSurprises, schaetzungGeprueft } from './fundamental-supplement';
import { normalizeFinancialRows, normalizeMarketCap, valuationDataCheck, convertReportCurrency } from './valuation-data';
import { jahrestauschBeleg, jahrestauschRoic } from './jahrestausch';
import { boersenwechselPruefen } from './boersenwechsel';
import { gesamtzahlStichtag, konzernaktien, konzernaktienQuartale, konzernaktienRoic } from './konzernaktien';
import { capexBerichtReihe, capexBerichtRoic, fcffAbgleichVorbereiten, fcffAbleitenVorbereiten } from './cash-conversion';
import { operativReihe, ebitdaOperativVorbereiten, ebitdaOhneAbschreibung } from './ebitda-operativ';
import {financialRiskInput} from './risk-score';
/**
 * roic.ts - Datenanbindung: rohe roic-API-Antworten -> Fund-Objekt.
 *
 * ARCHITEKTUR (Cloudflare):
 *   Der Worker holt die roic-Endpunkte (profile, enterprise-value, ratios,
 *   multiples, income-statement) - er hat den Schluessel. Dieses Modul
 *   TRANSFORMIERT die Rohantworten zum Fund-Objekt, das valuation.ts und
 *   scoring.ts verstehen. Kein Netzcode hier - reine Formung, damit sie
 *   testbar bleibt und im Browser laeuft.
 *
 * bundleLight: die 5 Rohantworten -> Fund (fuer Einzelanalyse UND Scanner).
 * jahresPaar: roic-Jahreslisten -> {akt, vorjahr} fuer scores.ts.
 *
 * Methode wie immer: 1:1 aus roic.py (bundle_light), gegen Python getestet.
 */

import type { Fund } from "./valuation";
import { phaseInputs, peObservations } from "./phase-data";
import { historicalPe } from "./lifecycle";

type Row = Record<string, unknown>;

// --- Helfer, exakt aus roic.py ---------------------------------------------

/** roic liefert je Endpunkt Liste oder Objekt - erste Zeile holen. */
export function first(data: unknown): Row | null {
  if (Array.isArray(data)) return (data[0] as Row) ?? null;
  if (data && typeof data === "object") {
    for (const k of ["data", "results", "rows"]) {
      const v = (data as Row)[k];
      if (Array.isArray(v)) return (v[0] as Row) ?? null;
    }
    return (data as Row) ?? null;
  }
  return null;
}

function num(x: unknown): number | null {
  if (x === null || x === undefined) return null;
  if (typeof x === "string" && !x.trim()) return null;
  const v = typeof x === "number" ? x : parseFloat(x as string);
  return Number.isFinite(v) ? v : null;
}

/** Prozentwert der Ratio-Endpunkte -> Dezimalbruch (12.5 -> 0.125). */
function pct(x: unknown): number | null {
  const v = num(x);
  return v !== null ? v / 100.0 : null;
}

/** Erster vorhandener Schluessel; prueft auch camelCase. */
function gval(d: Row | null | undefined, ...keys: string[]): unknown {
  if (!d) return null;
  for (const k of keys) {
    if (k in d && d[k] !== null && d[k] !== undefined) return d[k];
    const camel = k.split("_").map((w, i) => i ? w.charAt(0).toUpperCase() + w.slice(1) : w).join("");
    if (camel in d && d[camel] !== null && d[camel] !== undefined) return d[camel];
  }
  return null;
}

/** Umsatz einer Abschlusszeile. */
function yr(inc: Row | null): number | null {
  return num(gval(inc, "is_sales_revenue_turnover", "is_sales_and_services_revenues"));
}

// --- Rohantworten, wie der Worker sie liefert ------------------------------
export interface RoicRaw {
  fundamental_supplement?: unknown;
  rates?: unknown;              // cf_rates.json (Zins je Währung), geprüft in valuation.ts riskFree
  resolved_symbol?: string;
  supplement_status?: string;
  profile?: unknown;          // company/profile/{sym}
  quote?: unknown;            // stock-prices/latest/{sym} - der aktuelle Kurs
  enterprise_value?: unknown; // fundamental/enterprise-value/{sym}
  ratios?: unknown;           // fundamental/ratios/profitability/{sym}
  multiples?: unknown;        // fundamental/multiples/{sym}
  income?: unknown[];         // fundamental/income-statement/{sym}?limit=3
  balance?: unknown;          // fundamental/balance-sheet/{sym}
  liquidity?: unknown;        // fundamental/ratios/liquidity/{sym}
  cashflow?: unknown;         // fundamental/cash-flow/{sym}
  price_target?: unknown;     // Finnhub stock/price-target
  fmp_target?: unknown;       // FMP price-target-consensus (Rueckfall)
  recommendation?: unknown;   // Finnhub stock/recommendation
  metric?: unknown;           // Finnhub stock/metric?metric=all (52w-Band)
  earnings_surprise?: unknown; // Finnhub stock/earnings (Schaetzung vs Ist)
  _yahoo_52w_high?: number;    // Yahoo-Fallback, wenn roic/Finnhub leer
  _yahoo_52w_low?: number;
}

/**
 * bundleLight - 5 Rohantworten -> Fund. 1:1 aus roic.bundle_light.
 * Enthaelt Stammdaten, Groesse, Margen, Renditen, Umsatz, Multiples und
 * Wachstum aus zwei Geschaeftsjahren.
 */
// Boerse (aus dem roic-Symbol TSE:7269 / SIX:NESN) -> Handelswaehrung.
// Verhindert, dass ein Yen-Kurs (1728) faelschlich als EUR angezeigt wird.
const BOERSE_WAEHRUNG: Record<string, string> = {
  NASDAQ: "USD", NYSE: "USD", AMEX: "USD", ARCA: "USD", BATS: "USD", OTC: "USD",
  TSE: "JPY", JPX: "JPY", TYO: "JPY",
  SIX: "CHF", SWX: "CHF",
  LSE: "GBP", LON: "GBP",
  XETR: "EUR", FRA: "EUR", ETR: "EUR", GER: "EUR",
  EPA: "EUR", PAR: "EUR", AMS: "EUR", EBR: "EUR", MIL: "EUR", BME: "EUR",
  MCE: "EUR", VIE: "EUR", ELI: "EUR", HEL: "EUR", MUN: "EUR",
  STO: "SEK", OSL: "NOK", CPH: "DKK", WSE: "PLN", WAR: "PLN",
  TSX: "CAD", TSXV: "CAD", ASX: "AUD", HKEX: "HKD", HKG: "HKD",
};

function waehrungAusSymbol(sym: string | null | undefined): string | null {
  if (!sym || !sym.includes(":")) return null;
  const boerse = sym.split(":")[0].toUpperCase();
  return BOERSE_WAEHRUNG[boerse] ?? null;
}

const rowsOf = (r: unknown): Row[] => {
  if (Array.isArray(r)) return r as Row[];
  if (r && typeof r === "object") {
    const d = (r as Row).data ?? (r as Row).results;
    if (Array.isArray(d)) return d as Row[];
  }
  return [];
};
/** Felder, die aus ROIC-Mehrjahresblöcken abgeleitet werden (seit 17.11.2026 eine Funktion für Einzelanalyse und
 *  Screener): EV-Reihe (3 Jahre) → reihe_umsatz/ebitda/fcf, umsatz_3j; Multiples (5 Jahre) → pe_history und KGV-Band;
 *  GuV/Cashflow (3 Jahre) → phase_history, capital_return_period. Fehlt ein Block, entsteht das Feld nicht. */
export const ROIC_RAW_METHOD = 'roic_raw_blocks_v1';
export const HISTORY_FIELDS = ['reihe_umsatz','reihe_ebitda','reihe_fcf','umsatz_3j','jahresreihe','jahresreihe_status','jahresreihe_hinweis','pe_history','pe_hist_min','pe_hist_max','pe_hist_median','phase_history','capital_return_period','fcf_investitionen','revenue_history','gross_margin_history','ebitda_operativ_reihe','ebitda_ohne_abschreibung','guv_jahr'] as const;
/** Stichtag einer ROIC-Zeile (period_end_date), für den Periodenabgleich mit dem Jahresabschluss der Ergänzungsdatei. */
function endeVon(z: Row | null | undefined): string | null { const v = String(gval(z, "period_end_date") ?? ""); return /^\d{4}-\d{2}-\d{2}/.test(v) ? v.slice(0, 10) : null; }

/** Investitionsnachweis für den gemeldeten freien Cashflow (fcf_capex_nachweis_v1, seit 14.12.2026, Entscheidung des Nutzers).
 *  ROIC rechnet cf_free_cash_flow = operativer Cashflow − Investitionen. Fehlen die Investitionsfelder (KION: Auszahlungen nur
 *  unter „sonstige Investitionen“), ist der FCF gleich dem operativen Cashflow und der FCFF (ttm_free_cash_flow_firm) enthält
 *  keinen Capex-Abzug (KION 1,36 Mrd € statt eigenem FCF 0,71 Mrd €). Messung 14.12.: 316 von 1.334 Titeln mit FCF = OCF,
 *  7 davon mit DCF auf gemeldeter Basis. Nachweis gilt, wenn die Cashflow-Zeile desselben Stichtags wie die EV-Zeile ein
 *  Investitionsfeld meldet oder ihr FCF vom operativen Cashflow abweicht. Sonst bleibt der gemeldete FCF ungeprüft (valuation.ts,
 *  fcfBasis). Gewinn × geprüfte Cash-Conversion ist nicht betroffen: Sie verlangt ohnehin gemeldete Investitionen. */
export const FCF_CAPEX_METHOD = 'fcf_capex_nachweis_v1';
export const FCF_CAPEX_FELDER = ['cf_cap_expenditures','cf_capital_expenditures','cf_purchase_of_fixed_prod_assets','cf_acquis_fxd_and_intang_detailed','cf_chg_in_fxd_and_intang_ast_detailed','cf_acquisition_of_intang_assets'] as const;
/** Gleichheit von FCF und operativem Cashflow: Abstand höchstens 0,1 % (mindestens 1 Einheit). */
export const FCF_CAPEX_GLEICH = 0.001;
export type FcfInvestitionen = { method: string; nachweis: boolean; grund: string | null; ende: string | null };
export function fcfInvestitionsnachweis(cashflow: unknown, evZeile: Row | null | undefined): FcfInvestitionen {
  const offen = (grund: string, ende: string | null = null): FcfInvestitionen => ({ method: FCF_CAPEX_METHOD, nachweis: false, grund, ende });
  // Zuordnung über den Stichtag, ohne Stichtag über das Geschäftsjahr (ROIC liefert beide; die EV-Zeile hat bisher immer ein Datum).
  const jahr = num(gval(evZeile, "fiscal_year")), ende = endeVon(evZeile) ?? (jahr !== null ? `Geschäftsjahr ${jahr}` : null);
  if (!evZeile || !ende) return offen('Stichtag des gemeldeten freien Cashflows fehlt');
  const passt = (r: Row) => endeVon(evZeile) ? endeVon(r) === endeVon(evZeile) : num(gval(r, "fiscal_year")) === jahr;
  const z = rowsOf(cashflow).find((r) => passt(r) && String(gval(r, "period_type") ?? "annual") === "annual");
  if (!z) return offen(`Cashflow-Rechnung zum Stichtag ${ende} fehlt; Investitionen nicht prüfbar`, ende);
  if (FCF_CAPEX_FELDER.some((k) => num(z[k]) !== null)) return { method: FCF_CAPEX_METHOD, nachweis: true, grund: null, ende };
  const fcf = num(z.cf_free_cash_flow), ocf = num(z.cf_cash_from_oper);
  if (fcf === null || ocf === null) return offen(`Freier oder operativer Cashflow zum Stichtag ${ende} fehlt; Investitionen nicht prüfbar`, ende);
  if (Math.abs(fcf - ocf) <= Math.max(1, Math.abs(ocf) * FCF_CAPEX_GLEICH))
    return offen(`Freier Cashflow ohne Investitionsabzug: Quelle meldet keine Investitionen, FCF = operativer Cashflow (${ende})`, ende);
  return { method: FCF_CAPEX_METHOD, nachweis: true, grund: null, ende };
}
export function historyFromRoicRaw(raw: Pick<RoicRaw, 'enterprise_value'|'multiples'|'income'|'cashflow'>): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  // Mehrjahresreihen fuer die Saeulendiagramme (Umsatz/EBITDA/FCF): enterprise_value liefert 5 Jahre, neuestes zuerst;
  // die letzten 3, aeltestes zuerst fuer die Achse.
  const evAlle = rowsOf(raw.enterprise_value);
  // Anzeige (seit 20.11.2026): alle Geschäftsjahre des EV-Blocks, ältestes zuerst, je Jahr eine Zeile (nur Jahreszeilen,
  // gleiche Währung wie die jüngste Zeile). Nur für die Kennzahlen-Tabelle; Rechnungen lesen weiter reihe_* (3 Jahre).
  const jahre = new Map<number, Record<string, unknown>>();
  const wcur = gval(evAlle[0], "currency");
  for (const z of evAlle) {
    const j = num(gval(z, "fiscal_year")), pt = String(gval(z, "period_type") ?? "annual");
    if (j === null || pt !== "annual" || jahre.has(j) || (wcur && gval(z, "currency") && gval(z, "currency") !== wcur)) continue;
    jahre.set(j, { jahr: j, ende: endeVon(z), waehrung: typeof wcur === "string" ? wcur : null, umsatz: num(gval(z, "ttm_net_sales")), ebitda: num(gval(z, "ttm_ebitda")), fcf: num(gval(z, "ttm_free_cash_flow_firm")) });
  }
  const jr = [...jahre.values()].sort((a, b) => (a.jahr as number) - (b.jahr as number));
  if (jr.length >= 2) out.jahresreihe = jr;
  else out.jahresreihe_status = jr.length ? 'ROIC liefert nur ein Geschäftsjahr' : 'ROIC liefert keine Jahreswerte (EV-Block leer)';
  if (evAlle.length >= 2) {
    const drei = evAlle.slice(0, 3).reverse();
    out.reihe_umsatz = drei.map((z) => ({ jahr: num(gval(z, "fiscal_year")), wert: num(gval(z, "ttm_net_sales")), ende: endeVon(z) }));
    out.reihe_ebitda = drei.map((z) => ({ jahr: num(gval(z, "fiscal_year")), wert: num(gval(z, "ttm_ebitda")), ende: endeVon(z) }));
    out.reihe_fcf = drei.map((z) => ({ jahr: num(gval(z, "fiscal_year")), wert: num(gval(z, "ttm_free_cash_flow_firm")), ende: endeVon(z) }));
    const u0 = num(gval(drei[0], "ttm_net_sales")), uN = num(gval(drei[drei.length-1], "ttm_net_sales"));
    if (u0 && uN && u0 > 0) out.umsatz_3j = uN / u0 - 1;
  }
  // Jahresreihen fuer das Risiko-Konstrukt (neueste zuerst). Fehlende Werte werden ausgelassen, nie null gesetzt.
  // Seit 23.12.2026 hier statt nur in bundleLight (P54, eigener Fehler aus P22): Im Scanner fehlten beide Reihen, der
  // Vorwärtstest des Risikoscores füllte beim Wettbewerbsblock deshalb höchstens 5 von 15 Punkten.
  const annual = rowsOf(raw.income).map(r => ({
    period: String(gval(r, "period_end_date", "date") ?? "").slice(0, 10),
    revenue: yr(r), gross: num(gval(r, "is_gross_profit")),
    currency: (gval(r, "currency", "reporting_currency") as string | undefined) ?? null,
  })).filter(a => /^\d{4}-\d{2}-\d{2}$/.test(a.period) && a.revenue !== null && a.revenue > 0);
  out.revenue_history = annual.map(a => ({ period: a.period, value: a.revenue, currency: a.currency }));
  out.gross_margin_history = annual.filter(a => a.gross !== null)
    .map(a => ({ period: a.period, value: (a.gross as number) / (a.revenue as number), currency: a.currency }));
  // Jüngste Gewinnrechnung für den Einmalgewinn im Jahresabschluss (einmalgewinn_jahr_v1, seit 01.01.2027, P123), Berichtswährung.
  { const z = rowsOf(raw.income)[0], ende = endeVon(z), w = gval(z, "currency", "reporting_currency");
    if (z && ende && typeof w === "string" && String(gval(z, "period_type") ?? "annual") === "annual") out.guv_jahr = { ende, waehrung: w, umsatz: yr(z), ebit: num(gval(z, "is_oper_income")), gewinn: num(gval(z, "is_net_income")),
      vor_steuern: num(gval(z, "is_pretax_income")), steuern: num(gval(z, "is_inc_tax_exp")), sonstiges: num(gval(z, "is_other_nonop_income_loss")), aufgegeben: num(gval(z, "is_discontinued_operations")) }; }
  // KGV-Band aus 5 Jahren multiples (fuer die Bewertungshistorie und das 12M-Ziel)
  const peHistory = peObservations(rowsOf(raw.multiples));
  out.pe_history = peHistory;
  const peSummary = historicalPe({pe_history: peHistory});
  if (peHistory.length >= 3) {
    out.pe_hist_min = Math.min(...peHistory.map(p => p.value));
    out.pe_hist_max = Math.max(...peHistory.map(p => p.value));
    out.pe_hist_median = peSummary.median;
  }
  Object.assign(out, phaseInputs(raw as RoicRaw));
  // Operatives Ergebnis und Abschreibungen je Jahr (ebitda_operativ_v1, seit 25.12.2026, P71).
  out.ebitda_operativ_reihe = operativReihe(raw.income, raw.cashflow);
  // Abschluss ohne ausgewiesene Abschreibung (ebitda_ohne_abschreibung_v1, seit 25.12.2026, P75), nur Hinweis.
  { const x = ebitdaOhneAbschreibung(raw.income, raw.cashflow); if (x) out.ebitda_ohne_abschreibung = x; }
  // Investitionsnachweis für den gemeldeten FCF (fcf_capex_nachweis_v1): dieselbe EV-Zeile wie free_cashflow in bundleLight.
  out.fcf_investitionen = fcfInvestitionsnachweis(raw.cashflow, evAlle[0]);
  return out;
}

export function bundleLight(raw: RoicRaw): Fund & Record<string, unknown> {
  raw = normalizeFinancialRows(raw) as RoicRaw;
  // ROIC-Abschluss für ein Geschäftsjahr, das Yahoo nicht liefert (roic_abschluss_v1, P36): geprüft an die Stelle des Vorjahres.
  raw = { ...raw, fundamental_supplement: gesamtzahlStichtag(mitRoicAbschluss(raw.fundamental_supplement) as Row | null) };
  raw = jahrestauschRoic(raw, jahrestauschBeleg((raw as Row).fundamental_supplement as Row | null));
  // Investitionen aus dem Geschäftsbericht (capex_bericht_v1, P109): vor allen Feldern, die aus den Rohzeilen entstehen.
  const berichtIsin = gval(first(raw.profile), "isin"); raw = capexBerichtRoic(raw, berichtIsin);
  // Aktienzahl einer Zweitnotierung oder zweiten Gattung (konzernaktien_hk_v1, P134 und P135): vor allen Werten je Aktie.
  const ka = konzernaktien(raw.multiples, raw.fundamental_supplement as Row | null, raw.resolved_symbol, gval(first(raw.profile), "primary_symbol")); raw = konzernaktienRoic(raw, ka);
  raw = { ...raw, fundamental_supplement: konzernaktienQuartale(raw.fundamental_supplement as Row | null, ka) };
  const prof = first(raw.profile);
  const quote = first(raw.quote);
  const ev = first(raw.enterprise_value);
  const rp = first(raw.ratios);
  const lq = first(raw.liquidity);
  const mu = first(raw.multiples);
  // income kann {data:[...]}, {results:[...]} oder direkt ein Array sein.
  let inc: Row[] = [];
  const incRaw = raw.income;
  if (Array.isArray(incRaw)) inc = incRaw as Row[];
  else if (incRaw && typeof incRaw === "object") {
    const d = (incRaw as Row).data ?? (incRaw as Row).results ?? (incRaw as Row).rows;
    if (Array.isArray(d)) inc = d as Row[];
  }

  const out: Record<string, unknown> = {
    _src: "roic_light",
    risk_financial: financialRiskInput(raw as unknown as Record<string,any>),
    name: gval(prof, "name", "company_name"),
    isin: gval(prof, "isin"),
    cik: gval(prof,"cik"),
    sub_industry: gval(prof,"sub_industry","subIndustry"),
    sector: gval(prof, "sector"),
    industry: gval(prof, "industry"),
    country: gval(prof, "country_code"),
    // Handelswährung zuerst aus der Kurszeile (wie die Pipeline, roic.bundle_light; seit 16.11.2026). Das Profil führt
    // bei einigen Euronext-/Warschau-Titeln eine andere Währung; die App sperrte dann L'Oréal, AB InBev, Umicore u. a.
    currency: (gval(quote, "currency") as string | null)
              || (gval(prof, "trading_currency", "currency") as string | null)
              || waehrungAusSymbol(gval(ev, "symbol") as string ?? gval(prof, "symbol") as string)
              || waehrungAusSymbol(gval(quote, "symbol") as string),
    price: num(gval(quote, "close", "adj_close")) ?? num(gval(prof, "price")),
    market_cap: num(gval(ev, "market_cap")),
    enterprise_value: num(gval(ev, "enterprise_value")),
    total_debt: num(gval(ev, "short_and_long_term_debt")),
    cash: num(gval(ev, "bs_cash_near_cash_item")),
    revenue: num(gval(ev, "ttm_net_sales")),
    ebitda: num(gval(ev, "ttm_ebitda")),
    ebit: num(gval(ev, "ttm_oper_inc")),
    free_cashflow: num(gval(ev, "ttm_free_cash_flow_firm")),
    gross_margin: pct(gval(rp, "gross_margin")),
    operating_margin: pct(gval(rp, "oper_margin")),
    profit_margin: pct(gval(rp, "profit_margin")),
    ebitda_margin: pct(gval(rp, "ebitda_margin")),
    roe: pct(gval(rp, "return_com_eqy")),
    roa: pct(gval(rp, "return_on_asset")),
    roic: pct(gval(rp, "return_on_inv_capital")),
  };

  if (ka) out.konzernaktien = ka;
  const bw = boersenwechselPruefen((raw as Row).fundament_notierung, raw.resolved_symbol, out.isin); if (bw) out.fundament_notierung = bw;

  // net_debt aus total_debt - cash (in valuation.ts gebraucht)
  const td = out.total_debt as number | null, cash = out.cash as number | null;
  if (td !== null && cash !== null) out.net_debt = td - cash;
  // ROIC-Bilanzfeld net_debt des jüngsten Geschäftsjahres, wie es die Pipeline in den Screener schreibt (roic.py: balance-sheet,
  // annual). Nur für die Quellenprüfung nettoschulden_pruefung_v1 (Regel A); die Bewertung rechnet weiter mit Schulden − Kasse.
  // Seit 13.12.2026: vorher verglich die Einzelanalyse den Abschluss mit Schulden − Kasse aus dem EV-Block, Regel A griff dort nicht.
  const bilanz = (Array.isArray(raw.balance) ? raw.balance : ((raw.balance as Row | null)?.data ?? (raw.balance as Row | null)?.results ?? [])) as Row[];
  const bilanzNeu = bilanz.filter((z) => endeVon(z)).sort((a, b) => String(endeVon(b)).localeCompare(String(endeVon(a))))[0] ?? null;
  out._roic_bilanz_net_debt = bilanzNeu ? num(gval(bilanzNeu, "net_debt")) : null;

  // Buchwert je Aktie (seit 23.12.2026, P54): Eigenkapital ÷ Aktienzahl derselben Jahresbilanz, wie die Pipeline (roic.py). Vorher
  // fehlte er in der App, wenn keine Ergänzungsdatei griff (208 Titel am 20.12.), und die Live-Rechnung wich vom Scanner ab.
  const ek = bilanzNeu ? num(gval(bilanzNeu, "bs_total_equity")) : null, bilanzAktien = bilanzNeu ? num(gval(bilanzNeu, "bs_sh_out")) : null;
  if (ek && bilanzAktien && bilanzAktien > 0) out.book_value_ps = ek / bilanzAktien;

  // shares_out: bevorzugt die echte Aktienzahl aus den multiples (bs_sh_out),
  // sonst aus market_cap/price ableiten. bs_sh_out ist genauer als der
  // Quotient (der die diluted shares verfehlt).
  const shOut = num(gval(mu, "bs_sh_out", "shares_out"));
  if (shOut && shOut > 0) {
    out.shares_out = shOut;
  } else {
    const mc = out.market_cap as number | null, pr = out.price as number | null;
    if (mc && pr && pr > 0) out.shares_out = mc / pr;
  }

  // Historienfelder (Reihen, KGV-Band, Gewinnhistorie, Ausschüttungsperiode) aus denselben Rohblöcken wie der Screener.
  Object.assign(out, historyFromRoicRaw(raw));
  out.ticker = gval(prof, 'symbol', 'ticker') ?? gval(quote, 'symbol') ?? gval(ev, 'symbol');
  // Aufgerufene Notierung (z. B. TSE:6526), seit 28.11.2026 für den Abgleich mit der Scannerzeile; der ROIC-Ticker kann anders lauten.
  out._listing_symbol = typeof raw.resolved_symbol === 'string' && raw.resolved_symbol.includes(':') ? raw.resolved_symbol.toUpperCase() : null;
  out.dividend_yield = num(gval(prof, 'dividend_yield'));

  if (mu) {
    out.pe_trailing = num(gval(mu, "pe_ratio"));
    out.ps = num(gval(mu, "pr_to_sales_ratio"));
    out.pb = num(gval(mu, "pr_to_book_ratio"));
    out.ev_ebitda = num(gval(mu, "ev_to_ttm_ebitda"));
  }

  if (inc.length >= 2) {
    const r0 = yr(inc[0]), r1 = yr(inc[1]);
    if (r0 && r1 && r1 > 0) out.revenue_growth = r0 / r1 - 1.0;
    const e0 = num(gval(inc[0], "diluted_eps", "eps"));
    const e1 = num(gval(inc[1], "diluted_eps", "eps"));
    if (e0 !== null && e1 && e1 > 0) {
      const eg = e0 / e1 - 1.0;
      if (eg > -0.95 && eg < 10.0) out.earnings_growth = eg;
    }
    if (out.eps_trailing === undefined && e0 !== null) {
      out.eps_trailing = e0;
      const period = gval(inc[0], 'period_end_date', 'fiscal_year') ?? 'Stichtag fehlt';
      out.eps_trailing_basis = `letztes Geschäftsjahr (${String(period).slice(0,10)}), kein TTM`;
      const reporting = gval(inc[0], 'currency', 'reporting_currency');
      out.eps_trailing_comparable = !!reporting && reporting === out.currency;
    }
  }

  // net_debt_ebitda ableiten (health-Score)
  const nd = out.net_debt as number | null, eb = out.ebitda as number | null;
  if (nd !== null && eb && eb > 0) out.net_debt_ebitda = nd / eb;

  // Liquiditaet: current_ratio + quick_ratio (roic-Endpunkt ratios/liquidity).
  if (lq) {
    const cr = num(gval(lq, "cur_ratio", "current_ratio"));
    if (cr !== null) out.current_ratio = cr;
    const qr = num(gval(lq, "quick_ratio"));
    if (qr !== null) out.quick_ratio = qr;
  }

  // Analysten-Kursziel (Finnhub) - fuer fairValue-Anker, Quantum, 12M-Ziel.
  const pt = first(raw.price_target);
  if (pt) {
    const tm = num(gval(pt, "targetMean", "target_mean"));
    if (tm && tm > 0) out.target_mean = tm;
  }
  // Rueckfall: FMP price-target-consensus (Finnhub liefert oft null)
  if (!out.target_mean) {
    const fmpt = first(raw.fmp_target);
    if (fmpt) {
      const tm = num(gval(fmpt, "targetConsensus", "targetMedian", "targetMean"));
      if (tm && tm > 0) out.target_mean = tm;
    }
  }
  // Analystenempfehlungen (Finnhub, neueste Zeile) -> buy/hold/sell fuer Quantum
  const recArr = Array.isArray(raw.recommendation) ? raw.recommendation as Row[] : [];
  if (recArr.length) {
    const r0 = recArr[0];
    const buy = (num(gval(r0, "strongBuy")) ?? 0) + (num(gval(r0, "buy")) ?? 0);
    const hold = num(gval(r0, "hold")) ?? 0;
    const sell = (num(gval(r0, "sell")) ?? 0) + (num(gval(r0, "strongSell")) ?? 0);
    out.analyst_buy = buy; out.analyst_hold = hold; out.analyst_sell = sell;
    out.analyst_count = buy + hold + sell;
  }

  // hist_pe_median NICHT aus dem heutigen KGV erfinden - das verzerrt den
  // Fair Value (falsche Methode im Mix). Fehlt echte KGV-Historie, bleibt es
  // leer, genau wie in Pythons Light-Pfad. Nur fuers 12M-Kursziel brauchen
  // wir eine KGV-Basis; das setzt das Frontend separat mit dem heutigen KGV,
  // klar als Naeherung markiert.

  // 52-Wochen-Band (Finnhub-Metriken) -> Momentum-Score. Ohne diese Felder
  // faellt Momentum auf 50 (neutral) statt den echten Wert zu zeigen.
  const metricObj = raw.metric && typeof raw.metric === "object"
    ? ((raw.metric as Row).metric as Row) ?? (raw.metric as Row) : null;
  if (metricObj) {
    const hi = num(gval(metricObj, "52WeekHigh"));
    const lo = num(gval(metricObj, "52WeekLow"));
    if (hi) out["52w_high"] = hi;
    if (lo) out["52w_low"] = lo;
    // Forward-EPS kommt nur noch aus dem geprüften Konsens (applyForwardEstimate), nicht aus epsForward ohne Horizont.
  }

  // Earnings-Surprise: schlaegt die Firma regelmaessig ihre Schaetzungen?
  // Die einzige Forward-naheliegende Quelle, die der Tarif hergibt. Aus den
  // letzten Quartalen den Median-Surprise (%) - positiv = uebertrifft meist.
  const surpArr = Array.isArray(raw.earnings_surprise)
    ? raw.earnings_surprise as Row[] : [];
  if (surpArr.length >= 2) {
    const sp = surpArr
      .map((q) => num(gval(q, "surprisePercent")))
      .filter((v): v is number => v !== null && isFinite(v))
      .slice(0, 8);
    if (sp.length >= 2) {
      const sortiert = [...sp].sort((a, b) => a - b);
      out.surprise_median = sortiert[Math.floor(sortiert.length / 2)];
      // Trefferquote: Anteil der Quartale ueber Schaetzung
      out.surprise_beat_quote = sp.filter((x) => x > 0).length / sp.length;
      out.surprise_n = sp.length;
    }
  }

  // Yahoo-52w-Band als Fallback (wenn roic/Finnhub keins hatten)
  if (!out["52w_high"] && raw._yahoo_52w_high) out["52w_high"] = raw._yahoo_52w_high;
  if (!out["52w_low"] && raw._yahoo_52w_low) out["52w_low"] = raw._yahoo_52w_low;

  // Keine mechanische Fortschreibung als Prognose mehr (seit 14.11.2026): fehlt ein geprüfter Konsens, bleibt eps_forward offen.

  // Rohreihen fuer die Forensik (scores.ts): income+balance+cashflow je Jahr
  // gemischt, damit piotroskiF/altmanZ/beneishM ihre Felder finden.
  const listOf = (r: unknown): Row[] => {
    if (Array.isArray(r)) return r as Row[];
    if (r && typeof r === "object") {
      const d = (r as Row).data ?? (r as Row).results;
      if (Array.isArray(d)) return d as Row[];
    }
    return [];
  };
  const incL = listOf(raw.income), balL = listOf(raw.balance), cfL = listOf(raw.cashflow);

  // Finanzlage-Kennzahlen aus dem aktuellen Jahr (balance + income + cashflow).
  const bal0 = balL[0] ?? {}, inc0 = incL[0] ?? {}, cf0 = cfL[0] ?? {};
  const totAsset = num(gval(bal0, "bs_tot_asset", "total_assets"));
  const totLiab = num(gval(bal0, "bs_tot_liab", "total_liabilities"));
  const curLiab = num(gval(bal0, "bs_cur_liab"));
  const curAsset = num(gval(bal0, "bs_cur_asset_report", "bs_cur_asset"));
  const cashBs = num(gval(bal0, "bs_cash_near_cash_item")) ?? (out.cash as number | null);
  const receivables = num(gval(bal0, "bs_accounts_receivable"));
  const ltDebt = num(gval(bal0, "bs_lt_borrow"));
  const netInc = num(gval(inc0, "is_net_income", "net_income")) ?? (out.net_income as number | null);
  const rev0 = num(gval(inc0, "is_sales_revenue_turnover")) ?? (out.revenue as number | null);
  const operInc = num(gval(inc0, "is_oper_income")) ?? (out.ebit as number | null);
  const operCf = num(gval(cf0, "cf_cash_from_oper"));
  const eigenkapital = totAsset !== null && totLiab !== null ? totAsset - totLiab : null;
  const totDebt = out.total_debt as number | null;

  const fl: Record<string, number | null> = {};
  if (netInc !== null && rev0 && rev0 > 0) fl.profit_margin = netInc / rev0;
  if (out.ebitda && rev0 && rev0 > 0) fl.ebitda_margin = (out.ebitda as number) / rev0;
  if (operInc !== null && eigenkapital !== null && totDebt !== null && (eigenkapital + totDebt) > 0)
    fl.roic = (operInc * 0.79) / (eigenkapital + totDebt);
  if (totDebt !== null && eigenkapital && eigenkapital > 0) fl.debt_to_equity = totDebt / eigenkapital;
  if (totDebt !== null && totAsset && totAsset > 0) fl.debt_to_capital = totDebt / totAsset;
  if (totDebt !== null && operInc && operInc > 0) fl.debt_to_ebit = totDebt / operInc;
  if (ltDebt !== null && totAsset && totAsset > 0) fl.lt_debt_assets = ltDebt / totAsset;
  if (cashBs !== null && curLiab && curLiab > 0) fl.cash_ratio = cashBs / curLiab;
  if (operCf !== null && totLiab && totLiab > 0) fl.cf_to_liab = operCf / totLiab;
  if (receivables !== null && rev0 && rev0 > 0) fl.dso = receivables / rev0 * 365;
  // current/quick haben wir schon aus liquidity; sonst aus Bilanz
  if (!out.current_ratio && curAsset !== null && curLiab && curLiab > 0) fl.current_ratio = curAsset / curLiab;
  out._finanzlage = fl;
  if (incL.length && balL.length) {
    const merge = (i: number): Row => ({ ...(balL[i] ?? {}), ...(cfL[i] ?? {}), ...(incL[i] ?? {}) });
    out._forensik_akt = merge(0);
    out._forensik_vorjahr = merge(1);
  }

  ebitdaOperativVorbereiten(out);
  // FCFF mit Yahoo-Investitionen, wenn ROIC sie nicht oder falsch abzieht (fcff_abgleich_v1, P107), nur bei gleicher Notierung.
  { const sup = raw.fundamental_supplement as Record<string, any> | null;
    const hist = sup && sup.schema === 1 && sup.symbol === raw.resolved_symbol ? capexBerichtReihe(sup.cash_history, berichtIsin) : null;
    fcffAbgleichVorbereiten(out, raw, hist);
    // FCFF bei Verlust oder Steuerertrag, wenn ROIC keinen liefert (fcff_abgeleitet_v1, P109).
    fcffAbleitenVorbereiten(out, raw, hist); }
  applySupplement(out, raw);
  // Yahoo-Cashflow-Historie für den Cash-Conversion-Ersatz (evaluation.ts), nur bei gleicher Notierung.
  { const sup = raw.fundamental_supplement as Record<string, any> | null;
    if (sup && sup.schema === 1 && sup.symbol === raw.resolved_symbol && sup.cash_history) out._fundamental_cash_history = capexBerichtReihe(sup.cash_history, berichtIsin);
    // Bewertung je Aktie (seit 26.11.2026): Jahre, Konsens und Aktienbasis derselben Notierung für kennzahlen-je-aktie.ts.
    if (sup && sup.schema === 1 && sup.symbol === raw.resolved_symbol) out._je_aktie_quelle = { per_share: sup.per_share ?? null, estimates: schaetzungGeprueft(sup, 'estimates'), share_basis: sup.share_basis ?? null,
      // Splits für die Prüfung des EPS aus EDINET (eps_edinet_jahr_v1, seit 01.01.2027, P109).
      splits: sup.splits ?? null,
      // Eigene Schätzung (seit 28.11.2026): Jahresabschluss und Umsatzkonsens derselben Notierung, geprüft in eigene-schaetzung.ts.
      annual: sup.annual ?? null, revenue_estimates: schaetzungGeprueft(sup, 'revenue_estimates'),
      // Stichtag eines verworfenen Jahresblocks (seit 19.12.2026, annual_overdue_120d_v2), geprüft in abschluss-frist.ts.
      annual_diagnostics: sup.annual_diagnostics ?? null,
      // Marktreaktion auf Zahlen (seit 29.11.2026), geprüft in marktreaktion.ts.
      marktreaktion: sup.marktreaktion ?? null,
      // Eigene Schätzung je Quartal (seit 30.11.2026), geprüft in quartal-schaetzung.ts.
      quartal_konsens: sup.quartal_konsens ?? null, quartal_ist: sup.quartal_ist ?? null,
      // Laufendes Jahr „Ist + Rest“ (seit 22.12.2026, P28), geprüft in laufendes-jahr.ts: ROIC-Quartale und aktuelle Aktienzahl.
      symbol: sup.symbol, quartal_guv: sup.quartal_guv ?? null, aktien_aktuell: sup.market?.fields?.shares_out ?? null }; }
  // ROIC-Beträge in der Berichtswährung → Handelswährung (EZB-Kurs der Ergänzungsdatei), vor Prognose und Prüfung.
  epsOhneAbschlussPruefen(out, raw.fundamental_supplement as Record<string, any> | null, Date.now(), typeof raw.resolved_symbol === 'string' ? raw.resolved_symbol : '');
  convertReportCurrency(out, (raw.fundamental_supplement as Record<string, any> | null)?.fx ?? null);
  normalizeMarketCap(out, raw.fundamental_supplement as Record<string, unknown> | null, Date.now(), typeof raw.resolved_symbol === 'string' ? raw.resolved_symbol : '');
  // Prognose-EPS nur als geprüfter 12-Monats-Konsens (ersetzt Finnhub-Wert und mechanische Fortschreibung).
  applyForwardEstimate(out, raw.fundamental_supplement as Record<string, unknown> | null, Date.now(), typeof raw.resolved_symbol === 'string' ? raw.resolved_symbol : '');
  // Analystenempfehlungen nur aus der geprüften Ergänzungsdatei (ersetzt Finnhub, gleiche Quelle wie der Screener).
  applyAnalystRatings(out, raw.fundamental_supplement as Record<string, unknown> | null, Date.now(), typeof raw.resolved_symbol === 'string' ? raw.resolved_symbol : '');
  // Gewinnüberraschungen nur aus der geprüften Ergänzungsdatei (ersetzt Finnhub, gleiche Quelle wie der Screener).
  applyEarningsSurprises(out, raw.fundamental_supplement as Record<string, unknown> | null, Date.now(), typeof raw.resolved_symbol === 'string' ? raw.resolved_symbol : '');
  // Zins je Währung für die Kapitalkosten; Prüfung beim Rechnen (riskFree).
  if (raw.rates && typeof raw.rates === "object") out._rates = raw.rates;
  out.valuation_data = valuationDataCheck(out, raw);
  const clean: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(out)) {
    if (v !== null || k === "_src") clean[k] = v;
  }
  return clean as Fund & Record<string, unknown>;
}

/**
 * jahresPaar - roic-Jahreslisten (income + balance + cashflow) -> {akt, vorjahr}
 * fuer die Forensik in scores.ts. Verschmilzt die drei Quellen je Jahr.
 * 1:1 aus roic.jahres_paar (die Kernidee: gleiches Jahr aus 3 Listen mischen).
 */
export function jahresPaar(
  inc: Row[], bal: Row[], cf: Row[],
): { akt: Row; vorjahr: Row } | null {
  if (!inc || inc.length < 2) return null;
  const merge = (i: number): Row => ({
    ...(bal[i] ?? {}), ...(cf[i] ?? {}), ...(inc[i] ?? {}),
  });
  return { akt: merge(0), vorjahr: merge(1) };
}

/** Die roic-Endpunkt-Pfade, die der Worker fuer bundleLight holen muss. */
export function lightEndpoints(sym: string): Partial<Record<keyof RoicRaw, string>> {
  return {
    profile: `company/profile/${sym}`,
    enterprise_value: `fundamental/enterprise-value/${sym}`,
    ratios: `fundamental/ratios/profitability/${sym}`,
    multiples: `fundamental/multiples/${sym}`,
    income: `fundamental/income-statement/${sym}?period_type=annual&limit=2`,
  };
}

// --- News + Earnings: Transformation der Rohantworten ----------------------
export interface NewsItem {
  datum: string; titel: string; quelle: string | null;
  url: string | null; text: string | null;
}
export function parseNews(raw: unknown): NewsItem[] {
  const reihen = Array.isArray(raw) ? raw
    : (raw && typeof raw === "object" ? ((raw as Row).data as unknown[]) : null) ?? [];
  const out: NewsItem[] = [];
  for (const z of reihen as Row[]) {
    if (!z || typeof z !== "object") continue;
    const url = gval(z, "url", "link", "article_url", "news_url", "source_url", "story_url", "href", "web_url");
    const titel = gval(z, "title", "headline", "heading");
    if (!titel) continue;
    out.push({
      datum: String(gval(z, "published_date", "date", "datetime", "published_at", "publishedDate") ?? "").slice(0, 19),
      titel: String(titel),
      quelle: (gval(z, "site", "source", "publisher", "provider") as string) ?? null,
      url: url ? String(url) : null,
      text: (gval(z, "text", "summary", "content", "description") as string) ?? null,
    });
  }
  return out;
}

export interface EarningsCall { jahr: number | null; quartal: number | null; datum: string; }
export function parseEarnings(raw: unknown): EarningsCall[] {
  let reihen: unknown = Array.isArray(raw) ? raw
    : (raw && typeof raw === "object" ? ((raw as Row).data ?? (raw as Row).earnings_calls) : null) ?? [];
  if (reihen && typeof reihen === "object" && !Array.isArray(reihen)) reihen = [reihen];
  const out: EarningsCall[] = [];
  for (const z of (reihen as Row[])) {
    if (!z || typeof z !== "object") continue;
    const j = num(gval(z, "fiscal_year", "year"));
    const q = num(gval(z, "fiscal_quarter", "quarter"));
    const datum = String(gval(z, "date") ?? "").slice(0, 10);
    if (!datum && !j) continue;
    out.push({ jahr: j ? Math.floor(j) : null, quartal: q ? Math.floor(q) : null, datum });
  }
  out.sort((a, b) => (b.datum || "").localeCompare(a.datum || ""));
  return out;
}

