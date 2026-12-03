// Value-Trap-Prüfung (value_trap_signale_v1, seit 03.12.2026, Entscheidungen des Nutzers: vier belegte Signale, Schwellen je
// etwa die schlechtesten 10 % des Universums, Verdacht = billig und mindestens 2 Signale; erst anzeigen und messen, das Urteil
// bleibt unverändert, scoreContribution 0). Dieselbe Rechnung in Einzelanalyse und Scanner; die Pipeline speichert das Ergebnis
// täglich im Signalvergleich, damit gemessen werden kann, ob Titel mit Verdacht schlechter laufen.
// Belege (Literatur, für unser Universum noch nicht gemessen): Gewinnrevisionen (Chan, Jegadeesh, Lakonishok 1996), Momentum
// bei Value (Asness, Moskowitz, Pedersen 2013), Accruals (Sloan 1996), Piotroski F-Score (Piotroski 2000, nur Einzelanalyse).
// Kein Signal ist eine Verlustwahrscheinlichkeit oder ein Verkaufssignal.
type Row = Record<string, any>;
export const VT_METHODE = 'value_trap_signale_v1';
/** Schwellen (Messung 03.12.2026 über 1.340 Titel): Revision P10 = −4,9 %, Folgejahr P10 = −2,8 %, Gewinn > Cashflow ≈ P90. */
export const VT_REVISION = -0.05, VT_FOLGEJAHR = -0.03, VT_MOMENTUM = 40, VT_BILLIG_UPSIDE = 10, VT_MIN_SIGNALE = 2;
export const VT_KONSENS_MAX_TAGE = 7, VT_ABSCHLUSS_MAX_TAGE = 460, VT_MIN_ANALYSTEN = 3, VT_PIOTROSKI_SCHWACH = 3, VT_PIOTROSKI_STARK = 7;
const KONSENS = 'consensus_0y_1y_v1', TREND = 'consensus_revenue_trend_0y_1y_v1';
const zahl = (v: unknown): v is number => typeof v === 'number' && Number.isFinite(v);
const pc = (x: number) => (x > 0 ? '+' : '') + (x * 100).toLocaleString('de-DE', { maximumFractionDigits: 1 }) + ' %';
const frisch = (iso: unknown, tage: number, now: number) => typeof iso === 'string' && Number.isFinite(Date.parse(iso)) && now - Date.parse(iso) >= -60000 && now - Date.parse(iso) <= tage * 86400000;

export type Signal = { id: 'revision' | 'folgejahr' | 'momentum' | 'cashflow' | 'piotroski'; titel: string; status: 'warnung' | 'ok' | 'offen'; text: string; zaehlt: boolean };
export type VtErgebnis = { method: string; scoreContribution: 0; signale: Signal[]; anzahl: number; offen: number; billig: boolean | null; verdacht: boolean | null; text: string };
export type VtEingaben = { upside: number | null | undefined; momentum: number | null | undefined; profil: string | null | undefined; finanzwert?: boolean;
  quelle: { estimates?: Row | null; revenue_estimates?: Row | null; annual?: Row | null } | null | undefined; piotroski?: { score: number; max: number } | null };

