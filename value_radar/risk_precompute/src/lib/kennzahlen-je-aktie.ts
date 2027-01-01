/**
 * kennzahlen-je-aktie.ts - Bewertung je Aktie in der Einzelanalyse (seit 26.11.2026, Wunsch des Nutzers).
 * Je Geschäftsjahr: KGV, KBV, Graham-Zahl (KGV × KBV; Graham sah ≤ 22,5 als günstig; seit 06.12.2026 ohne Färbung), Gewinn je Aktie, Gewinn,
 * Gewinnwachstum, Dividende je Aktie und Dividendenrendite. Dazu aktuell: KGV, KBV, Graham-Zahl, PEG und Forward-KGV für
 * die nächsten zwei Geschäftsjahre (Analystenkonsens). Nur Anzeige, kein Score (scoreContribution 0).
 * Daten: Pipeline-Block per_share (yahoo_annual_per_share_v1) und estimates (consensus_0y_1y_v1) derselben Ergänzungsdatei.
 * Prüfungen: Methode, Stichtage, Alter, Wertebereiche; Verhältnisse nur, wenn Abschluss- und Kurswährung dieselbe Einheit
 * haben (GBP/GBp umgerechnet). ADR mit abweichender Aktienbasis: Forward-KGV offen. Fehlendes bleibt offen mit Grund.
 */
import type {PegWachstum} from './value-inputs';
import { unitRate, sharesPerUnit, epsBerichtGueltig, EPS_BERICHT_METHODE } from './fundamental-supplement';
import {JAHRESTAUSCH_METHODE} from './jahrestausch';
export const PER_SHARE_METHOD='yahoo_annual_per_share_v1', ESTIMATES_METHOD='consensus_0y_1y_v1';
export const GRAHAM_GRENZE=22.5, PER_SHARE_MAX_ALTER_TAGE=550, ESTIMATES_MAX_ALTER_TAGE=7;
/** Höchstens so viele Geschäftsjahre (seit 26.11.2026 mit Archiv, vorher 6). Herkunft je Jahr: Yahoo-Lieferung oder Archiv. */
export const PER_SHARE_MAX_JAHRE=20, PER_SHARE_HERKUNFT=['yahoo','archiv','sec','edinet'] as const;
/** Ältere japanische Jahre aus EDINET (seit 27.11.2026, Pipeline edinet_per_share_export_v1): Block mit Abgleich (≥ 1 Jahr, ≤ 2 %),
 *  je Jahr JPY, docID, EDINET-Adresse, Split-Faktor > 0 oder offen. Buchwert je Aktie kommt direkt (fields.bvps). */
export const EDINET_PER_SHARE_METHOD='edinet_per_share_export_v1';
/** Ältere US-Jahre aus SEC-10-K (seit 27.11.2026, Pipeline sec_annual_per_share_v1). Beim Lesen geprüft: Block mit Methode,
 *  Prüfsumme und Abgleich (mindestens 1 Jahr, höchstens 2 % Abweichung), je Jahr USD, Accession, SEC-Adresse, Split-Faktor. */
export const SEC_PER_SHARE_METHOD='sec_annual_per_share_v1', SEC_PS_TOLERANZ=0.02;
/** EPS aus früherem Yahoo-Abruf (seit 12.12.2026, Pipeline per_share_eps_frueher_v1): Yahoo liefert das verwässerte EPS seit
 *  01.12.2026 nicht mehr. Gültig nur in Yahoo- oder Archivjahren mit Methode und Lieferdatum; sonst bleibt das EPS offen. */
export const PS_EPS_FRUEHER_METHOD='per_share_eps_frueher_v1';
/** Lücken aus dem eigenen Bestand (jahr_aus_bestand_v1, seit 29.12.2026, P96): Fehlt im Yahoo- oder Archivjahr Gewinn, Eigenkapital oder EPS,
 *  zählt der geprüfte Jahresabschluss derselben Datei (Stichtag ±7 Tage, gleiche Währung), aber nur, wenn er in sich stimmig ist:
 *  EPS × Aktien trifft den Gewinn (±10 %, Spielraum für Verwässerung und Vorzugsdividenden). Das schließt falsche Aktienbasen aus
 *  (Hitachi Construction: Split 3:1; Medline: EPS nur seit dem Börsengang). Fehlt der Gewinn, muss der SEC-Wert das EPS bestätigen (±2 %).
 *  Ältere Jahre: SEC-Wert aus dem früheren Abgleich mit Yahoo, bestätigt durch Gewinn ÷ Aktien des Jahres oder, ohne Gewinn, durch den
 *  Abschluss (gleiche Aktienbasis). Vorhandene Werte werden nie ersetzt. */
export const BESTAND_METHODE='jahr_aus_bestand_v1', BESTAND_STIMMIG=0.10, BESTAND_TAGE=7;
/** Passen Gewinn je Aktie, Gewinn und Aktienzahl eines Jahres zusammen? (jahr_stimmig_v1, seit 29.12.2026, P98, Entscheidung des Nutzers.)
 *  EPS × Aktien ÷ Gewinn muss zwischen 1/STIMMIG_FAKTOR und STIMMIG_FAKTOR liegen (Rundung des EPS auf einen Cent erlaubt). Sonst, vom
 *  jüngsten zum ältesten Jahr, gemessen an der Aktienzahl des Folgejahres (im jüngsten Jahr: heutige Aktienzahl aller Gattungen):
 *  - Aktienzahl daneben, Gewinn ÷ EPS trifft (AKTIEN_MIN bis AKTIEN_MAX): andere Aktienart oder ADR (Berkshire B, HSBC, Lindt PS). Das KBV
 *    rechnet mit Gewinn ÷ EPS als Aktienzahl, gekennzeichnet.
 *  - Aktienzahl trifft: Das EPS ist verdächtig. Belegt eine Quelle den Wert (10-K, EDINET, SEC-Abgleich, Geschäftsbericht, geprüfter Abschluss),
 *    bleibt er (Vorzugsdividenden, Minderheiten: TKO, Carvana). Sonst ersetzt ihn der SEC-, EDINET- oder Abschlusswert, wenn dieser zu
 *    Gewinn ÷ Aktien passt; sonst bleibt er offen.
 *  - Nichts trifft oder kein Maßstab: KBV offen, unbelegtes EPS offen.
 *  SEC-Jahre ohne Kennzeichnung abspaltung_stichtag_v1 (vor dem 29.12.2026 erzeugt) können EPS und Aktienzahl auf verschiedener Basis
 *  tragen (eBay 2013, PayPal). Dort wird nur ein grober Meldefehler (Aktienzahl unter SEC_GROB des Maßstabs) berichtigt, sonst bleibt das KBV offen.
 *  Abweichungen unter Faktor 1,6 bleiben unentdeckt. */
