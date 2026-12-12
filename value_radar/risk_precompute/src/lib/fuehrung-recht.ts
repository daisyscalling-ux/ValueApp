// Führung und Recht aus Primärquellen (fuehrung_recht_v1, seit 12.12.2026, Entscheidung des Nutzers: Aufschlag je Art,
// sofort mit fester Skala, nicht kalibriert). Pipeline value_radar/sec_ereignisse/fuehrung_recht.py, Datei
// daten/cf_fuehrung_recht.json. Die App prüft beim Lesen erneut: Schema, Methode, Kennzeichnung „nicht kalibriert“, Alter,
// Punktetabelle und Deckel (müssen mit FR_ARTEN/FR_DECKEL übereinstimmen), Quelle (sec_8k_items_v1, ceo_wechsel_text_v3),
// Identität (Notierung, ISIN, Währung, CIK) und jedes Ereignis (Art, Formular, Datum, Ablauf, Zugangsnummer, Link nur ins
// SEC-Archiv derselben CIK, CEO-Beleg mit ceoSatz). Die Punkte rechnet die App mit ihrer eigenen Tabelle nach.
// Identisch mit ARTEN und DECKEL in fuehrung_recht.py; Begründung in RISIKOSCORE.md und value_radar/FUEHRUNG_RECHT.md.
// v2 (fuehrung_recht_v2, 12.12.2026, Entscheidung des Nutzers nach Stichprobe): Textklassen (item_text_v3) für 3.01 und 4.01,
// CFO-Wechsel als Hinweis. Je Gruppe nur ein Ereignis. Die App prüft jeden Klassen-Beleg mit ihren eigenen Mustern
// (FR_KLASSEN_REGELN, identisch mit KLASSEN_REGELN der Pipeline) nach.
import {SEC_8K_METHOD,SEC_TEXT_METHOD,ceoSatz,firmaWoerter} from './sec-8k';
type Rec=Record<string,any>;
export const FR_METHOD='fuehrung_recht_v2';
export const FR_KLASSEN_METHOD='item_text_v5';
export const FR_MAX_ALTER_H=72, FR_DECKEL=25;
export type FrArt={bezeichnung:string;herkunft:string;punkte:number;ablaufTage:number;gruppe:string};
export const FR_ARTEN:Record<string,FrArt>={
 bilanzkorrektur:{bezeichnung:'Frühere Abschlüsse nicht mehr verlässlich (Bilanzkorrektur)',herkunft:'8-K Item 4.02',punkte:10,ablaufTage:730,gruppe:'bilanzkorrektur'},
 insolvenz:{bezeichnung:'Insolvenz oder Zwangsverwaltung',herkunft:'8-K Item 1.03',punkte:10,ablaufTage:730,gruppe:'insolvenz'},
 frist_jahresbericht:{bezeichnung:'Jahresbericht verspätet (NT 10-K)',herkunft:'NT 10-K',punkte:8,ablaufTage:365,gruppe:'frist_jahresbericht'},
 frist_quartalsbericht:{bezeichnung:'Quartalsbericht verspätet (NT 10-Q)',herkunft:'NT 10-Q',punkte:6,ablaufTage:365,gruppe:'frist_quartalsbericht'},
 boersenregel_verstoss:{bezeichnung:'Börse meldet Verstoß gegen Börsenregeln',herkunft:'8-K Item 3.01, Text: Nichteinhaltung',punkte:6,ablaufTage:365,gruppe:'boerse'},
 delisting_hinweis:{bezeichnung:'Hinweis zur Börsennotierung ohne Regelverstoß',herkunft:'8-K Item 3.01',punkte:0,ablaufTage:365,gruppe:'boerse'},
 pruefer_befund:{bezeichnung:'Prüferwechsel mit Befund (Meinungsverschiedenheit, Kontrollschwäche oder Rücktritt des Prüfers)',herkunft:'8-K Item 4.01, Text',punkte:6,ablaufTage:365,gruppe:'pruefer'},
 pruefer_wechsel:{bezeichnung:'Wechsel des Abschlussprüfers, Text nicht eindeutig',herkunft:'8-K Item 4.01',punkte:3,ablaufTage:365,gruppe:'pruefer'},
 pruefer_ohne_befund:{bezeichnung:'Wechsel des Abschlussprüfers ohne Befund',herkunft:'8-K Item 4.01, Text: keine Meinungsverschiedenheit',punkte:1,ablaufTage:365,gruppe:'pruefer'},
 ceo_wechsel:{bezeichnung:'Wechsel an der Unternehmensspitze (CEO)',herkunft:'8-K Item 5.02 mit Textbeleg',punkte:3,ablaufTage:365,gruppe:'ceo'},
 cfo_wechsel:{bezeichnung:'Wechsel des Finanzvorstands (CFO)',herkunft:'8-K Item 5.02 mit Textbeleg',punkte:0,ablaufTage:365,gruppe:'cfo'},
};
/** Identisch mit KLASSEN_REGELN in fuehrung_recht.py (aus sec_8k_klassen.py, item_text_v5); Python re.I|re.A = JS 'i'. */
export const FR_KLASSEN_REGELN:Record<string,string>={
 regelverstoss:"\\bnot\\s+in\\s+compliance\\b|\\bnon-?compliance\\b|\\bdeficienc\\w*|\\bfail\\w*\\s+to\\s+(?:satisfy|comply|meet|timely\\s+file|file)\\b|\\bdoes\\s+not\\s+(?:satisfy|comply|meet)\\b|\\bminimum\\s+bid\\s+price\\b|\\bdelinquen\\w*|\\bno\\s+longer\\s+(?:complies|satisfies|meets)\\b",
 meinungsverschiedenheit:"\\bdisagreements?\\b",
 kontrollschwaeche:"\\bmaterial\\s+weakness(?:es)?\\b",
 ruecktritt_pruefer:"\\b(?:resign\\w*|declin\\w*\\s+to\\s+stand\\s+for\\s+re-?(?:election|appointment)|will\\s+not\\s+stand\\s+for\\s+re-?(?:election|appointment))\\b",
 ohne_befund:"\\b(?:no|not\\s+any|neither)\\b[^.]{0,120}?\\bdisagreements?\\b",
 cfo_titel:"(?:(?:executive\\s+vice\\s+president|senior\\s+vice\\s+president|vice\\s+president|acting|interim|group|global)\\s*(?:and\\s+|&\\s*|,\\s*)?)*(?:chief\\s+financial\\s+officers?|cfos?|principal\\s+financial(?:\\s+and\\s+accounting)?\\s+officer)\\b",
 cfo_fortfuehrung:"\\b(?:(?:continu\\w*|remain\\w*)(?:\\s+to\\s+(?:serve|act)|\\s+serving|\\s+acting|\\s+in\\s+(?:(?:his|her|their|the)\\s+)?(?:current\\s+)?(?:roles?|positions?|capacit\\w+))?|served|(?:previously|formerly)\\s+serv\\w*|has\\s+been\\s+serving)\\s+as\\s+(?:the\\s+)?(?:new\\s+|next\\s+|permanent\\s+)?(?:[\\w.&-]+[\u2019']s\\s+)?(?:new\\s+|next\\s+)?$",
};
const FORMEN:Record<string,string[]>={frist_jahresbericht:['NT 10-K','NT 10-K/A'],frist_quartalsbericht:['NT 10-Q','NT 10-Q/A']};
const BEFUNDE=['meinungsverschiedenheit','kontrollschwaeche','ruecktritt_pruefer'];
/** v5 (12.12.2026): CFO-Beleg gilt, wenn mindestens ein CFO-Titel nicht direkt hinter einem Fortführungs- oder Rückblickverb
 *  steht („will continue to serve as … CFO“, „who previously served as … CFO“) oder der Satz eine Nachfolge („succeed“)
 *  beschreibt. Das ist eine Obermenge der Pipeline-Regel (die prüft nur den Titel im Treffer): Was die Pipeline gelten lässt,
 *  verwirft die App nie; ein reiner Fortführungssatz fällt heraus. */
