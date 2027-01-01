// KBV je Jahr aus ROIC für die Lückenmessung (kbv_roic_v1, seit 01.01.2027, P109). Bewertung und Score lesen das Feld nicht.
// Nur bei Titeln, denen ein KBV fehlt; die Regel selbst steht in kennzahlen-je-aktie.ts (kbvAusRoic) und wird dort wie in der App angewendet.
import { kbvRoicZeilen, kennzahlenJeAktie, KBV_ROIC_METHODE, type KbvRoic } from './src/lib/kennzahlen-je-aktie';
export interface KbvLuecke { methode: typeof KBV_ROIC_METHODE; jahre: KbvRoic[] }
export function kbvFuerLuecken(fund: Record<string, any>, now = Date.now()): KbvLuecke | null {
  const je = kennzahlenJeAktie(fund._fundamental_supplement, { price: fund.price, currency: fund.currency, market_cap: fund.market_cap }, now);
  if (!je.jahre.some((x) => x.kbvFehlt)) return null;
  const jahre = kbvRoicZeilen(fund._roic_raw?.multiples);
  return jahre.length ? { methode: KBV_ROIC_METHODE, jahre } : null;
}