export function valueTrapPruefung(e: VtEingaben, now = Date.now()): VtErgebnis {
  const S: Signal[] = [], q = e.quelle ?? {};
  const add = (s: Signal) => S.push(s);
  // 1) Gewinnrevision: Konsens fürs laufende Jahr heute gegen vor 90 Tagen (Yahoo EPS-Trend derselben Datei)
  const t = q.revenue_estimates, p0 = t?.periods?.['0y'];
  if (!t || t.method !== TREND || !frisch(t.as_of, VT_KONSENS_MAX_TAGE, now)) add({ id: 'revision', titel: 'Gewinnrevision 90 Tage', status: 'offen', text: 'EPS-Trend fehlt oder ist älter als 7 Tage', zaehlt: true });
  else if (!zahl(p0?.eps_now) || !zahl(p0?.eps_90d) || p0.eps_90d <= 0) add({ id: 'revision', titel: 'Gewinnrevision 90 Tage', status: 'offen', text: 'Kein positiver Konsens vor 90 Tagen', zaehlt: true });
  else { const r = p0.eps_now / p0.eps_90d - 1; add({ id: 'revision', titel: 'Gewinnrevision 90 Tage', status: r <= VT_REVISION ? 'warnung' : 'ok', text: `Konsens laufendes Jahr ${p0.eps_90d.toFixed(2)} → ${p0.eps_now.toFixed(2)} (${pc(r)})${r <= VT_REVISION ? ': Analysten senken ihre Gewinnschätzung' : ''}`, zaehlt: true }); }
  // 2) Gewinnrückgang im Folgejahr: Konsens nächstes gegen laufendes Geschäftsjahr
  const k = q.estimates, a0 = k?.periods?.['0y'], a1 = k?.periods?.['+1y'];
  if (!k || k.method !== KONSENS || k.usable !== true || !frisch(k.as_of, VT_KONSENS_MAX_TAGE, now)) add({ id: 'folgejahr', titel: 'Gewinn im Folgejahr', status: 'offen', text: 'Konsens fehlt, ist unbrauchbar oder älter als 7 Tage', zaehlt: true });
  else if (!zahl(a0?.avg) || !zahl(a1?.avg) || a0.avg <= 0 || !(a0.analysts >= VT_MIN_ANALYSTEN) || !(a1.analysts >= VT_MIN_ANALYSTEN)) add({ id: 'folgejahr', titel: 'Gewinn im Folgejahr', status: 'offen', text: `Kein positiver Konsens mit mindestens ${VT_MIN_ANALYSTEN} Analysten je Jahr`, zaehlt: true });
  else { const r = a1.avg / a0.avg - 1; add({ id: 'folgejahr', titel: 'Gewinn im Folgejahr', status: r <= VT_FOLGEJAHR ? 'warnung' : 'ok', text: `Konsens ${a0.avg.toFixed(2)} → ${a1.avg.toFixed(2)} (${pc(r)})${r <= VT_FOLGEJAHR ? ': Gewinn soll sinken' : ''}`, zaehlt: true }); }
  // 3) Fallender Kurs: Momentum-Score der App
  if (!zahl(e.momentum)) add({ id: 'momentum', titel: 'Kursverlauf', status: 'offen', text: 'Momentum-Score fehlt', zaehlt: true });
  else add({ id: 'momentum', titel: 'Kursverlauf', status: e.momentum < VT_MOMENTUM ? 'warnung' : 'ok', text: `Momentum-Score ${Math.round(e.momentum)}${e.momentum < VT_MOMENTUM ? ': fallender Kurs (mögliches fallendes Messer)' : ''}`, zaehlt: true });
  // 4) Gewinn über Cashflow (Accruals): nur Unternehmen, bei Banken und Versicherern nicht aussagekräftig
  const a = q.annual, f = a?.fields ?? {};
  if ((e.profil && e.profil !== 'corporate') || e.finanzwert) add({ id: 'cashflow', titel: 'Gewinn gegen Cashflow', status: 'offen', text: 'Bei Finanzwerten nicht aussagekräftig', zaehlt: true });
  else if (!a || !frisch(a.end, VT_ABSCHLUSS_MAX_TAGE, now) || !zahl(f.net_income) || !zahl(f.operating_cashflow) || !zahl(f.total_assets) || f.total_assets <= 0) add({ id: 'cashflow', titel: 'Gewinn gegen Cashflow', status: 'offen', text: 'Gewinn, operativer Cashflow oder Bilanzsumme des Abschlusses fehlt', zaehlt: true });
  else { const acc = (f.net_income - f.operating_cashflow) / f.total_assets; const w = f.net_income > f.operating_cashflow && f.net_income > 0;
    add({ id: 'cashflow', titel: 'Gewinn gegen Cashflow', status: w ? 'warnung' : 'ok', text: `GJ ${String(a.end).slice(0, 4)}: Gewinn ${w ? 'über' : 'nicht über'} dem operativen Cashflow (Differenz ${pc(acc)} der Bilanzsumme)${w ? ': Gewinn nicht durch Geld gedeckt' : ''}`, zaehlt: true }); }
  // Piotroski: nur Einzelanalyse (Vorjahresbilanz), zählt nicht für den Verdacht, damit Scanner und Einzelanalyse gleich urteilen.
  if (e.piotroski && zahl(e.piotroski.score)) { const s = e.piotroski.score;
    add({ id: 'piotroski', titel: 'Piotroski F-Score', status: s <= VT_PIOTROSKI_SCHWACH ? 'warnung' : s >= VT_PIOTROSKI_STARK ? 'ok' : 'offen', text: `${s} von ${e.piotroski.max}${s <= VT_PIOTROSKI_SCHWACH ? ': schwache Bilanzentwicklung' : s >= VT_PIOTROSKI_STARK ? ': starke Bilanzentwicklung' : ': mittel'} (Hinweis, zählt nicht für den Verdacht)`, zaehlt: false }); }
  const gezaehlt = S.filter((s) => s.zaehlt), anzahl = gezaehlt.filter((s) => s.status === 'warnung').length, offen = gezaehlt.filter((s) => s.status === 'offen').length;
  const billig = zahl(e.upside) ? e.upside >= VT_BILLIG_UPSIDE : null;
  // Verdacht offen, wenn er von offenen Signalen abhängt (könnte noch die Schwelle erreichen) oder Upside fehlt.
  const verdacht = billig === null ? null : !billig ? false : anzahl >= VT_MIN_SIGNALE ? true : anzahl + offen >= VT_MIN_SIGNALE ? null : false;
  const text = verdacht === true ? `Value-Trap-Verdacht: billig (Upside ${Math.round(e.upside as number)} %) und ${anzahl} Warnsignale`
    : verdacht === false ? (billig ? `Kein Verdacht: ${anzahl} Warnsignal${anzahl === 1 ? '' : 'e'}` : 'Nicht billig (Upside unter 10 %): keine Value-Trap-Frage')
    : billig === null ? 'Verdacht offen: Upside fehlt' : `Verdacht offen: ${anzahl} Warnsignal${anzahl === 1 ? '' : 'e'}, ${offen} Signal${offen === 1 ? '' : 'e'} ohne Daten`;
  return { method: VT_METHODE, scoreContribution: 0, signale: S, anzahl, offen, billig, verdacht, text };
}

/** Scannerzeile prüfen (value_trap_pruefung): Methode, scoreContribution 0, Anzahl 0–4, Verdacht nur bei billig und ≥ 2 Signalen.
 *  Ungültig → null (Spalte und Filter bleiben leer statt falsch). */
export function pruefeVtZeile(x: unknown): { anzahl: number; verdacht: 'ja' | 'nein' | 'offen'; text: string } | null {
  const v = x as Row;
  if (!v || v.method !== VT_METHODE || v.scoreContribution !== 0 || !Number.isInteger(v.anzahl) || v.anzahl < 0 || v.anzahl > 4) return null;
  if (![true, false, null].includes(v.verdacht) || (v.verdacht === true && (v.billig !== true || v.anzahl < VT_MIN_SIGNALE))) return null;
  return { anzahl: v.anzahl, verdacht: v.verdacht === true ? 'ja' : v.verdacht === false ? 'nein' : 'offen', text: typeof v.text === 'string' ? v.text : '' };
}
