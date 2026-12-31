// Ein Stand für alle (seit 28.11.2026, Entscheidung des Nutzers): Einzelanalyse und Portfolio zeigen Fair Value, Einstieg,
// 12M-Ziel und die Methodenaufschlüsselung aus dem letzten Scannerlauf (cf_universum.json), damit Startseite, Scanner und
// Einzelanalyse dieselben Zahlen zeigen. Vorher rechnete die Einzelanalyse live mit anderen Eingängen (Kurs, Konsens zur
// Abrufzeit); an der Faktor-2-Grenze des Median-Kerns kippte dadurch die Methodenauswahl (Socionext 28.11.: Scanner
// 1.463 JPY, Einzelanalyse rund 1.130 JPY). Live bleiben Kurs, Abstand zum Kurs, Scores und die übrigen Diagnosen.
// Die Scannerzeile wird beim Lesen erneut geprüft: Methode, Notierung, ISIN, Währung, Alter, Wertebereiche und Nachrechnung
// des Fair Value aus den Kernmethoden. Scheitert eine Prüfung, rechnet die App live und nennt den Grund.
import {FV_EIGENE_METHODEN_MIN, FV_REGELN_VERSION, FV_STREUUNG_WARNUNG, FV_GRUND_METHOD, eigeneKernmethoden, eigenerAnteil, mindestgewichtText, nurAnalystText, type FairValueResult, type Kursziel12m} from './valuation';
import {schutzAnwenden} from './fv-schutz';

function analystAbstandAus(core: Record<string, number>): number | null {
  const e = Object.entries(core).filter(([k]) => k !== 'analyst' && k !== 'fallback').map(([, v]) => v).sort((a, b) => a - b);
  if (!core.analyst || !e.length) return null;
  const m = e.length % 2 ? e[e.length >> 1] : (e[e.length / 2 - 1] + e[e.length / 2]) / 2;
  return Math.round(core.analyst / m * 100) / 100;
}
/** höchster ÷ niedrigster Methodenwert ohne Analystenziel (wie valuation.ts). */
function streuungAus(values: Record<string, number>): number | null {
  const v = Object.entries(values).filter(([k, x]) => k !== 'analyst' && x > 0).map(([, x]) => x);
  return v.length >= 2 ? Math.round(Math.max(...v) / Math.min(...v) * 100) / 100 : null;
}

export const SCANNER_STAND_METHOD = 'ts-evaluate-v1';
/** Höchstalter des Scannerlaufs (Abruf ≤ 36 h, wie die übrigen Tagesquellen). */
export const SCANNER_STAND_MAX_ALTER_H = 36;
/** Nachrechnung Fair Value aus Kernmethoden × Gewichten: Kernwerte sind auf Cent gerundet, der Deckel nutzt den Kurs zur
 *  Rechenzeit. Gemessen 28.11.2026: 1.298 von 1.325 Titeln ≤ 0,1 %, größte Abweichung 1,5 % (DDOG, gedeckelt). */
export const SCANNER_FV_TOLERANZ = 0.02;
const DECKEL_MIN = 0.3, DECKEL_MAX = 3.0, STANDARD_GEWICHT = 0.15;
const URTEILE = new Set(['kauf', 'beobachten', 'meiden']);
/** Währungseinheiten mit Unterwährung (seit 28.11.2026): London notiert in Pence (GBp/GBX), der Scanner rechnet in Pfund.
 *  Wert je Einheit in der Basiswährung. Groß-/Kleinschreibung zählt: GBp ist nicht GBP. */
const EINHEITEN: Record<string, [string, number]> = { GBP: ['GBP', 1], GBp: ['GBP', 0.01], GBX: ['GBP', 0.01] };
/** Faktor Scanner-Einheit → Einheit der Einzelanalyse (GBP → GBp: 100); null bei anderer Währung. */
export function scannerEinheit(scanner: unknown, app: unknown): number | null {
  if (typeof scanner !== 'string' || typeof app !== 'string' || !scanner || !app) return null;
  const a = EINHEITEN[scanner] ?? [scanner, 1], b = EINHEITEN[app] ?? [app, 1];
  return a[0] === b[0] ? a[1] / b[1] : null;
}