export const STIMMIG_METHODE='jahr_stimmig_v1', STIMMIG_FAKTOR=1.6, AKTIEN_MIN=0.8, AKTIEN_MAX=1.25, EPS_RUNDUNG=0.005, ABWEICHUNG_MAX=0.25, ABSPALTUNG_METHODE='abspaltung_stichtag_v1', SEC_GROB=0.2;
/** Yahoo-Jahre vor einer Abspaltung (abspaltung_yahoo_v1, seit 29.12.2026, P100, Entscheidung des Nutzers): Yahoo bereinigt den Kurs, nicht aber EPS
 *  und Aktienzahl. Die Pipeline hängt den per SEC belegten Faktor an, die Rohwerte bleiben. Hier wird er nachgerechnet (abspaltungsFaktor) und erst
 *  nach allen Prüfungen angewendet: EPS ÷ Faktor, Aktienzahl × Faktor. Ungültige Angabe: EPS, KGV und KBV des Jahres bleiben offen. */
export const ABSPALTUNG_YAHOO='abspaltung_yahoo_v1', ABSPALTUNG_GEWINN=0.10, ABSPALTUNG_VIELFACHE=[1,2,3,4,5,8,10];
/** Umrechnung bei zwei Währungen (ezb_jahreskurs_v1, seit 01.01.2027, P127, Entscheidung des Nutzers): Die Pipeline hängt den EZB-Referenzkurs
 *  vom Tag des Aktienkurses an (höchstens EZB_TAGE_MAX Tage davor). Hier geprüft (Methode, Quelle, Prüfsumme, Währungen, Tag) und aus den beiden
 *  EUR-Kursen neu gerechnet. Nur KGV, KBV und Graham-Zahl; Gewinn je Aktie bleibt in der Abschlusswährung.
 *  Aktienbasis nur mit belegtem Verhältnis (share_basis). Bei ADR ungleich 1:1 nennt Yahoo das EPS je Jahr mal je Aktie, mal je ADR:
 *  EPS × Aktien ÷ Gewinn entscheidet (1 oder Verhältnis, je Faktor STIMMIG_FAKTOR); passt beides oder nichts, bleibt das KGV offen.
 *  Gegenprobe ROIC vom 01.01.2027: KBV 302 Jahre, 93,7 % auf 1 %; KGV 275 Jahre, 91,6 % auf 5 % genau. */
export const EZB_JAHRESKURS='ezb_jahreskurs_v1', EZB_HISTORIE='https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip', EZB_TAGE_MAX=7;
/** EPS einzelner japanischer Jahre aus der EDINET-Fünfjahresübersicht (eps_edinet_jahr_v1, seit 01.01.2027, P109): Yahoo nennt das Jahr ohne EPS.
 *  Hier geprüft: EDINET-Abgleich der Datei gültig, JPY, docID und Prüfsumme, Gewinn laut Bericht auf EDINET_JAHR_GEWINN gleich, EPS × Aktien trifft
 *  den Gewinn (BESTAND_STIMMIG), kein Split nach dem Stichtag. Sonst bleibt das EPS offen. */
export const EPS_EDINET_JAHR='eps_edinet_jahr_v1', EDINET_JAHR_GEWINN=0.01;
type Row=Record<string,any>;
const f=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
const pos=(v:unknown):v is number=>f(v)&&v>0;
const datum=(v:unknown):v is string=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v));
export type JahrJeAktie={ende:string;jahr:number;kurs:number|null;kursDatum:string|null;eps:number|null;gewinn:number|null;gewinnWachstum:number|null;
 kgv:number|null;kbv:number|null;graham:number|null;dividende:number|null;rendite:number|null;
 /** Archiviertes Jahr: Datum der letzten Lieferung durch Yahoo (per_share_archive_v1), sonst null. */
 archiv:string|null;
 /** Jahr aus einem SEC-10-K: Accession, sonst null. */
 sec:string|null;
 /** Jahr aus einem EDINET-Jahresbericht: docID, sonst null. */
 edinet:string|null;
 /** EPS aus früherem Yahoo-Abruf (per_share_eps_frueher_v1): Lieferdatum, sonst null. */
 epsFrueher:string|null;
 /** EPS aus dem Geschäftsbericht (eps_geschaeftsbericht_v1, seit 21.12.2026): Fundstelle, sonst null. */
 epsBericht:string|null;
 /** Fehlendes EPS aus dem EDINET-Jahresbericht (eps_edinet_jahr_v1): docID und ob nur das unverwässerte berichtet ist, sonst null. */
 epsEdinet:{docID:string;unverwaessert:boolean}|null;
 /** Aus dem geprüften Jahresabschluss derselben Datei ergänzt (jahr_aus_bestand_v1). */
 ausAbschluss:('eps'|'gewinn'|'eigenkapital')[];
 /** EPS aus dem SEC-Abgleich ergänzt (jahr_aus_bestand_v1). */
 epsSec:boolean;
 /** Unbelegtes EPS widersprach Gewinn ÷ Aktien und wurde ersetzt (jahr_stimmig_v1). */
 epsErsetzt:{quelle:'SEC-Jahresbericht (10-K)'|'EDINET-Jahresbericht'|'geprüfter Jahresabschluss';alt:number}|null;
 /** Aktienzahl für das KBV aus Gewinn ÷ Gewinn je Aktie (jahr_stimmig_v1). */
 aktienAusGewinn:boolean;
 /** Auf die Kursbasis nach einer Abspaltung umgerechnet (abspaltung_yahoo_v1): Faktor und gemeldetes EPS, sonst null. */
 abspaltung:{faktor:number;epsGemeldet:number|null}|null;
 /** Grund, warum EPS und KGV bzw. KBV trotz vorhandener Rohwerte offen sind (jahr_stimmig_v1), sonst null. */
 epsOffen:string|null;kbvOffen:string|null;
 /** KBV fehlt nur, weil der Jahresreihe Eigenkapital oder Aktienzahl fehlt; Kurs und Währung passen (kbv_roic_v1). */
 kbvFehlt:boolean;
 /** KBV dieses Jahres von ROIC (kbv_roic_v1). */
 kbvRoic:boolean;
 /** Mit dem EZB-Kurs vom Kurstag umgerechnet (ezb_jahreskurs_v1): Abschluss- und Kurswährung (Hauptwährung), Kurs und EZB-Tag, sonst null. */
 umrechnung:{von:string;nach:string;kurs:number;datum:string}|null;
 /** Nur das KGV ist offen: EPS des ADR ohne eindeutige Aktienbasis (ezb_jahreskurs_v1), sonst null. */
 kgvOffen:string|null};
