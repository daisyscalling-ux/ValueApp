// SEC-Meldungen 8-K zu Management und Strategie (sec_8k_items_v1, seit 09.12.2026, Wunsch des Nutzers): Pipeline
// value_radar/sec_ereignisse/sec_8k.py, Datei daten/cf_sec_8k.json. Die App prüft beim Lesen erneut: Schema, Methode,
// scoreContribution 0, Alter, Item-Liste, Identität (Notierung, ISIN, Währung), jede Meldung (Formular, Datum, Zugangsnummer,
// Items, Link nur ins SEC-Archiv derselben CIK). Wirkung auf die Stufe in halte-check.ts (halte_check_v3).
// CEO-Wechsel (ceo_wechsel_text_v1, seit 09.12.2026): Die Pipeline liest den Text jeder 5.02-Meldung einmal und führt den
// Beleg-Satz mit. Die App übernimmt ceo=true nur, wenn Textmethode und alle Regeln mit der App übereinstimmen, die Meldung
// Item 5.02 trägt und der Beleg-Satz die Regel selbst erfüllt (ceoSatz mit dem SEC-Firmennamen); sonst bleibt er offen (null).
export const SEC_8K_METHOD='sec_8k_items_v1';
export const SEC_8K_MAX_ALTER_H=72, SEC_8K_MAX_ALTER_TAGE=730;
export const SEC_8K_ITEMS:Record<string,string>={
 '1.03':'Insolvenz oder Zwangsverwaltung',
 '2.01':'Übernahme oder Verkauf bedeutender Vermögenswerte abgeschlossen',
 '2.05':'Kosten für Ausstieg oder Umbau (Restrukturierung)',
 '2.06':'Wesentliche Wertminderung',
 '3.01':'Hinweis auf Delisting oder Verstoß gegen Börsenregeln',
 '4.01':'Wechsel des Abschlussprüfers',
 '4.02':'Frühere Abschlüsse nicht mehr verlässlich (Korrektur)',
 '5.01':'Wechsel der Kontrolle über die Firma',
 '5.02':'Wechsel in Vorstand oder Aufsichtsrat, oder Vergütung der Führung',
};
export const SEC_TEXT_METHOD='ceo_wechsel_text_v3';
// ceo_wechsel_text_v3 (12.12.2026): Die Stichprobe der Textklassen fand 4 echte CEO-Wechsel, die v2 übersieht („reinstated
// … as CEO“, „CEO … retire from those positions“, „successor commences service as CEO“, „commence his role as CEO“). v3
// ergänzt diese Formen (SEC_CEO_POSITIV Nr. 12–14, „reinstat“ in Nr. 3), prüft alle großgeschriebenen Wörter nach „of“
// (Tochter „NextEra Energy Resources“), setzt den Tochter-Test beim letzten CEO-Titel im Treffer an und verwirft eine
// fremde Besitzform vor dem Titel („IPG’s CEO“).
/** Identisch mit CEO_TITEL, CEO_DET, CEO_POSITIV, CEO_AUSSCHLUSS, CEO_FOLGE_OK, CEO_FIRMA_OK und CEO_FIRMA_FUELL in
 *  value_radar/sec_ereignisse/sec_8k.py (ceo_wechsel_text_v3). Groß-/Kleinschreibung egal, nur ASCII-Klassen (Python re.A).
 *  v2 statt v1 (09.12.2026): v1 (CEO-Begriff und Wechselwort im selben Satz) traf in einer Stichprobe von 60 Belegen nur
 *  etwa 24 echte CEO-Wechsel; v2 verlangt den CEO-Titel als Gegenstand des Wechsels und schließt Vergütung, Lebensläufe,
 *  Töchter und Regionen aus. */
