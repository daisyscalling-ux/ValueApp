/**
 * bundle-fetch.ts - Rohdaten-Bundle einer Notierung, wie es /api/bundle liefert (seit 13.11.2026 als Modul, unveraendert).
 * Die App formt es mit bundleLight (src/lib/roic.ts) zum Fund. Die Pipeline nutzt eine identische Kopie, um denselben
 * Datenweg zu messen (ValueApp, bundle-compare). Abhaengigkeiten (Ergaenzungsdaten, Nachforderung) werden uebergeben.
 */
import {boersenwechselBeleg,frueherePaare,ohneZeilen,umschreiben} from '../src/lib/boersenwechsel';
export type BundleEnv={ROIC_API_KEY?:string;FINNHUB_API_KEY?:string;FMP_API_KEY?:string};
type Env=BundleEnv;
export const ROIC_BASE = "https://api.roic.ai/v3.0.0";
export type BundleDeps={prepared?:(sym:string)=>Promise<unknown>;requestSupplement?:(sym:string)=>Promise<unknown>};

/**
 * Notierung statt nacktem Kürzel (notierung_v1, seit 01.01.2027, P129, eigener Fehler): Finnhub, FMP und der Yahoo-Ersatzkurs wurden
 * nur mit dem Kürzel ohne Börse gefragt. In den USA gehört es oft einer anderen Firma: EURONEXT:MC (LVMH) lieferte Moelis,
 * XETR:ALV (Allianz) Autoliv, LSE:GSK den Dollarkurs aus New York.
 */
const US_BOERSEN = new Set(["NASDAQ", "NYSE", "NYSEAMERICAN", "AMEX", "NYSEARCA", "ARCA", "BATS", "CBOE", "OTC"]);
const YAHOO_ENDUNG: Record<string, [string, string[]]> = {
  XETR: [".DE", ["EUR"]], FRA: [".F", ["EUR"]], TSE: [".T", ["JPY"]], LSE: [".L", ["GBp", "GBX", "GBP", "USD", "EUR"]], MIL: [".MI", ["EUR"]], SIX: [".SW", ["CHF", "EUR", "USD"]],
  STO: [".ST", ["SEK", "EUR"]], BME: [".MC", ["EUR"]], OSL: [".OL", ["NOK"]], HEL: [".HE", ["EUR"]], CPH: [".CO", ["DKK"]], GPW: [".WA", ["PLN"]], VIE: [".VI", ["EUR"]], ATHEX: [".AT", ["EUR"]],
  HKEX: [".HK", ["HKD", "USD", "CNY"]], TSX: [".TO", ["CAD", "USD"]], ASX: [".AX", ["AUD"]],
};
const ENDUNGEN = /\.(DE|F|L|IL|PA|AS|BR|IR|LS|MI|MC|WA|AT|SW|VX|ST|HE|OL|CO|VI|T|HK|TO|AX|BK|KL|MU|BE|SG|DU|HM|HA|NS|BO)$/i;
/** Kürzel für Anbieter, die nur US-Kürzel eindeutig kennen (Finnhub, FMP); null bei jeder anderen Börse. */
export function usKuerzel(sym: string): string | null {
  const s = sym.trim(), i = s.indexOf(":");
  if (i < 0) return !s || ENDUNGEN.test(s) ? null : s;
  return US_BOERSEN.has(s.slice(0, i).toUpperCase()) ? s.slice(i + 1) || null : null;
}
/** Yahoo-Kürzel mit Börsenendung und erlaubten Währungen. Zuerst das geprüfte Kürzel der Ergänzungsdatei (nur dort ist bei Euronext
 *  die Stadt bekannt), sonst aus der Börse; nicht zuordenbar → null, nie geraten. */
