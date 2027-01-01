// Lücken der Kennzahlen-Tabelle in der Einzelanalyse (tabellen_luecken_v1, seit 28.12.2026, P96, Wunsch des Nutzers).
// Nur Messung: Bewertung, Score und Anzeige lesen das Ergebnis nicht. Gerechnet wird mit denselben Funktionen wie in der App
// (Kopien kennzahlen-luecken.ts, kennzahlen-je-aktie.ts), damit „leer“ hier dasselbe heißt wie dort.
// Drei Arten: gewollt (fachlich leer, z. B. KGV bei Verlust), quelle (alle angebundenen Quellen gefragt, keine liefert) und
// luecke (alles andere, auch wenn eine eigene Prüfregel der Grund ist).
// Quellen: fundamentals/ (Jahre je Aktie, Quartale) und cf_universum.json (jahresreihe_offen aus dem Precompute).
import { heuteWerte } from './src/lib/kennzahlen-luecken';
import { kbvAusRoic, kennzahlenJeAktie, KBV_ROIC_METHODE } from './src/lib/kennzahlen-je-aktie';
import { unitRate } from './src/lib/fundamental-supplement';
import { JAHRESREIHE_METHODE } from './jahresreihe-offen';

export const METHODE = 'tabellen_luecken_v1';
/** So viele jüngste Geschäftsjahre zählen; Yahoo liefert vier. */
export const JAHRE = 4;
export type Art = 'gewollt' | 'quelle' | 'luecke';
export interface Befund { feld: string; art: Art; grund: string; jahre?: number[] }
const UEBER = 'Verhältnis über 1.000 (Gewinn oder Eigenkapital nahe null)';
type Row = Record<string, any>;
const zahl = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const KEIN_QUARTAL = 'seit dem Jahresabschluss ist kein Quartal berichtet';

const WIDERSPRUCH = 'Gewinn je Aktie widerspricht Gewinn ÷ Aktien'; // jahr_stimmig_v1 (P98)

