/**
 * steuersatz.ts - Gewinnsteuersatz je Sitzland (seit 12.12.2026, Entscheidung des Nutzers nach Prüfung des Rechenwegs).
 * Vorher galt für alle Titel 21 % (US-Bundessatz), auch für Japan, Deutschland, Frankreich oder Irland.
 * Regel (STEUERSATZ_METHODE):
 *  - Land = die ersten zwei Zeichen einer gültigen ISIN (ISO 6166, Prüfsumme). Das ist der Sitz der Aktiengattung. Das Feld
 *    `country` ist die Börse (ROIC country_code) und taugt nicht: ASML, Accenture, Medtronic oder Chubb stehen dort auf US.
 *  - Satz = OECD-Gesamtsatz der Körperschaftsteuer („General government“, mit Ländern und Gemeinden), Jahr 2026
 *    (Israel: 2025, neuester Wert).
 *  - Untergrenze STEUER_UNTERGRENZE 15 % wie die globale Mindeststeuer (Pillar Two). Holdings mit Sitz in Jersey, Bermuda,
 *    Cayman oder Irland verdienen ihr Geld meist anderswo; 0 % oder 12,5 % würde sie schönrechnen.
 *  - Ohne gültige ISIN, ohne hinterlegtes Land oder nach Ablauf der Prüfung: gekennzeichneter Ersatz 21 % wie bisher.
 * Der Satz ist ein Grenzsatz am Sitz, nicht die tatsächliche Steuerquote eines Konzerns.
 * Quelle: OECD Corporate Tax Statistics, Datensatz DSD_TAX_CIT@DF_CIT (2.0), Abruf 12.12.2026, SHA-256 der CSV-Datei.
 * Identische Kopie unter ValueApp/value_radar/risk_precompute/src/lib.
 */
import { isinGueltig } from './isin-korrektur';

export const STEUERSATZ_METHODE = 'oecd_cit_isin_v1';
export const STEUER_UNTERGRENZE = 0.15, STEUER_ERSATZ = 0.21;
export const STEUER_QUELLE = {
  name: 'OECD Corporate Tax Statistics, DSD_TAX_CIT@DF_CIT (2.0), Statutory, General government',
  url: 'https://sdmx.oecd.org/public/rest/data/OECD.CTP.TPS,DSD_TAX_CIT@DF_CIT,/all?startPeriod=2025&format=csvfilewithlabels',
  sha256: 'b3490944cbd26e45c0b59e8c5dd3ba1370149f20d3f8ef1724bdfe419a27e3ab',
  abgerufen: '2026-12-12', reviewed_on: '2026-12-12', review_expires: '2027-12-31',
} as const;
/** OECD-Gesamtsatz je ISIN-Land (Anteil, ungerundet aus der Quelle). Nur Länder, die im Universum als ISIN-Land vorkommen. */
export const STEUERSAETZE: Readonly<Record<string, { satz: number; jahr: number }>> = {
  US: { satz: 0.255285, jahr: 2026 }, JP: { satz: 0.2974, jahr: 2026 }, GB: { satz: 0.25, jahr: 2026 },
  DE: { satz: 0.30133026, jahr: 2026 }, FR: { satz: 0.3613, jahr: 2026 }, CH: { satz: 0.19471871, jahr: 2026 },
  SE: { satz: 0.206, jahr: 2026 }, NL: { satz: 0.258, jahr: 2026 }, IT: { satz: 0.2781, jahr: 2026 },
  ES: { satz: 0.25, jahr: 2026 }, DK: { satz: 0.22, jahr: 2026 }, IE: { satz: 0.125, jahr: 2026 },
  NO: { satz: 0.22, jahr: 2026 }, FI: { satz: 0.20, jahr: 2026 }, PL: { satz: 0.19, jahr: 2026 },
  BE: { satz: 0.25, jahr: 2026 }, JE: { satz: 0, jahr: 2026 }, GR: { satz: 0.22, jahr: 2026 },
  AT: { satz: 0.23, jahr: 2026 }, BM: { satz: 0, jahr: 2026 }, LU: { satz: 0.2387, jahr: 2026 },
  PT: { satz: 0.295, jahr: 2026 }, CA: { satz: 0.26, jahr: 2026 }, IM: { satz: 0, jahr: 2026 },
  SG: { satz: 0.17, jahr: 2026 }, IL: { satz: 0.23, jahr: 2025 }, LR: { satz: 0.25, jahr: 2026 },
  KY: { satz: 0, jahr: 2026 },
  CN: { satz: 0.25, jahr: 2026 }, HK: { satz: 0.165, jahr: 2026 }, // seit 02.01.2027 (P132), dieselbe geprüfte Datei
};

export interface Steuersatz {
  wert: number; quelle: 'oecd_sitz' | 'untergrenze' | 'ersatz'; land: string | null; jahr: number | null;
  oecd: number | null; methode: string; note: string;
}
const pz = (v: number) => `${(Math.round(v * 1000) / 10).toLocaleString('de-DE')} %`;

export function steuersatz(isin: unknown, now = Date.now()): Steuersatz {
  const ersatz = (land: string | null, grund: string): Steuersatz =>
    ({ wert: STEUER_ERSATZ, quelle: 'ersatz', land, jahr: null, oecd: null, methode: STEUERSATZ_METHODE, note: `Steuersatz ${pz(STEUER_ERSATZ)} (Ersatz: ${grund})` });
  if (!(now <= Date.parse(STEUER_QUELLE.review_expires + 'T23:59:59Z'))) return ersatz(null, `Steuertabelle seit ${STEUER_QUELLE.review_expires} abgelaufen`);
  if (!isinGueltig(isin)) return ersatz(null, 'keine gültige ISIN');
  const land = isin.slice(0, 2), e = STEUERSAETZE[land];
  if (!e) return ersatz(land, `kein OECD-Satz für Sitzland ${land} hinterlegt`);
  if (e.satz < STEUER_UNTERGRENZE)
    return { wert: STEUER_UNTERGRENZE, quelle: 'untergrenze', land, jahr: e.jahr, oecd: e.satz, methode: STEUERSATZ_METHODE,
      note: `Steuersatz ${pz(STEUER_UNTERGRENZE)} (Mindeststeuer; Sitzland ${land} laut OECD ${e.jahr}: ${pz(e.satz)})` };
  return { wert: e.satz, quelle: 'oecd_sitz', land, jahr: e.jahr, oecd: e.satz, methode: STEUERSATZ_METHODE,
    note: `Steuersatz ${pz(e.satz)} (Sitzland ${land}, OECD ${e.jahr})` };
}
