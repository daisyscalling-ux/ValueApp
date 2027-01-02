/**
 * laenderaufschlag.ts - Länderaufschlag und Urteilsdeckel für Titel aus China und Hongkong (seit 02.01.2027, P132, Entscheidung des Nutzers).
 * Aufschlag (LAENDERAUFSCHLAG_METHODE): Der HKD-Zins folgt dem US-Dollar und enthält kein Länderrisiko für China (Staatseinfluss,
 *  Kapitalverkehr, Anlegerrechte). Ohne Aufschlag wären die Titel systematisch zu günstig. Angesetzt wird der „Country Risk Premium“
 *  für China nach Damodaran (Rating A1), auf Zins und Untergrenze, damit alle Methoden mit Kapitalkosten denselben Satz tragen.
 *  Nur für die geprüften 50 Notierungen aus dem HSCEI (Kopie von daten/hscei_liste.json, im Test der Pipeline verglichen) und
 *  chinesische Firmen mit Notierung außerhalb Hongkongs (CHINA_TITEL, heute nur PDD; Beleg dort).
 *  Der Aufschlag darf den Fair Value nie erhöhen (Gewichtung von Ausreißern): dann gilt der Wert ohne ihn (evaluation.ts).
 *  Abgelaufene Prüfung: Fair Value offen, denn ohne Aufschlag sähen die Titel besser aus.
 * Deckel (LAENDERDECKEL_METHODE): „kauf“ gibt es für Hongkonger Notierungen vorerst nicht, höchstens „beobachten“, bis der
 *  Vorwärtstest Ergebnisse für diese Titel hat. Gilt für CHINA_TITEL und jede Hongkonger Notierung, auch außerhalb der Liste.
 * Grenze: Japan trägt bei Damodaran denselben Aufschlag und hier keinen; dort steckt das Risiko des Staates im eigenen Zins.
 * Identische Kopie unter ValueApp/value_radar/risk_precompute/src/lib.
 */
export const LAENDERAUFSCHLAG_METHODE = 'laenderaufschlag_china_v1', LAENDERDECKEL_METHODE = 'kauf_laenderdeckel_v1';
export const LAENDERAUFSCHLAG = {
  land: 'CN', wert: 0.0091, rating: 'A1', stand: '2026-01-05',
  name: 'Damodaran, Country Default Spreads and Risk Premiums',
  url: 'https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/ctryprem.html',
  sha256: 'ea30d57fc0858072c520930e2e5b8a5e5affdce81f7f2e1f9054efab79959dbc',
  reviewed_on: '2027-01-02', review_expires: '2027-06-30',
} as const;
/** Notierung -> ISIN der Hongkonger Gattung. */
export const HSCEI_TITEL: Readonly<Record<string, string>> = {'HKEX:939':'CNE1000002H1','HKEX:9988':'KYG017191142','HKEX:700':'KYG875721634','HKEX:1398':'CNE1000003G1','HKEX:1810':'KYG9830T1067','HKEX:941':'HK0941009539','HKEX:3988':'CNE1000001Z5','HKEX:3690':'KYG596691041','HKEX:883':'HK0883013259','HKEX:2318':'CNE1000003X6','HKEX:9999':'KYG6427A1022','HKEX:6160':'CH1391448177','HKEX:981':'KYG8020E1199','HKEX:1211':'CNE100000296','HKEX:857':'CNE1000003W8','HKEX:3968':'CNE1000002M1','HKEX:1288':'CNE100000Q43','HKEX:2628':'CNE1000002L3','HKEX:9888':'KYG070341048','HKEX:9618':'KYG8208B1014','HKEX:2899':'CNE100000502','HKEX:1088':'CNE1000002R0','HKEX:1801':'KYG4818G1010','HKEX:9987':'US98850P1093','HKEX:992':'HK0992009065','HKEX:9961':'KYG9066F1019','HKEX:2328':'CNE100000593','HKEX:2020':'KYG040111059','HKEX:386':'CNE1000002Q2','HKEX:9992':'KYG7170M1033','HKEX:2423':'KYG5223Y1089','HKEX:1109':'KYG2108Y1052','HKEX:9633':'CNE100004272','HKEX:175':'KYG3777B1032','HKEX:3328':'CNE100000205','HKEX:1024':'KYG532631028','HKEX:267':'HK0267001375','HKEX:2057':'KYG9897K1058','HKEX:9868':'KYG982AW1003','HKEX:1093':'HK1093012172','HKEX:1378':'KYG211501005','HKEX:2015':'KYG5479M1050','HKEX:3692':'KYG549581067','HKEX:688':'HK0688002218','HKEX:9926':'KYG0146B1032','HKEX:9660':'KYG4602S1057','HKEX:762':'HK0000049939','HKEX:6618':'KYG5074A1004','HKEX:2513':'CNE100007DH9','HKEX:100':'KYG6181S1093'};
/** Chinesische Firmen an anderen Börsen: Notierung -> ISIN. Kuratiert mit Beleg; die Prüfung läuft mit der des Aufschlags ab.
 *  PDD: Jahresbericht 20-F für 2025 (Kaimaninseln, Abschluss in Yuan, Umsatz vor allem von Händlern in China). Gelesen über eine
 *  Zusammenfassung Dritter, nicht im Original; den Anteil von Temu außerhalb Chinas nennt sie nicht. Deshalb ohne Prüfsumme. */