export function yahooNotierung(sym: string, sup?: unknown): { kuerzel: string; waehrungen: string[] } | null {
  const s = sup as Record<string, any> | null | undefined, us = usKuerzel(sym), [ex, t] = sym.includes(":") ? [sym.slice(0, sym.indexOf(":")).toUpperCase(), sym.slice(sym.indexOf(":") + 1)] : ["", sym];
  if (s?.schema === 1 && s.symbol === sym && typeof s.yahoo_symbol === "string" && s.yahoo_symbol) {
    const w = s.market?.currency;
    return { kuerzel: s.yahoo_symbol, waehrungen: typeof w === "string" && w ? (w === "GBp" || w === "GBX" ? ["GBp", "GBX"] : [w]) : YAHOO_ENDUNG[ex]?.[1] ?? [us ? "USD" : "EUR"] };
  }
  if (us) return { kuerzel: us.replaceAll(".", "-"), waehrungen: ["USD"] };
  const e = YAHOO_ENDUNG[ex];
  if (!e || !t) return null;
  const name = ex === "LSE" ? t.replace(/\.+$/, "") : ["STO", "CPH", "HEL"].includes(ex) ? t.replace(/[_ ]([A-Z]|FI)$/, "-$1")
    : ex === "HKEX" ? t.replace(/^0+/, "").padStart(4, "0") : t; // Yahoo schreibt 0700.HK (hongkong_kuerzel_v1, P133)
  return { kuerzel: name + e[0], waehrungen: e[1] };
}
export const YAHOO_KURS_MAX_TAGE = 7;
/** Yahoo-Antwort nur bei gleichem Kürzel, passender Währung und Kurs von höchstens 7 Tagen; sonst Grund. */
export function yahooKursPruefen(meta: any, n: { kuerzel: string; waehrungen: string[] }, now = Date.now()): { kurs: Record<string, unknown> } | { grund: string } {
  if (!meta || !(typeof meta.regularMarketPrice === "number" && meta.regularMarketPrice > 0)) return { grund: `Yahoo nennt für ${n.kuerzel} keinen Kurs` };
  if (meta.symbol !== n.kuerzel) return { grund: `Yahoo antwortete mit ${String(meta.symbol ?? "unbekanntem Kürzel")} statt ${n.kuerzel}` };
  if (!n.waehrungen.includes(meta.currency)) return { grund: `Yahoo nennt ${n.kuerzel} in ${String(meta.currency ?? "unbekannter Währung")}, erwartet ${n.waehrungen.join(" oder ")}` };
  const zeit = Number(meta.regularMarketTime) * 1000;
  if (!Number.isFinite(zeit) || zeit <= 0 || zeit - now > 3600000 || now - zeit > YAHOO_KURS_MAX_TAGE * 86400000) return { grund: `Yahoo-Kurs für ${n.kuerzel} ohne aktuelles Datum` };
  return { kurs: { close: meta.regularMarketPrice, currency: meta.currency, date: new Date(zeit).toISOString().slice(0, 10) } };
}

export async function finnhub(path: string, sym: string, env: Env, extra = "", fetcher: typeof fetch = fetch): Promise<unknown> {
  if (!env.FINNHUB_API_KEY) return null;
  const basis = usKuerzel(sym);  // Finnhub kennt nur US-Kürzel eindeutig (notierung_v1)
  if (!basis) return null;
  try {
    const r = await fetcher(
      `https://finnhub.io/api/v1/${path}?symbol=${encodeURIComponent(basis)}${extra}&token=${env.FINNHUB_API_KEY}`, {signal:AbortSignal.timeout(10000)});
    return r.ok ? await r.json() : null;
  } catch { return null; }
}

export async function fmp(path: string, sym: string, env: Env, fetcher: typeof fetch = fetch): Promise<unknown> {
  if (!env.FMP_API_KEY) return null;
  const basis = usKuerzel(sym);
  if (!basis) return null;
  try {
    const r = await fetcher(
      `https://financialmodelingprep.com/stable/${path}?symbol=${encodeURIComponent(basis)}&apikey=${env.FMP_API_KEY}`, {signal:AbortSignal.timeout(10000)});
    return r.ok ? await r.json() : null;
  } catch { return null; }
}

