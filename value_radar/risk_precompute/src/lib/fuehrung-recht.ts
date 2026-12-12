// Führung und Recht aus Primärquellen (fuehrung_recht_v1, seit 12.12.2026, Entscheidung des Nutzers: Aufschlag je Art,
// sofort mit fester Skala, nicht kalibriert). Pipeline value_radar/sec_ereignisse/fuehrung_recht.py, Datei
// daten/cf_fuehrung_recht.json. Die App prüft beim Lesen erneut: Schema, Methode, Kennzeichnung „nicht kalibriert“, Alter,
// Punktetabelle und Deckel (müssen mit FR_ARTEN/FR_DECKEL übereinstimmen), Quelle (sec_8k_items_v1, ceo_wechsel_text_v2),
// Identität (Notierung, ISIN, Währung, CIK) und jedes Ereignis (Art, Formular, Datum, Ablauf, Zugangsnummer, Link nur ins
// SEC-Archiv derselben CIK, CEO-Beleg mit ceoSatz). Die Punkte rechnet die App mit ihrer eigenen Tabelle nach.
// Identisch mit ARTEN und DECKEL in fuehrung_recht.py; Begründung in RISIKOSCORE.md und value_radar/FUEHRUNG_RECHT.md.
import {SEC_8K_METHOD,SEC_TEXT_METHOD,ceoSatz,firmaWoerter} from './sec-8k';
type Rec=Record<string,any>;
export const FR_METHOD='fuehrung_recht_v1';
export const FR_MAX_ALTER_H=72, FR_DECKEL=25;
export type FrArt={bezeichnung:string;herkunft:string;punkte:number;ablaufTage:number};
export const FR_ARTEN:Record<string,FrArt>={
 bilanzkorrektur:{bezeichnung:'Frühere Abschlüsse nicht mehr verlässlich (Bilanzkorrektur)',herkunft:'8-K Item 4.02',punkte:10,ablaufTage:730},
 insolvenz:{bezeichnung:'Insolvenz oder Zwangsverwaltung',herkunft:'8-K Item 1.03',punkte:10,ablaufTage:730},
 frist_jahresbericht:{bezeichnung:'Jahresbericht verspätet (NT 10-K)',herkunft:'NT 10-K',punkte:8,ablaufTage:365},
 frist_quartalsbericht:{bezeichnung:'Quartalsbericht verspätet (NT 10-Q)',herkunft:'NT 10-Q',punkte:6,ablaufTage:365},
 // 0 Punkte: Item 3.01 umfasst auch den freiwilligen Börsenwechsel (Probelauf 12.12.2026). Nur Hinweis, bis der Text geprüft wird.
 delisting_hinweis:{bezeichnung:'Hinweis auf Delisting, Regelverstoß oder Börsenwechsel',herkunft:'8-K Item 3.01',punkte:0,ablaufTage:365},
 pruefer_wechsel:{bezeichnung:'Wechsel des Abschlussprüfers',herkunft:'8-K Item 4.01',punkte:3,ablaufTage:365},
 ceo_wechsel:{bezeichnung:'Wechsel an der Unternehmensspitze (CEO)',herkunft:'8-K Item 5.02 mit Textbeleg',punkte:3,ablaufTage:365},
};
const FORMEN:Record<string,string[]>={frist_jahresbericht:['NT 10-K','NT 10-K/A'],frist_quartalsbericht:['NT 10-Q','NT 10-Q/A']};
export const FR_NULL_HINWEIS='Zählt nicht: Item 3.01 umfasst auch einen freiwilligen Börsenwechsel; Text noch nicht geprüft.';
export type FrEreignis={art:string;bezeichnung:string;herkunft:string;datum:string;bis:string;form:string;accession:string;url:string;punkte:number;beleg?:string;hinweis?:string};
export type FuehrungRecht={generatedAt:string;kennzeichnung:string;erfasstAb:string;ereignisse:FrEreignis[];punkte:number;punkteUngedeckelt:number;verworfen:number;ceoTextOffen:number};
const DAY=86400000;
const plusTage=(d:string,n:number)=>new Date(Date.parse(d+'T00:00:00Z')+n*DAY).toISOString().slice(0,10);
export function checkFuehrungRecht(doc:unknown,ident:{listing:string;isin?:unknown;currency?:unknown},now=Date.now()):{daten:FuehrungRecht|null;reason:string}{
 const d=doc as Rec;
 if(!d||d.schema!==1||d.method!==FR_METHOD)return {daten:null,reason:'Führung und Recht: Datei fehlt oder hat ein unbekanntes Format.'};
 if(d.kalibriert!==false||typeof d.kennzeichnung!=='string'||!d.kennzeichnung)return {daten:null,reason:'Führung und Recht verworfen: Kennzeichnung „nicht kalibriert“ fehlt.'};
 const t=Date.parse(String(d.generatedAt));
 if(!Number.isFinite(t)||t>now+3600000)return {daten:null,reason:'Führung und Recht ohne gültiges Datum.'};
 if(now-t>FR_MAX_ALTER_H*3600000)return {daten:null,reason:`Führung und Recht älter als ${FR_MAX_ALTER_H} Stunden.`};
 if(d.deckel!==FR_DECKEL||JSON.stringify(d.arten)!==JSON.stringify(FR_ARTEN))return {daten:null,reason:'Führung und Recht verworfen: Punktetabelle der Pipeline weicht von der App ab.'};
 const q=(d.quelle??{}) as Rec;
 if(q.method!==SEC_8K_METHOD||q.textMethode!==SEC_TEXT_METHOD||!/^[0-9a-f]{64}$/.test(String(q.sha256)))return {daten:null,reason:'Führung und Recht verworfen: Quelle ohne Prüfsumme oder mit anderer Methode.'};
 const e=(d.titel as Rec|undefined)?.[ident.listing] as Rec|undefined;
 if(!e)return {daten:null,reason:'Führung und Recht: Notierung nicht im Universum der Pipeline.'};
 const id=(e.identity??{}) as Rec;
 if(id.listing_symbol!==ident.listing)return {daten:null,reason:'Führung und Recht gehört zu einer anderen Notierung.'};
 if(typeof ident.isin==='string'&&ident.isin&&id.isin!==ident.isin)return {daten:null,reason:'Führung und Recht: ISIN weicht ab.'};
 if(typeof ident.currency==='string'&&ident.currency&&id.currency!==ident.currency)return {daten:null,reason:'Führung und Recht: Währung weicht ab.'};
 if(typeof e.offen==='string')return {daten:null,reason:e.offen.slice(0,160)};
 const cik=Number(id.cik);if(!Number.isInteger(cik)||cik<=0)return {daten:null,reason:'Führung und Recht ohne gültige CIK.'};
 const ab=String(e.erfasstAb??'');if(!/^\d{4}-\d{2}-\d{2}$/.test(ab))return {daten:null,reason:'Führung und Recht ohne Erfassungsbeginn.'};
 const firma=firmaWoerter(id.sec_name,ident.listing.split(':').pop());
 const praefix=`https://www.sec.gov/Archives/edgar/data/${cik}/`,heute=new Date(now).toISOString().slice(0,10);
 const out:FrEreignis[]=[],gesehen=new Set<string>();let verworfen=0;
 for(const x of Array.isArray(e.ereignisse)?e.ereignisse as Rec[]:[]){
  const a=FR_ARTEN[x?.art],datum=String(x?.datum??''),p=Date.parse(datum+'T00:00:00Z');
  const formOk=a&&(FORMEN[x.art]??['8-K','8-K/A']).includes(x.form);
  if(!a||!formOk||gesehen.has(x.art)||!/^\d{4}-\d{2}-\d{2}$/.test(datum)||!Number.isFinite(p)||datum>heute||x.bis!==plusTage(datum,a.ablaufTage)
   ||x.punkte!==a.punkte||!/^\d{10}-\d{2}-\d{6}$/.test(String(x.accession))||typeof x.url!=='string'||!x.url.startsWith(praefix+String(x.accession).replace(/-/g,'')+'/')){verworfen++;continue}
  if(x.bis<heute)continue; // abgelaufen (wie die Pipeline: bis einschließlich Datum + Ablauf)
  const ev:FrEreignis={art:x.art,bezeichnung:a.bezeichnung,herkunft:a.herkunft,datum,bis:x.bis,form:x.form,accession:x.accession,url:x.url,punkte:a.punkte};
  if(x.art==='ceo_wechsel'){const b=x.beleg;if(typeof b!=='string'||!b.trim()||b.length>300||!ceoSatz(b,firma)){verworfen++;continue}ev.beleg=b}
  if(a.punkte===0)ev.hinweis=FR_NULL_HINWEIS;
  gesehen.add(x.art);out.push(ev);
 }
 out.sort((a,b)=>b.datum.localeCompare(a.datum)||a.art.localeCompare(b.art));
 const summe=out.reduce((s,x)=>s+x.punkte,0);
 return {daten:{generatedAt:String(d.generatedAt),kennzeichnung:d.kennzeichnung,erfasstAb:ab,ereignisse:out,punkte:Math.min(FR_DECKEL,summe),punkteUngedeckelt:summe,
  verworfen,ceoTextOffen:Number.isInteger(e.ceo_text_offen)?e.ceo_text_offen:0},reason:''};
}
export function frAuszug(doc:unknown,listing:string):unknown{
 const d=doc as Rec;if(!d||typeof d!=='object')return null;const {titel,messung,lauf,...rest}=d;
 return {...rest,titel:titel&&typeof titel==='object'&&listing in titel?{[listing]:titel[listing]}:{}};
}