type Row = Record<string, any>;
export interface ScannerStand {
  fair_value: number; entry: number; price: number; target_12m: number | null;
  core: Record<string, number>; values: Record<string, number>; weights: Record<string, number>;
  confidence: 'hoch' | 'mittel' | 'niedrig'; reliable: boolean; fallback: boolean;
  /** Gewicht des Fair Value im fundamentalen 12M-Teil (methodenkanten_glatt_v1, seit 08.12.2026); null in älteren Zeilen. */
  ziel_fv_gewicht: number | null; eigene_spanne: number | null;
  ziel_teile: {fundamental: number | null; analyst: number | null; momentum: number | null; eps: number | null; kgv: number | null} | null;
  /** Grund der Verlässlichkeit aus dem Scannerlauf; gilt, wenn live kein Fair Value entsteht (stand_eingaben_v1). */
  grund_verlaesslichkeit: FairValueResult['verlaesslichkeit_grund'] | null;
  kauf_urteil: string; zeit: string;
  /** Faktor Scanner-Einheit → Einheit der Einzelanalyse (1, oder 100 bei Pfund → Pence). */
  einheit: number;
  /** Schutzregeln des Scannerlaufs (Beträge in Scanner-Einheit); fehlendes Feld: ältere Zeile, dann gilt die Live-Anzeige. */
  schutz: {fv_zyklus_mitte?: Row | null; fv_korrektur_schutz?: Row | null; fv_rueckgang_schutz?: Row | null};
}
export type StandHerkunft = {quelle: 'scanner'; zeit: string; hinweis?: string; urteil?: string; kurs?: number; waehrung?: string} | {quelle: 'live'; grund: string};

const zahl = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const positiv = (v: unknown): v is number => zahl(v) && v > 0;
const r2 = (v: number) => Math.round(v * 100) / 100;

/** "2026-11-28 05:16 UTC" (export_observed_at) als Zeitpunkt; sonst null. */
export function scannerZeit(s: unknown): number | null {
  if (typeof s !== 'string') return null;
  const m = /^(\d{4}-\d{2}-\d{2})[ T](\d{2}:\d{2})(?::\d{2})?(?: ?UTC|Z|\+00:00)$/.exec(s.trim());
  if (!m) return null;
  const t = Date.parse(`${m[1]}T${m[2]}:00Z`);
  return Number.isFinite(t) ? t : null;
}

function zahlenMap(v: unknown, erlaubtNull = false): Record<string, number> | null {
  if (!v || typeof v !== 'object' || Array.isArray(v)) return null;
  const out: Record<string, number> = {};
  for (const [k, x] of Object.entries(v as Row)) {
    if (erlaubtNull ? !(zahl(x) && x >= 0) : !positiv(x)) return null;
    out[k] = x as number;
  }
  return out;
}

/** Prüft die Scannerzeile gegen die Notierung der Einzelanalyse. fund: Ticker (Notierung), ISIN und Handelswährung vor der
 *  Euro-Umrechnung. Ergebnis: geprüfter Stand oder ein konkreter Grund, warum live gerechnet wird. */