export const SEC_CEO_TITEL="(?:(?:president|chair(?:man|woman|person)?(?:\\s+of\\s+the\\s+board)?|acting|interim|co-|sole|group|global)\\s*(?:and\\s+|&\\s*|,\\s*)?)*(?:chief\\s+executive\\s+officers?|ceos?)\\b";
export const SEC_CEO_DET="(?:the\\s+)?(?:new\\s+|next\\s+|permanent\\s+)?(?:[\\w.&-]+[’']s\\s+)?(?:new\\s+|next\\s+)?";
const _T=SEC_CEO_DET+SEC_CEO_TITEL;
export const SEC_CEO_POSITIV:string[]=[
 "\\b(?:retir|resign|step(?:s|ped|ping)?\\s+down|depart|transition)\\w*\\s+(?:from\\s+(?:(?:his|her|their|the)\\s+)?(?:roles?|positions?|offices?|duties)\\s+)?as\\s+" + _T,
 "\\b(?:retir|resign|step(?:s|ped|ping)?\\s+down|depart)\\w*\\s+from\\s+(?:(?:his|her|their|the)\\s+)?" + SEC_CEO_TITEL,
 "\\b(?:appoint\\w*|named?\\b(?!\\s+executive)|elect\\w*|promot\\w*|hired?|reinstat\\w*)\\s+(?:[^;]{0,100}?\\s)?as\\s+" + _T,
 "\\b(?:appoint\\w*|named?\\b(?!\\s+executive)|elect\\w*|promot\\w*)\\s+(?:to\\s+)?" + _T,
 "\\b(?:appoint\\w*|named?|elect\\w*|promot\\w*|transition\\w*)\\s+(?:[^;]{0,100}?\\s)?to\\s+(?:the\\s+)?(?:role|position|office)s?\\s+of\\s+" + _T,
 "\\bsucceed\\w*\\s+[^;]{0,100}?\\s+as\\s+" + _T,
 "\\b" + SEC_CEO_TITEL + "\\s+(?:succession|transition)\\b",
 "\\b(?:appointment|election|departure|retirement|resignation|succession)\\s+of\\s+" + _T,
 "\\b(?:no\\s+longer\\s+serv\\w*|ceas\\w*\\s+(?:to\\s+serve|serving))\\s+as\\s+" + _T,
 "\\bsuccessor\\s+(?:to\\s+[^;]{0,60}?\\s+)?as\\s+" + _T,
 "\\b" + SEC_CEO_TITEL + "(?:\\s*\\([^)]{0,20}\\))?\\s*,\\s+(?:has\\s+|will\\s+|intends\\s+to\\s+|plans\\s+to\\s+|is\\s+expected\\s+to\\s+)?(?:retire|resign|step\\s+down|depart)\\w*",
 // v3
 "\\b" + SEC_CEO_TITEL + "[^;]{0,200}?\\b(?:retir|resign|step(?:s|ped|ping)?\\s+down|depart)\\w*\\s+from\\s+(?:all\\s+of\\s+|each\\s+of\\s+)?(?:those|these|such|both|his|her|their)\\s+(?:positions|roles|offices)\\b",
 "\\b(?:commenc|assum|begin|start)\\w*\\s+(?:(?:his|her|their|the)\\s+)?(?:roles?|positions?|offices?|duties)\\s+as\\s+" + _T,
 "\\bsuccessor\\b[^;]{0,60}?\\b(?:commenc|begin|start|assum)\\w*\\s+(?:(?:service|serving|employment|duties)\\s+)?as\\s+" + _T,
];
export const SEC_CEO_AUSSCHLUSS="\\b(?:awards?|grants?|granted|compensation|salary|bonus|incentive|severance|equity|rsus?|psus?|stock\\s+options?|perquisites?)\\b|\\bfrom\\s+(?:[a-z]+\\s+)?(?:\\d{1,2},\\s+)?\\d{4}\\s+(?:to|until|through)\\b|\\bprior\\s+to\\b|\\bformerly\\b|\\bwhere\\s+(?:he|she|they)\\s+served\\b|\\bsuccession\\s+planning\\b|\\bjoined\\b";
export const SEC_CEO_FOLGE_OK:string[]=["effective", "and", "age", "who", "which", "in", "on", "with", "to", "as", "until", "following", "upon", "subject", "replacing", "succeeding", "mr", "ms", "mrs", "dr", "the", "a", "an", "his", "her", "their", "its", "will", "has", "was", "is", "by", "for", "from", "at", "date", "plan", "this", "transition", "succession", "elect", "designate"];
export const SEC_CEO_FIRMA_OK:string[]=["company", "corporation", "registrant"];
export const SEC_CEO_FIRMA_FUELL:string[]=["inc", "corp", "corporation", "company", "the", "group", "holdings", "holding", "plc", "ltd", "co", "incorporated", "and", "n.v", "nv", "sa", "ag", "se", "llc", "lp"];
export const SEC_BELEG_LAENGE=300;
/** ceo: true = CEO-Wechsel im Meldungstext erkannt (mit Beleg), false = Text gelesen, kein CEO-Wechsel, null = offen. Nur bei 5.02. */
export type Sec8kMeldung={form:string;datum:string;accession:string;items:string[];url:string;ceo?:boolean|null;beleg?:string};
export type Sec8k={generatedAt:string;erfasstAb:string;meldungen:Sec8kMeldung[];verworfen:number;textGeprueft:boolean};
const POS_RE=new RegExp(SEC_CEO_POSITIV.map((x)=>`(?:${x})`).join('|'),'gi'),AUS_RE=new RegExp(SEC_CEO_AUSSCHLUSS,'i'),TITEL_RE=new RegExp(SEC_CEO_TITEL,'gi');
/** Wörter des SEC-Firmennamens (ohne Rechtsform) und das Kürzel (wie firma_woerter in der Pipeline). */
export function firmaWoerter(name:unknown,ticker:unknown):string[]{
 const w=(String(name??'').toLowerCase().match(/[a-z0-9&!.-]+/g)??[]).map((x)=>x.replace(/^\.+|\.+$/g,'')).filter((x)=>!SEC_CEO_FIRMA_FUELL.includes(x)&&x.length>=2);
 const set=new Set(w);if(ticker)set.add(String(ticker).toLowerCase());return [...set].sort();
}
/** CEO-Titel gehört zu Tochter, Region oder fremder Firma (wie ceo_tochter in der Pipeline). */
export function ceoTochter(rest:string,firma:string[]):boolean{
 rest=rest.replace(/^\s*\([^)]{0,40}\)/,'');
 // v3: „… CEO and Chair of the Board (of Directors)“ ist die eigene Firma
 rest=rest.replace(/^\s+and\s+[Cc]hair\w*\s+of\s+the\s+[Bb]oard(?:\s+of\s+[Dd]irectors)?/,'');
 let m=rest.match(/^\s*,\s*([A-Za-z]+)/);
 if(m&&/^[A-Z]/.test(m[1])&&!SEC_CEO_FOLGE_OK.includes(m[1].toLowerCase()))return true;
 if(/^\s*[-–—]\s*[A-Z]/.test(rest))return true;
 m=rest.match(/^\s+(?:and\s+(?:[Pp]resident|[Cc]hair\w*)\s+)?(?:of|at)\s+(?:the\s+)?([A-Za-z0-9][\w&!.-]*)((?:\s+[A-Z][\w&-]*)*)/);
 if(m){
  const w1=m[1].toLowerCase().replace(/\.+$/,'');
  if(!SEC_CEO_FIRMA_OK.includes(w1)&&!firma.includes(w1))return true;
  // v3: alle folgenden großgeschriebenen Wörter (vorher nur eines)
  for(const x of m[2].split(/\s+/).filter(Boolean)){const w=x.toLowerCase().replace(/\.+$/,'');
   if(firma.includes(w1)&&!firma.includes(w)&&!SEC_CEO_FIRMA_FUELL.includes(w))return true;}
 }
 m=rest.match(/^\s+([A-Z][a-z]+)\b/);
 if(m&&!SEC_CEO_FOLGE_OK.includes(m[1].toLowerCase()))return true;
 return false;
}
/** Satz beschreibt einen CEO-Wechsel der Firma selbst (wie ceo_satz in der Pipeline). */
/** v3: fremde Besitzform direkt vor dem Titel („IPG’s CEO“, „ComEd’s CFO“; wie besitz_fremd in der Pipeline). */
export function besitzFremd(vorher:string,firma:string[]):boolean{
 const v=vorher.match(/([\w.&-]+)[’']s\s+(?:new\s+|next\s+)?$/);
 return !!v&&!firma.includes(v[1].toLowerCase().replace(/^\.+|\.+$/g,''))&&!SEC_CEO_FIRMA_OK.includes(v[1].toLowerCase());
}
/** Letzter Titel-Treffer im Bereich [von, bis) (wie list(TITEL.finditer(satz, von, bis))[-1] in der Pipeline). */
export function letzterTitel(satz:string,von:number,bis:number,re:RegExp=TITEL_RE):[number,number]|null{
 const r=new RegExp(re.source,'gi');r.lastIndex=von;const s=satz.slice(0,bis);let t:[number,number]|null=null,x;
 while((x=r.exec(s))){t=[x.index,x.index+x[0].length];if(!x[0].length)r.lastIndex++;}
 return t;
}
export function ceoSatz(satz:string,firma:string[]):boolean{
 if(AUS_RE.test(satz))return false;
 for(const m of satz.matchAll(POS_RE)){
  const a=m.index??0,e=a+m[0].length,t=letzterTitel(satz,a,e);
  if(t&&besitzFremd(satz.slice(0,t[0]),firma))continue;
  if(!ceoTochter(satz.slice(t?t[1]:e),firma))return true;
 }
 return false;
}
const gleich=(a:unknown,b:unknown)=>JSON.stringify(a)===JSON.stringify(b);
/** Prüft die CEO-Angabe einer 5.02-Meldung erneut am Beleg-Satz. */
export function ceoPruefen(m:Record<string,any>,textOk:boolean,firma:string[]):{ceo:boolean|null;beleg?:string}{
 if(!textOk)return {ceo:null};
 if(m.ceo===false)return {ceo:false};
 if(m.ceo!==true)return {ceo:null};
 const b=m.beleg;
 if(typeof b!=='string'||!b.trim()||b.length>SEC_BELEG_LAENGE||!ceoSatz(b,firma))return {ceo:null};
 return {ceo:true,beleg:b};
}
export function checkSec8k(doc:unknown,ident:{listing:string;isin?:unknown;currency?:unknown},now=Date.now()):{daten:Sec8k|null;reason:string}{
 const d=doc as Rec;
 if(!d||d.schema!==1||d.method!==SEC_8K_METHOD)return {daten:null,reason:'SEC-Meldungen fehlen oder haben ein unbekanntes Format.'};
 if(d.scoreContribution!==0)return {daten:null,reason:'SEC-Meldungen verworfen: Score-Beitrag unzulässig.'};
 const t=Date.parse(String(d.generatedAt));
 if(!Number.isFinite(t)||t>now+3600000)return {daten:null,reason:'SEC-Meldungen ohne gültiges Datum.'};
 if(now-t>SEC_8K_MAX_ALTER_H*3600000)return {daten:null,reason:`SEC-Meldungen älter als ${SEC_8K_MAX_ALTER_H} Stunden.`};
 const it=d.items as Rec|undefined;
 if(!it||Object.keys(it).sort().join()!==Object.keys(SEC_8K_ITEMS).sort().join())return {daten:null,reason:'SEC-Meldungen verworfen: Item-Liste der Pipeline weicht von der App ab.'};
 const e=(d.titel as Rec|undefined)?.[ident.listing] as Rec|undefined;
 if(!e)return {daten:null,reason:'Keine SEC-Meldungsliste (kein US-Emittent mit CIK im Universum).'};
 const id=(e.identity??{}) as Rec;
 if(id.listing_symbol!==ident.listing)return {daten:null,reason:'SEC-Meldungen gehören zu einer anderen Notierung.'};
 if(typeof ident.isin==='string'&&ident.isin&&id.isin&&id.isin!==ident.isin)return {daten:null,reason:'SEC-Meldungen: ISIN weicht ab.'};
 if(typeof ident.currency==='string'&&ident.currency&&id.currency&&id.currency!==ident.currency)return {daten:null,reason:'SEC-Meldungen: Währung weicht ab.'};
 if(typeof e.offen==='string')return {daten:null,reason:e.offen.slice(0,160)};
 const cik=Number(id.cik);if(!Number.isInteger(cik)||cik<=0)return {daten:null,reason:'SEC-Meldungen ohne gültige CIK.'};
 const ab=String(e.erfasstAb??'');if(!/^\d{4}-\d{2}-\d{2}$/.test(ab))return {daten:null,reason:'SEC-Meldungen ohne Erfassungsbeginn.'};
 const tm=d.textMuster as Rec|undefined;
 const textOk=d.textMethode===SEC_TEXT_METHOD&&gleich(tm,{titel:SEC_CEO_TITEL,det:SEC_CEO_DET,positiv:SEC_CEO_POSITIV,ausschluss:SEC_CEO_AUSSCHLUSS,
  folgeOk:SEC_CEO_FOLGE_OK,firmaOk:SEC_CEO_FIRMA_OK,firmaFuell:SEC_CEO_FIRMA_FUELL});
 const firma=firmaWoerter(id.sec_name,ident.listing.split(':').pop());
 const praefix=`https://www.sec.gov/Archives/edgar/data/${cik}/`;let verworfen=0;const out:Sec8kMeldung[]=[];
 for(const m of Array.isArray(e.meldungen)?e.meldungen as Rec[]:[]){
  const p=Date.parse(String(m?.datum));const items=Array.isArray(m?.items)?m.items.map(String):[];
  if(!['8-K','8-K/A'].includes(m?.form)||!/^\d{4}-\d{2}-\d{2}$/.test(String(m?.datum))||!Number.isFinite(p)||p>now+86400000||now-p>SEC_8K_MAX_ALTER_TAGE*86400000
   ||!/^\d{10}-\d{2}-\d{6}$/.test(String(m?.accession))||!items.length||!items.every((x:string)=>x in SEC_8K_ITEMS)
   ||typeof m.url!=='string'||!m.url.startsWith(praefix+String(m.accession).replace(/-/g,'')+'/')){verworfen++;continue}
  const x:Sec8kMeldung={form:m.form,datum:m.datum,accession:m.accession,items,url:m.url};
  if(items.includes('5.02'))Object.assign(x,ceoPruefen(m,textOk,firma));
  out.push(x);
 }
 out.sort((a,b)=>b.datum.localeCompare(a.datum));
 return {daten:{generatedAt:String(d.generatedAt),erfasstAb:ab,meldungen:out,verworfen,textGeprueft:textOk},reason:''};
}
export function secAuszug(doc:unknown,listing:string):unknown{
 const d=doc as Rec;if(!d||typeof d!=='object')return null;const {titel,...rest}=d;
 return {...rest,titel:titel&&typeof titel==='object'&&listing in titel?{[listing]:titel[listing]}:{}};
}
