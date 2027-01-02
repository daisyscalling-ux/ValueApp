// Aktienzahl von ROIC bei Hongkonger Notierungen (konzernaktien_hk_v1, seit 01.01.2027, P134, Auftrag des Nutzers).
// ROIC rechnet die Aktienzahl einer Zweitnotierung mit dem heutigen Kursverhältnis zur Hauptnotierung um. BYD: A-Aktie 78,59 Yuan,
// H-Aktie 59,90 HK$ = 50,91 Yuan, Faktor 1,543; 14,07 statt 9,12 Mrd. Aktien. Gewinn, Buchwert und Dividende je Aktie sind dann um den
// Faktor zu klein, KGV, KBV und Börsenwert zu groß, in allen Jahren gleich. Genau das ist der Nachweis: Nur ein konstanter Faktor
// gegen die Aktienzahl am Bilanzstichtag (Yahoo, Block per_share) wird herausgerechnet. Alles andere bleibt offen mit Grund.
type Row=Record<string,any>;
export const KONZERNAKTIEN_METHODE='konzernaktien_hk_v1';
/** Gesetzt, nicht kalibriert: bis 5 % gilt die Zahl als gleich; der Faktor darf je Jahr um 1 % schwanken; zwei Jahre Beleg; A-Aufschlag höchstens Faktor 4. */
export const KA_GLEICH=0.05,KA_KONSTANT=0.01,KA_MIN_JAHRE=2,KA_FAKTOR_MAX=4,KA_STICHTAG_TAGE=10,KA_MAX_ALTER_TAGE=550;
export type Konzernaktien={methode:string;status:'passt'|'berichtigt'|'offen';faktor:number|null;aktien:number|null;ende:string|null;jahre:number;grund:string|null};
const DAY=86400000,zahl=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v),pos=(v:unknown):v is number=>zahl(v)&&v>0;
const liste=(x:any):Row[]=>Array.isArray(x)?x:Array.isArray(x?.data)?x.data:Array.isArray(x?.results)?x.results:Array.isArray(x?.rows)?x.rows:[];
const jahreszeile=(z:Row)=>z&&(z.period_type??'annual')==='annual'&&/^\d{4}-\d{2}-\d{2}/.test(String(z.period_end_date??''));
const nah=(a:unknown,b:unknown,t:number)=>pos(a)&&pos(b)&&Math.abs(a/b-1)<=t;
export const istHongkong=(s:unknown):s is string=>typeof s==='string'&&/^(HKEX|HKG):/.test(s);
/** Prüft die Aktienzahl von ROIC. null: andere Börse ohne Nachweis, oder Hongkong ist bei ROIC die Hauptnotierung und es fehlt nur die Gegenprobe. */
export function konzernaktien(multiples:unknown,s:Row|null|undefined,symbol:unknown,hauptnotierung:unknown=null,now=Date.now()):Konzernaktien|null{
 if(!istHongkong(symbol)){
  // Andere Börsen (seit 02.01.2027, P135): nur der vollständig belegte Fall (Carlsberg B 1,114, News Corp A 1,134). Ohne Nachweis bleibt
  // ROIC unverändert, denn bei ADRs, Splits und Berkshire B ist die Umrechnung richtig.
  const k=pruefe(multiples,s,symbol,null,now);return k?.status==='berichtigt'?k:null;
 }
 return pruefe(multiples,s,symbol,hauptnotierung,now);
}
function pruefe(multiples:unknown,s:Row|null|undefined,symbol:unknown,hauptnotierung:unknown,now:number):Konzernaktien|null{
 const offen=(grund:string,ende:string|null=null,jahre=0):Konzernaktien=>({methode:KONZERNAKTIEN_METHODE,status:'offen',faktor:null,aktien:null,ende,jahre,grund});
 const ohneProbe=(grund:string)=>istHongkong(hauptnotierung)?null:offen(grund);
 const b=s&&s.schema===1&&s.symbol===symbol?s.per_share:null;
 if(b?.method!=='yahoo_annual_per_share_v1'||!Array.isArray(b.jahre))return ohneProbe('keine Aktienzahl zum Bilanzstichtag als Gegenprobe');
 const roic=liste(multiples).filter(z=>jahreszeile(z)&&pos(z.bs_sh_out));
 const paare=(b.jahre as Row[]).filter(j=>pos(j?.fields?.shares)&&Number.isFinite(Date.parse(j.end))).flatMap(j=>{
  const t=roic.filter(z=>Math.abs(Date.parse(z.period_end_date)-Date.parse(j.end))<=KA_STICHTAG_TAGE*DAY);
  return t.length===1?[{ende:String(j.end),aktien:j.fields.shares as number,faktor:t[0].bs_sh_out/j.fields.shares as number}]:[];
 }).sort((x,y)=>y.ende.localeCompare(x.ende));
 const n=paare[0],alter=n?(now-Date.parse(n.ende))/DAY:NaN;
 if(!n||!(alter>=0&&alter<=KA_MAX_ALTER_TAGE))return ohneProbe('keine gemeinsame Aktienzahl zu einem aktuellen Bilanzstichtag');
 // Nach einem Split nach dem Stichtag ist unklar, welche Quelle schon umgestellt hat.
 if((Array.isArray(s!.splits)?s!.splits:[]).some((x:Row)=>Date.parse(x?.date)>Date.parse(n.ende)&&Date.parse(x.date)<=now&&pos(x.ratio)&&x.ratio!==1))return offen('Aktiensplit nach dem Bilanzstichtag',n.ende,paare.length);
 // Yahoo darf am Stichtag nicht nur eine Gattung zählen: heutige Gesamtzahl aller Gattungen als zweiter Beleg.
 const gesamt=s!.market?.fields?.implied_shares_out,belegt=nah(gesamt,n.aktien,KA_GLEICH);
 if(nah(n.faktor,1,KA_GLEICH))return {methode:KONZERNAKTIEN_METHODE,status:'passt',faktor:n.faktor,aktien:belegt?gesamt:null,ende:n.ende,jahre:paare.length,grund:null};
 if(!belegt)return offen('Gesamtzahl aller Aktien nicht durch zwei Angaben belegt',n.ende,paare.length);
 if(paare.length<KA_MIN_JAHRE)return offen('nur ein Vergleichsjahr',n.ende,paare.length);
 if(!paare.every(p=>nah(p.faktor,n.faktor,KA_KONSTANT)))return offen('Abweichung schwankt von Jahr zu Jahr, kein reiner Umrechnungsfaktor',n.ende,paare.length);
 if(n.faktor>KA_FAKTOR_MAX||n.faktor<1/KA_FAKTOR_MAX)return offen('Abweichung über Faktor '+KA_FAKTOR_MAX,n.ende,paare.length);
 return {methode:KONZERNAKTIEN_METHODE,status:'berichtigt',faktor:n.faktor,aktien:gesamt,ende:n.ende,jahre:paare.length,grund:null};
}
/**
 * Yahoo zählt die notierte Gattung falsch (gesamtzahl_stichtag_v1, seit 02.01.2027, P135). Fox A: 347,7 Mio., in der Summe 567,9 Mio.;
 * am Bilanzstichtag gab es 419,6 Mio. Aktien beider Gattungen. Die Zahl vom Stichtag ersetzt die Summe nur, wenn sie deutlich (GZ_ABSTAND)
 * zwischen beiden Angaben liegt UND der Jahresschnitt des Abschlusses sie bestätigt (GZ_BELEG). Sagax bleibt so unberührt: Der Schnitt
 * (338 Mio.) zählt die D-Aktien nicht, der Stichtag (465 Mio.) schon. Schwellen gesetzt wie GATTUNG_ABSTAND, nicht kalibriert.
 */