export function pruefeScannerStand(row: Row | null | undefined, fund: {ticker?: unknown; isin?: unknown; currency?: unknown},
  now = Date.now()): {stand: ScannerStand | null; grund: string | null} {
  const nein = (grund: string) => ({stand: null, grund});
  if (!row || typeof row !== 'object' || !Object.keys(row).length) return nein('Keine Scannerzeile für diese Notierung');
  // Seit 07.12.2026: Abruf von /api/peers gescheitert (z. B. Rechenzeitgrenze des Workers) – das ist kein fehlender Scannerstand.
  if (typeof row._abruffehler === 'string') return nein(`Scannerstand nicht abrufbar (${row._abruffehler}); auch Peer-Methoden fehlen`);
  if (!('fair_value' in row) || !('scanner_method' in row)) return nein('Scannerzeile ohne Bewertungsfelder');
  if (row.scanner_method !== SCANNER_STAND_METHOD) return nein('Scannerzeile mit unbekannter Methode');
  const sym = String(fund.ticker ?? '').toUpperCase();
  if (!sym || String(row.listing_symbol ?? '').toUpperCase() !== sym) return nein('Scannerzeile gehört zu einer anderen Notierung');
  const isinA = String(row.isin ?? '').toUpperCase(), isinB = String(fund.isin ?? '').toUpperCase();
  if (isinA && isinB && isinA !== isinB) return nein('ISIN der Scannerzeile weicht ab');
  const einheit = scannerEinheit(row.currency, fund.currency);
  if (einheit === null) return nein('Währung der Scannerzeile weicht ab');
  const t = scannerZeit(row.export_observed_at);
  if (t === null) return nein('Scannerzeile ohne Zeitstempel');
  if (t > now + 3600_000) return nein('Zeitstempel der Scannerzeile liegt in der Zukunft');
  if (now - t > SCANNER_STAND_MAX_ALTER_H * 3600_000) return nein(`Scannerlauf älter als ${SCANNER_STAND_MAX_ALTER_H} h (${row.export_observed_at})`);
  const {fair_value: fv, entry, price} = row;
  if (!positiv(fv) || !positiv(price)) return nein('Scannerzeile ohne Fair Value');
  if (!positiv(entry) || entry > fv) return nein('Einstieg der Scannerzeile außerhalb des Bereichs');
  if (row.target_12m !== null && row.target_12m !== undefined && !positiv(row.target_12m)) return nein('12M-Ziel der Scannerzeile außerhalb des Bereichs');
  if (!URTEILE.has(row.kauf_urteil)) return nein('Urteil der Scannerzeile unbekannt');
  const diag = row.score_diagnostics ?? {};
  const fm = diag.fv_methods, check = diag.fv_check;
  const core = zahlenMap(fm?.core), values = zahlenMap(fm?.values), weights = zahlenMap(fm?.weights, true);
  if (!core || !values || !weights || !Object.keys(core).length) return nein('Methodenaufschlüsselung der Scannerzeile fehlt oder ist ungültig');
  for (const k of Object.keys(core)) if (k !== 'fallback' && !(k in values)) return nein(`Kernmethode ${k} ohne Rohwert`);
  if (!check || !['hoch', 'mittel', 'niedrig'].includes(check.confidence) || typeof check.reliable !== 'boolean' || typeof check.fallback !== 'boolean')
    return nein('Verlässlichkeit der Scannerzeile fehlt');
  // Gewicht im 12M-Ziel (seit 08.12.2026): optional; wenn vorhanden 0–1 und bei verlässlichem Fair Value genau 1.
  const zg = check.ziel_fv_gewicht, sp = check.eigene_spanne;
  if (zg !== undefined && zg !== null && !(typeof zg === 'number' && Number.isFinite(zg) && zg >= 0 && zg <= 1))
    return nein('Gewicht des Fair Value im 12M-Ziel außerhalb 0–1');
  if (typeof zg === 'number' && check.reliable && zg !== 1) return nein('Gewicht im 12M-Ziel widerspricht der Verlässlichkeit');
  // fv_eigene_methoden_v1 (seit 23.12.2026): Zählt höchstens eine eigene Methode, ist der Fair Value „niedrig“, sein Gewicht im
  // 12M-Ziel bleibt aber 1. Ab dieser Regelversion ist „verlässlich“ mit so wenigen Methoden ein Widerspruch.
  const wenigEigene = !check.fallback && eigeneKernmethoden(core).length < FV_EIGENE_METHODEN_MIN;
  if (wenigEigene && check.reliable && row.fv_regeln === FV_REGELN_VERSION) return nein('Verlässlichkeit mit höchstens einer eigenen Methode');
  // fv_mindestgewicht_v1 (seit 31.12.2026, P116): Ab dieser Regelversion ist ein Fair Value mit so wenig eigenem Gewicht ein Widerspruch.
  if (!check.fallback && row.fv_regeln === FV_REGELN_VERSION && mindestgewichtText(eigenerAnteil(core, weights))) return nein('Eigene Methoden der Scannerzeile unter dem Mindestgewicht');
  if (typeof zg === 'number' && !check.reliable && zg > 0 && !(wenigEigene && zg === 1) && !(typeof sp === 'number' && sp > 90))
    return nein('Gewicht im 12M-Ziel ohne Spanne über 90 %');
  // Doppelte Prüfung: Fair Value aus Kernmethoden und Gewichten nachrechnen (gleicher Schnitt und Deckel wie fairValue).
  const ks = Object.keys(core), wsum = ks.reduce((s, k) => s + (weights[k] ?? STANDARD_GEWICHT), 0);
  if (!(wsum > 0)) return nein('Gewichte der Scannerzeile ergeben null');
  let nach = ks.reduce((s, k) => s + core[k] * (weights[k] ?? STANDARD_GEWICHT), 0) / wsum;
  nach = Math.min(Math.max(nach, DECKEL_MIN * price), DECKEL_MAX * price);
  // Seit 23.12.2026 (fv_schutz_nachrechnung_v1): Greift eine Schutzregel, gilt der geprüfte Vergleichswert statt des Schnitts.
  const schutz = schutzAnwenden(nach, price, row.fv_zyklus_mitte, row.fv_korrektur_schutz, row.playbook, ks);
  if (schutz.wert === null) return nein(`Schutzregel der Scannerzeile ungültig: ${schutz.grund}`);
  nach = schutz.wert;
  if (Math.abs(nach / fv - 1) > SCANNER_FV_TOLERANZ && Math.abs(nach - fv) > 0.01)
    return nein(`Fair Value der Scannerzeile lässt sich nicht nachrechnen (${r2(fv)} gegen ${r2(nach)})`);
  const tg = diag.target, opt = (v: unknown) => (positiv(v) ? v : null);
  return {grund: null, stand: {
    fair_value: fv, entry, price, target_12m: positiv(row.target_12m) ? row.target_12m : null, core, values, weights,
    confidence: check.confidence, reliable: check.reliable, fallback: check.fallback,
    ziel_fv_gewicht: typeof zg === 'number' ? zg : null, eigene_spanne: typeof sp === 'number' && Number.isFinite(sp) ? sp : null,
    ziel_teile: tg && typeof tg === 'object' ? {fundamental: opt(tg.fundamental), analyst: opt(tg.analyst), momentum: opt(tg.momentum), eps: opt(tg.eps), kgv: opt(tg.kgv)} : null,
    grund_verlaesslichkeit: row.fv_verlaesslichkeit_grund?.methode === FV_GRUND_METHOD && typeof row.fv_verlaesslichkeit_grund.text === 'string' ? row.fv_verlaesslichkeit_grund : null,
    kauf_urteil: row.kauf_urteil, zeit: String(row.export_observed_at), einheit,
    schutz: Object.fromEntries(['fv_zyklus_mitte', 'fv_korrektur_schutz', 'fv_rueckgang_schutz'].filter((k) => k in row).map((k) => [k, row[k] ?? null])),
  }};
}