/** Alle leeren Felder eines Titels. d: Ergänzungsdatei, r: Zeile aus cf_universum.json. */
export function titelLuecken(d: Row | null, r: Row, now = Date.now()): Befund[] {
  const out = new Map<string, Befund>(), finanz = r.playbook === 'financial';
  const add = (feld: string, art: Art, grund: string, jahr?: number) => { const k = `${feld}|${art}|${grund}`, b = out.get(k) ?? { feld, art, grund };
    if (jahr !== undefined) (b.jahre ??= []).push(jahr); out.set(k, b); };
  // Umsatz, EBITDA, FCFF je Geschäftsjahr (ROIC, aus dem Precompute). Fehlt die Angabe, ist das Feld nicht geprüft, nicht vollständig.
  const jr = r.jahresreihe_offen;
  if (jr?.methode === JAHRESREIHE_METHODE) {
    if (!jr.jahre) add('Jahresreihe', 'luecke', String(jr.status || 'ROIC-Jahresreihe fehlt'));
    for (const [k, name] of [['umsatz', 'Umsatz'], ['ebitda', 'EBITDA'], ['fcf', 'FCFF']] as const)
      for (const j of jr[k] ?? []) add(name, k === 'ebitda' && finanz ? 'gewollt' : 'luecke', k === 'ebitda' && finanz ? 'bei Finanzwerten nicht aussagekräftig' : k === 'fcf' ? 'ROIC liefert keinen Wert (Verlust- und Steuerertragsjahre leitet die App gekennzeichnet ab)' : 'ROIC liefert keinen Wert', j);
  }
  // Je Aktie
  const je = kbvAusRoic(kennzahlenJeAktie(d, { price: r.price, currency: r.currency, market_cap: r.market_cap }, now), r.kbv_roic?.methode === KBV_ROIC_METHODE ? r.kbv_roic.jahre ?? [] : []);
  if (je.status !== 'ok') add('Kennzahlen je Aktie', 'luecke', je.grund);
  else {
    const roh = new Map<string, Row>((d!.per_share.jahre as Row[]).map((x) => [x.end, x])), js = je.jahre.slice(-JAHRE);
    if (js.length < JAHRE) add('Kennzahlen je Aktie', 'luecke', `weniger als ${JAHRE} Geschäftsjahre`);
    for (const j of js) {
      const z = roh.get(j.ende) ?? {}, f: Row = z.fields ?? {}, kw = z.kurs?.waehrung ?? r.currency;
      const kurs = j.kurs === null ? 'kein Kurs zum Geschäftsjahresende (z. B. vor der Erstnotierung)' : unitRate(z.currency, kw) === null && !j.umrechnung ? 'Abschluss- und Kurswährung verschieden' : UEBER;
      if (j.eps === null) add('Gewinn je Aktie', 'luecke', j.epsOffen ? WIDERSPRUCH : 'Gewinn je Aktie fehlt', j.jahr);
      if (j.gewinn === null) add('Gewinn', 'luecke', 'Jahresgewinn fehlt', j.jahr);
      if (j.kgv === null) { if (j.eps !== null && j.eps <= 0) add('KGV', 'gewollt', 'Verlustjahr', j.jahr);
        else if (j.kgvOffen) add('KGV', 'luecke', j.kgvOffen, j.jahr);
        else if (j.eps !== null && kurs === UEBER) add('KGV', 'gewollt', kurs, j.jahr);
        else add('KGV', 'luecke', j.epsOffen ? WIDERSPRUCH : j.eps === null ? 'Gewinn je Aktie fehlt' : kurs, j.jahr); }
      if (j.kbv === null) { if (zahl(f.equity) && f.equity <= 0) add('KBV', 'gewollt', 'negatives Eigenkapital', j.jahr);
        else if (j.kbvOffen) add('KBV', 'luecke', 'Aktienzahl widerspricht Gewinn und Gewinn je Aktie', j.jahr);
        else if (kurs === UEBER && (zahl(f.bvps) || zahl(f.equity) && zahl(f.shares))) add('KBV', 'gewollt', kurs, j.jahr);
        else add('KBV', 'luecke', !zahl(f.bvps) && !zahl(f.equity) ? 'Eigenkapital fehlt' : !zahl(f.bvps) && !zahl(f.shares) ? 'Aktienzahl fehlt' : kurs, j.jahr); }
    }
  }
  // Spalte „Heute“: Umsatz, Gewinn und EPS der letzten vier Quartale
  const h = heuteWerte(d, now), g = d?.quartal_guv;
  if (!h.heute) {
    const grund = h.grund.replace(/ zum \d\d\.\d\d\.\d{4}/, '');
    if (grund === KEIN_QUARTAL) add('Heute', 'gewollt', grund);
    else if (grund === 'keine Quartalszahlen' && g && !g.usable && /meist Halbjahresberichter|keine Quartalszeilen/.test(String(g.reason))) add('Heute', 'quelle', 'Yahoo und ROIC ohne Quartale (meist Halbjahresberichter)');
    else add('Heute', 'luecke', `${grund}${g?.usable ? '; ROIC-Quartale vorhanden' : g ? '; ROIC ohne verwendbare Quartale' : '; ROIC nicht gefragt'}`);
  } else if (h.heute.eps === null) add('Heute (nur Gewinn je Aktie)', 'luecke', h.heute.epsGrund ?? 'Aktienzahl der Quartale nicht belegt');
  return [...out.values()];
}

/** Zusammenfassung: je Feld, Art und Grund die Titel; dazu die Zahl der Titel je Feld (ein Titel zählt je Feld und Art einmal). */
export function auswerten(zeilen: Row[], lade: (symbol: string) => Row | null, now = Date.now()) {
  const gruppen = new Map<string, { feld: string; art: Art; grund: string; titel: string[] }>(), je: Record<string, Record<Art, Set<string>>> = {};
  let jahresreihe = 0, dateiFehlt = 0;
  for (const r of zeilen) {
    const s = String(r.listing_symbol ?? r.ticker), d = lade(s);
    if (!d) dateiFehlt++;
    if (r.jahresreihe_offen?.methode === JAHRESREIHE_METHODE) jahresreihe++;
    for (const b of titelLuecken(d, r, now)) {
      const k = `${b.feld}|${b.art}|${b.grund}`, x = gruppen.get(k) ?? { feld: b.feld, art: b.art, grund: b.grund, titel: [] };
      x.titel.push(s); gruppen.set(k, x);
      (je[b.feld] ??= { gewollt: new Set(), quelle: new Set(), luecke: new Set() })[b.art].add(s);
    }
  }
  return { methode: METHODE, erstellt: new Date(now).toISOString(), titel: zeilen.length, jahre: JAHRE, datei_fehlt: dateiFehlt,
    jahresreihe_geprueft: jahresreihe, nicht_geprueft: ['Dividende je Aktie', 'Prognosespalten', 'Operativer CF − Capex (SEC)'],
    je_feld: Object.fromEntries(Object.entries(je).map(([k, v]) => [k, { gewollt: v.gewollt.size, quelle: v.quelle.size, luecke: v.luecke.size }])),
    gruppen: [...gruppen.values()].map((x) => ({ ...x, anzahl: x.titel.length, titel: x.titel.sort() })).sort((a, b) => b.anzahl - a.anzahl || a.grund.localeCompare(b.grund)) };
}
