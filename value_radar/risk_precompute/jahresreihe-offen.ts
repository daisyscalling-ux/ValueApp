// Leere Jahre der ROIC-Reihe Umsatz/EBITDA/FCFF (jahresreihe_offen_v1, seit 28.12.2026, P96). Nur Messung für tabellen-luecken.ts;
// Bewertung und Score lesen das Feld nicht. Immer gesetzt, auch ohne Lücke: Fehlt das Feld, wurde nicht geprüft.
export const JAHRESREIHE_METHODE = 'jahresreihe_offen_v1';
export const JAHRESREIHE_JAHRE = 4;
export interface JahresreiheOffen { methode: typeof JAHRESREIHE_METHODE; jahre: number; status: string | null; umsatz: number[]; ebitda: number[]; fcf: number[] }
export function jahresreiheOffen(fund: Record<string, any>): JahresreiheOffen {
  const jr = (Array.isArray(fund.jahresreihe) ? fund.jahresreihe : []).slice(-JAHRESREIHE_JAHRE) as Record<string, any>[];
  const leer = (k: string) => jr.filter((z) => typeof z[k] !== 'number' || !Number.isFinite(z[k])).map((z) => Number(z.jahr));
  return { methode: JAHRESREIHE_METHODE, jahre: jr.length, status: jr.length ? null : String(fund.jahresreihe_status ?? 'ROIC-Mehrjahresblöcke fehlen'), umsatz: leer('umsatz'), ebitda: leer('ebitda'), fcf: leer('fcf') };
}