/** Fehlen nur der Live-Rechnung die Eingaben (stand_eingaben_v1, seit 25.12.2026, P72)? Der Anbieter liefert der App bei manchen Titeln
 *  weniger als dem Scanner (REITs: Land und operativer Cashflow). Live bleibt dann nur das Analystenziel, und fv_nur_analyst_v1 (P59)
 *  öffnet den Fair Value. Fehlt live mindestens eine eigene Methode, die im Scannerlauf trägt, widerspricht das dem geprüften Stand
 *  nicht, er gilt weiter. Hat die Live-Rechnung alle diese Methoden und verwirft sie, sperrt die Datenprüfung, fehlt das EPS oder ist
 *  die Zyklusmitte offen, bleibt der Fair Value offen. */
export const STAND_EINGABEN_METHOD = 'stand_eingaben_v1';
export function nurEingabenFehlen(live: FairValueResult, s: ScannerStand | null | undefined): boolean {
  return !!s && live.fair_value === null && live.offen_grund === nurAnalystText(Object.keys(live.method_values))
    && eigeneKernmethoden(s.core).some((k) => !(k in live.method_values));
}

/** Fair Value der Anzeige aus dem geprüften Scannerstand. faktor: Umrechnung Handelswährung → Anzeigewährung (1 ohne
 *  Umrechnung); preis: aktueller Kurs in der Anzeigewährung (Abstand zum Kurs bleibt live). herkunft: Methode → Herkunft. */