export const GESAMTZAHL_METHODE='gesamtzahl_stichtag_v1',GZ_ABSTAND=0.05,GZ_BELEG=0.05;
export function gesamtzahlStichtag<T extends Row|null|undefined>(s:T,now=Date.now()):T{
 const m=s?.market,l=m?.fields?.shares_out,g=m?.fields?.implied_shares_out,a=s?.annual,w=a?.fields?.weighted_shares,b=s?.per_share,ende=Date.parse(String(a?.end??''));
 if(!s||s.schema!==1||s.share_basis||!pos(l)||!pos(g)||!pos(w)||b?.method!=='yahoo_annual_per_share_v1'||!Array.isArray(b.jahre)||!a.currency||a.currency!==m.currency)return s;
 if(!(ende<=now&&now-ende<=KA_MAX_ALTER_TAGE*DAY)||(Array.isArray(s.splits)?s.splits:[]).some((x:Row)=>Date.parse(x?.date)>ende&&pos(x.ratio)&&x.ratio!==1))return s;
 const st=(b.jahre as Row[]).filter(j=>pos(j?.fields?.shares)&&Math.abs(Date.parse(j.end)-ende)<=KA_STICHTAG_TAGE*DAY),n=st.length===1?st[0].fields.shares as number:null;
 if(n===null||!(n/l>1+GZ_ABSTAND)||!(g/n>1+GZ_ABSTAND)||!nah(w,n,GZ_BELEG))return s;
 return {...s,market:{...m,fields:{...m.fields,implied_shares_out:n},gesamtzahl_beleg:{method:GESAMTZAHL_METHODE,quelle:g,notiert:l,stichtag:n,ende:a.end}}} as T;
}
/** Aktien je Quartal stammen aus derselben ROIC-Umrechnung; nur bei Status berichtigt. */
export function konzernaktienQuartale<T extends Row|null|undefined>(s:T,k:Konzernaktien|null):T{
 const q=s?.quartal_guv;
 if(!s||k?.status!=='berichtigt'||!pos(k.faktor)||!Array.isArray(q?.quartale)||q.aktien_faktor)return s;
 return {...s,quartal_guv:{...q,aktien_faktor:k.faktor,quartale:q.quartale.map((z:Row)=>pos(z?.weighted_shares)?{...z,weighted_shares:z.weighted_shares/k.faktor!}:z)}} as T;
}
const mal=(z:Row,k:string,x:number|null)=>zahl(z[k])?(x===null?null:z[k]*x):z[k];
const JE_AKTIE=/^(eps|eps_cont_ops|diluted_eps|dil_eps_cont_ops|div_per_shr|free_cash_flow_per_sh)$/,AKTIEN=/^(bs_sh_out|is_avg_num_sh_for_eps|is_sh_for_diluted_eps)$/;
const KURS_JE=/^(pe_ratio|average_price_earnings_ratio|pr_to_|(average|high|low)(_closing)?_price_to_)/,BOERSENWERT=/^(market_cap|diluted_mkt_cap)$/,UNTERNEHMENSWERT=/^(enterprise_value|diluted_ev)$/,EV_JE=/(^|_)ev_to_ttm_/,OFFEN=/^(ev_to_sh_out|total_debt_to_ev)$/;
/** ROIC-Rohblöcke mit der Aktienzahl des Konzerns. Status offen: alles, was von der Aktienzahl abhängt, wird null. */
export function konzernaktienRoic<T extends Row>(raw:T,k:Konzernaktien|null):T{
 if(!k||k.status==='passt')return raw;
 const F=k.status==='berichtigt'&&pos(k.faktor)?k.faktor:null,inv=F===null?null:1/F;
 // Unternehmenswert = Börsenwert + Rest; nur der Börsenwert hängt an der Aktienzahl. Je Stichtag ein Verhältnis neu zu alt.
 const neuEv=(z:Row|undefined,ev:unknown=z?.enterprise_value,mc:unknown=z?.market_cap)=>inv!==null&&zahl(ev)&&pos(mc)?ev-mc+mc*inv:null;
 const evZeilen=new Map(liste(raw.enterprise_value).filter(jahreszeile).map(z=>[String(z.period_end_date).slice(0,10),z]));
 const zeile=(z:Row):Row=>{
  const e=evZeilen.get(String(z?.period_end_date??'').slice(0,10)),en=neuEv(e),evQ=en!==null&&zahl(e!.enterprise_value)&&e!.enterprise_value!==0?en/e!.enterprise_value:null;
  return Object.fromEntries(Object.keys(z).map(f=>[f,
   JE_AKTIE.test(f)?mal(z,f,F):AKTIEN.test(f)||KURS_JE.test(f)||BOERSENWERT.test(f)?mal(z,f,inv):EV_JE.test(f)?mal(z,f,evQ)
   :UNTERNEHMENSWERT.test(f)?neuEv(z,z[f],f==='diluted_ev'?z.diluted_mkt_cap:z.market_cap):OFFEN.test(f)?null:z[f]]));
 };
 const block=(x:any)=>{
  const um=(l:any[])=>l.map(z=>z&&typeof z==='object'?zeile(z):z);
  if(Array.isArray(x))return um(x);
  for(const n of ['data','results','rows'])if(Array.isArray(x?.[n]))return {...x,[n]:um(x[n])};
  return x&&typeof x==='object'?zeile(x):x;
 };
 const neu:Row={...raw};
 for(const n of ['multiples','enterprise_value','income','balance','cashflow'])if(raw[n])neu[n]=block(raw[n]);
 return neu as T;
}
/** Scanner: dieselbe Berichtigung für die Felder, die die Pipeline schon aus den Rohblöcken gelesen hat. roh: Blöcke VOR der Berichtigung. */
export function konzernaktienZeile(f:Row,roh:Row|null,k:Konzernaktien|null):void{
 if(!k||k.status==='passt'||f.konzernaktien?.methode===KONZERNAKTIEN_METHODE)return;
 const juengste=(x:unknown)=>liste(x).filter(jahreszeile).sort((a,b)=>String(b.period_end_date).localeCompare(String(a.period_end_date)))[0];
 const mu=juengste(roh?.multiples),inc=juengste(roh?.income),ev=juengste(roh?.enterprise_value),F=k.status==='berichtigt'&&pos(k.faktor)?k.faktor:null;
 // Nur Werte, die nachweislich aus dieser ROIC-Zeile stammen, werden umgerechnet; alles andere bleibt offen.
 const um=(feld:string,quelle:unknown,x:number|null)=>{if(f[feld]!=null)f[feld]=x!==null&&zahl(f[feld])&&zahl(quelle)&&Math.abs(f[feld]-quelle)<=0.005*Math.abs(quelle)?f[feld]*x:null;};
 const inv=F===null?null:1/F,aktienPassen=nah(f.shares_out,mu?.bs_sh_out,0.005);
 f.book_value_ps=F!==null&&aktienPassen&&zahl(f.book_value_ps)?f.book_value_ps*F:null;
 um('shares_out',mu?.bs_sh_out,inv);um('eps_trailing',inc?.diluted_eps??inc?.eps,F);
 um('pe_trailing',mu?.pe_ratio,inv);um('pb',mu?.pr_to_book_ratio,inv);um('ps',mu?.pr_to_sales_ratio,inv);um('market_cap',ev?.market_cap,inv);
 f.enterprise_value=inv!==null&&zahl(ev?.enterprise_value)&&pos(ev?.market_cap)?ev!.enterprise_value-ev!.market_cap+ev!.market_cap*inv:null;
 f.ev_ebitda=pos(f.enterprise_value)&&pos(ev?.ttm_ebitda)?f.enterprise_value/ev!.ttm_ebitda:null;
 for(const x of ['pfcf','hist_pe_median','hist_pe_high','hist_pe_low'])delete f[x];
}
const mrd=(v:number)=>(v/1e9).toLocaleString('de-DE',{maximumFractionDigits:2}),tag=(d:string|null)=>String(d??'').slice(0,10).split('-').reverse().join('.');
/** Hinweis (berichtigt) oder Sperrgrund (offen) für „Berechnung und Datenqualität“. */
export function konzernaktienText(x:unknown):{sperre:string|null;hinweis:string|null}{
 const k=x as Konzernaktien|null|undefined;
 if(k?.methode!==KONZERNAKTIEN_METHODE||k.status==='passt')return {sperre:null,hinweis:null};
 if(k.status==='berichtigt'&&pos(k.faktor)&&pos(k.aktien))return {sperre:null,hinweis:`Aktienzahl von ROIC um Faktor ${k.faktor.toLocaleString('de-DE',{maximumFractionDigits:3})} berichtigt: ROIC rechnet die Aktien mit dem Kurs der Hauptnotierung oder einer anderen Gattung um. Belegt durch ${k.jahre} Bilanzstichtage bis ${tag(k.ende)}, Konzern ${mrd(k.aktien)} Mrd. Aktien.`};
 return {sperre:`Aktienzahl von ROIC für die Hongkonger Notierung nicht belegt (${k.grund??'Grund unbekannt'}). Werte je Aktie und Fair Value offen.`,hinweis:null};
}