export const CHINA_TITEL: Readonly<Record<string, { isin: string; quelle: string; reviewed_on: string; review_expires: string }>> = {
  'NASDAQ:PDD': { isin: 'US7223041028', quelle: 'https://www.sec.gov/Archives/edgar/data/0001737806/000110465926050727/pdd-20251231x20f.htm', reviewed_on: '2027-01-02', review_expires: '2027-06-30' },
};
export const LAENDERDECKEL_GRUND = 'Titel aus China oder Hongkong: vorerst höchstens „beobachten“, bis der Vorwärtstest Ergebnisse für diese Titel hat';

type Row = Record<string, any>;
/** Hongkonger Notierung in der Schreibweise HKEX:700, sonst null. */
export function hongkongNotierung(f: Row | null | undefined): string | null {
  for (const s of [f?._supplement_symbol, f?._listing_symbol, f?.listing_symbol, f?.symbol]) {
    const m = typeof s === 'string' ? /^HK(?:EX|G):0*(\d+)$/.exec(s.trim().toUpperCase()) : null;
    if (m) return 'HKEX:' + m[1];
  }
  const t = typeof f?.ticker === 'string' ? /^0*(\d+)\.HK$/.exec(f.ticker.trim().toUpperCase()) : null;
  return t ? 'HKEX:' + t[1] : null;
}
/** Chinesische Firma an einer anderen Börse (CHINA_TITEL), sonst null. Das Kürzel allein zählt nur, wenn keine Notierung angegeben ist. */
export function chinaNotierung(f: Row | null | undefined): string | null {
  const s = [f?._supplement_symbol, f?._listing_symbol, f?.listing_symbol, f?.symbol].filter((x): x is string => typeof x === 'string' && x.includes(':')).map(x => x.trim().toUpperCase());
  const kurz = typeof f?.ticker === 'string' ? f.ticker.trim().toUpperCase() : null;
  return Object.keys(CHINA_TITEL).find(n => s.length ? s.includes(n) : n.split(':')[1] === kurz) ?? null;
}
/** Deckel „höchstens beobachten“: jede Hongkonger Notierung und CHINA_TITEL. */
export const laenderDeckel = (f: Row | null | undefined): boolean => hongkongNotierung(f) !== null || chinaNotierung(f) !== null;
export interface Laenderaufschlag { wert: number; abgelaufen: boolean; text: string }
/** Aufschlag dieser Notierung, null außerhalb der Liste. Die Notierung entscheidet: ROIC nennt für 20 Titel die ISIN der Festlandaktie
 *  oder des US-ADR; eine fehlende ISIN-Korrektur darf den Aufschlag nicht entfernen. */
export function laenderaufschlag(f: Row | null | undefined, now = Date.now()): Laenderaufschlag | null {
  const n = hongkongNotierung(f), c = chinaNotierung(f);
  if (!c && (!n || !Object.prototype.hasOwnProperty.call(HSCEI_TITEL, n))) return null;
  const fristen = [LAENDERAUFSCHLAG.review_expires, ...(c ? [CHINA_TITEL[c]!.review_expires] : [])];
  const abgelaufen = !fristen.every(d => now <= Date.parse(d + 'T23:59:59Z'));
  return { wert: LAENDERAUFSCHLAG.wert, abgelaufen, text: `einschließlich Länderaufschlag China ${(LAENDERAUFSCHLAG.wert * 100).toFixed(2)} % (Damodaran, Stand ${LAENDERAUFSCHLAG.stand})` };
}
/** Grund für einen offenen Fair Value bei abgelaufener Prüfung, sonst null. */
export function laenderaufschlagOffen(f: Row | null | undefined, now = Date.now()): string | null {
  return laenderaufschlag(f, now)?.abgelaufen ? `Fair Value offen: Länderaufschlag China seit ${LAENDERAUFSCHLAG.review_expires} nicht mehr geprüft; ohne ihn sähe der Titel zu günstig aus` : null;
}