/** Rohdaten zu einer bereits aufgeloesten Notierung (z. B. NASDAQ:AAPL). */
// Rendite 10-jähriger Staatsanleihen je Währung (Pipeline, seit 17.11.2026); geprüft in valuation.ts riskFree.
export const RATES_URL='https://raw.githubusercontent.com/daisyscalling-ux/ValueApp/main/value_radar/daten/cf_rates.json';
export async function fetchRates(fetcher: typeof fetch = fetch): Promise<unknown> {
  try { const r = await fetcher(RATES_URL, { signal: AbortSignal.timeout(8000), cf: { cacheTtl: 3600, cacheEverything: true } } as RequestInit); if (!r.ok) return null; const t = await r.text(); return t.length > 200000 ? null : JSON.parse(t); } catch { return null; }
}
export async function fetchRawBundle(sym: string, env: Env, deps: BundleDeps = {}, fetcher: typeof fetch = fetch): Promise<Record<string, unknown>> {
  const paths: Record<string, string> = {
    profile: `company/profile/${sym}`,
    quote: `stock-prices/latest/${sym}`,
    enterprise_value: `fundamental/enterprise-value/${sym}`,
    ratios: `fundamental/ratios/profitability/${sym}`,
    liquidity: `fundamental/ratios/liquidity/${sym}`,
    multiples: `fundamental/multiples/${sym}?period_type=annual&limit=5`,
    income: `fundamental/income-statement/${sym}?period_type=annual&limit=3`,
    balance: `fundamental/balance-sheet/${sym}?period_type=annual&limit=3`,
    cashflow: `fundamental/cash-flow/${sym}?period_type=annual&limit=3`,
  };
  const raw: Record<string, unknown> = {resolved_symbol:sym};
  const roic = async (p: string): Promise<any> => {
    try {
      const r = await fetcher(`${ROIC_BASE}/${p}`, { headers: { Authorization: `Bearer ${env.ROIC_API_KEY}` }, signal: AbortSignal.timeout(12000) });
      return r.ok ? await r.json() : null;
    } catch { return null; }
  };
  await Promise.all([
    (async () => { raw.fundamental_supplement = deps.prepared?await deps.prepared(sym):null; const saved=raw.fundamental_supplement as any; if(!saved || Date.now()-Date.parse(saved.retrieved_at)>86400000) raw.supplement_status=deps.requestSupplement?await deps.requestSupplement(sym):null; })(),
    ...Object.entries(paths).map(async ([key, p]) => { raw[key] = await roic(p); }),
    (async () => { raw.price_target = await finnhub("stock/price-target", sym, env, "", fetcher); })(),
    (async () => { raw.recommendation = await finnhub("stock/recommendation", sym, env, "", fetcher); })(),
    (async () => { raw.metric = await finnhub("stock/metric", sym, env, "&metric=all", fetcher); })(),
    (async () => { raw.earnings_surprise = await finnhub("stock/earnings", sym, env, "", fetcher); })(),
    (async () => { raw.fmp_target = await fmp("price-target-consensus", sym, env, fetcher); })(),
    (async () => { raw.rates = await fetchRates(fetcher); })(),
  ]);

  // Börsenwechsel (boersenwechsel_v1, P109): Abschlüsse der früheren Notierung, nur mit gleicher ISIN und CIK.
  if (ohneZeilen(raw.enterprise_value)) for (const alt of frueherePaare(sym)) {
    const [profil, kurs, ev] = await Promise.all([roic(`company/profile/${alt}`), roic(`stock-prices/latest/${alt}`), roic(`fundamental/enterprise-value/${alt}`)]);
    const w = boersenwechselBeleg(sym, alt, { profil: raw.profile, kurs: raw.quote }, { profil, kurs });
    if (!w || !ev || ohneZeilen(ev)) continue;
    raw.fundament_notierung = w; raw.enterprise_value = umschreiben(ev, w);
    await Promise.all(Object.entries(paths).filter(([k, p]) => k !== "enterprise_value" && p.startsWith("fundamental/") && ohneZeilen(raw[k]))
      .map(async ([k, p]) => { const d = await roic(p.replace(sym, alt)); if (d) raw[k] = umschreiben(d, w); }));
    break;
  }

  // Kurs-Fallback: hat roic keinen Kurs (quote+profile leer), aus Yahoo holen, seit 01.01.2027 mit Börse und Prüfung (notierung_v1).
  const hatKurs = (() => {
    const q = raw.quote as Record<string, unknown> | null;
    const q0 = Array.isArray(q) ? q[0] : q;
    if (q0 && (q0 as any).close) return true;
    const p = raw.profile as Record<string, unknown> | null;
    const p0 = p && (p as any).data ? (p as any).data[0] : p;
    return !!(p0 && (p0 as any).price);
  })();
  if (!hatKurs) {
    const n = yahooNotierung(sym, raw.fundamental_supplement);
    let grund = n ? "" : `Börse von ${sym} bei Yahoo nicht eindeutig`;
    if (n) try {
      const yr = await fetcher(
        `https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(n.kuerzel)}?range=1d&interval=1d`,
        { headers: { "User-Agent": "Mozilla/5.0" } });
      const meta = yr.ok ? (await yr.json() as any)?.chart?.result?.[0]?.meta : null;
      const p = yr.ok ? yahooKursPruefen(meta, n) : { grund: `Yahoo HTTP ${yr.status}` };
      if ("kurs" in p) {
        raw.quote = p.kurs;
        // 52w-Band von Yahoo mitnehmen, falls roic-metric leer
        if (meta.fiftyTwoWeekHigh) (raw as any)._yahoo_52w_high = meta.fiftyTwoWeekHigh;
        if (meta.fiftyTwoWeekLow) (raw as any)._yahoo_52w_low = meta.fiftyTwoWeekLow;
      } else grund = p.grund;
    } catch { grund = "Yahoo nicht erreichbar"; }
    raw.kurs_ersatz = { method: "notierung_v1", quelle: "Yahoo Finance", kuerzel: n?.kuerzel ?? null, grund: grund || null, datum: (raw.quote as any)?.date ?? null };
  }
  return raw;
}