export type JeAktie={status:'ok'|'offen';grund:string;abschlussWaehrung:string;kursWaehrung:string;jahre:JahrJeAktie[];
 aktuell:{kgv:number|null;kbv:number|null;graham:number|null;peg:number|null;pegWachstum:PegWachstum|null};prognose:{jahr:string;jahrNum:number|null;/** Ende des Geschäftsjahres laut Konsens (seit 25.12.2026). */ende?:string|null;eps:number;kgv:number|null;analysten:number|null}[];hinweise:string[]};

/** EPS × Aktien ÷ Gewinn; null, wenn nicht prüfbar. */
function stimmigkeit(eps:unknown,aktien:unknown,gewinn:unknown):{falsch:boolean}|null{
 if(!f(eps)||!pos(aktien)||!f(gewinn)||gewinn===0)return null;
 return {falsch:!nahBei(eps*aktien/gewinn)&&Math.abs(eps-gewinn/aktien)>EPS_RUNDUNG};
}
const nahBei=(v:number)=>v>=1/STIMMIG_FAKTOR&&v<=STIMMIG_FAKTOR,trifft=(v:number)=>v>=AKTIEN_MIN&&v<=AKTIEN_MAX;
/** Belegter Abspaltungsfaktor eines Yahoo-Jahres: 1 ohne Angabe, null bei ungültiger Angabe. */
export function abspaltungsFaktor(j:Row):number|null{
 const a=j.abspaltung;if(a==null)return 1;
 const b=a.beleg,k=a.zusammenlegung,nah=(x:number,y:number,t:number)=>Math.abs(x-y)<=t*Math.max(Math.abs(x),Math.abs(y),.01);
 if(a.method!==ABSPALTUNG_YAHOO||j.currency!=='USD'||!pos(a.faktor)||!pos(k)||!ABSPALTUNG_VIELFACHE.some((v)=>Math.abs(k-v)<1e-6||Math.abs(k-1/v)<1e-6))return null;
 if(!Array.isArray(a.splits)||!a.splits.length||!a.splits.every((s:Row)=>datum(s?.date)&&s.date>j.end&&pos(s.ratio)))return null;
 if(!nah(a.splits.reduce((p:number,s:Row)=>p*s.ratio,1)*k,a.faktor,.001))return null;
 if(!datum(b?.ende)||!f(b.sec)||!pos(b.faktor))return null;
 if(b.ende===j.end&&(!nah(b.faktor,a.faktor,.001)||(b.art==='eps'&&b.yahoo!==j.fields?.eps_diluted)))return null;
 return (b.art==='eps'?f(b.yahoo)&&nah(b.sec*b.faktor,b.yahoo,SEC_PS_TOLERANZ)&&Math.abs(b.sec*b.faktor-b.yahoo)<Math.abs(b.sec-b.yahoo):b.art==='gewinn'&&k===1&&f(b.gewinn_je_aktie)&&b.gewinn_je_aktie!==0&&Math.abs(b.sec*b.faktor/b.gewinn_je_aktie-1)<=ABSPALTUNG_GEWINN+1e-6)?a.faktor:null;
}
const haupt=(w:unknown)=>w==='GBp'||w==='GBX'?'GBP':w;
/** Geprüfter EZB-Kurs eines Jahres; null, wenn eine Angabe fehlt oder nicht passt. */
export function jahresKurs(j:Row,kw:string):{von:string;nach:string;kurs:number;datum:string}|null{
 const u=j?.umrechnung,k=j?.kurs?.datum;
 if(u?.method!==EZB_JAHRESKURS||u.source_url!==EZB_HISTORIE||!/^[0-9a-f]{64}$/.test(String(u.sha256))||!Number.isFinite(Date.parse(u.importiert)))return null;
 if(u.von!==haupt(j.currency)||u.nach!==haupt(kw)||u.von===u.nach||!pos(u.eur_von)||!pos(u.eur_nach)||!datum(u.datum)||!datum(k))return null;
 const tage=(Date.parse(k)-Date.parse(u.datum))/86400000;if(tage<0||tage>EZB_TAGE_MAX)return null;
 const kurs=u.eur_nach/u.eur_von;return pos(u.faktor)&&Math.abs(u.faktor/kurs-1)<=1e-4?{von:u.von,nach:u.nach,kurs,datum:u.datum}:null;
}
/** Gewinn je notiertem Anteil bei ADR-Verhältnis r ≠ 1: je Aktie gemeldet → × r, je ADR gemeldet → unverändert, sonst null. */
function epsJeAnteil(eps:number|null,aktien:unknown,gewinn:unknown,r:number):number|null{
 if(eps===null||!pos(aktien)||!f(gewinn)||gewinn===0)return null;
 const q=eps*aktien/gewinn,jeAktie=nahBei(q),jeAdr=nahBei(q/r);return jeAktie===jeAdr?null:jeAktie?eps*r:eps;
}
export function kennzahlenJeAktie(sup:Row|null|undefined,fund:Row,now=Date.now()):JeAktie{
 // In der EUR-Anzeige (fundInEur) zählen Kurs und Währung der Notierung, nicht die umgerechnete Anzeige.
 const fx=f(fund._fx)&&fund._fx>0?fund._fx:null,nativ=typeof fund._native_currency==='string'&&fund._native_currency?fund._native_currency:null;
 const kursW=String(nativ??fund.currency??''),kursNativ=pos(fund.price)?(nativ&&fx?fund.price/fx:fund.price):null,hinweise:string[]=[];
 const aktuell={kgv:pos(fund.pe_trailing)?fund.pe_trailing:null,kbv:pos(fund.pb)?fund.pb:null,graham:null as number|null,peg:pos(fund.value_inputs?.peg)?fund.value_inputs.peg:null,pegWachstum:(fund.value_inputs?.peg_wachstum??null) as PegWachstum|null};
 if(aktuell.kgv!==null&&aktuell.kbv!==null)aktuell.graham=aktuell.kgv*aktuell.kbv;
 const out:JeAktie={status:'offen',grund:'',abschlussWaehrung:'',kursWaehrung:kursW,jahre:[],aktuell,prognose:[],hinweise};
 // Forward-KGV aus dem Konsens (nächste zwei Geschäftsjahre)
 const e=sup?.estimates;
 if(e?.method===ESTIMATES_METHOD&&Number.isFinite(Date.parse(e.as_of))&&now-Date.parse(e.as_of)<=ESTIMATES_MAX_ALTER_TAGE*86400000&&now>=Date.parse(e.as_of)-3600000){
  const sc=unitRate(e.currency,kursW),basis=sup?.share_basis,adr=!!basis&&sharesPerUnit(basis)!==1;   // nur 1:1-Anteile
  if(sc===null)hinweise.push(`Forward-KGV offen: Schätzung in ${e.currency}, Kurs in ${kursW}.`);
  else if(adr)hinweise.push('Forward-KGV offen: Notierung ist kein 1:1-Anteil (ADR); Schätzung je Stammaktie.');
  else for(const k of ['0y','+1y']){const p=e.periods?.[k];if(!f(p?.avg)||p.avg===0)continue;const eps=p.avg*sc;   // erwarteter Verlust: Gewinn je Aktie gezeigt, KGV offen (seit 25.12.2026, vorher fehlte die Spalte)
   out.prognose.push({jahr:datum(p.fiscal_end)?'GJ '+p.fiscal_end.slice(0,4)+'e':k,jahrNum:datum(p.fiscal_end)?Number(p.fiscal_end.slice(0,4)):null,ende:datum(p.fiscal_end)?p.fiscal_end:null,eps,kgv:kursNativ!==null&&eps>0?kursNativ/eps:null,analysten:f(p.analysts)?p.analysts:null})}
 }else if(e)hinweise.push('Forward-KGV offen: Analystenkonsens fehlt oder ist älter als 7 Tage.');
 const b=sup?.per_share;
 if(!b||b.method!==PER_SHARE_METHOD||!Array.isArray(b.jahre)){out.grund='Kennzahlen je Geschäftsjahr fehlen in der Ergänzungsdatei (nächster fundamentals-daily-Lauf).';return out}
 // Abweichende Jahre (jahr_stimmig_v1) werden nachgerechnet, nicht übernommen: Das Yahoo-Jahr muss widersprechen, der Behördenwert treffen.
 const imAbschluss=(ende:string)=>b.jahre.find((j:Row)=>j?.end===ende&&(j.herkunft===undefined||j.herkunft==='yahoo'||j.herkunft==='archiv'))?.fields;
 const belegt=([ende,x]:[string,any]):boolean=>{const fl=imAbschluss(ende);return !!fl&&f(x?.wert)&&!!stimmigkeit(x?.yahoo,fl.shares,fl.net_income)?.falsch&&f(x.wert*fl.shares/fl.net_income)&&trifft(x.wert*fl.shares/fl.net_income)};
 const abgleichOk=(a:Row|undefined):boolean=>{const ab=Object.entries((a?.abweichend??{}) as Row);if(!f(a?.jahre)||a!.jahre<0||(ab.length&&a!.method!==STIMMIG_METHODE))return false;
  return (a!.jahre>=1||ab.some(belegt))&&ab.every(([e,x])=>belegt([e,x])||(f(x?.wert)&&f(x?.yahoo)&&Math.abs(x.wert-x.yahoo)<=ABWEICHUNG_MAX*Math.max(Math.abs(x.wert),Math.abs(x.yahoo),.01)))};
 // Herkunft prüfen (seit 26.11.2026): unbekannte Herkunft oder Archivjahr ohne Lieferdatum wird verworfen, nicht angepasst.
 const sb=b.sec,secOk=!!sb&&sb.method===SEC_PER_SHARE_METHOD&&typeof sb.sha256==='string'&&sb.sha256.length>0&&abgleichOk(sb.abgleich)
  &&f(sb.abgleich?.max_abweichung)&&sb.abgleich.max_abweichung>=0&&sb.abgleich.max_abweichung<=SEC_PS_TOLERANZ;
 const secJahr=(j:Row)=>secOk&&j.currency==='USD'&&/^\d{10}-\d{2}-\d{6}$/.test(String(j.sec?.accession??''))&&String(j.sec?.source_url??'').startsWith('https://www.sec.gov/Archives/edgar/data/')&&pos(j.sec?.split_faktor);
 const eb=b.edinet,edinetOk=!!eb&&eb.method===EDINET_PER_SHARE_METHOD&&abgleichOk(eb.abgleich)&&f(eb.abgleich?.max_abweichung)&&eb.abgleich.max_abweichung>=0&&eb.abgleich.max_abweichung<=SEC_PS_TOLERANZ;
 const edinetJahr=(j:Row)=>edinetOk&&j.currency==='JPY'&&/^S[0-9A-Z]{7}$/.test(String(j.edinet?.docID??''))&&String(j.edinet?.source_url??'').startsWith('https://disclosure2.edinet-fsa.go.jp/')
  &&(j.edinet?.split_faktor===null||pos(j.edinet?.split_faktor))&&(j.edinet?.split_faktor!==null||(j.fields?.eps_diluted==null&&j.fields?.bvps==null));
 if(typeof b.edinet_status==='string'&&b.edinet_status)hinweise.push(`Keine EDINET-Jahre: ${b.edinet_status}.`);
 const gueltig=(j:Row)=>(j?.herkunft==='edinet'&&edinetJahr(j))||j?.herkunft===undefined||j.herkunft==='yahoo'||(j.herkunft==='archiv'&&Number.isFinite(Date.parse(j.zuletzt_geliefert)))||(j.herkunft==='sec'&&secJahr(j));
 if(typeof b.sec_status==='string'&&b.sec_status)hinweise.push(`Keine SEC-Jahre: ${b.sec_status}.`);
 const verworfen=b.jahre.filter((j:Row)=>datum(j?.end)&&!gueltig(j)).length;
 if(verworfen)hinweise.push(`${verworfen} Geschäftsjahr(e) verworfen: Herkunft unbekannt, Archivjahr ohne Lieferdatum oder SEC-/EDINET-Jahr ohne gültigen Nachweis.`);
 const jahre=b.jahre.filter((j:Row)=>datum(j?.end)&&gueltig(j)).sort((x:Row,y:Row)=>x.end.localeCompare(y.end)).slice(-PER_SHARE_MAX_JAHRE);
 if(!jahre.length){out.grund='Keine gültigen Geschäftsjahre.';return out}
 if(now-Date.parse(jahre.at(-1).end)>PER_SHARE_MAX_ALTER_TAGE*86400000){out.grund='Letztes Geschäftsjahr älter als 550 Tage.';return out}
 const abW=String(jahre.at(-1).currency??'');out.abschlussWaehrung=abW;
 const an=sup?.annual,af=an?.fields??{},nahe=(x:unknown,y:string)=>datum(x)&&Math.abs(Date.parse(x)-Date.parse(y))<=BESTAND_TAGE*86400000;
 const secEps=(ende:string):number|null=>{if(!secOk)return null;const t=Object.entries((sb.abgleich.je_jahr??{}) as Row).filter(([e,v])=>nahe(e,ende)&&f(v));return t.length===1?t[0][1] as number:null;};
 // SEC-Wert für Jahre, zu denen Yahoo kein EPS nennt (eps_sec_fehlend_v1, seit 01.01.2027, P109): eigener Schlüssel, kein Abgleich; gilt nur mit passender Aktienzahl.
 const secFehlend=(ende:string):number|null=>{const v=secOk?sb.abgleich.fehlend?.[ende]:null;return f(v)?v:null;};
 const splitNach=(ende:string)=>!Array.isArray(sup?.splits)||sup!.splits.some((s:Row)=>String(s?.date??'').slice(0,10)>ende);
 const passt=(eps:unknown,aktien:unknown,gewinn:unknown)=>f(eps)&&pos(aktien)&&f(gewinn)&&gewinn!==0&&Math.abs(eps*aktien/gewinn-1)<=BESTAND_STIMMIG;
 const gleichesEps=(x:unknown,y:unknown)=>f(x)&&f(y)&&y!==0&&Math.abs(x/y-1)<=SEC_PS_TOLERANZ;
 const anker=datum(an?.end)&&an.currency==='USD'&&gleichesEps(af.eps_trailing,secEps(an.end));   // SEC-Wert und Abschluss auf gleicher Aktienbasis
 let vorher:number|null=null,vorherEnde:string|null=null;const epsVerworfen:number[]=[],getauscht:number[]=[];
 const roh=jahre.map((j:Row)=>{
  const fl=j.fields??{},k=j.kurs??{};
  const kurs=pos(k.schluss)&&datum(k.datum)&&Math.abs(Date.parse(j.end)-Date.parse(k.datum))<=7*86400000?k.schluss:null;
  const kw=String(k.waehrung??kursW),einheit=unitRate(j.currency,kw),ezb=einheit===null?jahresKurs(j,kw):null,anteil=ezb?sharesPerUnit(sup?.share_basis):1;
  // Abschluss → Kurswährung: Einheiten (GBP/GBp) oder geprüfter EZB-Kurs mit belegter Aktienbasis.
  const umrechnung=anteil===null?null:ezb,sc=umrechnung?umrechnung.kurs*unitRate(umrechnung.nach,kw)!:einheit;
  // Gehaltenes EPS (seit 12.12.2026): Kennzeichnung beim Lesen prüfen; ungültig → EPS offen, Jahr bleibt.
  const qe=j.feld_quellen?.eps_diluted,yahooJahr=j.herkunft===undefined||j.herkunft==='yahoo'||j.herkunft==='archiv';
  const bericht=yahooJahr&&qe?.derivation===EPS_BERICHT_METHODE&&epsBerichtGueltig(qe,j.end,now);
  const tausch=yahooJahr&&j.currency==='JPY'&&qe?.derivation===JAHRESTAUSCH_METHODE&&/^S[0-9A-Z]{7}$/.test(String(qe.docID??''));
  if((tausch||j.feld_quellen?.net_income?.derivation===JAHRESTAUSCH_METHODE)&&j.currency==='JPY')getauscht.push(Number(j.end.slice(0,4)));
  const ausEdinet=yahooJahr&&edinetOk&&!b.edinet_status&&j.currency==='JPY'&&qe?.derivation===EPS_EDINET_JAHR&&/^S[0-9A-Z]{7}$/.test(String(qe.docID??''))&&/^[0-9a-f]{64}$/.test(String(qe.sha256))
   &&String(qe.source_url).startsWith('https://disclosure2.edinet-fsa.go.jp/')&&f(qe.gewinn_bericht)&&f(fl.net_income)&&fl.net_income!==0&&Math.abs(qe.gewinn_bericht/fl.net_income-1)<=EDINET_JAHR_GEWINN
   &&passt(fl.eps_diluted,fl.shares,fl.net_income)&&!splitNach(j.end);
  const qeOk=qe==null||bericht||tausch||ausEdinet||(yahooJahr&&qe.derivation===PS_EPS_FRUEHER_METHOD&&typeof qe.zuletzt_geliefert==='string'&&datum(qe.zuletzt_geliefert.slice(0,10)));
  if(!qeOk&&f(fl.eps_diluted))epsVerworfen.push(Number(j.end.slice(0,4)));
  let eps:number|null=f(fl.eps_diluted)&&qeOk?fl.eps_diluted:null,gewinn:number|null=f(fl.net_income)?fl.net_income:null,equity=fl.equity;
  const ausAbschluss:JahrJeAktie['ausAbschluss']=[];let epsSec=false;
  if(yahooJahr&&an&&an.currency===j.currency&&nahe(an.end,j.end)&&(passt(af.eps_trailing,af.weighted_shares??fl.shares,af.net_income)||(!f(af.net_income)&&anker))){
   if(fl.eps_diluted==null&&f(af.eps_trailing)){eps=af.eps_trailing;ausAbschluss.push('eps')}
   if(gewinn===null&&f(af.net_income)){gewinn=af.net_income;ausAbschluss.push('gewinn')}
   if(equity==null&&f(af.equity)){equity=af.equity;ausAbschluss.push('eigenkapital')}
  }
  if(eps===null&&fl.eps_diluted==null&&yahooJahr&&j.currency==='USD'){const se=secEps(j.end);if(se!==null&&(gewinn!==null?passt(se,fl.shares,gewinn):anker)){eps=se;epsSec=true}
   const sf=secFehlend(j.end);if(eps===null&&sf!==null&&j.abspaltung==null&&passt(sf,fl.shares,gewinn)){eps=sf;epsSec=true}}
  const hinten=ausAbschluss.includes('eps')||epsSec;
  const beleg=!yahooJahr||bericht||tausch||ausEdinet||hinten||gleichesEps(eps,secEps(j.end))||(!!an&&an.currency===j.currency&&nahe(an.end,j.end)&&gleichesEps(eps,af.eps_trailing));
  const faktor=yahooJahr?abspaltungsFaktor(j):1;
  return {j,fl,k,kurs,yahooJahr,faktor,kw,sc,umrechnung,anteil:anteil??1,basisOffen:ezb!==null&&anteil===null,qe,bericht,ausEdinet,eps,gewinn,equity,ausAbschluss,epsSec,beleg,aktien:pos(fl.shares)?fl.shares as number:null,
   epsErsetzt:null as JahrJeAktie['epsErsetzt'],aktienAusGewinn:false,epsOffen:null as string|null,kbvOffen:null as string|null};
 });
 // Stimmigkeit je Jahr (jahr_stimmig_v1), vom jüngsten zum ältesten Jahr.
 const abweichend=(j:Row):{wert:number;quelle:'SEC-Jahresbericht (10-K)'|'EDINET-Jahresbericht'}|null=>{
  for(const [ok,bl,w,quelle] of [[secOk,sb,'USD','SEC-Jahresbericht (10-K)'],[edinetOk,eb,'JPY','EDINET-Jahresbericht']] as const){const x=ok&&j.currency===w?bl.abgleich.abweichend?.[j.end]:null;if(f(x?.wert)&&gleichesEps(x.yahoo,j.fields?.eps_diluted))return {wert:x.wert,quelle}}
  return null};
 // Heutige Aktienzahl aller Gattungen: Marktwert ÷ Kurs (beide in derselben Anzeigewährung), sonst aus der Ergänzungsdatei.
 const mf=sup?.market?.fields;let mass:number|null=pos(fund.market_cap)&&pos(fund.price)?fund.market_cap/fund.price:pos(mf?.implied_shares_out)?mf.implied_shares_out:pos(mf?.shares_out)?mf.shares_out:null,falscheBasis:number|null=null;
 // Ohne heutige Aktienzahl gilt das jüngste stimmige Jahr als Maßstab.
 if(mass===null)mass=[...roh].reverse().find((x)=>stimmigkeit(x.eps,x.aktien,x.gewinn)?.falsch===false)?.aktien??null;
 // SEC-Jahre stehen schon auf Kursbasis: Der Maßstab wechselt am Übergang mit dem Faktor des ältesten Yahoo-Jahres.
 let uebergang=roh.find((x:Row)=>x.yahooJahr)?.faktor??1;
 for(const x of [...roh].reverse()){
  if(!x.yahooJahr&&uebergang!==1){if(mass!==null)mass*=uebergang;uebergang=1}
  const s=stimmigkeit(x.eps,x.aktien,x.gewinn),sh=x.aktien;if(sh===null)continue;
  const aktienOk=mass!==null&&nahBei(sh/mass);
  if(s===null){ // nicht prüfbar: nur die im Folgejahr als falsch erkannte Aktienbasis fällt auf
   if(falscheBasis!==null&&!aktienOk&&trifft(sh/falscheBasis))x.kbvOffen='Aktienzahl gehört wie im Folgejahr nicht zur notierten Aktie';else if(aktienOk)mass=sh;
   continue}
  if(!s.falsch){mass=sh;falscheBasis=null;continue}
  const ausGewinn=x.gewinn!/x.eps!;
  if(mass!==null&&!aktienOk&&f(ausGewinn)&&trifft(ausGewinn/mass)){
   if(x.j.herkunft==='sec'&&x.j.sec?.abspaltung!==ABSPALTUNG_METHODE&&sh/mass>=SEC_GROB)x.kbvOffen='Umrechnung des SEC-Jahres auf die heutige Aktienbasis noch nicht geprüft (Abspaltungen), folgt mit dem nächsten Abruf';
   else{x.aktien=ausGewinn;x.aktienAusGewinn=true}
   falscheBasis=sh;mass=ausGewinn;continue}
  if(!aktienOk)x.kbvOffen='Gewinn je Aktie, Gewinn und Aktienzahl passen nicht zusammen';else mass=sh;
  if(x.beleg)continue;
  const alt=x.eps!,am=abweichend(x.j),ab=!!an&&an.currency===x.j.currency&&nahe(an.end,x.j.end)&&f(af.eps_trailing)?af.eps_trailing as number:null;
  const neu=!aktienOk?null:am&&trifft(am.wert*sh/x.gewinn!)?{eps:am.wert,quelle:am.quelle}:ab!==null&&trifft(ab*sh/x.gewinn!)?{eps:ab,quelle:'geprüfter Jahresabschluss' as const}:null;
  if(neu){x.eps=neu.eps;x.epsErsetzt={quelle:neu.quelle,alt}}
  else{x.eps=null;x.epsOffen='Gewinn je Aktie widerspricht Gewinn ÷ Aktienzahl, keine zweite Quelle bestätigt ihn'}
 }
 // Abspaltung: nach allen Prüfungen auf Kursbasis umrechnen.
 const umgerechnet=roh.map((x:Row)=>{
  if(x.faktor===1)return {...x,abspaltung:null as JahrJeAktie['abspaltung']};
  if(x.faktor===null){const g='Umrechnung nach Abspaltung nicht belegt';return {...x,eps:null,epsOffen:x.epsOffen??g,kbvOffen:x.kbvOffen??g,abspaltung:null}}
  return {...x,eps:x.eps===null?null:x.eps/x.faktor,aktien:x.aktien===null?null:x.aktien*x.faktor,abspaltung:{faktor:x.faktor,epsGemeldet:x.eps}};
 });
 for(const {abspaltung,j,fl,k,kurs,kw,sc,umrechnung,anteil,basisOffen,qe,bericht,ausEdinet,eps,gewinn,equity,ausAbschluss,epsSec,aktien,epsErsetzt,aktienAusGewinn:ausG,epsOffen,kbvOffen:kbvO,faktor} of umgerechnet){
  // ADR ungleich 1:1 mit EZB-Umrechnung: Aktienzahl des Abschlusses × Verhältnis statt der Herleitung aus Gewinn ÷ EPS.
  const adr=anteil!==1,kbvOffen=adr?null:kbvO,aktienAusGewinn=adr?false:ausG;
  // Buchwert je Aktie direkt (EDINET, seit 27.11.2026), sonst Eigenkapital ÷ Aktien.
  const bvps=adr?(pos(equity)&&pos(fl.shares)&&faktor===1?equity/fl.shares*anteil:null):pos(fl.bvps)?fl.bvps:kbvOffen===null&&pos(equity)&&aktien!==null?equity/aktien:null;
  const epsA=!adr?eps:faktor===1?epsJeAnteil(eps,fl.shares,gewinn,anteil):null;
  const kgvOffen=adr&&eps!==null&&eps>0&&epsA===null?'Gewinn je Aktie passt nicht eindeutig zu Stammaktie oder ADR':null;
  const kgv=kurs!==null&&sc!==null&&epsA!==null&&epsA>0?kurs/(epsA*sc):null;
  const kbv=kurs!==null&&sc!==null&&bvps!==null?kurs/(bvps*sc):null;
  const dps=f(k.dividende_je_aktie)&&k.dividende_je_aktie>=0?k.dividende_je_aktie:null;
  out.jahre.push({ende:j.end,jahr:Number(j.end.slice(0,4)),kurs,kursDatum:kurs!==null?k.datum:null,eps,gewinn,gewinnWachstum:gewinn!==null&&vorher!==null&&vorher>0&&vorherEnde!==null&&Math.abs(Date.parse(j.end)-Date.parse(vorherEnde)-365*86400000)<=35*86400000?gewinn/vorher-1:null,
   kgv:kgv!==null&&kgv<1000?kgv:null,kbv:kbv!==null&&kbv<1000?kbv:null,graham:kgv!==null&&kbv!==null&&kgv<1000&&kbv<1000?kgv*kbv:null,dividende:dps,rendite:dps!==null&&kurs!==null?dps/kurs:null,archiv:j.herkunft==='archiv'?String(j.zuletzt_geliefert).slice(0,10):null,sec:j.herkunft==='sec'?String(j.sec.accession):null,edinet:j.herkunft==='edinet'?String(j.edinet.docID):null,epsFrueher:eps!==null&&qe!=null&&!bericht&&!ausEdinet&&!epsSec&&!epsErsetzt&&!ausAbschluss.includes('eps')?String(qe.zuletzt_geliefert).slice(0,10):null,epsBericht:eps!==null&&bericht&&!epsSec&&!epsErsetzt&&!ausAbschluss.includes('eps')?String(qe.seite):null,epsEdinet:eps!==null&&ausEdinet?{docID:String(qe.docID),unverwaessert:!String(qe.eps_art).startsWith('verwässert')}:null,ausAbschluss,epsSec,epsErsetzt,aktienAusGewinn:aktienAusGewinn&&kbv!==null,abspaltung,epsOffen,kbvOffen:pos(equity)?kbvOffen:null,kbvFehlt:kurs!==null&&sc!==null&&bvps===null&&kbvOffen===null&&!(f(equity)&&equity<=0),kbvRoic:false,umrechnung,kgvOffen});
  vorher=gewinn;vorherEnde=j.end;
  if(sc===null&&kurs!==null)hinweise.push(`GJ ${j.end.slice(0,4)}: Abschluss in ${j.currency}, Kurs in ${kw}; KGV und KBV offen${basisOffen?' (Verhältnis von Aktie zu notiertem Anteil nicht belegt)':''}.`);
 }
 const abgleichText=(a:Row)=>{const n=Object.keys(a.abweichend??{}).length;return (a.jahre>=1?`abgeglichen mit Yahoo in ${a.jahre} Jahr(en), höchste Abweichung ${(a.max_abweichung*100).toFixed(1).replace('.',',')} %`:'Aktienbasis über Gewinn ÷ Aktienzahl belegt')+(n?`; in ${n} weiteren Jahr(en) weicht Yahoo ab`:'')};
 const um=out.jahre.filter((j)=>j.umrechnung&&(j.kgv!==null||j.kbv!==null));
 if(um.length){const u=um[0].umrechnung!;hinweise.push(`KGV, KBV und Graham-Zahl ${um.map((j)=>`GJ ${j.jahr}`).join(', ')} umgerechnet (kursiv): Abschluss in ${u.von}, Kurs in ${u.nach}; EZB-Referenzkurs vom Tag des Aktienkurses (${um.map((j)=>`${j.umrechnung!.datum.split('-').reverse().join('.')}: 1 ${j.umrechnung!.von} = ${j.umrechnung!.kurs.toLocaleString('de-DE',{maximumFractionDigits:4})} ${j.umrechnung!.nach}`).join('; ')}).`)}
 const arch=out.jahre.filter((j)=>j.archiv);
 const sj=out.jahre.filter((j)=>j.sec);
 if(sj.length)hinweise.push(`GJ ${sj[0].jahr}–${sj.at(-1)!.jahr} aus SEC-Jahresberichten (10-K, kursiv): Gewinn je Aktie und Aktienzahl auf die heutige Aktienbasis umgerechnet (Splits laut Yahoo); ${abgleichText(sb.abgleich)}.`);
 const ej=out.jahre.filter((j)=>j.edinet);
 if(ej.length)hinweise.push(`GJ ${ej[0].jahr}–${ej.at(-1)!.jahr} aus EDINET-Jahresberichten (有価証券報告書, Fünfjahresübersicht, kursiv): Gewinn je Aktie und Buchwert je Aktie über das berichtete KGV auf die heutige Aktienbasis umgerechnet; ${abgleichText(eb.abgleich)}.`+(Array.isArray(eb.offen)&&eb.offen.length?` Je Aktie offen: ${eb.offen.slice(0,6).map((x:unknown)=>String(x)).join('; ')}${eb.offen.length>6?' …':''}.`:''));
 const fr=out.jahre.filter((j)=>j.epsFrueher);
 if(fr.length)hinweise.push(`Gewinn je Aktie ${fr.map((j)=>`GJ ${j.jahr}`).join(', ')} aus früherem Yahoo-Abruf (zuletzt geliefert ${[...new Set(fr.map((j)=>j.epsFrueher))].join(', ')}, kursiv): Yahoo liefert das verwässerte EPS seit 01.12.2026 nicht mehr; übernommen nur bei gleichem Jahresgewinn und ohne Split seit dem Abruf.`);
 const gb=out.jahre.filter((j)=>j.epsBericht);
 if(gb.length)hinweise.push(`Gewinn je Aktie ${gb.map((j)=>`GJ ${j.jahr}`).join(', ')} aus dem Geschäftsbericht (verwässert, Aktionärsanteil, kursiv): Der Anbieter liefert kein EPS; übernommen nur bei gleicher ISIN und Währung und gleichem Jahresgewinn (±2 %).`);
 const ee=out.jahre.filter((j)=>j.epsEdinet),eu=ee.filter((j)=>j.epsEdinet!.unverwaessert);
 if(ee.length)hinweise.push(`Gewinn je Aktie ${ee.map((j)=>`GJ ${j.jahr}`).join(', ')} aus dem EDINET-Jahresbericht (Fünfjahresübersicht, kursiv): Yahoo nennt das Jahr ohne Gewinn je Aktie; übernommen nur bei gleichem Jahresgewinn, passender Aktienzahl und ohne Split seit dem Stichtag${eu.length?`. ${eu.map((j)=>`GJ ${j.jahr}`).join(', ')} unverwässert, der Bericht nennt keine Verwässerung`:''}.`);
 const NAMEN={eps:'Gewinn je Aktie',gewinn:'Gewinn',eigenkapital:'Eigenkapital'} as const;
 for(const x of out.jahre)if(x.ausAbschluss.length)hinweise.push(`${x.ausAbschluss.map((k)=>NAMEN[k]).join(', ')} GJ ${x.jahr} aus dem geprüften Jahresabschluss (${String(an?.source??'Ergänzungsdatei')}, kursiv): Die Jahresreihe von Yahoo hat hier eine Lücke.`);
 const es=out.jahre.filter((x)=>x.epsSec);
 if(es.length)hinweise.push(`Gewinn je Aktie ${es.map((x)=>`GJ ${x.jahr}`).join(', ')} aus SEC-Jahresberichten (10-K, kursiv): Yahoo liefert ihn nicht; SEC-Reihe mit Yahoo abgeglichen.`);
 const liste=(l:JahrJeAktie[])=>l.map((x)=>`GJ ${x.jahr}`).join(', '),zahlDe=(v:number)=>v.toLocaleString('de-DE',{maximumFractionDigits:2});
 const as=out.jahre.filter((x)=>x.abspaltung);
 if(as.length)hinweise.push(`Nach Abspaltung umgerechnet (kursiv): ${as.map((x)=>`GJ ${x.jahr} Faktor ${x.abspaltung!.faktor.toLocaleString('de-DE',{maximumFractionDigits:3})}${x.abspaltung!.epsGemeldet!==null?`, Gewinn je Aktie ${zahlDe(x.eps!)} statt gemeldet ${zahlDe(x.abspaltung!.epsGemeldet)}`:''}`).join('; ')}. Yahoo rechnet die Abspaltung aus dem Kurs heraus, nicht aus Gewinn je Aktie und Aktienzahl; belegt mit dem SEC-Jahresbericht.`);
 const er=out.jahre.filter((x)=>x.epsErsetzt),aa=out.jahre.filter((x)=>x.aktienAusGewinn);
 if(er.length)hinweise.push(`Gewinn je Aktie berichtigt (kursiv): ${er.map((x)=>`GJ ${x.jahr} ${zahlDe(x.eps!)} statt ${zahlDe(x.epsErsetzt!.alt)} (${x.epsErsetzt!.quelle})`).join('; ')}. Der Yahoo-Wert widersprach Gewinn ÷ Aktienzahl.`);
 if(aa.length)hinweise.push(`KBV ${liste(aa)} (kursiv): Aktienzahl aus Gewinn ÷ Gewinn je Aktie, weil die gemeldete Aktienzahl nicht zur notierten Aktie gehört (andere Aktienart, ADR oder Meldefehler).`);
 for(const [k,name] of [['epsOffen','Gewinn je Aktie und KGV'],['kbvOffen','KBV'],['kgvOffen','KGV']] as const)for(const g of [...new Set(out.jahre.map((x)=>x[k]).filter(Boolean))])hinweise.push(`${name} ${liste(out.jahre.filter((x)=>x[k]===g))} offen: ${g}.`);
 if(getauscht.length)hinweise.push(`Gewinn und Gewinn je Aktie GJ ${getauscht.join(', ')} berichtigt: Der Anbieter hat die Geschäftsjahre vertauscht (Beleg: EDINET-Bericht).`);
 if(epsVerworfen.length)hinweise.push(`Gewinn je Aktie GJ ${epsVerworfen.join(', ')} offen: Kennzeichnung ungültig (früherer Abruf oder Geschäftsbericht).`);
 if(arch.length)hinweise.push(`Aus dem Archiv (Yahoo liefert nur vier Geschäftsjahre): ${arch.map((j)=>`GJ ${j.jahr}, zuletzt geliefert ${j.archiv}`).join('; ')}.`);
 out.status='ok';return out;
}
/** Kurslage aus der Kursstatistik (risk-statistics.ts): RSI 14 und Abstand zum SMA 200. */
export function kurslageText(st:Row|null|undefined):{rsi:string;sma:string}|null{
 if(!st||st.error)return null;
 const rsi=f(st.rsi14)&&st.rsi14>=0&&st.rsi14<=100?st.rsi14:null,ab=f(st.sma200Abstand)?st.sma200Abstand:null;
 if(rsi===null&&ab===null)return null;
 return {rsi:rsi===null?'RSI 14: offen':`RSI 14: ${rsi.toLocaleString('de-DE',{maximumFractionDigits:0})} (${rsi>=70?'überkauft':rsi<=30?'überverkauft':'neutral'})`,
  sma:ab===null?'SMA 200: offen':`Kurs ${Math.abs(ab*100).toLocaleString('de-DE',{maximumFractionDigits:1})} % ${ab>=0?'über':'unter'} dem 200-Tage-Durchschnitt`};
}
/** Fehlendes KBV einzelner Jahre aus ROIC (kbv_roic_v1, seit 01.01.2027, P109, Entscheidung des Nutzers). Nur Anzeige.
 *  ROIC rechnet Kurs ÷ Buchwert je Aktie zum selben Stichtag. Nur wenn das eigene KBV des Jahres allein wegen fehlendem Eigenkapital oder
 *  fehlender Aktienzahl leer ist und ROIC in allen vergleichbaren Jahren (mindestens einem) das eigene KBV auf KBV_ROIC_TOLERANZ trifft.
 *  Gegenprobe vom 01.01.2027 (ein Jahr weggelassen, 4.400 Jahre): 98,3 % auf 2 %, 99,6 % auf 5 % genau. Ein Widerspruch der Aktienzahl
 *  (kbvOffen), verschiedene Währungen und negatives Eigenkapital bleiben offen. */