export function cfoBelegOk(b:unknown):boolean{
 if(!passt(b,'cfo_titel'))return false;
 const s=b as string;if(/succeed/i.test(s))return true;
 const fort=new RegExp(FR_KLASSEN_REGELN.cfo_fortfuehrung,'i'),titel=new RegExp(FR_KLASSEN_REGELN.cfo_titel,'gi');
 for(const m of s.matchAll(titel))if(m[0].length&&!fort.test(s.slice(0,m.index)))return true;
 return false;
}
const passt=(b:unknown,regel:string)=>typeof b==='string'&&b.trim().length>0&&b.length<=300&&new RegExp(FR_KLASSEN_REGELN[regel],'i').test(b);
export type FrEreignis={art:string;gruppe:string;bezeichnung:string;herkunft:string;datum:string;bis:string;form:string;accession:string;url:string;punkte:number;beleg?:string;hinweis?:string;klasse?:string|null;klassenBeleg?:string;befund?:string[]};
export type FuehrungRecht={generatedAt:string;kennzeichnung:string;klassenGueltig:boolean;erfasstAb:string;ereignisse:FrEreignis[];punkte:number;punkteUngedeckelt:number;verworfen:number;ceoTextOffen:number};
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
 const kl=(d.klassen??{}) as Rec,klassenGueltig=kl.gueltig===true&&kl.method===FR_KLASSEN_METHOD&&JSON.stringify(kl.regeln)===JSON.stringify(FR_KLASSEN_REGELN)&&/^[0-9a-f]{64}$/.test(String(kl.sha256));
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
  if(!a||!formOk||gesehen.has(a.gruppe)||!/^\d{4}-\d{2}-\d{2}$/.test(datum)||!Number.isFinite(p)||datum>heute||x.bis!==plusTage(datum,a.ablaufTage)
   ||x.punkte!==a.punkte||!/^\d{10}-\d{2}-\d{6}$/.test(String(x.accession))||typeof x.url!=='string'||!x.url.startsWith(praefix+String(x.accession).replace(/-/g,'')+'/')){verworfen++;continue}
  if(x.bis<heute)continue; // abgelaufen (wie die Pipeline: bis einschließlich Datum + Ablauf)
  const ev:FrEreignis={art:x.art,gruppe:a.gruppe,bezeichnung:a.bezeichnung,herkunft:a.herkunft,datum,bis:x.bis,form:x.form,accession:x.accession,url:x.url,punkte:a.punkte};
  if(x.art==='ceo_wechsel'){const b=x.beleg;if(typeof b!=='string'||!b.trim()||b.length>300||!ceoSatz(b,firma)){verworfen++;continue}ev.beleg=b}
  // Klassen aus dem Meldungstext: nur mit gültigen Textklassen und einem Beleg, der das Muster der App erfüllt.
  const kb=x.klassenBeleg,befund=Array.isArray(x.befund)?x.befund.map(String):[];
  const klasseOk=x.art==='boersenregel_verstoss'?klassenGueltig&&x.klasse==='regelverstoss'&&passt(kb,'regelverstoss')
   :x.art==='pruefer_befund'?klassenGueltig&&x.klasse==='mit_befund'&&befund.length>0&&befund.every((b:string)=>BEFUNDE.includes(b))&&befund.some((b:string)=>passt(kb,b))
   :x.art==='pruefer_ohne_befund'?klassenGueltig&&x.klasse==='ohne_befund'&&passt(kb,'ohne_befund')
   :x.art==='cfo_wechsel'?klassenGueltig&&cfoBelegOk(kb):true;
  if(!klasseOk){verworfen++;continue}
  if(['boersenregel_verstoss','pruefer_befund','pruefer_ohne_befund','cfo_wechsel'].includes(x.art)||(x.art==='delisting_hinweis'&&typeof kb==='string'&&kb.length<=300))ev.klassenBeleg=kb;
  if('klasse' in (x??{}))ev.klasse=typeof x.klasse==='string'?x.klasse:null;
  if(befund.length&&x.art==='pruefer_befund')ev.befund=befund;
  if(a.punkte===0)ev.hinweis=typeof x.hinweis==='string'&&x.hinweis.startsWith('Zählt nicht')?x.hinweis.slice(0,200):'Zählt nicht.';
  gesehen.add(a.gruppe);out.push(ev);
 }
 out.sort((a,b)=>b.datum.localeCompare(a.datum)||a.art.localeCompare(b.art));
 const summe=out.reduce((s,x)=>s+x.punkte,0);
 return {daten:{generatedAt:String(d.generatedAt),kennzeichnung:d.kennzeichnung,klassenGueltig,erfasstAb:ab,ereignisse:out,punkte:Math.min(FR_DECKEL,summe),punkteUngedeckelt:summe,
  verworfen,ceoTextOffen:Number.isInteger(e.ceo_text_offen)?e.ceo_text_offen:0},reason:''};
}
export function frAuszug(doc:unknown,listing:string):unknown{
 const d=doc as Rec;if(!d||typeof d!=='object')return null;const {titel,messung,lauf,...rest}=d;
 return {...rest,titel:titel&&typeof titel==='object'&&listing in titel?{[listing]:titel[listing]}:{}};
}
