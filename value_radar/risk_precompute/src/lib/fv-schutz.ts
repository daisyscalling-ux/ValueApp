// Schutzregeln beim Nachrechnen des Fair Value (fv_schutz_nachrechnung_v1, seit 23.12.2026, P54 Paket 2). Greift der
// Zyklusmitte- oder der Korrektur-Schutz, gilt der Fair Value eines Vergleichslaufs; Kernmethoden und Gewichte stammen aber aus dem
// eigentlichen Lauf. Vorher verwarf die Leseprüfung solche Scannerzeilen als „nicht nachrechenbar“ (81 Titel am 23.12.).
// Der Vergleichswert wird nicht blind übernommen: Methode, Modell, Richtung, Wertebereich und Anteil müssen zur Regel passen.
// Reihenfolge wie fairValue: erst Zyklusmitte, dann Korrekturen.
import { AUSREISSER_GRENZE_METHOD, ausreisserGrenze, type Playbook, FAIR_VALUE_MAX_MULT, FAIR_VALUE_MIN_MULT, KBV_AUSFALL_METHOD, KORREKTUR_SCHUTZ_FINANZ_METHOD, KORREKTUR_SCHUTZ_METHOD, ZYKLUS_MITTE_METHODE, kbvAusfallAnteil } from './valuation';

export const FV_SCHUTZ_NACHRECHNUNG = 'fv_schutz_nachrechnung_v1';
/** Spielraum der Richtungsprüfung: Kernwerte sind auf Cent, Gewichte gerundet. */
export const SCHUTZ_RICHTUNG_TOLERANZ = 0.005;
export type SchutzRegel = 'zyklusmitte' | 'korrektur' | 'kbv_ausfall';
export interface SchutzErgebnis { wert: number | null; regeln: SchutzRegel[]; grund: string | null }

type Row = Record<string, any>;
const positiv = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v) && v > 0;
const objekt = (v: unknown): Row | null => (v && typeof v === 'object' && !Array.isArray(v) ? v as Row : null);

/** Ausreißer begrenzen (ausreisser_grenze_v1, seit 23.12.2026, P63) beim Lesen neu rechnen: aus Methodenwerten, geplanten Gewichten
 *  und Kurs; gespeicherter Wert und Kennzeichen werden nur verglichen. schnitt: ungedeckelter Schnitt der Kernmethoden. */
export const GRENZE_TOLERANZ = 0.02;
export function grenzeAnwenden(schnitt: number, preis: number | null, grenze: unknown, werte: Record<string, number>, playbook: unknown): { wert: number | null; angewandt: boolean; grund: string | null } {
  const nein = (grund: string) => ({ wert: null, angewandt: false, grund }), g = objekt(grenze);
  if (!g) return { wert: schnitt, angewandt: false, grund: null };
  const plan = objekt(g.plan), ks = Object.keys(werte);
  if (g.methode !== AUSREISSER_GRENZE_METHOD) return nein('Ausreißergrenze mit unbekannter Methode');
  if (!plan || !ks.length || Object.keys(plan).length !== ks.length || ks.some((k) => !positiv(plan[k]) || plan[k] > 1)) return nein('Ausreißergrenze: geplante Gewichte passen nicht zu den Methoden');
  if (typeof g.kgv_faktor !== 'number' || !(g.kgv_faktor >= 0 && g.kgv_faktor <= 1)) return nein('Ausreißergrenze: Gewicht des begründeten KGV außerhalb 0–1');
  const neu = ausreisserGrenze(werte, plan as Record<string, number>, preis, playbook as Playbook, g.kgv_faktor);
  if (!neu || !positiv(g.fv_grenze) || Math.abs(neu.wert / g.fv_grenze - 1) > GRENZE_TOLERANZ && Math.abs(neu.wert - g.fv_grenze) > 0.01) return nein('Ausreißergrenze lässt sich nicht nachrechnen');
  const deutlich = Math.abs(neu.wert / schnitt - 1) > GRENZE_TOLERANZ && Math.abs(neu.wert - schnitt) > 0.01;
  if (deutlich && (g.angewandt === true) !== (neu.wert < schnitt)) return nein('Ausreißergrenze widerspricht ihrer Richtung');
  return { wert: Math.min(schnitt, neu.wert), angewandt: g.angewandt === true, grund: null };
}