export function fvAusScannerStand(live: FairValueResult, s: ScannerStand, faktor: number, preis: number | null,
  herkunft: Record<string, string>): FairValueResult {
  const sk = (v: number) => r2(v * faktor);
  const map = (m: Record<string, number>) => Object.fromEntries(Object.entries(m).map(([k, v]) => [k, sk(v)]));
  const fv = sk(s.fair_value), entry = sk(s.entry), core = map(s.core);
  const vals = Object.values(core), lo = Math.min(...vals), hi = Math.max(...vals);
  const sortiert = [...vals].sort((a, b) => a - b), mitte = sortiert.length / 2;
  const med = sortiert.length % 2 ? sortiert[Math.floor(mitte)] : (sortiert[mitte - 1] + sortiert[mitte]) / 2;
  const verworfen: FairValueResult['verworfen'] = {};
  for (const [k, v] of Object.entries(s.values)) if (!(k in s.core)) verworfen[k] = {
    wert: sk(v), vs_kurs: Math.round((v / s.price - 1) * 1000) / 10,
    grund: 'nicht im Kern des Scannerlaufs (außerhalb des Kursbands oder mehr als Faktor 2 vom Median)',
  };
  const wsum = Object.keys(s.core).reduce((x, k) => x + (s.weights[k] ?? STANDARD_GEWICHT), 0);
  // Anteile am gewichteten Schnitt (Summe 1), auch wenn Deckel oder Schutzregel einen anderen Fair Value ergeben.
  const schnitt = Object.entries(core).reduce((x, [k, v]) => x + v * (s.weights[k] ?? STANDARD_GEWICHT), 0) / wsum;
  const nachHerkunft: Record<string, number> = {};
  for (const [k, v] of Object.entries(core)) {
    const h = herkunft[k] ?? 'unbekannt';
    nachHerkunft[h] = (nachHerkunft[h] ?? 0) + v * (s.weights[k] ?? STANDARD_GEWICHT) / wsum / schnitt;
  }
  const naechste = Object.entries(core).sort((a, b) => Math.abs(a[1] - fv) - Math.abs(b[1] - fv)).slice(0, 3);
  const capped = Math.abs(s.fair_value / (DECKEL_MIN * s.price) - 1) < 0.005 || Math.abs(s.fair_value / (DECKEL_MAX * s.price) - 1) < 0.005;
  // Schutzregeln aus demselben Lauf wie der Fair Value; Beträge in der Anzeigewährung.
  const betraege = (o: Row | null | undefined, felder: string[]) => o ? {...o, ...Object.fromEntries(felder.filter((k) => zahl(o[k])).map((k) => [k, sk(o[k])]))} : null;
  const schutz: Partial<FairValueResult> = {};
  if ('fv_zyklus_mitte' in s.schutz) schutz.zyklus_mitte = betraege(s.schutz.fv_zyklus_mitte, ['fv_ohne', 'ebitda_gemeldet', 'ebitda_mitte']) as FairValueResult['zyklus_mitte'];
  if ('fv_korrektur_schutz' in s.schutz) schutz.korrektur_schutz = betraege(s.schutz.fv_korrektur_schutz, ['fv_ohne']) as FairValueResult['korrektur_schutz'];
  if ('fv_rueckgang_schutz' in s.schutz) schutz.rueckgang_schutz = betraege(s.schutz.fv_rueckgang_schutz, ['fv_rueckgang', 'fv_ohne']) as FairValueResult['rueckgang_schutz'];
  return {
    ...live, ...schutz,
    // Seit 29.11.2026 speichert der Scanner die wirksamen Gewichte (fv_stetig_v1); ältere Zeilen die geplanten (gleiche Rechnung).
    method_weights: live.method_weights, wirksame_gewichte: {...s.weights}, core_methods: core, used_fallback: s.fallback,
    methoden_streuung: streuungAus(s.values), streuung_warnung: (streuungAus(s.values) ?? 0) >= FV_STREUUNG_WARNUNG,
    // Analystenabstand aus dem Scannerstand: Analystenziel ÷ Median der übrigen Kernmethoden (wie valuation.ts, ohne Faktorgrenze).
    analyst_abstand: analystAbstandAus(s.core),
    fair_value: fv, entry_price: entry, offen_grund: null,
    ...(live.fair_value === null ? {verlaesslichkeit_grund: s.grund_verlaesslichkeit as FairValueResult['verlaesslichkeit_grund']} : {}),
    target_12m: live.target_12m && live.fair_value ? r2(live.target_12m * fv / live.fair_value) : live.target_12m,
    upside_pct: preis && preis > 0 ? Math.round((fv / preis - 1) * 1000) / 10 : null,
    methods: Object.fromEntries(naechste), method_values: map(s.values), verworfen,
    confidence: s.confidence, reliable: s.reliable,
    // Ältere Zeilen ohne Gewicht: wie vor dem 08.12.2026 (1 bei verlässlich, sonst 0).
    ziel_fv_gewicht: s.ziel_fv_gewicht ?? (s.reliable ? 1 : 0), eigene_spanne: s.eigene_spanne,
    spread_pct: med ? Math.round((hi - lo) / med * 100) : null, n_methods: naechste.length,
    capped, margin_of_safety: Math.round((1 - s.entry / s.fair_value) * 1000) / 1000, nach_herkunft: nachHerkunft,
  };
}

