// Geprüfte Gattungs-ISIN (seit 28.11.2026). ROIC liefert bei einigen Notierungen die ISIN einer anderen Aktiengattung
// (Kesko B, Orion B, Stora Enso R: A-Aktie; XETR:VOW3: Stammaktie; STO:VOLV_B: A-Aktie). Die Pipeline korrigiert sie mit
// Quelle und Prüfdatum (reviewed_listing_reference.json, listing_reference_status 'applied'); die Scannerzeile trägt die
// korrigierte ISIN und die Ausgangs-ISIN. Die App übernimmt die Korrektur nur, wenn die Notierung gleich ist, die
// Ausgangs-ISIN genau der ROIC-ISIN entspricht, beide ISIN gültig aufgebaut sind, eine https-Quelle vorliegt und die Prüfung
// höchstens ISIN_KORREKTUR_MAX_TAGE alt ist. Kurs- und Finanzdaten ändert die Korrektur nie, nur die Identität.

export const ISIN_KORREKTUR_MAX_TAGE = 183;   // Prüfungen der Pipeline gelten rund sechs Monate (review_until)
const ISIN = /^[A-Z]{2}[A-Z0-9]{9}[0-9]$/;

export interface IsinKorrektur { von: string; nach: string; geprueft_am: string; quellen: string[] }

/** Prüfsumme nach ISO 6166 (Luhn über die Ziffernfolge). */
export function isinGueltig(s: unknown): s is string {
  if (typeof s !== 'string' || !ISIN.test(s)) return false;
  const ziffern = [...s].map((c) => (c >= 'A' ? String(c.charCodeAt(0) - 55) : c)).join('');
  let summe = 0;
  for (let i = 0; i < ziffern.length; i++) {
    let d = Number(ziffern[ziffern.length - 1 - i]);
    if (i % 2 === 1) { d *= 2; if (d > 9) d -= 9; }
    summe += d;
  }
  return summe % 10 === 0;
}

/** Korrektur aus der Scannerzeile, wenn alle Bedingungen erfüllt sind; sonst null (dann gilt die ROIC-ISIN unverändert). */
export function isinKorrektur(row: Record<string, any> | null | undefined, fund: { listing?: unknown; isin?: unknown }, now = Date.now()): IsinKorrektur | null {
  if (!row || row.listing_reference_status !== 'applied') return null;
  const listing = String(fund.listing ?? '').toUpperCase();
  if (!listing.includes(':') || String(row.listing_symbol ?? '').toUpperCase() !== listing) return null;
  const von = String(fund.isin ?? '').toUpperCase(), nach = String(row.isin ?? '').toUpperCase();
  if (!isinGueltig(von) || !isinGueltig(nach) || von === nach) return null;
  if (String(row.listing_reference_original?.isin ?? '').toUpperCase() !== von) return null;
  const quellen = Array.isArray(row.listing_reference_sources) ? row.listing_reference_sources.filter((q: unknown) => typeof q === 'string' && q.startsWith('https://')).slice(0, 5) : [];
  if (!quellen.length) return null;
  const am = String(row.listing_reference_reviewed_at ?? '');
  const t = /^\d{4}-\d{2}-\d{2}$/.test(am) ? Date.parse(am + 'T00:00:00Z') : NaN;
  if (!Number.isFinite(t) || t > now + 86400_000 || now - t > ISIN_KORREKTUR_MAX_TAGE * 86400_000) return null;
  return { von, nach, geprueft_am: am, quellen };
}