/** nach: gewichteter, gedeckelter Schnitt der Kernmethoden. Ergebnis: Fair Value nach den Schutzregeln oder ein konkreter Grund. */
export function schutzAnwenden(nach: number, preis: number | null, zyklus: unknown, korrektur: unknown, playbook: unknown, kern: readonly string[]): SchutzErgebnis {
  const regeln: SchutzRegel[] = [], nein = (grund: string): SchutzErgebnis => ({ wert: null, regeln: [], grund });
  const imBand = (v: number) => preis === null || (v >= preis * FAIR_VALUE_MIN_MULT * (1 - SCHUTZ_RICHTUNG_TOLERANZ) && v <= preis * FAIR_VALUE_MAX_MULT * (1 + SCHUTZ_RICHTUNG_TOLERANZ));
  const passt = (senkt: boolean, wert: number, ohne: number) => senkt ? wert >= ohne * (1 - SCHUTZ_RICHTUNG_TOLERANZ) : wert <= ohne * (1 + SCHUTZ_RICHTUNG_TOLERANZ);
  let wert = nach;
  const z = objekt(zyklus), k = objekt(korrektur);
  if (z?.geschuetzt === true) {
    if (z.methode !== ZYKLUS_MITTE_METHODE || z.angewandt !== true || playbook !== 'cyclical') return nein('Zyklusmitte-Schutz mit unbekannter Methode oder falschem Modell');
    if (!positiv(z.fv_ohne) || !imBand(z.fv_ohne)) return nein('Zyklusmitte-Schutz ohne gültigen Vergleichswert');
    if (!['abwaerts', 'aufwaerts'].includes(z.richtung) || !passt(z.richtung === 'abwaerts', wert, z.fv_ohne)) return nein('Zyklusmitte-Schutz widerspricht seiner Richtung');
    wert = z.fv_ohne; regeln.push('zyklusmitte');
  }
  const ka = objekt(k?.kbv_ausfall);
  if (k && (k.geschuetzt === true || ka)) {
    if (k.methode !== (playbook === 'cyclical' ? KORREKTUR_SCHUTZ_METHOD : playbook === 'financial' ? KORREKTUR_SCHUTZ_FINANZ_METHOD : null)) return nein('Korrektur-Schutz mit unbekannter Methode oder falschem Modell');
    if (k.geschuetzt === true && ka) return nein('Korrektur-Schutz zugleich angewandt und ausgesetzt');
    if (!positiv(k.fv_ohne) || !imBand(k.fv_ohne)) return nein('Korrektur-Schutz ohne gültigen Vergleichswert');
    if (!['senkt', 'hebt'].includes(k.richtung) || !passt(k.richtung === 'senkt', wert, k.fv_ohne)) return nein('Korrektur-Schutz widerspricht seiner Richtung');
    if (!ka) { wert = k.fv_ohne; regeln.push('korrektur'); }
    else {
      const nurPb = Array.isArray(k.gesenkt) && k.gesenkt.length === 1 && k.gesenkt[0] === 'pb';
      if (ka.methode !== KBV_AUSFALL_METHOD || playbook !== 'cyclical' || k.richtung !== 'senkt' || !nurPb || kern.includes('pb')) return nein('Ausnahme bei ausgefallenem Buchwert unzulässig');
      if (!positiv(ka.anteil) || ka.anteil > 1 || !positiv(ka.faktor) || Math.abs(kbvAusfallAnteil(ka.faktor) - ka.anteil) > 0.002) return nein('Anteil der Ausnahme bei ausgefallenem Buchwert passt nicht zum Faktor');
      if (ka.anteil < 1) { wert = k.fv_ohne + ka.anteil * (wert - k.fv_ohne); regeln.push('kbv_ausfall'); }
    }
  }
  return { wert, regeln, grund: null };
}