/** 12M-Ziel der Anzeige aus dem Scannerstand; Spanne im selben Verhältnis verschoben, Konfidenz bleibt die Live-Regel.
 *  Ohne Scannerziel bleibt das Live-Ziel (gekennzeichnet in der Herleitung). */
export function zielAusScannerStand(live: Kursziel12m | null, s: ScannerStand, faktor: number, preis: number | null): Kursziel12m | null {
  if (!live) return live;
  if (s.target_12m === null) return {...live, herleitung: [...live.herleitung, 'Scannerlauf ohne 12M-Ziel: Ziel live gerechnet.']};
  const ziel = r2(s.target_12m * faktor), q = ziel / live.ziel, t = s.ziel_teile;
  const sk = (v: number | null | undefined) => (zahl(v) ? r2(v * faktor) : null);
  return {
    ...live, ziel,
    upside_pct: preis && preis > 0 ? Math.round((ziel / preis - 1) * 1000) / 10 : live.upside_pct,
    eps_annahme: t?.eps !== null && t?.eps !== undefined ? r2(t.eps * faktor) : live.eps_annahme,
    kgv_annahme: t?.kgv ?? live.kgv_annahme,
    ziel_fundamental: t ? sk(t.fundamental) : live.ziel_fundamental,
    ziel_analyst: t ? sk(t.analyst) : live.ziel_analyst,
    ziel_momentum: t ? sk(t.momentum) : live.ziel_momentum,
    spanne_tief: r2(live.spanne_tief * q), spanne_hoch: r2(live.spanne_hoch * q),
    herleitung: [...live.herleitung, `Ziel aus dem Scannerlauf ${s.zeit} übernommen (Startseite und Einzelanalyse gleich).`],
  };
}
