// Monatsschlüsse je Notierung für die Messung wirtschaftlicher Abhängigkeiten (OPL P38, Stufe 1a, seit 17.12.2026).
// Quelle ist dieselbe bereinigte Tagesreihe (ROIC, total_return), die der Risikolauf ohnehin abruft; es gibt keine weitere
// Anfrage. Je Kalendermonat zählt der letzte Handelstag. Der laufende Monat ist unvollständig und fehlt deshalb.
// Widersprüchliche oder fehlerhafte Kurse verwerfen die ganze Reihe; sie wird nicht repariert (Grundsatz 1).
type Row = Record<string, any>;
export const MONATSKURSE_METHODE = 'monatsschluss_total_return_v1';
export const MONATSKURSE_SCHEMA = 1;
/** Höchstens so viele Monate bleiben gespeichert (5 Jahre). Längere Reihen entstehen im Renditen-Archiv der Messung
 *  (value_radar/wirtschaft/treiber_messung.py, cf_monatsrenditen_archiv.json). */
export const MONATE_MAX = 60;
/** Jahre, die der Risikolauf abruft. Ein Abruf mit 7 Jahren wurde am 18.12.2026 von ROIC mit HTTP 402 abgelehnt;
 *  deshalb wieder 5 Jahre (Entscheidung des Nutzers vom 18.12.2026). */
export const MONATSKURSE_JAHRE = 5;
/** Ein Monat zählt nur mit mindestens so vielen Handelstagen; sonst fehlt er (z. B. Börsengang mitten im Monat). */
export const MIN_TAGE_JE_MONAT = 10;

const datum = (d: unknown) => typeof d === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(d) && Number.isFinite(Date.parse(d));

/** Monatsschlüsse aus einer Tagesreihe des Risikolaufs. Wirft bei unbereinigter oder widersprüchlicher Reihe. */
export function monatsschluesse(h: Row, inputSymbol: string, now = Date.now()): Row {
  if (h?.adjustment !== 'total_return' || !Array.isArray(h?.bars)) throw Error('Monatskurse: bereinigte Kursreihe fehlt.');
  if (typeof h.currency !== 'string' || !/^[A-Z]{3}$/.test(h.currency)) throw Error('Monatskurse: Währung fehlt.');
  const laufend = new Date(now).toISOString().slice(0, 7), tage = new Map<string, number>();
  for (const b of h.bars) {
    if (!datum(b?.date) || typeof b.close !== 'number' || !Number.isFinite(b.close) || b.close <= 0) throw Error('Monatskurse: fehlerhafter Kurs.');
    if (tage.has(b.date) && tage.get(b.date) !== b.close) throw Error('Monatskurse: widersprüchliche Kurse am selben Tag.');
    tage.set(b.date, b.close);
  }
  const monate = new Map<string, { datum: string; kurs: number; tage: number }>();
  for (const [d, kurs] of [...tage].sort((a, b) => a[0].localeCompare(b[0]))) {
    const m = d.slice(0, 7);
    if (m >= laufend) continue;
    const alt = monate.get(m);
    monate.set(m, { datum: d, kurs, tage: (alt?.tage ?? 0) + 1 });
  }
  const punkte = [...monate].filter(([, v]) => v.tage >= MIN_TAGE_JE_MONAT).map(([m, v]) => [m, v.datum, v.kurs]).slice(-MONATE_MAX);
  return { schema: MONATSKURSE_SCHEMA, methode: MONATSKURSE_METHODE, inputSymbol, symbol: h.symbol ?? inputSymbol, currency: h.currency,
    adjustment: h.adjustment, provider: h.provider || 'ROIC', retrievedAt: h.retrievedAt, punkte };
}

/** Schneidet eine längere Abrufreihe exakt auf das bisherige Fünfjahresfenster zurück (gleicher Beginn wie riskHistory
 *  mit years=5). Risikokennzahlen, Branchenvergleich und Validierung sehen damit unverändert fünf Jahre. */
export function aufFuenfJahre(h: Row): Row {
  if (!(h?.requestedYears > 5)) return h;
  const now = Date.parse(h.retrievedAt);
  if (!Number.isFinite(now)) throw Error('Kurshistorie: Abrufzeit fehlt.');
  const beginn = new Date(now); beginn.setUTCFullYear(beginn.getUTCFullYear() - 5); beginn.setUTCDate(beginn.getUTCDate() + 2);
  const from = beginn.toISOString().slice(0, 10);
  return { ...h, bars: h.bars.filter((b: Row) => typeof b?.date === 'string' && b.date >= from), requestedYears: 5, requestedFrom: from,
    historyNote: 'Knapp fünf Jahre angefordert; tatsächlichen Zeitraum beachten.' };
}

/** Prüft eine gespeicherte Reihe beim Lesen erneut (Grundsatz 6). Rückgabe: Fehlertext oder null. */
export function monatsreihePruefen(r: Row | undefined, inputSymbol: string, now = Date.now(), maxAlterTage = 45): string | null {
  if (!r || r.schema !== MONATSKURSE_SCHEMA || r.methode !== MONATSKURSE_METHODE) return 'Schema oder Methode passt nicht';
  if (r.inputSymbol !== inputSymbol) return 'Notierung passt nicht';
  if (r.adjustment !== 'total_return') return 'Reihe nicht bereinigt';
  const abruf = Date.parse(r.retrievedAt);
  if (!Number.isFinite(abruf) || abruf > now + 3600000) return 'Abrufzeit fehlt oder liegt in der Zukunft';
  if (now - abruf > maxAlterTage * 86400000) return `Abruf älter als ${maxAlterTage} Tage`;
  if (!Array.isArray(r.punkte)) return 'Punkte fehlen';
  let vorher = '';
  for (const p of r.punkte) {
    if (!Array.isArray(p) || !/^\d{4}-\d{2}$/.test(p[0]) || !datum(p[1]) || String(p[1]).slice(0, 7) !== p[0] || typeof p[2] !== 'number' || !(p[2] > 0)) return 'Punkt fehlerhaft';
    if (p[0] <= vorher) return 'Monate nicht aufsteigend';
    vorher = p[0];
  }
  return null;
}