export const KBV_ROIC_METHODE='kbv_roic_v1', KBV_ROIC_TOLERANZ=0.05;
export type KbvRoic={ende:string;wert:number};
/** ROIC-Bewertungskennzahlen → KBV je Geschäftsjahr. Nur Jahreszeilen mit Kurs und Abschluss in einer Währung, ohne Umrechnung; ROIC nennt
 *  britische Kurse GBX (Pence), das Verhältnis ist dort schon richtig. */
export function kbvRoicZeilen(multiples:unknown):KbvRoic[]{
 const l=(multiples as Row)?.data??multiples;
 return (Array.isArray(l)?l:[]).filter((r:Row)=>r&&(r.period_type??'annual')==='annual'&&datum(String(r.period_end_date??'').slice(0,10))&&pos(r.pr_to_book_ratio)&&r.pr_to_book_ratio<1000
  &&typeof r.currency==='string'&&r.currency!==''&&(r.price_currency===r.currency||(r.currency==='GBP'&&r.price_currency==='GBX'))&&r.fx_applied!==true).map((r:Row)=>({ende:String(r.period_end_date).slice(0,10),wert:r.pr_to_book_ratio}));
}
export function kbvAusRoic(je:JeAktie,zeilen:KbvRoic[]):JeAktie{
 if(je.status!=='ok'||!je.jahre.some((x)=>x.kbvFehlt))return je;
 const fuer=(ende:string):number|null=>{const t=zeilen.filter((r)=>pos(r?.wert)&&datum(r.ende)&&Math.abs(Date.parse(r.ende)-Date.parse(ende))<=BESTAND_TAGE*86400000);return t.length===1?t[0].wert:null};
 const vergleich=je.jahre.flatMap((x)=>{const r=x.kbv===null?null:fuer(x.ende);return r===null?[]:[r/x.kbv!-1]});
 if(!vergleich.length||!vergleich.every((d)=>Math.abs(d)<=KBV_ROIC_TOLERANZ))return je;
 const jahre=je.jahre.map((x)=>{const w=x.kbvFehlt?fuer(x.ende):null;return w===null?x:{...x,kbv:w,graham:x.kgv===null?null:x.kgv*w,kbvFehlt:false,kbvRoic:true}}),neu=jahre.filter((x)=>x.kbvRoic);
 if(!neu.length)return je;
 return {...je,jahre,hinweise:[...je.hinweise,`KBV ${neu.map((x)=>`GJ ${x.jahr}`).join(', ')} von ROIC (kursiv): Der Jahresreihe fehlt Eigenkapital oder Aktienzahl. In ${vergleich.length} ${vergleich.length===1?'anderen Jahr weicht ROIC':'anderen Jahren weicht ROIC'} höchstens ${(Math.max(...vergleich.map(Math.abs))*100).toFixed(1).replace('.',',')} % vom eigenen KBV ab.`]};
}
