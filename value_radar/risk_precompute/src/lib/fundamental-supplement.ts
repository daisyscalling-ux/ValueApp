import {latestRows,period,annualUnitsPerListingUnit,UMBAU_METHODE,SPLIT_MARKT_METHODE} from './valuation-data';
import {JAHR_BERICHT_METHODE} from './ebitda-operativ';
import {jahrestauschBeleg,TAUSCH_FELDER} from './jahrestausch';
type Row=Record<string,any>;
const DAY=86400000;
/** marktdaten_frist_v2 (P86, 27.12.2026): Höchstalter der Kurszeit für Kurs, Aktienzahl, Band, Analystenziel und Beta, in Kalendertagen. */
export const MARKTDATEN_MAX_TAGE=7;
/** Gleiche Periode: Stichtage höchstens so viele Tage auseinander (Jahresblock, Reihen). */
export const SAME_PERIOD_DAYS=35;
/** Toleranz für 52/53-Wochen-Jahre (stichtag_5253_v1), wie ABGLEICH_STICHTAG_TAGE im Exporter. */
export const STICHTAG_5253_TAGE=7;
const finite=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x);
// Unit conversion only. FX rates come from the ECB file; ADR ratios only from share_basis (issuer-reviewed or the double check below).
export const unitRate=(from:unknown,to:unknown):number|null=>{
 if(typeof from!=='string'||typeof to!=='string')return null;
 if(from===to)return 1;
 const units:Record<string,number>={GBP:1,GBp:0.01,GBX:0.01};
 return units[from]&&units[to]?units[from]/units[to]:null;
};
const age=(s:unknown,now:number,max:number)=>typeof s==='string'&&Number.isFinite(Date.parse(s))&&now-Date.parse(s)>=0&&now-Date.parse(s)<=max;
// ADR-Verhältnis ungleich 1:1 nur aus der doppelten Prüfung der Pipeline (Aktienzahl auf 2 %, Kurs auf 10 % am selben Standardwert).
export const PRICE_CONFLICT_FACTOR=1.5;
export const DERIVED_ADR_METHOD='share_count_and_price_ratio_v1';
const STANDARD_RATIOS=[0.01,0.02,0.04,0.05,0.1,0.2,0.25,1/3,0.5,1,2,3,4,5,6,8,10,12,15,16,20,25,30,40,50,100];
// Die Pipeline speichert Verhältnisse auf 6 Nachkommastellen (1/3 = 0,333333); Toleranz deshalb 1e-5.
export function sharesPerUnit(b:Row|undefined):number|null{
 const r=b?.ordinary_shares_per_unit;
 if(r===1)return 1;
 if(b?.kind!=='ADR'||b?.method!==DERIVED_ADR_METHOD||!finite(r)||!STANDARD_RATIOS.some(x=>Math.abs(x/r-1)<1e-5))return null;
 const e=b.evidence;if(!finite(e?.byShareCount)||!finite(e?.byPrice)||Math.abs(e.byShareCount/r-1)>.02||Math.abs(e.byPrice/r-1)>.10)return null;
 return r;
}
function verifiedFxScale(s:Row,target:string,now:number):number|null{
 const fx=s.fx,b=s.share_basis,a=s.annual;
 if(!a||!b||b.symbol!==s.symbol||b.report_currency!==a.currency||b.quote_currency!==s.market?.currency||annualUnitsPerListingUnit(s)===null||!['ADR','ordinary'].includes(b.kind)||!age(b.reviewed_at,now,180*DAY)||!String(b.source_url??'').startsWith('https://'))return null;
 if(!fx||fx.base!=='EUR'||!age(fx.observed_at,now,7*DAY)||fx.source_url!=='https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml')return null;
 const baseTarget=['GBp','GBX'].includes(target)?'GBP':target;
 const from=fx.rates?.[a.currency],to=fx.rates?.[baseTarget];
 if(!finite(from)||from<=0||!finite(to)||to<=0)return null;
 const scale=to/from*(baseTarget===target?1:100);
 return Number.isFinite(scale)&&scale>0?scale:null;
}
const FINANCIAL=['eps_trailing','eps_forward','net_income','revenue','ebit','ebitda','free_cashflow','cash','total_debt','net_debt','total_assets','book_value_ps','gross_margin','operating_margin','profit_margin','roe','roic','revenue_growth','earnings_growth','net_debt_ebitda','ev_ebitda','pe_trailing','pb'];
/**
 * Umsatz-Ersatz (umsatz_ersatz_gesamtumsatz_v1, seit 02.12.2026, Entscheidung des Nutzers): Weicht der SEC-Umsatz um mehr als
 * 10 % vom Gesamtumsatz desselben Geschäftsjahres (Yahoo) ab und sind Gewinn und EPS gleich, setzt die Pipeline den Gesamtumsatz
 * ein (Camden 0,013 statt 1,57 Mrd $: nur ASC 606 ohne Mieterlöse). Die App prüft die Kennzeichnung beim Lesen erneut:
 * Methode, ersetzter Wert, Abweichung > 10 %, Abgleich über Gewinn und EPS, gleicher Stichtag, Quelle. Fehlt etwas, gilt der
 * ersetzte SEC-Wert und das Umsatzwachstum bleibt offen (ein Ersatz ohne Beleg überschreibt nie echte Daten).
 */
export const UMSATZ_ERSATZ_METHODE='umsatz_ersatz_gesamtumsatz_v1',UMSATZ_ERSATZ_SCHWELLE=0.10;
/**
 * Bestätigter gehaltener Abschluss (yahoo_abschluss_bestaetigt_v1, seit 17.12.2026, P36, Entscheidung des Nutzers): Yahoo liefert
 * seit Anfang Dezember 2026 die Zeilen „Total Revenue“ und „Diluted EPS“ nicht mehr (yfinance #3095, #3083). Die Pipeline hält
 * den vorigen Block und bestätigt ihn, wenn der heutige Abruf denselben Stichtag zeigt und Jahresüberschuss und operativer
 * Cashflow auf 0,5 % übereinstimmen. Die App prüft hier erneut: Methode, Yahoo-Quelle, gleicher Stichtag, gleiches Abrufdatum
 * der Werte, Bestätigung höchstens 7 Tage alt und nicht vor dem Abruf, beide Werte gleich dem Block, eigene Yahoo-Werte (kein
 * Eintrag in field_sources), gleiche Richtung und Toleranz neu gerechnet. Die Werte bleiben die des ursprünglichen Abrufs.
 */
export const BESTAETIGT_METHODE='yahoo_abschluss_bestaetigt_v1',BESTAETIGT_TOLERANZ=0.005,BESTAETIGT_TAGE=7;
/** Zweiter Name derselben gemeldeten Cashflow-Zeile bei Yahoo (yahoo_bestaetigung.py, CASHFLOW_ERSATZNAME). */
export const CASHFLOW_ERSATZNAME='Cash Flowsfromusedin Operating Activities Direct';
const BESTAETIGT_NAMEN:Record<string,string>={net_income:'Jahresüberschuss',operating_cashflow:'operativer Cashflow',equity:'Eigenkapital',total_assets:'Bilanzsumme'};
export function pruefeBestaetigung(s:Row,a:Row,now:number):string|null{
 const b=s?.annual_bestaetigung;
 if(!b||typeof b!=='object'||b.methode!==BESTAETIGT_METHODE)return null;
 if(a?.source!=='Yahoo annual statements'||a.period_type!=='annual'||b.stichtag!==a.end)return null;
 if(typeof s.annual_retrieved_at!=='string'||b.abgerufen_am!==s.annual_retrieved_at)return null;
 if(!age(b.bestaetigt_am,now,BESTAETIGT_TAGE*DAY)||!(Date.parse(b.bestaetigt_am)>Date.parse(s.annual_retrieved_at)))return null;
 // Seit 22.12.2026 (P47): Hat EDINET den Gewinn ersetzt, gilt der Vergleich dem ersetzten Anbieterwert. Fehlt dann der Cashflow
 // im Block und heute, genügt der Gewinn: Stichtag und Gewinn sind durch EDINET belegt.
 // Seit 26.12.2026 (P79): Der zweite Anbietername des Cashflows ist eine gemeldete Zeile und zählt. Fehlt ein Hauptwert auf beiden
 // Seiten, müssen an seiner Stelle Eigenkapital und Bilanzsumme übereinstimmen; mindestens ein Hauptwert ist Pflicht.
 const fs=a.field_sources??{},eq=fs.net_income,belegt=eq?.derivation===GEWINN_EDINET_METHODE&&!pruefeGewinnErsatz(a).verworfen,edinet=belegt&&finite(eq.ersetzter_wert);
 // Seit 31.12.2026 (P115): Stammt der Gewinn aus dem geprüften Geschäftsbericht, wird er mit dem heutigen Anbieterwert verglichen, wenn es
 // einen gibt; sonst zählt er als fehlend und Eigenkapital und Bilanzsumme müssen übereinstimmen.
 const bericht=eq?.derivation===EPS_BERICHT_METHODE&&!pruefeGewinnErsatz(a,now).verworfen;
 const verglichen:string[]=[],passt=(k:string,g:unknown)=>{
  const v=b.verglichen?.[k],h=v?.heute;
  if(!finite(g)||!finite(h)||v.gehalten!==g||g===0||h===0||(g>0)!==(h>0)||Math.abs(g-h)>BESTAETIGT_TOLERANZ*Math.max(Math.abs(g),Math.abs(h)))return false;
  verglichen.push(BESTAETIGT_NAMEN[k]);return true;
 };
 let fehlt=0;
 for(const k of ['net_income','operating_cashflow']){
  const q=fs[k],gewinn=k==='net_income';let g=a.fields?.[k];
  if(q){
   if(gewinn&&belegt)g=eq.ersetzter_wert;
   else if(gewinn&&bericht)g=b.verglichen?.net_income?g:undefined;
   else if(gewinn||q.derivation!=='reported_alternative_label'||q.provider_field!==CASHFLOW_ERSATZNAME||q.end!==a.end)return null;
  }
  if(finite(g)){if(!passt(k,g))return null;continue;}
  if(b.verglichen?.[k])return null;
  if(edinet&&!gewinn)continue;
  fehlt++;
 }
 if(!verglichen.length)return null;
 if(fehlt)for(const k of ['equity','total_assets'])if(fs[k]||!passt(k,a.fields?.[k]))return null;
 const namen=verglichen.length>1?`${verglichen.slice(0,-1).join(', ')} und ${verglichen.at(-1)}`:verglichen[0];
 return `Jahresabschluss ${a.end} aus dem Abruf vom ${s.annual_retrieved_at.slice(0,10)}, am ${String(b.bestaetigt_am).slice(0,10)} bestätigt (yahoo_abschluss_bestaetigt_v1): gleicher Stichtag, ${namen} unverändert. Der Anbieter liefert die Umsatzzeile seit Anfang Dezember 2026 nicht mehr.`;
}
/**
 * Jahresumsatz aus ROIC (umsatz_roic_jahr_v1, seit 29.12.2026, P97, Entscheidung des Nutzers): Yahoo liefert den Jahresumsatz seit
 * Dezember 2026 nicht mehr. Die Pipeline setzt bei US-Titeln den ROIC-Jahreswert ein, wenn der SEC-Umsatz um mehr als 10 % abweicht.
 * Die App rechnet den Beleg nach: SEC-Abschluss in USD, gleiche Notierung und ISIN, Stichtag ±7 Tage, Quartalssumme auf 1 %,
 * Quartalsgewinn auf 0,1 % gleich dem SEC-Gewinn, mindestens 2 Yahoo-Quartale auf 2 %, Wachstum gleich Jahreswert ÷ Vorjahr.
 * Fehlt etwas, gilt der SEC-Umsatz und das Wachstum bleibt offen.
 */
export const UMSATZ_ROIC_METHODE='umsatz_roic_jahr_v1',UMSATZ_ROIC_SUMME=0.01,UMSATZ_ROIC_GEWINN=0.001,UMSATZ_ROIC_YAHOO=0.02,UMSATZ_ROIC_YAHOO_MIN=2;
function umsatzRoicBelegt(a:Row,q:Row,ident?:{symbol?:unknown;isin?:unknown}):boolean{
 const neu=a.fields?.revenue,alt=q.ersetzter_wert,ni=a.fields?.net_income,b=q.beleg??{},i=q.inputIdentity??{},y=Array.isArray(b.yahoo_quartale)?b.yahoo_quartale:[];
 const pos=(x:unknown):x is number=>finite(x)&&x>0,nah=(x:unknown,z:unknown)=>Math.abs(Date.parse(String(x))-Date.parse(String(z)))<=STICHTAG_5253_TAGE*DAY;
 if(!pos(neu)||!pos(alt)||neu!==q.wert||Math.abs(alt/neu-1)<=UMSATZ_ERSATZ_SCHWELLE)return false;
 if(!String(a.source).startsWith('SEC companyfacts')||a.currency!=='USD'||q.currency!=='USD'||i.currency!=='USD'||q.end!==a.end||!nah(q.quelle_stichtag,a.end))return false;
 if(!String(q.source).startsWith('ROIC')||!String(q.source_url??'').startsWith('https://'))return false;
 if((typeof ident?.symbol==='string'&&i.listing_symbol!==ident.symbol)||(typeof ident?.isin==='string'&&ident.isin&&i.isin!==ident.isin)||!i.isin)return false;
 if(!pos(b.quartalssumme)||Math.abs(b.quartalssumme/neu-1)>UMSATZ_ROIC_SUMME||!finite(ni)||ni===0||!finite(b.quartalsgewinn)||Math.abs(b.quartalsgewinn-ni)>UMSATZ_ROIC_GEWINN*Math.abs(ni))return false;
 if(y.length<UMSATZ_ROIC_YAHOO_MIN||new Set(y.map((x:Row)=>x?.end)).size!==y.length||y.some((x:Row)=>!pos(x?.roic)||!pos(x?.yahoo)||Math.abs(x.roic/x.yahoo-1)>UMSATZ_ROIC_YAHOO))return false;
 const g=a.fields?.revenue_growth;
 return pos(b.vorjahr)?finite(g)&&Math.abs(g-(neu/b.vorjahr-1))<1e-6:!finite(g);
}
export function pruefeUmsatzErsatz(a:Row,ident?:{symbol?:unknown;isin?:unknown}):{hinweis:string|null;zuruecksetzen:number|null}{
 const q=a?.field_sources?.revenue;
 if(q?.derivation===UMSATZ_ROIC_METHODE){
  const alt=q.ersetzter_wert,sec=finite(alt)&&alt>0;
  if(!umsatzRoicBelegt(a,q,ident))return {hinweis:sec?'Umsatz aus ROIC nicht belegt: SEC-Umsatz gilt, Umsatzwachstum offen':null,zuruecksetzen:sec?alt:null};
  const neu=a.fields.revenue,mrd=(x:number)=>(x/1e9).toLocaleString('de-DE',{maximumFractionDigits:3});
  return {hinweis:`Umsatz: Jahresumsatz ${mrd(neu)} Mrd (ROIC) statt SEC-Umsatz ${mrd(alt)} Mrd (${((alt/neu-1)*100).toLocaleString('de-DE',{maximumFractionDigits:0})} %, Teilumsatz oder andere Abgrenzung); vier ROIC-Quartale treffen Umsatz und SEC-Gewinn, ${q.beleg.yahoo_quartale.length} davon bestätigt Yahoo`,zuruecksetzen:null};
 }
 if(!q||q.derivation!==UMSATZ_ERSATZ_METHODE)return {hinweis:null,zuruecksetzen:null};
 const neu=a.fields?.revenue,alt=q.ersetzter_wert,mf=Array.isArray(q.matched_fields)?q.matched_fields:[];
 const ok=finite(neu)&&neu>0&&finite(alt)&&alt>0&&Math.abs(alt/neu-1)>UMSATZ_ERSATZ_SCHWELLE&&mf.includes('net_income')&&mf.includes('eps_trailing')
  &&q.end===a.end&&String(q.source_url??'').startsWith('https://')&&typeof q.source==='string';
 const mrd=(x:number)=>(x/1e9).toLocaleString('de-DE',{maximumFractionDigits:3});
 if(!ok)return {hinweis:finite(alt)&&alt>0?'Umsatz-Ersatz nicht belegt: ersetzter SEC-Umsatz gilt, Umsatzwachstum offen':null,zuruecksetzen:finite(alt)&&alt>0?alt:null};
 return {hinweis:`Umsatz: Gesamtumsatz ${mrd(neu)} Mrd (${q.source}) statt SEC-Umsatz ${mrd(alt)} Mrd (${((alt/neu-1)*100).toLocaleString('de-DE',{maximumFractionDigits:0})} %, Teilumsatz oder andere Abgrenzung); Gewinn und EPS beider Quellen gleich`,zuruecksetzen:null};
}
/**
 * Gesamtschulden ohne Anbieterwert (seit 06.12.2026, Entscheidung des Nutzers „Offen, außer geprüft schuldenfrei“).
 * Die Pipeline (fundamental_export/schulden.py) setzt fehlende Gesamtschulden nur gekennzeichnet ein:
 * – sec_finanzschulden_v1: Finanzschulden aus demselben 10-K (vollständiger Posten), USD, gleicher Stichtag, SEC-Herkunft mit Prüfsumme;
 * – gepruefte_schuldenfreiheit_v1: 0 laut Geschäftsbericht, Prüfung nicht abgelaufen, Geschäftsjahr ±15 Tage, Quelle mit Prüfsumme.
 * Die App prüft die Kennzeichnung beim Lesen erneut. Fehlt etwas, bleiben Gesamt- und Nettoschulden offen (EV-Methoden entfallen).
 * Andere Herkunftsangaben (z. B. Summe gemeldeter Posten) bleiben unberührt.
 */
export const SCHULDEN_SEC_METHODE='sec_finanzschulden_v1',SCHULDEN_FREI_METHODE='gepruefte_schuldenfreiheit_v1',SCHULDEN_STICHTAG_TOLERANZ_TAGE=15;
/** Zulässige SEC-Herkunft der Finanzschulden (seit 08.12.2026): Datenschnittstelle (companyfacts) oder das Einreichungsarchiv
 *  des 10-K (EDGAR, mit Accession). Vorher nur data.sec.gov; die Pipeline schreibt bei 8 von 9 Titeln die Archiv-Adresse.
 *  Dadurch verwarf die App alle diese Ersatzwerte, Nettoschulden und EV-Methoden fielen weg (WDC: Fair Value nur aus dem
 *  Analystenziel, Urteil „kauf“). Fehler im eigenen Code vom 06.12.2026. */
export const SCHULDEN_SEC_QUELLE=/^https:\/\/(data\.sec\.gov\/|www\.sec\.gov\/Archives\/edgar\/data\/)/;
/**
 * Nettoschulden-Prüfung (nettoschulden_pruefung_v1, seit 13.12.2026, Entscheidung des Nutzers).
 * Befund 13.12. (Eingaben 12.12., 1.342 Titel): 1.238 bewertete Nettoschulden sind in sich stimmig (Schulden − Kasse).
 * A) Quellenwiderspruch nach unten: Die Nettoschulden aus dem Jahresabschluss (Gesamtschulden − Kasse) liegen um mindestens
 *    ND_QUELLEN_ABWEICHUNG_EBITDA × EBITDA unter den Nettoschulden der ROIC-Zeile (Carrefour −0,92 statt 4,15 Mrd. €, laut
 *    Geschäftsbericht 3,97 Mrd. €; VYLR). Verglichen werden Beträge, beide auf das EBITDA des Abschlusses bezogen; nur wenn
 *    ROIC-Zeile und Abschluss dieselbe Währung haben (sonst ungeprüft). Nicht je EBITDA der jeweiligen Quelle: ein
 *    abweichendes ROIC-EBITDA (Datadog 51× gegen 4,5×) löste sonst 73 statt 3 Fälle aus (Probelauf 13.12.).
 *    Dann bleiben die Nettoschulden offen, EBITDA und EBIT entfallen (EV-Methoden aus), mit Grund. Kein Raten, keine Wahl
 *    des höheren Werts. Nach oben (Abschluss höher, 196 Titel) gilt der Abschluss: ROIC lässt dort oft Schulden weg.
 * B) Schulden weggelassen: net_debt = −Kasse (Toleranz ND_KASSE_TOLERANZ), obwohl dieselbe Zeile Gesamtschulden von mindestens
 *    ND_SCHULDEN_MIN_ANTEIL von (Schulden + Kasse) meldet (20 Titel, z. B. E.ON, Kawasaki Heavy, Vestas). Dann gilt
 *    Gesamtschulden − Kasse derselben Zeile, gekennzeichnet. So rechnet die Einzelanalyse ohnehin (roic.ts).
 */
export const NETTOSCHULDEN_METHOD='nettoschulden_pruefung_v1',ND_KASSE_TOLERANZ=0.005,ND_SCHULDEN_MIN_ANTEIL=0.05,ND_QUELLEN_ABWEICHUNG_EBITDA=0.5;
export function nettoschuldenQuellenPruefen(f:Row,before:Row,skala:number,roicWaehrung:unknown,abschlussWaehrung:unknown):void{
 // ROIC-Wert: im Screener net_debt der Universumszeile (Bilanzfeld), in der Einzelanalyse dasselbe Bilanzfeld aus bundleLight
 // (_roic_bilanz_net_debt, seit 13.12.2026). Fehlt es dort, bleibt die Prüfung aus; kein Rückfall auf Schulden − Kasse.
 const nd=finite(f.net_debt_mit_leasing)?f.net_debt_mit_leasing:f.net_debt,eb=f.ebitda,rnd=before&&'_roic_bilanz_net_debt' in before?before._roic_bilanz_net_debt:before?.net_debt;
 if(!finite(nd)||!finite(eb)||eb<=0||!finite(rnd)||!finite(skala)||skala<=0)return;
 if(typeof roicWaehrung!=='string'||typeof abschlussWaehrung!=='string'||roicWaehrung!==abschlussWaehrung)return;
 const roic=rnd*skala,abstand=(roic-nd)/eb;
 if(abstand<ND_QUELLEN_ABWEICHUNG_EBITDA)return;
 const z=(v:number)=>(Math.round(v*100)/100).toLocaleString('de-DE');
 const grund=`Nettoschulden offen: Jahresabschluss ${z(nd/eb)}× EBITDA, ROIC-Zeile ${z(roic/eb)}× EBITDA (beide auf das EBITDA des Abschlusses). Die Quellen widersprechen sich, EV-Methoden entfallen`;
 f.nettoschulden_pruefung={method:NETTOSCHULDEN_METHOD,regel:'quellen_widerspruch',abschluss_je_ebitda:Math.round(nd/eb*1000)/1000,roic_je_ebitda:Math.round(roic/eb*1000)/1000,grund};
 for(const k of ['net_debt','net_debt_mit_leasing','net_debt_ebitda','ebitda','ebit','leasing_bereinigt'])delete f[k];
 f.nettoschulden_status=grund;f.supplement_status=(f.supplement_status??'')+' · '+grund;
}
export function nettoschuldenZeilePruefen(f:Row):void{
 if(f.nettoschulden_pruefung)return;
 const nd=f.net_debt,td=f.total_debt,c=f.cash;
 if(!finite(nd)||!finite(td)||!finite(c)||td<=0||c<0)return;
 const summe=td+c;
 if(Math.abs(nd+c)>ND_KASSE_TOLERANZ*summe||td<ND_SCHULDEN_MIN_ANTEIL*summe)return;
 const neu=td-c;
 f.nettoschulden_pruefung={method:NETTOSCHULDEN_METHOD,regel:'schulden_weggelassen',anbieter:nd,neu};
 f.net_debt_anbieter=nd;f.net_debt=neu;
 if(finite(f.ebitda)&&f.ebitda>0)f.net_debt_ebitda=neu/f.ebitda;
 f.nettoschulden_status='Nettoschulden = Gesamtschulden − Kasse derselben Zeile: Der Anbieterwert entsprach nur der negativen Kasse, die gemeldeten Schulden fehlten';
}
/**
 * Belegte Gesamtschulden (schulden_bericht_v1, seit 31.12.2026, P118, Entscheidung des Nutzers): Yahoo und ROIC melden bei einigen
 * Titeln nur das Leasing (Carrefour 5,3 statt 15,6 Mrd. €, Orange 7,5 statt 45,5). Die Pipeline setzt die Summe aus der Konzernbilanz
 * ein, solange der Anbieter genau den geprüften falschen Wert liefert. Hier erneut geprüft: ISIN, Stichtag, Frist, Summe der Posten.
 */
export const SCHULDEN_BERICHT_METHODE='schulden_bericht_v1';
/**
 * Warnung (schulden_verdacht_v1, seit 31.12.2026, P118): Laut ROIC-Zeile bestehen die Schulden nur aus Leasing (Nettoschulden = −Kasse)
 * und die Zinsen sind dafür auffällig hoch. Grenzen gesetzt, nicht kalibriert. Nur Hinweis: Zinsen können
 * auch Einmaleffekte oder Gebühren sein (GEA). Ohne Finanzwerte (Zinsen sind dort Geschäft).
 */
export const SCHULDEN_VERDACHT_METHODE='schulden_verdacht_v1',VERDACHT_ZINS_JE_SCHULDEN=0.05,VERDACHT_ZINS_JE_EBITDA=0.03;
export function schuldenVerdacht(fields:Row,roicNettoschulden:unknown,belegt:boolean,sektor:unknown):Row|null{
 const td=fields?.total_debt,c=fields?.cash,z=fields?.interest_expense,eb=fields?.ebitda;
 if(belegt||/^(finance|financial services)$/i.test(String(sektor??''))||!finite(td)||!finite(c)||!finite(z)||!finite(eb)||!finite(roicNettoschulden)||td<=0||c<=0||eb<=0||z<=0)return null;
 if(Math.abs(roicNettoschulden+c)>ND_KASSE_TOLERANZ*c)return null;
 if(z/td<VERDACHT_ZINS_JE_SCHULDEN||z/eb<VERDACHT_ZINS_JE_EBITDA)return null;
 const p=(v:number)=>(v*100).toLocaleString('de-DE',{maximumFractionDigits:1});
 return {method:SCHULDEN_VERDACHT_METHODE,scoreContribution:0,zins_je_schulden:Math.round(z/td*1000)/1000,zins_je_ebitda:Math.round(z/eb*1000)/1000,
  grund:`Schulden prüfen: Der Anbieter meldet offenbar nur Leasing, der Zinsaufwand entspricht aber ${p(z/td)} % der Schulden. Kredite oder Anleihen können fehlen, der Fair Value wäre dann zu hoch`};
}
export function pruefeSchuldenErsatz(a:Row,now=Date.now(),isin:unknown=undefined):{verworfen:boolean;hinweis:string|null}{
 const q=a?.field_sources?.total_debt,w=a?.fields?.total_debt;
 if(!q||(q.derivation!==SCHULDEN_SEC_METHODE&&q.derivation!==SCHULDEN_FREI_METHODE&&q.derivation!==SCHULDEN_BERICHT_METHODE))return {verworfen:false,hinweis:null};
 const sha=typeof q.sha256==='string'&&/^[0-9a-f]{64}$/.test(q.sha256);
 if(q.derivation===SCHULDEN_BERICHT_METHODE){
  const d=(x:unknown)=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)?Date.parse(x):NaN,von=d(q.reviewed_on),bis=d(q.review_expires);
  if(!(finite(von)&&finite(bis)&&von<=now&&now<bis+DAY))return {verworfen:true,hinweis:'Gesamtschulden offen: Prüfung der Schulden laut Geschäftsbericht abgelaufen oder ungültig datiert'};
  const p=Array.isArray(q.posten)?q.posten:[],summe=p.reduce((n:number,x:Row)=>n+(finite(x?.wert)&&x.wert>=0?x.wert:NaN),0),tl=a?.fields?.total_liabilities;
  const ok=finite(w)&&p.length>0&&Math.abs(summe-w)<=1&&finite(q.anbieter_wert)&&w>q.anbieter_wert&&(!finite(tl)||w<=tl)&&q.end===a.end&&sha
   &&String(q.source_url??'').startsWith('https://')&&typeof q.isin==='string'&&q.isin===isin;
  if(!ok)return {verworfen:true,hinweis:'Gesamtschulden offen: Schulden laut Geschäftsbericht nicht belegt (ISIN, Stichtag, Summe oder Quelle)'};
  const m=(v:number)=>(v/1e6).toLocaleString('de-DE',{maximumFractionDigits:0});
  return {verworfen:false,hinweis:`Gesamtschulden ${m(w)} Mio. ${a.currency} laut Konzernbilanz zum ${a.end} (mit Leasing). Der Anbieter meldete nur ${m(q.anbieter_wert)} Mio. Geprüft am ${q.reviewed_on}, gültig bis ${q.review_expires}.`};
 }
 if(q.derivation===SCHULDEN_SEC_METHODE){
  const ok=finite(w)&&w>=0&&a.currency==='USD'&&q.end===a.end&&sha&&SCHULDEN_SEC_QUELLE.test(String(q.source_url??''))&&typeof q.tag==='string'&&q.tag.length>0;
  return ok?{verworfen:false,hinweis:`Gesamtschulden: Finanzschulden aus dem 10-K zum ${a.end} (${q.tag}; ohne Operating-Leasing). Der Anbieter lieferte keine Gesamtschulden.`}
   :{verworfen:true,hinweis:'Gesamtschulden offen: Ersatz aus dem 10-K nicht belegt (Stichtag, Währung oder Herkunft)'};
 }
 const tag=(x:unknown)=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)?Date.parse(x):NaN;
 const rv=tag(q.reviewed_on),ab=tag(q.review_expires),gj=tag(q.geschaeftsjahr_ende),ende=Date.parse(a.end);
 if(!(finite(rv)&&finite(ab)&&rv<=now&&now<ab+DAY))return {verworfen:true,hinweis:'Gesamtschulden offen: Prüfung der Schuldenfreiheit abgelaufen oder ungültig datiert'};
 const ok=w===0&&finite(gj)&&finite(ende)&&Math.abs(gj-ende)<=SCHULDEN_STICHTAG_TOLERANZ_TAGE*DAY&&sha&&String(q.source_url??'').startsWith('https://')&&typeof q.beleg==='string'&&q.beleg.trim().length>0;
 return ok?{verworfen:false,hinweis:`Gesamtschulden 0: geprüft schuldenfrei laut Geschäftsbericht zum ${q.geschaeftsjahr_ende} (keine Kredite oder Anleihen; Leasing nicht enthalten), geprüft am ${q.reviewed_on}, gültig bis ${q.review_expires}.`}
  :{verworfen:true,hinweis:'Gesamtschulden offen: geprüfte Schuldenfreiheit nicht belegt (Geschäftsjahr, Betrag oder Quelle)'};
}
/**
 * EPS-Plausibilität (eps_plausibel_v1, seit 06.12.2026, Entscheidung des Nutzers „Prüfregel + Zweitquelle“).
 * Weicht das Jahres-EPS um mehr als Faktor 2 von Jahresgewinn ÷ verwässerter Aktienzahl ab, gilt es nur, wenn die Pipeline
 * eine Bestätigung durch SEC, EDINET oder die freigegebene ROIC-Zeile vermerkt und der vermerkte Faktor zum Abschluss passt.
 * Sonst bleibt das EPS offen (Airbnb 1,03 statt rund 4,03 $, Yamaha Motor 160,58 statt 16,58 ¥). Die App rechnet den Faktor
 * selbst nach, auch für Dateien ohne Prüfvermerk.
 */
export const EPS_PRUEF_METHODE='eps_plausibel_v1',EPS_FAKTOR_MIN=0.5,EPS_FAKTOR_MAX=2;
export function pruefeEps(a:Row):{verworfen:boolean;hinweis:string|null}{
 const f=a?.fields??{},e=f.eps_trailing,ni=f.net_income,sh=f.weighted_shares,p=a?.eps_pruefung;
 const offen=p?.method===EPS_PRUEF_METHODE&&p.status==='offen'&&typeof p.grund==='string'?p.grund:null;
 if(!finite(e))return {verworfen:false,hinweis:offen};
 if(!finite(ni)||!finite(sh)||sh<=0||ni===0)return {verworfen:false,hinweis:null};
 const r=e/(ni/sh);
 if(r>=EPS_FAKTOR_MIN&&r<=EPS_FAKTOR_MAX)return {verworfen:false,hinweis:null};
 const ok=p?.method===EPS_PRUEF_METHODE&&p.status==='bestaetigt'&&typeof p.bestaetigt_durch==='string'&&/^(SEC 10-K|EDINET|ROIC)/.test(p.bestaetigt_durch)
  &&p.end===a.end&&finite(p.faktor)&&Math.abs(p.faktor-r)<=Math.max(Math.abs(r),1)*0.01;
 const fk=r.toLocaleString('de-DE',{maximumFractionDigits:2});
 return ok?{verworfen:false,hinweis:`EPS weicht um Faktor ${fk} von Gewinn ÷ Aktien ab, bestätigt durch ${p.bestaetigt_durch} (z. B. Vorzugsdividenden, Minderheitsanteile, mehrere Aktiengattungen).`}
  :{verworfen:true,hinweis:`EPS offen: ${e} weicht um Faktor ${fk} von Gewinn ÷ Aktien ab, keine Zweitquelle bestätigt den Wert. KGV-Modelle entfallen.`};
}
/**
 * Jahresgewinn aus EDINET (gewinn_edinet_v1, seit 06.12.2026, Entscheidung des Nutzers „Gewinn aus EDINET, gekennzeichnet“).
 * Yahoo liefert bei einigen japanischen Titeln den Vorjahresgewinn (Mitsubishi Heavy, JPX) oder eine andere Abgrenzung (Sompo).
 * Die Pipeline setzt dann den EDINET-Gewinn desselben Stichtags ein, wenn das EPS beider Quellen gleich ist. Die App prüft:
 * Stichtag, JPY, Bericht (docID), Prüfsumme, Quelle und dass Gewinn ÷ Aktienzahl zum EPS passt (±5 %). Sonst bleibt der Gewinn offen.
 */
export const GEWINN_EDINET_METHODE='gewinn_edinet_v1',GEWINN_JE_AKTIE_TOLERANZ=0.05;
/** Gewinn aus dem Geschäftsbericht (seit 31.12.2026, P115, zuerst Genmab): nur wenn der Anbieter keinen nannte. Geprüft: gültiger Beleg
 *  (epsBerichtGueltig), belegter Umsatz auf GEWINN_BERICHT_UMSATZ gleich dem Umsatz des Abschlusses, Gewinn ÷ Aktien passt zum EPS. */
export const GEWINN_BERICHT_UMSATZ=0.005;
export function pruefeGewinnErsatz(a:Row,now=Date.now()):{verworfen:boolean;hinweis:string|null}{
 const q=a?.field_sources?.net_income,f=a?.fields??{};
 if(q?.derivation===EPS_BERICHT_METHODE){
  const ni=f.net_income,eps=f.eps_trailing,sh=f.weighted_shares,u=f.revenue;
  const ok=epsBerichtGueltig(q,a.end,now)&&q.end===a.end&&q.ersetzter_wert===null&&finite(ni)&&finite(q.umsatz)&&q.umsatz>0&&finite(u)&&u>0
   &&Math.abs(q.umsatz-u)<=GEWINN_BERICHT_UMSATZ*Math.max(q.umsatz,u)&&(!(finite(eps)&&finite(sh)&&sh>0)||Math.abs(ni/sh-eps)<=Math.max(Math.abs(eps),1e-9)*GEWINN_JE_AKTIE_TOLERANZ);
  if(!ok)return {verworfen:true,hinweis:'Jahresgewinn offen: Wert aus dem Geschäftsbericht nicht belegt (Stichtag, Umsatz, Gewinn je Aktie oder Prüfung)'};
  return {verworfen:false,hinweis:`Jahresgewinn ${(ni/1e6).toLocaleString('de-DE',{maximumFractionDigits:1})} Mio. ${a.currency} aus dem Geschäftsbericht (${q.seite}), geprüft am ${q.reviewed_on}: Der Anbieter liefert ihn nicht zuverlässig`};
 }
 if(!q||q.derivation!==GEWINN_EDINET_METHODE)return {verworfen:false,hinweis:null};
 const ni=f.net_income,eps=f.eps_trailing,sh=f.weighted_shares;
 const passt=!(finite(eps)&&finite(sh)&&sh>0)||Math.abs(ni/sh-eps)<=Math.max(Math.abs(eps),1e-9)*GEWINN_JE_AKTIE_TOLERANZ;
 const ok=finite(ni)&&a.currency==='JPY'&&q.end===a.end&&typeof q.docID==='string'&&q.docID.length>0&&typeof q.sha256==='string'&&/^[0-9a-f]{64}$/.test(q.sha256)
  &&/^https:\/\/disclosure2?\.edinet-fsa\.go\.jp\//.test(String(q.source_url??''))&&passt;
 if(!ok)return {verworfen:true,hinweis:'Jahresgewinn offen: Ersatz aus EDINET nicht belegt (Stichtag, Bericht, Prüfsumme oder Gewinn je Aktie)'};
 const mrd=(x:number)=>(x/1e9).toLocaleString('de-DE',{maximumFractionDigits:1});
 return {verworfen:false,hinweis:`Jahresgewinn ${mrd(ni)} Mrd ¥ aus dem EDINET-Bericht ${q.docID}${finite(q.ersetzter_wert)?` statt ${mrd(q.ersetzter_wert)} Mrd ¥ (Anbieter)`:''}; EPS beider Quellen gleich.${typeof q.grund==='string'?' '+q.grund+'.':''}`};
}
/**
 * Eigenkapital und EPS aus der Yahoo-Jahresreihe (seit 30.12.2026, P103, Entscheidung des Nutzers; Pipeline jahresreihe_ersatz.py).
 * eigenkapital_jahresreihe_v1: Die SEC-Datenschnittstelle nennt bei 25 US-Titeln kein Eigenkapital. eps_jahresreihe_v1: nur geprüfte
 * Titel (CaixaBank). Die App prüft erneut: Notierung, ISIN, Währung, Stichtag ±7 Tage, Jahresgewinn auf 0,1 % gleich, Abrufalter,
 * Prüfsumme, Wertebereich; beim EPS auch Prüfdatum mit Ablauf und EPS × Aktien gegen den Gewinn (5 %). Sonst bleibt der Wert offen.
 */
export const EK_REIHE_METHODE='eigenkapital_jahresreihe_v1',EPS_REIHE_METHODE='eps_jahresreihe_v1',JAHRESREIHE_GEWINN=0.001,JAHRESREIHE_ALTER_TAGE=40,JAHRESREIHE_EPS_GEWINN=0.05;
/** Eigenkapital der Aktionäre aus dem Geschäftsbericht (eigenkapital_geschaeftsbericht_v1, seit 01.01.2027, P109, Entscheidung des Nutzers;
 *  Pipeline eigenkapital_bericht.py, zuerst Münchener Rück und Belimo). Erneut geprüft: Notierung, ISIN, Währung, Stichtag, Gewinn und
 *  Bilanzsumme auf 1 % gleich, Quelle mit Prüfsumme und Fundstelle, Prüfung nicht abgelaufen, 0 < Eigenkapital ≤ Bilanzsumme. */
export const EK_BERICHT_METHODE='eigenkapital_geschaeftsbericht_v1',EK_BERICHT_TOLERANZ=0.01;
function pruefeEigenkapitalBericht(a:Row,q:Row,ident:{symbol?:unknown;isin?:unknown}|undefined,now:number):{verworfen:boolean;hinweis:string|null}{
 const f=a.fields??{},w=f.equity,i=q.inputIdentity??{},rv=Date.parse(String(q.reviewed_on??'')),ab=Date.parse(String(q.review_expires??''));
 const nah=(x:unknown,y:unknown)=>finite(x)&&finite(y)&&y!==0&&Math.abs(x-y)<=EK_BERICHT_TOLERANZ*Math.abs(y);
 const ok=finite(w)&&w>0&&w===q.wert&&finite(f.total_assets)&&w<=f.total_assets&&nah(f.net_income,q.gewinn_quelle)&&nah(f.total_assets,q.bilanzsumme_quelle)
  &&String(q.source_url??'').startsWith('https://')&&/^[0-9a-f]{64}$/.test(String(q.sha256??''))&&typeof q.seite==='string'&&q.seite.trim()!==''
  &&q.end===a.end&&Math.abs(Date.parse(String(q.quelle_stichtag))-Date.parse(a.end))<=STICHTAG_5253_TAGE*DAY&&rv<=now&&now<ab+DAY
  &&typeof a.currency==='string'&&q.currency===a.currency&&i.currency===a.currency&&typeof i.isin==='string'&&i.isin!==''&&typeof i.listing_symbol==='string'
  &&!(typeof ident?.symbol==='string'&&i.listing_symbol!==ident.symbol)&&!(typeof ident?.isin==='string'&&ident.isin&&i.isin!==ident.isin);
 if(!ok)return {verworfen:true,hinweis:'Eigenkapital offen: Wert aus dem Geschäftsbericht nicht belegt (Notierung, Stichtag, Gewinn, Bilanzsumme oder Prüfung abgelaufen)'};
 return {verworfen:false,hinweis:`Eigenkapital ${(w/1e9).toLocaleString('de-DE',{maximumFractionDigits:2})} Mrd ${a.currency} aus dem Geschäftsbericht (${q.seite}), geprüft am ${q.reviewed_on}: Der Anbieter liefert es für diesen Abschluss nicht`};
}
export function pruefeJahresreihe(a:Row,feld:'equity'|'eps_trailing',ident:{symbol?:unknown;isin?:unknown}|undefined,now:number):{verworfen:boolean;hinweis:string|null}{
 const q=a?.field_sources?.[feld],ek=feld==='equity',name=ek?'Eigenkapital':'Gewinn je Aktie';
 if(ek&&q?.derivation===EK_BERICHT_METHODE)return pruefeEigenkapitalBericht(a,q,ident,now);
 if(!q||q.derivation!==(ek?EK_REIHE_METHODE:EPS_REIHE_METHODE))return {verworfen:false,hinweis:null};
 const f=a.fields??{},w=f[feld],ni=f.net_income,i=q.inputIdentity??{};
 let ok=finite(w)&&w!==0&&w===q.wert&&finite(ni)&&ni!==0&&finite(q.gewinn_quelle)&&Math.abs(q.gewinn_quelle-ni)<=JAHRESREIHE_GEWINN*Math.abs(ni)
  &&q.source==='Yahoo annual statements'&&String(q.source_url??'').startsWith('https://')&&/^[0-9a-f]{64}$/.test(String(q.sha256??''))
  &&q.end===a.end&&Math.abs(Date.parse(String(q.quelle_stichtag))-Date.parse(a.end))<=STICHTAG_5253_TAGE*DAY&&age(q.retrieved_at,now,JAHRESREIHE_ALTER_TAGE*DAY)
  &&typeof a.currency==='string'&&q.currency===a.currency&&i.currency===a.currency&&typeof i.isin==='string'&&i.isin!==''&&typeof i.listing_symbol==='string'
  &&!(typeof ident?.symbol==='string'&&i.listing_symbol!==ident.symbol)&&!(typeof ident?.isin==='string'&&ident.isin&&i.isin!==ident.isin);
 if(ek)ok=ok&&String(a.source).startsWith('SEC companyfacts')&&finite(f.total_assets)&&w<=f.total_assets;
 else{
  const rv=Date.parse(String(q.reviewed_on??'')),ab=Date.parse(String(q.review_expires??''));
  ok=ok&&a.source==='Yahoo annual statements'&&finite(q.aktien)&&q.aktien>0&&Math.abs(w*q.aktien-ni)<=JAHRESREIHE_EPS_GEWINN*Math.abs(ni)&&rv<=now&&now<ab+DAY;
 }
 if(!ok)return {verworfen:true,hinweis:`${name} offen: Ersatz aus der Yahoo-Jahresreihe nicht belegt (Notierung, Stichtag, Gewinn, Alter oder Prüfung)`};
 return {verworfen:false,hinweis:ek?`Eigenkapital ${(w/1e9).toLocaleString('de-DE',{maximumFractionDigits:2})} Mrd ${a.currency} aus der Yahoo-Jahresreihe (${q.quelle_stichtag}): Die SEC-Daten nennen es für diesen Abschluss nicht; Jahresgewinn beider Quellen gleich`
  :`Gewinn je Aktie ${w.toLocaleString('de-DE',{maximumFractionDigits:2})} ${a.currency} aus der Yahoo-Jahresreihe (${q.quelle_stichtag}), geprüft am ${q.reviewed_on}: Der Anbieter liefert ihn für diesen Abschluss nicht mehr`};
}
/**
 * Offenes EPS der Split-Prüfung gilt auch ohne übernommenen Jahresabschluss (split_eps_offen_v1, seit 14.12.2026).
 * Befund Lauf 14.12.: Bei QIA.DE setzte die Pipeline das EPS des Abschlusses 2025 offen (Kursbereinigung 0,95 ohne Beleg
 * durch die Aktienzahl). Der Abschluss wurde in der App aber nicht übernommen; damit blieb das gleich alte Anbieter-EPS
 * (2,04 $, genau der verworfene Wert) stehen und ging ins begründete KGV. Jetzt: Steht in der Ergänzungsdatei derselben
 * Notierung ein offener Befund (split_basis_v1 oder split_basis_klein_v1, Grund und Stichtag vorhanden) und kennt die Datei
 * keinen neueren Abschluss, wird auch das EPS aus anderen Quellen entfernt, mit Grund. Ein neuerer Abschluss hebt das auf.
 */
/** EPS aus dem Geschäftsbericht (seit 21.12.2026, Pipeline eps_geschaeftsbericht_v1, zuerst OHB): Beim Lesen erneut geprüft:
 *  Methode, https-Quelle, SHA-256 (64 Hex), Fundstelle, Geschäftsjahr gleich dem Abschluss und Prüfung nicht abgelaufen.
 *  Ungültig → EPS offen mit Grund, nicht angepasst. */
export const EPS_BERICHT_METHODE='eps_geschaeftsbericht_v1';
export function epsBerichtGueltig(q:Row|null|undefined,ende:string|null|undefined,now=Date.now()):boolean{
 if(!q||q.derivation!==EPS_BERICHT_METHODE)return false;
 const rv=Date.parse(String(q.reviewed_on??'')),ab=Date.parse(String(q.review_expires??''));
 return String(q.source_url??'').startsWith('https://')&&typeof q.sha256==='string'&&/^[0-9a-f]{64}$/.test(q.sha256)
  &&typeof q.seite==='string'&&q.seite.trim()!==''&&Number.isFinite(rv)&&Number.isFinite(ab)&&rv<=now&&now<ab+DAY
  &&typeof ende==='string'&&String(q.geschaeftsjahr_ende??'').slice(0,10)===ende.slice(0,10);
}
/** Gewinnanteil der Stammaktionäre (gewinn_stammaktionaere_v1, seit 27.12.2026, P82, Entscheidung des Nutzers). Der Jahresgewinn
 *  der Quelle enthält Dividenden auf Vorzugsaktien und Zinsen auf Nachranganleihen; das EPS nicht. Anteil = verwässertes EPS ×
 *  verwässerte Aktien ÷ Jahresgewinn desselben Abschlusses. Unter STAMMANTEIL_MIN Lücke (oder innerhalb der EPS-Rundung) keine
 *  Kürzung, über STAMMANTEIL_MAX keine Kürzung mit Grund: So viel erklärt Vorzugskapital nicht (höchste Bank 13,9 %, Barclays). */
export const STAMMANTEIL_METHODE='gewinn_stammaktionaere_v1',STAMMANTEIL_MIN=.01,STAMMANTEIL_MAX=.2;
export function gewinnStammanteil(f:Row|null|undefined):{method:string,anteil:number,luecke:number,grund:string|null}|null{
 const ni=f?.net_income,eps=f?.eps_trailing,sh=f?.weighted_shares;
 if(!finite(ni)||!finite(eps)||!finite(sh)||ni<=0||eps<=0||sh<=0)return null;
 const luecke=1-eps*sh/ni,runden=(Math.abs(eps*100-Math.round(eps*100))<1e-6?.005:.0005)/eps;
 if(luecke<=Math.max(STAMMANTEIL_MIN,runden))return null;
 const zuGross=luecke>STAMMANTEIL_MAX;
 return {method:STAMMANTEIL_METHODE,anteil:zuGross?1:1-luecke,luecke,grund:zuGross?`EPS × Aktien liegt ${Math.round(luecke*100)} % unter dem Jahresgewinn; Ursache ungeklärt, Gewinn nicht gekürzt`:null};
}
/** Eigenkapital der Stammaktionäre (stammkapital_v1, seit 28.12.2026, P82, Entscheidung des Nutzers). Das Eigenkapital der Quelle
 *  enthält Vorzugsaktien und Nachranganleihen (AT1); je Stammaktie ist der Buchwert dann zu hoch, die Bank wirkt zu billig.
 *  getrennt: Yahoo meldet das Stammkapital selbst. nachrangkapital: „Other Equity Interest“ zählt nur, wenn die Ausschüttung 3–12 %
 *  seines Durchschnitts beträgt. Rohwerte aus stammkapital.py, hier vollständig neu geprüft; Art und Grenzen müssen gleich bleiben.
 *  gewinnanteil: Anteil des Jahresgewinns für Stammaktionäre laut derselben Quelle, null wenn nicht plausibel. */
export const STAMMKAPITAL_METHODE='stammkapital_v1',STAMMKAPITAL_GLEICH=.005,STAMMKAPITAL_MIN=.01,STAMMKAPITAL_MAX_GETRENNT=.5,STAMMKAPITAL_MAX_NACHRANG=.25,STAMMKAPITAL_KUPON=[.03,.12] as const;
export type Stammkapital={method:string,art:'getrennt'|'nachrangkapital',anteil:number,gewinnanteil:number|null,ende:string,abruf:string};
export function stammkapital(a:Row|null|undefined,now=Date.now()):Stammkapital|null{
 const b=a?.stammkapital,ek=b?.eigenkapital,alt=a?.fields?.equity;
 if(!b||b.method!==STAMMKAPITAL_METHODE||b.playbook!=='financial'||b.end!==a?.end||b.currency!==a?.currency)return null;
 if(!finite(ek)||ek<=0||!finite(alt)||alt<=0||Math.abs(ek/alt-1)>STAMMKAPITAL_GLEICH)return null;
 if(!String(b.source_url??'').startsWith('https://')||!(Date.parse(String(b.retrieved_at??''))<=now))return null;
 const n=b.gewinn,ns=b.gewinn_stamm,s=b.stammkapital,w=b.weitere,vor=b.weitere_vorjahr;
 let art:Stammkapital['art'],anteil:number;
 if(finite(s)&&s>0&&1-s/ek>STAMMKAPITAL_MIN&&1-s/ek<=STAMMKAPITAL_MAX_GETRENNT){art='getrennt';anteil=1-s/ek;}
 else if(finite(w)&&w/ek>STAMMKAPITAL_MIN&&w/ek<=STAMMKAPITAL_MAX_NACHRANG&&finite(n)&&finite(ns)){
  const satz=(n-ns)/((w+(finite(vor)&&vor>0?vor:w))/2);
  if(!(satz>=STAMMKAPITAL_KUPON[0]&&satz<=STAMMKAPITAL_KUPON[1]))return null;
  art='nachrangkapital';anteil=w/ek;
 }else return null;
 if(b.art!==art)return null;
 const ni=a!.fields.net_income,luecke=finite(n)&&n>0&&finite(ns)&&finite(ni)&&Math.abs(n/ni-1)<=.02?1-ns/n:null;
 return {method:STAMMKAPITAL_METHODE,art,anteil,gewinnanteil:luecke!==null&&luecke>=0&&luecke<=STAMMANTEIL_MAX?1-luecke:null,ende:b.end,abruf:b.retrieved_at};
}
export function stammkapitalSatz(s:Stammkapital|null|undefined):string|null{
 if(!s||s.method!==STAMMKAPITAL_METHODE)return null;
 const p=(x:number)=>(x*100).toLocaleString('de-DE',{minimumFractionDigits:1,maximumFractionDigits:1})+' %';
 return `Buchwert je Aktie und KBV nur mit dem Eigenkapital der Stammaktionäre: ${p(s.anteil)} des Eigenkapitals sind ${s.art==='getrennt'?'Vorzugsaktien und ähnliche Papiere, laut Quelle getrennt ausgewiesen':'Nachranganleihen (abgeleitet aus dem Posten „weitere Eigenkapitalinstrumente“, bestätigt durch die Höhe der Ausschüttung)'}. `
  +(s.gewinnanteil!==null?`Die Eigenkapitalrendite rechnet mit ${p(s.gewinnanteil)} des Jahresgewinns auf dieses Eigenkapital.`:'Der Gewinnanteil der Stammaktionäre ist nicht belegt; die Eigenkapitalrendite bezieht sich deshalb weiter auf das gesamte Eigenkapital.');
}
/** Buchwert je Aktie aus dem Geschäftsbericht (buchwert_geschaeftsbericht_v1, seit 26.12.2026, P79, zuerst Investec): Zwei notierte
 *  Gesellschaften mit einem Abschluss; die Quelle nennt das Eigenkapital beider (samt Vorzugsaktien und Nachranganleihen), aber
 *  nur die Aktien der einen (9,69 statt 6,366 £). Beim Lesen erneut geprüft: Quelle, Prüfsumme, Frist, Stichtag, Währung, Gewinn
 *  (2 %), Anteile und Aktienzahl (10 %). Ungültig oder offen → Buchwert offen, denn der selbst gerechnete Wert ist hier falsch. */
export const BUCHWERT_BERICHT_METHODE='buchwert_geschaeftsbericht_v1';
export function buchwertBericht(a:Row|null|undefined,now=Date.now()):{wert:Row|null,offen:string|null}{
 const b=a?.buchwert_bericht;
 if(!b||typeof b!=='object')return {wert:null,offen:null};
 if(b.method===BUCHWERT_BERICHT_METHODE&&b.status==='offen')return {wert:null,offen:String(b.grund??'nicht belegt')};
 const f=a?.fields??{},rv=Date.parse(String(b.reviewed_on??'')),ab=Date.parse(String(b.review_expires??''));
 const bw=b.buchwert_je_aktie,ek=b.eigenkapital_stammaktionaere,gs=b.gewinn_stammaktionaere,ge=b.gewinn_eigentuemer;
 const ok=b.method===BUCHWERT_BERICHT_METHODE&&b.status==='geprueft'&&b.end===a?.end&&b.waehrung===a?.currency
  &&String(b.source_url??'').startsWith('https://')&&/^[0-9a-f]{64}$/.test(String(b.sha256??''))&&Number.isFinite(rv)&&Number.isFinite(ab)&&rv<=now&&now<ab+DAY
  &&[bw,ek,gs,ge,f.net_income,f.equity,f.weighted_shares].every(finite)&&bw>0&&ek>0&&f.weighted_shares>0
  &&Math.abs(ge-f.net_income)<=.02*Math.max(Math.abs(ge),Math.abs(f.net_income))&&gs<=ge&&ek<=f.equity*1.001&&Math.abs(ek/bw/f.weighted_shares-1)<=.1;
 return ok?{wert:b,offen:null}:{wert:null,offen:'Kennzeichnung ungültig oder Prüfung abgelaufen'};
}
/** Substanzwert je Aktie aus dem Bericht (substanzwert_bericht_v1, seit 27.12.2026, P84, Entscheidung des Nutzers für Porsche SE): Bei
 *  einer reinen Beteiligungsholding ist das EBITDA das anteilige Ergebnis der Beteiligungen samt Zu- und Abschreibungen, kein
 *  Betriebsergebnis. Gemeldeter Net Asset Value = Marktwert der Beteiligungen − Nettoschulden, je Aktie aller Gattungen. Beim Lesen
 *  erneut geprüft: ISIN der Datei, Quelle, Prüfsumme, Frist, Alter, Rechnung (0,1 %), Aktienzahl (2 %), Währung. Vorhandener, aber
 *  ungültiger oder offener Eintrag → Fair Value offen; die operativen Methoden sind hier bekannt falsch und kehren nicht zurück. */
export const SUBSTANZWERT_METHODE='substanzwert_bericht_v1',SUBSTANZWERT_MAX_TAGE=200;
export function substanzwertBericht(s:Row|null|undefined,waehrung:unknown,now=Date.now(),isin:unknown=null):Row|null{
 const b=s?.substanzwert_bericht;
 if(!b||typeof b!=='object')return null;
 const offen=(grund:string):Row=>({methode:SUBSTANZWERT_METHODE,je_aktie:null,marktwert_je_aktie:null,schulden_je_aktie:null,stichtag:null,quelle:null,geprueft:null,grund});
 if(b.method===SUBSTANZWERT_METHODE&&b.status==='offen')return offen(String(b.grund??'nicht belegt'));
 const st=Date.parse(String(b.stichtag??'')),rv=Date.parse(String(b.reviewed_on??'')),ab=Date.parse(String(b.review_expires??''));
 const nav=b.substanzwert,mw=b.marktwert_beteiligungen,ns=b.nettoschulden,n=b.aktienzahl,m=s?.market?.fields?.implied_shares_out;
 if(b.method!==SUBSTANZWERT_METHODE||b.status!=='geprueft'||!String(b.source_url??'').startsWith('https://')||!/^[0-9a-f]{64}$/.test(String(b.sha256??''))
  ||![st,rv,ab].every(Number.isFinite)||rv>now||now>=ab+DAY||st>rv||![nav,mw,ns,n].every(finite)||!(nav>0&&mw>0&&n>0))return offen('Kennzeichnung ungültig oder Prüfung abgelaufen');
 if(now-st>SUBSTANZWERT_MAX_TAGE*DAY)return offen(`gemeldeter Substanzwert älter als ${SUBSTANZWERT_MAX_TAGE} Tage`);
 if(typeof b.isin!=='string'||typeof isin==='string'&&isin&&isin!==b.isin)return offen('ISIN abweichend');
 if(Math.abs(mw-ns-nav)>.001*nav)return offen('Marktwert minus Nettoschulden ergibt nicht den Substanzwert');
 if(!finite(m)||Math.abs(n/m-1)>.02)return offen('Aktienzahl aller Gattungen fehlt oder weicht ab');
 const k=unitRate(b.waehrung,waehrung);
 if(k===null)return offen('Währung abweichend');
 return {methode:SUBSTANZWERT_METHODE,je_aktie:nav/n*k,marktwert_je_aktie:mw/n*k,schulden_je_aktie:ns/n*k,stichtag:b.stichtag,quelle:b.source_url,geprueft:b.reviewed_on,grund:String(b.grund??'')};
}
/** Fehlendes ältestes Geschäftsjahr der Zyklusreihe aus dem Originalbericht (jahr_bericht_v1, seit 30.12.2026, Entscheidung des Nutzers
 *  für SanDisk). Beim Lesen erneut geprüft: ISIN, Währung, Quelle, Prüfsumme, Frist, Rechnung EBITDA = operatives Ergebnis +
 *  Abschreibungen, Wertebereiche. Ungültig → kein Jahr, die Zyklusmitte bleibt wie ohne Eintrag offen. Einsatz: zyklusReiheBericht. */
export function jahrBericht(s:Row|null|undefined,waehrung:unknown,now=Date.now(),isin:unknown=null):Row|null{
 const b=s?.jahr_bericht;if(!b||typeof b!=='object'||b.method!==JAHR_BERICHT_METHODE)return null;
 const ende=Date.parse(String(b.geschaeftsjahr_ende??'')),rv=Date.parse(String(b.reviewed_on??'')),ab=Date.parse(String(b.review_expires??''));
 const {umsatz:u,ebit:e,abschreibungen:d,gewinn:g}=b,v=b.anschluss_umsatz;
 if(![ende,rv,ab].every(Number.isFinite)||ende>rv||rv>now||now>=ab+DAY||!String(b.source_url??'').startsWith('https://')||!/^[0-9a-f]{64}$/.test(String(b.sha256??'')))return null;
 if(typeof isin!=='string'||!isin||b.isin!==isin||typeof b.waehrung!=='string'||b.waehrung!==waehrung)return null;
 if(![u,e,d,g,v].every(finite)||!(u>0&&d>=0&&v>0)||Math.abs(e+d)>u||Math.abs(g)>u||!Number.isInteger(b.jahr)||Math.abs(new Date(ende).getUTCFullYear()-b.jahr)>1)return null;
 return {methode:JAHR_BERICHT_METHODE,jahr:b.jahr,umsatz:u,ebit:e,abschreibungen:d,gewinn:g,anschluss_umsatz:v,waehrung:b.waehrung,quelle:b.source_url,geprueft:b.reviewed_on};
}
/** Marktdaten rund um einen Split (split_markt_v1, seit 30.12.2026, P102, Entscheidung des Nutzers): Yahoo stellt Kurs, Aktienzahl
 *  und Analystenziel nicht gleichzeitig um. Hitachi Construction stand am Splittag mit neuem Kurs und alter Aktienzahl da, der Fair
 *  Value war rund dreimal zu hoch. Die Pipeline liefert den letzten Stand vor dem Split; die App rechnet selbst nach, welche Werte
 *  umgestellt sind (Verhältnis näher am Splitfaktor als an 1). Sind sie gemischt, bleibt der Fair Value offen, höchstens 30 Tage. */
export const SPLIT_MARKT_TAGE=30,SPLIT_MARKT_MIN=1.5,SPLIT_MARKT_MAX=50;
export function splitMarkt(s:Row|null|undefined,now=Date.now()):{methode:string;faktor:number;datum:string;alt:string[];neu:string[]}|null{
 const b=s?.split_markt,m=s?.market,v=b?.vorher,pos=(x:unknown):x is number=>finite(x)&&x>0;
 if(!b||typeof b!=='object'||b.method!==SPLIT_MARKT_METHODE||b.abgeschlossen||!m||b.currency!==m.currency||!age(b.seit,now,(SPLIT_MARKT_TAGE+1)*DAY))return null;
 const F=b.faktor;if(!pos(F)||!pos(v?.price)||!pos(v?.shares_out)||!pos(m.fields?.price)||!pos(m.fields?.shares_out)||!Number.isFinite(Date.parse(String(b.split_datum??''))))return null;
 const g=Math.max(F,1/F);if(g<SPLIT_MARKT_MIN||g>SPLIT_MARKT_MAX||Math.abs(g*2-Math.round(g*2))>1e-6*g)return null;
 const um=(k:string,f:number)=>{const x=Math.log(m.fields[k]/v[k]);return Math.abs(x-Math.log(f))<Math.abs(x);};
 const neu:string[]=[],alt:string[]=[];
 (um('price',1/F)?neu:alt).push('Kurs');(um('shares_out',F)?neu:alt).push('Aktienzahl');
 if(pos(m.fields.target_mean)&&pos(v.target_mean))(um('target_mean',1/F)?neu:alt).push('Analystenziel');
 return neu.length&&alt.length?{methode:SPLIT_MARKT_METHODE,faktor:F,datum:String(b.split_datum).slice(0,10),alt,neu}:null;
}
/** Umbau nach dem Jahresabschluss (umbau_nach_abschluss_v1, seit 27.12.2026, P81, Entscheidung des Nutzers: 15 Prozentpunkte):
 *  Nach einem großen Kauf oder Verkauf zeigen Gewinn und EBITDA des Abschlusses noch die alte Firma, Schulden und Prognosen schon
 *  die neue (Charter nach Cox: Fair Value 387 bei Kurs 184). Der Fair Value bleibt offen, wenn beides zutrifft:
 *  1. eigene SEC-Meldung 8-K, Item 2.01 (Kauf oder Verkauf bedeutender Vermögenswerte abgeschlossen) nach dem Stichtag;
 *  2. das erwartete Umsatzwachstum zum Vorjahresquartal weicht von jedem bisherigen Maß (Geschäftsjahr, letztes Quartal vor der
 *     Meldung) in dieselbe Richtung ab, mindestens um UMBAU_SCHWELLE. Es zählen nur Quartale, die nach der Meldung beginnen
 *     und deren Vorjahresquartal davor endet; ohne Prognose das gemeldete Quartal.
 *  Eine Verlangsamung zählt nur bei schrumpfendem Umsatz: ONEOK wuchs um 55 %, erwartet sind noch 9 bis 16 %, kein Umbau. */
export const UMBAU_SCHWELLE=0.15,UMBAU_MIN_ANALYSTEN=2,UMBAU_KONSENS_MAX_TAGE=45,UMBAU_BEGINN_SPIELRAUM=14;
export type Umbau={methode:string;offen:boolean;abschluss:string;datum:string;url:string;erwartet:number|null;bisher:number|null;abweichung:number|null;basis:'prognose'|'gemeldet'|null};
export function umbauNachAbschluss(s:Row|null|undefined,isin:unknown,wachstumErsatz:unknown=null,now=Date.now()):Umbau|null{
 const b=s?.umbau_meldung,ende=s?.annual?.end??s?.latest_fiscal_end,e=Date.parse(String(ende??''));
 if(!b||typeof b!=='object'||b.method!==UMBAU_METHODE||typeof b.isin!=='string'||b.isin!==isin||!Number.isFinite(e))return null;
 const ciks=(Array.isArray(b.cik)?b.cik:[]).filter((c:unknown)=>Number.isInteger(c)&&(c as number)>0);
 const tag=(x:unknown)=>/^\d{4}-\d{2}-\d{2}$/.test(String(x??''))?Date.parse(String(x)):NaN;
 const meldungen=(Array.isArray(b.meldungen)?b.meldungen as Row[]:[]).filter((m)=>{const d=tag(m?.datum),acc=String(m?.accession??'');
  return d>e&&d<=now+DAY&&/^\d{10}-\d{2}-\d{6}$/.test(acc)&&ciks.some((c:number)=>String(m.url??'').startsWith(`https://www.sec.gov/Archives/edgar/data/${c}/${acc.replace(/-/g,'')}/`));});
 if(!meldungen.length)return null;
 const quartale=(s?.quartal_guv?.usable===true&&Array.isArray(s.quartal_guv.quartale)?s.quartal_guv.quartale as Row[]:[])
  .filter((q)=>Number.isFinite(tag(q?.quarter_end))&&finite(q.revenue)&&q.revenue>0).sort((x,y)=>tag(y.quarter_end)-tag(x.quarter_end));
 const jahr=(q:Row):number|null=>{const v=quartale.find((x)=>Math.abs(tag(q.quarter_end)-tag(x.quarter_end)-365*DAY)<=10*DAY);return v?q.revenue/v.revenue-1:null;};
 const k=s?.quartal_konsens,prognosen=(k?.usable===true&&age(k.as_of,now,UMBAU_KONSENS_MAX_TAGE*DAY)?['0q','+1q'].map((x)=>k.periods?.[x]):[])
  .filter((q:Row|undefined):q is Row=>!!q&&finite(q.revenue_avg)&&q.revenue_avg>0&&finite(q.year_ago_revenue)&&q.year_ago_revenue>0&&finite(q.revenue_analysts)&&q.revenue_analysts>=UMBAU_MIN_ANALYSTEN);
 const jw=finite(s?.annual?.fields?.revenue_growth)?s!.annual.fields.revenue_growth:s?.annual?null:wachstumErsatz;
 const juengste=[...meldungen].sort((x,y)=>String(y.datum).localeCompare(String(x.datum)))[0];
 let best:Umbau={methode:UMBAU_METHODE,offen:false,abschluss:String(ende),datum:juengste.datum,url:juengste.url,erwartet:null,bisher:null,abweichung:null,basis:null};
 for(const m of meldungen){
  const d=tag(m.datum),passt=(q:Row)=>{const t=tag(q.quarter_end);return t-91*DAY+UMBAU_BEGINN_SPIELRAUM*DAY>=d&&t-365*DAY<d;};
  const vor=quartale.find((q)=>tag(q.quarter_end)<d),bisher=[jw,vor?jahr(vor):null].filter(finite);
  let basis:'prognose'|'gemeldet'='prognose',neu=prognosen.filter(passt).map((q:Row)=>q.revenue_avg/q.year_ago_revenue-1);
  if(!neu.length){basis='gemeldet';neu=quartale.filter(passt).map(jahr).filter(finite);}
  let x:Umbau|null=null,gleich=true;
  for(const n of neu)for(const a of bisher){const v=n-a;if(x&&v*x.abweichung!<=0)gleich=false;if(!x||Math.abs(v)<Math.abs(x.abweichung!))x={...best,datum:m.datum,url:m.url,erwartet:n,bisher:a,abweichung:v,basis};}
  if(!x)continue;
  x.offen=gleich&&Math.abs(x.abweichung!)>=UMBAU_SCHWELLE&&neu.every((n:number)=>n*x!.abweichung!>0);
  if(best.abweichung===null||x.offen&&!best.offen||x.offen===best.offen&&Math.abs(x.abweichung!)>Math.abs(best.abweichung))best=x;
 }
 return best;
}
export const SPLIT_EPS_OFFEN_METHODE='split_eps_offen_v1',SPLIT_BASIS_METHODEN=['split_basis_v1','split_basis_klein_v1'];
export function splitEpsOffen(s:Row|null|undefined):string|null{
 const b=s?.annual?.split_basis;
 if(!b||typeof b!=='object'||!SPLIT_BASIS_METHODEN.includes(b.method)||b.status!=='offen'||typeof b.grund!=='string'||!b.grund)return null;
 const ende=Date.parse(String(b.end??''));
 if(!Number.isFinite(ende)||String(s?.annual?.end??'')!==String(b.end))return null;
 const neuer=Date.parse(String(s?.latest_fiscal_end??''));
 if(Number.isFinite(neuer)&&neuer-ende>35*DAY)return null;
 return b.grund;
}
/**
 * Buchwert je Aktie bei mehreren Aktiengattungen (buchwert_gattungen_v1, seit 23.12.2026, P57): Das Eigenkapital gehört allen
 * Gattungen, Yahoo zählt in shares_out aber oft nur die notierte (Henkel Vz.: 135 € statt 51 € je Aktie). Die Gesamtzahl aller
 * Gattungen gilt nur mit zweitem Beleg: Der von ROIC gemeldete Buchwert je Aktie desselben Geschäftsjahres liegt höchstens
 * BUCHWERT_TOLERANZ daneben und näher als bei der notierten Gattung. Sonst bleibt die notierte Zahl: Bei Up-C-Firmen (TKO,
 * Carvana) gehört das ausgewiesene Eigenkapital nur der notierten Klasse.
 */
export const BUCHWERT_METHODE='buchwert_gattungen_v1',BUCHWERT_TOLERANZ=0.15,BUCHWERT_GATTUNG_AB=1.05;
export function buchwertJeAktie(equity:number,notiert:number,alle:unknown,roic:unknown):{wert:number,alle:boolean}{
 const eigen=equity/notiert;
 if(!finite(alle)||alle/notiert<=BUCHWERT_GATTUNG_AB||!finite(roic)||roic<=0||eigen<=0)return {wert:eigen,alle:false};
 const gesamt=equity/alle,ab=Math.abs(gesamt/roic-1);
 return ab<=BUCHWERT_TOLERANZ&&ab<Math.abs(eigen/roic-1)?{wert:gesamt,alle:true}:{wert:eigen,alle:false};
}
/**
 * EBITDA einheitlich von ROIC (ebitda_roic_v1, seit 23.12.2026, P58, Entscheidung des Nutzers „ROIC für alle“).
 * Yahoo rechnet Vorsteuergewinn + Zinsaufwand + Abschreibungen, also mit Beteiligungs- und Einmalerträgen (Prosus 12,9 statt
 * 0,35 Mrd. USD). ROIC rechnet überwiegend operativ, bei rund einem Viertel der Titel aber mit Einmalposten (ebitda_operativ_v1, P71); daher kommen auch SEC-Titel, Margenreihe (zyklus_mitte_v1) und Risikoscore. Nur bei gleichem
 * Geschäftsjahr und bekannter Währung. Liegt das ROIC-EBITDA unter dem operativen Ergebnis des Abschlusses, ist es nicht plausibel
 * (Moncler: 338 bei 913 Mio. EUR EBIT) und der Wert des Abschlusses bleibt. Fehlt das EBITDA im Abschluss, gilt die Regel für
 * beibehaltene ROIC-Felder.
 */
export const EBITDA_ROIC_METHODE='ebitda_roic_v1',EBITDA_EBIT_TOLERANZ=0.001;
export function ebitdaAusRoic(abschluss:unknown,ebit:unknown,roic:unknown):{wert:number|null,roic:boolean}{
 if(!finite(abschluss))return {wert:null,roic:false};
 if(!finite(roic)||(finite(ebit)&&roic<ebit-Math.abs(ebit)*EBITDA_EBIT_TOLERANZ))return {wert:abschluss,roic:false};
 return {wert:roic,roic:true};
}
/** Satz für „Berechnung und Datenqualität“, wenn das EBITDA des Abschlusses mindestens 20 % vom verwendeten ROIC-Wert abweicht. */
export function ebitdaRoicText(b:unknown):string|null{
 const x=b as Row|null|undefined;
 if(x?.method!==EBITDA_ROIC_METHODE||!finite(x.ebitda)||!finite(x.abschluss)||x.ebitda===0||Math.abs(x.abschluss/x.ebitda-1)<0.2)return null;
 const q=x.abschluss/x.ebitda,wie=q>0?`das ${q.toLocaleString('de-DE',{maximumFractionDigits:q<10?2:0})}-Fache`:'einen Wert mit anderem Vorzeichen';
 return `EBITDA von ROIC. Der Jahresabschluss${typeof x.quelle==='string'&&x.quelle?` (${x.quelle})`:''} nennt ${wie}; beide Quellen behandeln Beteiligungs- und Einmaleffekte verschieden.`;
}
export function applySupplement(f:Row,raw:Row,now=Date.now()):void {
 const s=raw.fundamental_supplement;
 f.data_sources=[];
 if(!s||s.schema!==1||s.symbol!==raw.resolved_symbol){f.supplement_status=raw.supplement_status??'Keine datierte Ersatzquelle verfügbar';return;}
 // Vor der Altersprüfung der Datei: Der Substanzwert hat eigene Fristen, und ohne ihn kämen die falschen Methoden zurück.
 const substanz=substanzwertBericht(s,f.currency,now,f.isin);if(substanz)f.substanzwert=substanz;else delete f.substanzwert;
 // Ein Originalbericht veraltet nicht; die Prüfung hat eine eigene Frist (jahr_bericht_v1).
 const jb=jahrBericht(s,f.currency,now,f.isin);if(jb)f.jahr_bericht=jb;else delete f.jahr_bericht;
 // Ebenfalls vor der Altersprüfung: Eine eingereichte SEC-Meldung veraltet nicht, der Konsens hat ein eigenes Höchstalter.
 const umbau=umbauNachAbschluss(s,f.isin,f.revenue_growth,now);if(umbau)f.umbau=umbau;else delete f.umbau;
 const split=splitMarkt(s,now);if(split)f.split_markt=split;else delete f.split_markt;
 if(!age(s.retrieved_at,now,7*DAY)){f.supplement_status='Ersatzdaten veraltet oder ungültig datiert';return;}
 f.supplement_status=[raw.supplement_status,...(s.issues??[])].filter(Boolean).join(' · ')||'Datierte Ersatzquelle verfügbar';
 // split_eps_offen_v1: offenes EPS der Split-Prüfung auch gegen Anbieterwerte, bevor ein Jahresblock übernommen wird.
 const splitOffen=splitEpsOffen(s);
 if(splitOffen){delete f.eps_trailing;delete f.pe_trailing;f.eps_trailing_comparable=false;f.split_eps_offen=splitOffen;}
 const m=s.market;
 const quoteScale=unitRate(m?.currency,f.currency);
 // Seit 21.11.2026 (Entscheidung des Nutzers nach QA-Lauf): maßgeblich ist das Alter der Kursangabe (quote_at ≤ 4 Tage),
 // nicht der Abruf der Datei (≤ 7 Tage, oben). Vorher zusätzlich Abruf ≤ 36 h: Bei ~700 Titeln fehlten je nach Tageszeit
 // Band, Aktienzahl, Analystenziel und Beta in der App, der Scanner hatte sie (QA K1/E4). Ein älterer Yahoo-Kurs ersetzt
 // weiterhin nie einen neueren ROIC-Kurs (primaryTime).
 // Seit 27.12.2026 (marktdaten_frist_v2, P86, Entscheidung des Nutzers): 7 statt 4 Tage, wie beim letzten Kurs im Arbeitsstandard.
 // Mit 4 Tagen liefen die Daten über Weihnachten ab; ohne Hinweis galt dann die Aktienzahl des letzten Jahresabschlusses.
 if(quoteScale!==null&&typeof m.quote_at==='string'&&Date.parse(m.quote_at)<now-MARKTDATEN_MAX_TAGE*DAY)
  f.supplement_status+=` · Marktdaten vom ${m.quote_at.slice(0,10)} älter als ${MARKTDATEN_MAX_TAGE} Tage: Aktienzahl, Kursband, Analystenziel und Beta nicht übernommen`;
 if(quoteScale!==null&&age(m.quote_at,now,MARKTDATEN_MAX_TAGE*DAY)){
  // Prefer the quote with the verifiable newer observation timestamp.
  const quote=latestRows(raw.quote)[0];
  // kurszeit_zeile_v1 (P64, 24.12.2026): Der Scanner hat keinen ROIC-Quote-Block, aber die Kurszeit der Zeile (price_time).
  // Ohne sie ersetzte der ältere Kurs der Ergänzungsdatei den frischen Kurs des Laufs; Kurs und Potenzial passten nicht zusammen.
  const zeilenzeit=typeof f.price_time==='string'?Date.parse(f.price_time):NaN;
  const primaryTime=quote ? period(quote) : Number.isFinite(zeilenzeit)&&zeilenzeit<=now ? zeilenzeit : null;
  // Seit 19.11.2026: Weichen der bisherige Kurs (ROIC) und der Kurs der Ergänzungsdatei um mehr als PRICE_CONFLICT_FACTOR ab
  // (Keyence: ROIC 14.690 nach dem Split, Yahoo 73.610 davor), werden Kurs, Band, Aktienzahl und Analystenziel nicht gemischt;
  // die Bewertung bleibt gesperrt (valuationDataCheck), bis beide Quellen übereinstimmen. Vorher nahm der Screener ohne
  // ROIC-Zeitstempel immer den Yahoo-Kurs, die Einzelanalyse den neueren ROIC-Kurs.
  const yp=finite(m.fields?.price)&&m.fields.price>0?m.fields.price*quoteScale:null;
  if(yp!==null&&finite(f.price)&&f.price>0&&Math.max(yp/f.price,f.price/yp)>PRICE_CONFLICT_FACTOR){
   f.price_source_conflict={roic:f.price,supplement:yp,factor:Math.round(Math.max(yp/f.price,f.price/yp)*100)/100,quote_at:m.quote_at};
  } else {
  if(finite(m.fields?.price)&&m.fields.price>0&&(primaryTime===null||Date.parse(m.quote_at)>primaryTime)){f.price=m.fields.price*quoteScale;f.price_observed_at=m.quote_at;}
  for(const key of ['shares_out','52w_high','52w_low','target_mean','analyst_count','beta']){
   if(finite(m.fields?.[key])&&m.fields[key]>0)f[key]=m.fields[key]*(['52w_high','52w_low','target_mean'].includes(key)?quoteScale:1);
  }
  // Der vom Anbieter gemeldete Börsenwert bleibt für die Gegenprüfung erhalten (seit 02.01.2027, P135); vorher prüfte sie Kurs × Aktien gegen sich selbst.
  if(finite(f.price)&&finite(f.shares_out)){if(!f.market_cap_kurseinheit)f.market_cap_gemeldet=f.market_cap??null;f.market_cap=f.price*f.shares_out;f.market_cap_kurseinheit=true;}
  f.data_sources.push({source:m.source,url:m.source_url,observed_at:m.quote_at,retrieved_at:s.retrieved_at,basis:'Kurs/Aktienzahl/Band; Analystenziel als Anbieterbeobachtung, kein Berichtswert'});
  }
 }
 const a=s.annual;
 // Vertauschte Geschäftsjahre (jahrestausch_edinet_v1, P47): Anbieterwerte des falschen Jahres entfernen, auch wenn der Abschluss
 // unten nicht übernommen wird. Dann bleiben sie offen statt falsch.
 const tausch=jahrestauschBeleg(s,now);
 if(tausch){for(const k of TAUSCH_FELDER)delete f[k];f.jahrestausch=String(tausch.hinweis??'');f.supplement_status+=' · '+f.jahrestausch;}
 if(s.latest_fiscal_end) f.provider_latest_fiscal_end=s.latest_fiscal_end;
 if(!a){f.supplement_status+=' · Kein aktueller datierter Jahresabschluss verfügbar';return;}
 const unitScale=unitRate(a.currency,f.currency);
 const annualScale=unitScale??verifiedFxScale(s,f.currency,now);
 if(annualScale===null){f.supplement_status+=` · Jahresabschluss in ${a.currency??'unbekannter Währung'}, Notierung in ${f.currency}: Währungs- und ggf. ADR-Überleitung fehlt`;return;}
 const abgerufen=age(s.annual_retrieved_at??s.retrieved_at,now,7*DAY);
 const bestaetigt=abgerufen?null:pruefeBestaetigung(s,a,now);
 if(a.period_type!=='annual'||!age(a.end,now,460*DAY)||(!abgerufen&&!bestaetigt))return;
 if(s.latest_fiscal_end&&Date.parse(s.latest_fiscal_end)-Date.parse(a.end)>35*DAY)return;
 const primary=latestRows(raw.income,true)[0];
 const primaryDate=primary?period(primary):null;
 const candidate=Date.parse(a.end);
 // 52/53-Wochen-Jahre (stichtag_5253_v1, seit 16.12.2026): ROIC und Yahoo führen das Monatsende (AAPL 30.09.), SEC den echten
 // Stichtag (26.09.). Ein Abschluss bis STICHTAG_5253_TAGE vor der ROIC-Periode ist dasselbe Geschäftsjahr, nicht älter.
 if(primaryDate!==null&&candidate<primaryDate-STICHTAG_5253_TAGE*DAY)return;
 const fields:Row={...a.fields};
 const ersatz=pruefeUmsatzErsatz(a,{symbol:s.symbol,isin:f.isin});
 const schulden=pruefeSchuldenErsatz(a,now,f.isin);
 if(schulden.verworfen)delete fields.total_debt;
 const gewinn=pruefeGewinnErsatz(a,now);
 if(gewinn.verworfen)delete fields.net_income;
 // Eigenkapital und EPS aus der Jahresreihe (P103): ungültig → offen mit Grund.
 const reihe=(['equity','eps_trailing'] as const).map(k=>{const p=pruefeJahresreihe(a,k,{symbol:s.symbol,isin:f.isin},now);if(p.verworfen)delete fields[k];return p;});
 // EPS-Prüfung auf dem geprüften Gewinn: ein verworfener EDINET-Gewinn darf das EPS nicht zusätzlich sperren (seit 08.12.2026).
 const epsPruefung=pruefeEps(gewinn.verworfen?{...a,fields:{...a.fields,net_income:undefined}}:a);
 if(epsPruefung.verworfen)delete fields.eps_trailing;
 // EPS aus dem Geschäftsbericht: Kennzeichnung prüfen (seit 21.12.2026); ungültig → EPS und Aktienzahl derselben Quelle offen.
 const qBericht=a.field_sources?.eps_trailing;let epsBericht:string|null=null;
 if(qBericht?.derivation===EPS_BERICHT_METHODE&&finite(fields.eps_trailing)){
  if(epsBerichtGueltig(qBericht,a.end,now))epsBericht=`Geschäftsbericht ${a.end} · verwässert, Aktionärsanteil · ${qBericht.seite}`;
  else{delete fields.eps_trailing;if(a.field_sources?.weighted_shares?.derivation===EPS_BERICHT_METHODE)delete fields.weighted_shares;
   f.supplement_status+=' · EPS aus dem Geschäftsbericht verworfen: Kennzeichnung ungültig oder Prüfung abgelaufen';}
 }
 if(ersatz.zuruecksetzen){fields.revenue=ersatz.zuruecksetzen;delete fields.revenue_growth;}
 if(!finite(fields.revenue)||fields.revenue<=0)return;
 if(ersatz.hinweis)f.umsatz_ersatz=ersatz.hinweis;
 if(bestaetigt){f.abschluss_bestaetigt=bestaetigt;f.supplement_status+=' · '+bestaetigt;}
 if(s.roic_abschluss){f.roic_abschluss=s.roic_abschluss.hinweis;f.supplement_status+=' · '+f.roic_abschluss;}
 if(schulden.hinweis){f.schulden_ersatz=schulden.hinweis;f.supplement_status+=' · '+schulden.hinweis;}
 const reiheHinweis=reihe.map(p=>p.hinweis).filter(Boolean).join('. ');
 if(reiheHinweis){f.jahresreihe_ersatz=reiheHinweis;f.supplement_status+=' · '+reiheHinweis;}
 if(gewinn.hinweis){f.gewinn_ersatz=gewinn.hinweis;f.supplement_status+=' · '+gewinn.hinweis;}
 if(epsPruefung.hinweis){f.eps_pruefung=epsPruefung.hinweis;f.supplement_status+=' · '+epsPruefung.hinweis;}
 for(const key of ['eps_trailing','revenue','net_income','gross_profit','ebit','ebitda','cash','total_debt','total_assets','equity','operating_cashflow','capex'])if(finite(fields[key]))fields[key]*=annualScale;
 // Gewinn je Aktie gilt je Stammaktie; je ADR-Einheit mal Verhältnis. Firmenweite Beträge bleiben, die Aktienzahl ist bereits in ADR-Einheiten.
 // Einheit des Abschlusses je ADR wird gegen die Aktienzahlen geprüft (annualUnitsPerListingUnit), nicht nur behauptet.
 const perUnit=unitScale===null?annualUnitsPerListingUnit(s)??1:1;
 const ratio=unitScale===null?sharesPerUnit(s.share_basis)??1:1;
 if(finite(fields.eps_trailing))fields.eps_trailing*=perUnit;
 // Replace a coherent annual block, not isolated numbers from different years.
 const before:Row={...f};
 // ROIC-Zeile desselben Geschäftsjahres in der Berichtswährung des Abschlusses: Faktor in die Handelswährung, sonst null.
 const sameYear=primaryDate!==null&&Math.abs(candidate-primaryDate)<=SAME_PERIOD_DAYS*DAY;
 const roicWaehrung=before.report_fx?null:before.risk_financial?.currency??null;
 const roicFx=roicWaehrung===null?null:unitRate(roicWaehrung,f.currency)??(unitRate(roicWaehrung,a.currency)===1?annualScale:null);
 delete f.ebitda_basis;
 // Operativ gerechnetes EBITDA und EBIT (ebitda_operativ_v1, P71) nur für dasselbe Geschäftsjahr und mit bekannter Währung.
 const operativ=sameYear&&roicFx!==null?before.ebitda_operativ as Row|undefined:undefined;
 if(!operativ)delete f.ebitda_operativ;
 else if(finite(fields.ebit))fields.ebit=operativ.ebit*(roicFx as number);
 const eb=ebitdaAusRoic(fields.ebitda,fields.ebit,operativ?operativ.ebitda*(roicFx as number):sameYear&&roicFx!==null&&finite(before.risk_financial?.ebitda)?before.risk_financial.ebitda*roicFx:null); // nur die geprüfte ROIC-Zeile; f.ebitda kann im Screener von Yahoo stammen
 if(operativ)f.supplement_status+=' · EBITDA operativ gerechnet (operatives Ergebnis + Abschreibungen von ROIC)';
 if(eb.roic&&operativ)fields.ebitda=eb.wert;
 else if(eb.roic){f.ebitda_basis={method:EBITDA_ROIC_METHODE,ebitda:eb.wert,abschluss:fields.ebitda,quelle:a.source??null,periode:a.end};fields.ebitda=eb.wert;f.supplement_status+=' · EBITDA von ROIC (operatives Ergebnis vor Abschreibungen) statt aus dem Abschluss';}
 for(const k of FINANCIAL)delete f[k];
 delete f.reported_equity_fcf;
 delete f.investitionsanteil;
 for(const k of ['eps_trailing','net_income','revenue','ebit','ebitda','cash','total_debt','total_assets','revenue_growth'])if(finite(fields[k]))f[k]=fields[k];
 if(finite(fields.cash)&&finite(fields.total_debt))f.net_debt=fields.total_debt-fields.cash;
  if(!finite(f.net_debt)){delete f.ebitda;delete f.ebit;} // EV methods must not silently assume zero net debt.
 if(finite(fields.gross_profit))f.gross_margin=fields.gross_profit/fields.revenue;
 if(finite(fields.ebit))f.operating_margin=fields.ebit/fields.revenue;
 if(finite(fields.net_income))f.profit_margin=fields.net_income/fields.revenue;
 if(finite(fields.equity)&&fields.equity>0&&finite(fields.net_income))f.roe=fields.net_income/fields.equity;
 delete f.buchwert_basis;delete f.gewinn_stammanteil;delete f.stammkapital;
 const bericht=buchwertBericht(a,now),bb=bericht.wert;
 if(bb&&finite(f.shares_out)&&f.shares_out>0){
  // Aktien beider Gesellschaften = Eigenkapital ÷ Buchwert je Aktie laut Bericht; Börsenwert wie bei mehreren Gattungen.
  const alle=bb.eigenkapital_stammaktionaere/bb.buchwert_je_aktie,listed=f.shares_out_listed_class??f.shares_out,mio=(x:number)=>Math.round(x/1e6);
  f.book_value_ps=bb.buchwert_je_aktie*annualScale;f.roe=bb.gewinn_stammaktionaere/bb.eigenkapital_stammaktionaere;
  f.shares_out_listed_class=listed;f.shares_out=alle;f.share_count_basis='alle_gattungen';if(finite(f.price)){f.market_cap=f.price*alle;f.market_cap_kurseinheit=true;}
  f.share_count_note=`${bb.grund}: Aktienzahl beider Gesellschaften (${mio(alle)} Mio. statt ${mio(listed)} Mio.), Börsenwert zum Kurs dieser Notierung`;
  f.buchwert_basis={method:BUCHWERT_BERICHT_METHODE,aktien:alle,notiert:listed,quelle:bb.source_url,geprueft:bb.reviewed_on};
  f.supplement_status+=` · Buchwert je Aktie laut Geschäftsbericht ${a.end}, nur Anteil der Stammaktionäre`;
 }else{
  // Investec oben rechnet schon mit dem Gewinn der Stammaktionäre laut Bericht.
  const st=finite(fields.eps_trailing)&&finite(fields.net_income)?gewinnStammanteil(a.fields):null;if(st)f.gewinn_stammanteil=st;
 }
 if(!bb&&finite(fields.equity)&&finite(f.shares_out)&&f.shares_out>0){
  const b=buchwertJeAktie(fields.equity,f.shares_out,m?.fields?.implied_shares_out,sameYear&&roicFx!==null&&finite(before.book_value_ps)?before.book_value_ps*roicFx:null);
  f.book_value_ps=b.wert;
  if(bericht.offen){delete f.book_value_ps;f.supplement_status+=' · Buchwert je Aktie offen: Eigenkapital und Aktienzahl der Quelle gehören nicht zusammen ('+bericht.offen+')';}
  else if(b.alle){f.buchwert_basis={method:BUCHWERT_METHODE,aktien:m.fields.implied_shares_out,notiert:f.shares_out};f.supplement_status+=' · Buchwert je Aktie auf alle Aktiengattungen bezogen, bestätigt durch ROIC';}
  // stammkapital_v1: nach der Gattungsprüfung, denn auch der Buchwert von ROIC enthält das ganze Eigenkapital. Die Rendite wechselt nur
  // mit belegtem Gewinnanteil auf das Stammkapital; sonst stünde der ganze Gewinn über dem gekürzten Eigenkapital (zu hohe Rendite).
  const sk=bericht.offen?null:stammkapital(a,now);
  if(sk&&f.book_value_ps>0){
   const st=f.gewinn_stammanteil,anteil=st&&!st.grund?st.anteil:sk.gewinnanteil;
   f.book_value_ps*=1-sk.anteil;
   if(anteil!==null&&finite(f.roe)){f.roe*=anteil/(1-sk.anteil);delete f.gewinn_stammanteil;}
   f.stammkapital={...sk,gewinnanteil:anteil};f.supplement_status+=' · '+stammkapitalSatz(f.stammkapital);
  }
 }
 if(finite(f.net_debt)&&finite(f.ebitda)&&f.ebitda>0)f.net_debt_ebitda=f.net_debt/f.ebitda;
 applyOperatingLease(f,s,a,fields,annualScale,now);
 if(finite(fields.operating_cashflow)&&finite(fields.capex))f.reported_equity_fcf=fields.operating_cashflow-Math.abs(fields.capex);
 // Investitionsanteil der bereinigten EKR aus demselben Abschluss (seit 22.11.2026, valuation.ts investitionsanteil).
 if(finite(fields.operating_cashflow)&&fields.operating_cashflow>0&&finite(fields.capex))f.investitionsanteil={method:'capex_share_annual_v1',wert:Math.abs(fields.capex)/fields.operating_cashflow,periode:a.end,quelle:a.source??null};
 // Gleiches Geschäftsjahr (Stichtage ≤ 35 Tage auseinander, seit 16.11.2026): Felder, die der Abschluss nicht liefert
 // (SEC: kein Wachstum, Versicherer: keine Bruttomarge/EBIT), bleiben aus der ROIC-Zeile derselben Periode erhalten.
 // Vorher fielen sie ersatzlos weg (Hartford: begründetes KGV 203 → 127). Beträge nur bei gleicher Währung (Faktor 1),
 // EBITDA/EBIT nur mit Nettoschulden. Bei neuerem Geschäftsjahr gehören die ROIC-Werte zum Vorjahr und bleiben weg.
 if(sameYear){
  const kept:string[]=[];
  const keep=(k:string)=>{if(!finite(f[k])&&finite(before[k])){f[k]=before[k];kept.push(k);}};
  for(const k of ['revenue_growth','earnings_growth','gross_margin','operating_margin','roic','ev_ebitda'])keep(k);
  // Seit 19.11.2026 auch bei reinem Einheitenfaktor (London: Notierung GBp, Abschluss und ROIC-Beträge GBP, Faktor 100),
  // umgerechnet. Vorher fiel in der Einzelanalyse (GBp) z. B. der freie Cashflow weg, im Screener (GBP) nicht (Tesco).
  const roicScale=unitRate(f.risk_financial?.currency??a.currency,f.currency);
  // Seit 23.12.2026 (P57) auch bei Umrechnung zum EZB-Kurs, wenn ROIC und Abschluss dieselbe Berichtswährung haben. Vorher fielen
  // freier Cashflow und zum Teil EBIT, EBITDA und Nettoschulden ersatzlos weg.
  if(annualScale===1||(unitScale!==null&&roicScale===unitScale)||(unitScale===null&&roicFx===annualScale)){
   const sc=annualScale;
   const keepScaled=(k:string)=>{if(!finite(f[k])&&finite(before[k])){f[k]=before[k]*sc;kept.push(k);}};
   // Seit 06.12.2026: Schulden und Nettoschulden aus ROIC nur, wenn ROIC Schulden > 0 meldet. ROIC setzt fehlende Schulden auf 0,
   // die Nettoschulden waren dann nur −Kasse (21 Titel, z. B. E.ON, Knorr-Bremse). Schuldenfreiheit gilt nur geprüft (schulden.py).
   for(const k of ['free_cashflow','cash'])keepScaled(k);
   if(!schulden.verworfen&&finite(before.total_debt)&&before.total_debt>0)for(const k of ['total_debt','net_debt'])keepScaled(k);
   // Seit 02.12.2026: Kommen die Nettoschulden aus der ROIC-Zeile desselben Jahres, gilt wieder das EBIT/EBITDA des Abschlusses
   // (oben nur mangels Nettoschulden entfernt). Vorher kam das ROIC-EBIT zurück, die operative Marge aber aus dem Abschluss
   // (QA F3, 24 US-Titel, z. B. Diamondback: Marge 8,4 %, EBIT 32,7 % vom Umsatz).
   if(finite(f.net_debt))for(const k of ['ebitda','ebit']){if(!finite(f[k])&&finite(fields[k]))f[k]=fields[k];else keepScaled(k);}
  }
  if(!finite(f.net_debt_ebitda)&&finite(f.net_debt)&&finite(f.ebitda)&&f.ebitda>0)f.net_debt_ebitda=f.net_debt/f.ebitda;
  if(kept.length){f.supplement_retained_fields=kept;f.supplement_status+=` · Aus der ROIC-Zeile desselben Geschäftsjahres beibehalten: ${kept.join(', ')}`;}
 }
 nettoschuldenQuellenPruefen(f,before,annualScale,before.risk_financial?.currency??a.currency,a.currency);
 {const v=(before.risk_financial?.currency??a.currency)===a.currency?schuldenVerdacht(a.fields,'_roic_bilanz_net_debt' in before?before._roic_bilanz_net_debt:before.net_debt,schulden.hinweis!==null,f.sector):null;
  if(v)f.schulden_verdacht=v;else delete f.schulden_verdacht;}
 if(finite(f.price)&&f.price>0){if(finite(f.eps_trailing)&&f.eps_trailing>0)f.pe_trailing=f.price/f.eps_trailing;if(finite(f.book_value_ps)&&f.book_value_ps>0)f.pb=f.price/f.book_value_ps;}
 // CFO-capex is not unlevered FCFF. Never insert it in the existing EV-DCF.
 if(ersatz.hinweis)f.supplement_status+=' · '+ersatz.hinweis;
 f.eps_trailing_basis=finite(fields.eps_trailing)?(epsBericht??`Jahresabschluss ${a.end} · verwässert · ${a.source}`):epsPruefung.verworfen?`Jahresabschluss ${a.end} · EPS offen (Plausibilitätsprüfung)`:`Jahresabschluss ${a.end} · verwässertes EPS nicht gemeldet`;
 f.eps_trailing_comparable=finite(fields.eps_trailing);
 if(!finite(fields.eps_trailing))f.supplement_status+=' · Jahreszahlen übernommen; EPS fehlt, KGV-Modell nicht verfügbar';
 if(unitScale===null){
  f.supplement_status+=` · Umrechnung ${a.currency} → ${f.currency} zum EZB-Referenzkurs ${s.fx.observed_at}; `+(ratio===1?'Aktienbasis 1:1 geprüft':`1 ADR = ${+ratio.toFixed(4)} Stammaktien (aus Aktienzahl und Kurs abgeleitet)`+(perUnit===1?'; Abschluss bereits je ADR (Aktienzahl geprüft), EPS unverändert':''));
  f.data_sources.push({source:s.fx.source,url:s.fx.source_url,observed_at:s.fx.observed_at,basis:`Bewertungsumrechnung ${a.currency} → ${f.currency}, Faktor ${annualScale}; keine historische Neuberechnung des Abschlusses`});
  f.data_sources.push({source:'Aktienbasis · Emittent',url:s.share_basis.source_url,observed_at:s.share_basis.reviewed_at,basis:ratio===1?'1 handelbare Einheit = 1 gewöhnliche Aktie; Zuordnung zeitlich befristet geprüft':`1 ADR = ${+ratio.toFixed(4)} Stammaktien; Abschluss ${perUnit===1?'je ADR':'je Stammaktie'} (Aktienzahl geprüft); doppelt geprüft über Aktienzahl (${s.share_basis.evidence.byShareCount}) und Kurs (${s.share_basis.evidence.byPrice}) gegenüber ${s.share_basis.evidence.homeListing}`});
 }else if(annualScale!==1||quoteScale!==null&&quoteScale!==1)f.supplement_status+=' · Pfund/Pence-Einheiten abgeglichen (1 GBP = 100 Pence)';
 f.annual_supplement_applied=true;
 f.supplement_annual_end=a.end;
 // Old phase and forensic inputs cannot explain the newly selected period.
 // ROIC-Abschluss desselben Jahres (roic_abschluss_v1): Phase und Forensik stammen aus denselben Zeilen und bleiben.
 const roicGleich=!!s.roic_abschluss&&sameYear;
 // Phase (phase_reihe_v1, seit 23.12.2026, P48): Die Reihe bleibt im selben Geschäftsjahr. Vorher fehlte sie bei jedem übernommenen
 // Abschluss; gleiche Firmen bekamen je nach Datenquelle eine andere Phase.
 if(!sameYear)delete f.phase_history;
 if(!roicGleich){delete f._forensik_akt;delete f._forensik_vorjahr;}
 // Kapitalrückgabe (seit 23.12.2026): bleibt bei gleichem Stichtag (≤ SAME_PERIOD_DAYS) und gleicher Berichtswährung. Vorher wurde
 // sie immer gelöscht, auch im selben Geschäftsjahr. Reine Anzeige: mature und capital_return haben gleiche Methodengewichte.
 const kap=f.capital_return_period as Row|undefined;
 if(kap&&!(kap.currency===a.currency&&Math.abs(Date.parse(String(kap.date))-candidate)<=SAME_PERIOD_DAYS*DAY))delete f.capital_return_period;
 // Mehrjahresreihen (seit 20.11.2026): nur löschen, wenn ihr letzter Stichtag nicht dieselbe Periode ist wie der übernommene
 // Abschluss (≤ SAME_PERIOD_DAYS). Vorher wurden sie immer gelöscht, auch bei gleichem Geschäftsjahr (49 von 49 im
 // Bundle-Compare 20.11.); dadurch fehlten Endwachstum und Dreijahreswachstum bei 1.330 von 1.341 Titeln.
 const reihenEnde=(Array.isArray(f.reihe_umsatz)?f.reihe_umsatz:[]).at(-1)?.ende,gleichePeriode=typeof reihenEnde==='string'&&Math.abs(Date.parse(reihenEnde)-candidate)<=SAME_PERIOD_DAYS*DAY;
 if(!gleichePeriode){for(const key of Object.keys(f))if(key.startsWith('reihe_')||key==='umsatz_3j')delete f[key];
  // Anzeige (seit 20.11.2026): die ROIC-Jahresreihe bleibt in der Kennzahlen-Tabelle; das neuere Jahr kommt als eigene,
  // gekennzeichnete Spalte aus dem übernommenen Abschluss (nur Umsatz und EBITDA, gleiche Währung). Rechenreihen entfallen wie bisher.
  const jr=Array.isArray(f.jahresreihe)?f.jahresreihe:null,letzte=jr?.at(-1);
  if(jr&&letzte?.ende&&candidate-Date.parse(letzte.ende)>SAME_PERIOD_DAYS*DAY&&letzte.waehrung===a.currency&&finite(a.fields?.revenue)&&a.fields.revenue>0){
   const versatz=Number(letzte.jahr)-Number(String(letzte.ende).slice(0,4));
   f.jahresreihe=[...jr,{jahr:Number(a.end.slice(0,4))+versatz,ende:a.end,waehrung:a.currency,umsatz:a.fields.revenue,ebitda:finite(a.fields.ebitda)?a.fields.ebitda:null,fcf:null,quelle:'abschluss',quelle_text:`Jahresabschluss ${a.end} · ${a.source}`}];
   f.jahresreihe_hinweis=`ROIC-Reihe bis ${letzte.ende}; GJ ${Number(a.end.slice(0,4))+versatz} (Stichtag ${a.end}) aus dem Jahresabschluss (${a.source}), noch nicht bei ROIC. FCFF für dieses Jahr offen.`;
  }else if(jr){delete f.jahresreihe;f.jahresreihe_status=`Neuerer Jahresabschluss ${a.end} als die ROIC-Reihe${typeof reihenEnde==='string'?` (bis ${reihenEnde})`:' (ohne Stichtag)'}, Währung oder Umsatz nicht vergleichbar: Reihe entfällt, bis ROIC das Jahr liefert`;}}
 if(gleichePeriode)f.history_series_basis=`ROIC-Reihen bis ${reihenEnde}, gleiche Periode wie der Jahresabschluss ${a.end}`;
 // Finanzlage aus demselben Abschluss (finanzlage_abschluss_v1, seit 29.11.2026, Entscheidung des Nutzers). Vorher wurde der
 // Block geleert, damit keine ROIC-Werte des Vorjahres stehen bleiben: bei 1.312 von 1.342 Titeln fehlten dadurch 10 der 17
 // Kennzahlen, und health rechnete nur mit Nettoverschuldung, Current Ratio und Altman Z. Jetzt periodengleich neu, gleiche
 // Formeln wie roic.ts; was der Abschluss nicht liefert (kurzfristige Verbindlichkeiten, langfristige Schulden, Forderungen),
 // bleibt offen. Aus den unumgerechneten Abschlusswerten (a.fields, eine Währung): `fields` rechnet total_liabilities und
 // interest_expense nicht mit um, gemischte Faktoren würden die Verhältnisse verfälschen.
 { const af:Row={...a.fields};if(ersatz.zuruecksetzen)af.revenue=ersatz.zuruecksetzen;if(schulden.verworfen)delete af.total_debt;if(gewinn.verworfen)delete af.net_income;if(reihe[0].verworfen)delete af.equity;if(eb.roic)af.ebitda=(eb.wert as number)/annualScale;if(!roicGleich||!f._finanzlage)f._finanzlage=finanzlageAusAbschluss(af);}
 f.data_sources.push({source:a.source,url:a.source_url,period_end:a.end,published_at:a.published_at,retrieved_at:s.annual_retrieved_at??s.retrieved_at,...(bestaetigt?{confirmed_at:s.annual_bestaetigung.bestaetigt_am}:{}),basis:'Jahresabschluss; CFO − Capex separat, kein bestätigter FCFF'+(bestaetigt?` · am ${String(s.annual_bestaetigung.bestaetigt_am).slice(0,10)} bestätigt (yahoo_abschluss_bestaetigt_v1)`:'')});
 const labels:Record<string,string>={revenue:'Umsatz (Gesamtumsatz)',total_debt:'Finanzschulden',cash:'Liquide Mittel',capex:'Investitionsausgaben',operating_cashflow:'Operativer Cashflow',ebit:'EBIT',ebitda:'EBITDA',gross_profit:'Bruttogewinn',net_income:'Jahresüberschuss',total_assets:'Bilanzsumme',equity:'Eigenkapital',revenue_growth:'Umsatzwachstum',weighted_shares:'Verwässerte Aktienzahl',eps_trailing:'Gewinn je Aktie (verwässert)'};
 const additions=new Map<string,{source:Row,fields:string[]}>();
 for(const [key,src] of Object.entries(a.field_sources??{}) as [string,Row][]){
  if(key==='total_debt'&&schulden.verworfen)continue;
  if(key==='net_income'&&gewinn.verworfen)continue;
  if(key==='equity'&&reihe[0].verworfen)continue;
  // Gewinn je Aktie nur aus dem geprüften Geschäftsbericht oder der geprüften Jahresreihe als eigene Quelle zeigen (andere EPS-Quellen tragen keine URL).
  if((key==='eps_trailing'||(key==='weighted_shares'&&src?.derivation===EPS_BERICHT_METHODE))&&(src?.derivation!==EPS_BERICHT_METHODE||!epsBericht)&&!(key==='eps_trailing'&&src?.derivation===EPS_REIHE_METHODE&&!reihe[1].verworfen))continue;
  if(key==='total_debt'&&src?.derivation===SCHULDEN_BERICHT_METHODE&&!schulden.verworfen){f.data_sources.push({source:'Geschäftsbericht · Gesamtschulden',url:src.source_url,period_end:src.end,observed_at:src.reviewed_on,retrieved_at:src.reviewed_on,basis:`Kredite, Anleihen und Leasing · Seite ${src.seite??'–'} · Prüfung gültig bis ${src.review_expires}`});continue;}
  if(key==='total_debt'&&src?.derivation===SCHULDEN_FREI_METHODE&&!schulden.verworfen){f.data_sources.push({source:'Geschäftsbericht · geprüfte Schuldenfreiheit',url:src.source_url,period_end:src.geschaeftsjahr_ende,observed_at:src.reviewed_on,retrieved_at:src.reviewed_on,basis:`Gesamtschulden 0 (Kredite, Anleihen) · Seite ${src.seite??'–'} · Prüfung gültig bis ${src.review_expires}`});continue;}
  if(!src||src.end!==a.end||!finite(a.fields?.[key])||!labels[key]||!String(src.source_url??'').startsWith('https://'))continue;
  const id=JSON.stringify([src.source,src.source_url,src.end]);
  if(!additions.has(id))additions.set(id,{source:src,fields:[]});
  additions.get(id)!.fields.push(labels[key]);
 }
 for(const {source,fields:provided} of additions.values())f.data_sources.push({source:source.source,url:source.source_url,period_end:source.end,published_at:source.published_at,retrieved_at:s.annual_retrieved_at??s.retrieved_at,basis:`Ergänzt und periodenabgeglichen: ${provided.join(', ')}`+(typeof source.quelle_stichtag==='string'&&source.quelle_stichtag!==source.end?` (Stichtag der Quelle ${source.quelle_stichtag}, 52/53-Wochen-Jahr)`:'')+(Array.isArray(source.matched_fields)?` · abgeglichen über ${source.matched_fields.join(', ')}`:'')});
}

/**
 * Geprüfte Prognose-EPS (seit 14.11.2026, Entscheidung des Nutzers): Analystenkonsens als 12-Monats-Mix aus laufendem
 * (0y) und nächstem Geschäftsjahr (+1y), gewichtet nach Restlaufzeit des laufenden Jahres. Gilt nur, wenn
 * – der Block zur Notierung gehört und höchstens ESTIMATE_MAX_AGE_DAYS alt ist,
 * – beide Jahre mindestens FORWARD_MIN_ANALYSTS Analysten haben und das laufende Jahr noch nicht abgelaufen ist
 *   (Ausnahme seit 28.12.2026: Übergang nach dem Jahresende, konsens_uebergang_v1),
 * – die Währung gleich, Pfund/Pence oder per frischem EZB-Kurs überleitbar ist (ADR mit Verhältnis ≠ 1: offen),
 * – das Ergebnis höchstens Faktor FORWARD_MAX_FACTOR vom berichteten EPS abweicht (Schutz gegen bereinigte Gewinne).
 * Sonst bleibt eps_forward offen (eps_forward_status nennt den Grund); ungeprüfte Anbieterwerte und die mechanische
 * Fortschreibung werden entfernt, damit Scanner und Einzelanalyse dieselbe Prognose verwenden.
 */
export const FORWARD_METHOD='consensus_ntm_blend_v1';
export const ESTIMATE_SOURCE_METHOD='consensus_0y_1y_v1';
/**
 * Übergang nach dem Jahresende (konsens_uebergang_v1, seit 28.12.2026, P89, Entscheidung des Nutzers). Yahoo führt das
 * abgelaufene Geschäftsjahr weiter als „laufendes“, bis das Unternehmen berichtet. Bisher fiel die Prognose am Tag nach dem
 * Jahresende weg. Jetzt zählt höchstens UEBERGANG_MAX_TAGE lang allein die Schätzung für das Folgejahr, gekennzeichnet
 * (eps_forward_uebergang). Das setzt die Gewichtung ohne Sprung fort: Am letzten Tag des Jahres zählt es ohnehin 0 %.
 * Alle übrigen Prüfungen gelten weiter. Hat die Quelle die Schätzung schon fortgeschrieben, das Jahresende aber nicht,
 * bleibt die Prognose offen (konsensFortgeschrieben), sonst gälte die Schätzung für das übernächste Jahr.
 */
export const UEBERGANG_METHOD='konsens_uebergang_v1', UEBERGANG_MAX_TAGE=120, UEBERGANG_STICHTAG_TAGE=35;
/** true, wenn das volle Ist des abgelaufenen Jahres (vier Quartale, gleiche Quelle) näher am Vorjahreswert als an der Schätzung
 *  liegt: Dann meint „laufendes Jahr“ schon das nächste. Ohne vier passende Quartale nicht feststellbar (false). */
function konsensFortgeschrieben(s:Row,p0:Row,end0:number):boolean{
 const su=s.surprises;
 if(!su||su.method!=='yahoo_earnings_history_v1'||!su.usable||!finite(p0.year_ago_eps))return false;
 const qs=(Array.isArray(su.quarters)?su.quarters:[]).filter((q:Row)=>Number.isFinite(Date.parse(String(q?.quarter_end)))).sort((a:Row,b:Row)=>Date.parse(b.quarter_end)-Date.parse(a.quarter_end)).slice(0,4);
 if(qs.length<4||qs.some((q:Row)=>!finite(q.eps_actual))||Math.abs(Date.parse(qs[0].quarter_end)-end0)>UEBERGANG_STICHTAG_TAGE*DAY)return false;
 const ist=qs.reduce((x:number,q:Row)=>x+q.eps_actual,0);
 return Math.abs(p0.year_ago_eps-ist)<Math.abs(p0.avg-ist);
}
export const VORJAHR_TAGE_MIN=330, VORJAHR_TAGE_MAX=400;
export const FORWARD_MIN_ANALYSTS=3, FORWARD_MAX_FACTOR=2, ESTIMATE_MAX_AGE_DAYS=7, FORWARD_BASIS_TOLERANCE=0.25, FORWARD_MAX_GROWTH=3;
/**
 * Gewinnbasis der letzten vier Quartale (konsens_quartalsbasis_v1, seit 14.12.2026, Entscheidung des Nutzers).
 * Yahoo-Ist der Analysten (yahoo_earnings_history_v1, meist bereinigt) gegen das berichtete verwässerte Quartals-EPS
 * (yahoo_quarterly_actuals_v1), dieselben vier jüngsten Quartalsstichtage. Verhältnis = Summe bereinigt ÷ Summe berichtet.
 * – Höchstens ×QUARTAL_BASIS_MAX (und mindestens 1/QUARTAL_BASIS_MAX): gleiche Basis. Eine Abweichung über Faktor 2 im
 *   Geschäftsjahr war dann ein Einmaleffekt, der Konsens gilt (gekennzeichnet, eps_forward_check 'quartale_gleiche_basis').
 * – Darüber: dauerhaft bereinigte Basis. Gesperrte Prognosen bleiben offen; gültige bekommen nur einen Hinweis
 *   (eps_forward_basis, scoreContribution 0).
 * Ohne vier passende, frische Quartale (Abruf ≤ QUARTAL_MAX_AGE_DAYS, jüngstes Quartal ≤ QUARTAL_MAX_END_DAYS) bleibt es offen.
 */
// Seit 14.12.2026 (konsens_waehrung_v1): Erkennung einer falsch gekennzeichneten Konsenswährung, nur für den Grundtext.
// Passt das Vorjahres-Ist ohne Umrechnung mindestens KONSENS_WAEHRUNG_FAKTOR-mal besser zum berichteten EPS als mit
// Umrechnung, meldet die Quelle vermutlich Werte in Notierungswährung unter der Berichtswährung (GMAB, YAR, NOD, NSIS,
// ROCK). Die Prognose bleibt offen wie zuvor (Identität vor Inhalt); es ändert sich nur der Grund.
export const KONSENS_WAEHRUNG_FAKTOR=2;
export const QUARTAL_BASIS_METHOD='konsens_quartalsbasis_v1', QUARTAL_BASIS_MAX=1.33, QUARTAL_MAX_AGE_DAYS=45, QUARTAL_MAX_END_DAYS=200;
/**
 * Abgeleitetes Quartals-EPS (quartal_eps_aus_gewinn_v1, seit 15.12.2026, Entscheidung des Nutzers „Ableiten“).
 * Yahoo lässt das verwässerte Quartals-EPS bei 33 Titeln leer (v. a. JP, US, DE) und liefert nur den Gewinn der
 * Stammaktionäre. Fehlt das EPS eines Quartals, gilt Quartalsgewinn ÷ verwässerte Aktienzahl des letzten Jahresabschlusses,
 * nur für die Prüfung der Gewinnbasis (nie für KGV oder Fair Value) und nur wenn:
 * – der Jahresabschluss Gewinn, EPS und Aktienzahl hat und Gewinn ÷ Aktienzahl das Jahres-EPS auf ±QUARTAL_EPS_TOLERANZ trifft;
 * – Abschluss und Quartale dieselbe Währung haben und der Abschluss höchstens QUARTAL_EPS_ABSCHLUSS_MAX_TAGE alt ist;
 * – kein Split seit Beginn des ältesten verwendeten Quartals (oder seit dem Abschluss, falls früher) und kein offener
 *   Befund der Split-Prüfung;
 * – Gegenprobe: Mindestens ein Quartal desselben Vier-Quartals-Fensters hat geliefertes EPS und Gewinn, und die Ableitung
 *   trifft jedes solche Quartal auf ±QUARTAL_EPS_GEGENPROBE (Bezug: der größere Wert aus |EPS| und |Jahres-EPS| ÷ 4, damit
 *   Quartale nahe null nicht sperren). Probelauf 15.12.: Median-Abweichung 0,7 %, P90 3,7 % über 644 Quartale; ohne
 *   Gegenprobe wäre Sartorius (Vorzugsaktien, geliefert 0,96 gegen abgeleitet 0,42) durchgerutscht.
 * Die abgeleiteten Quartale werden im Ergebnis genannt und in der Einzelanalyse gekennzeichnet.
 */
export const QUARTAL_EPS_METHOD='quartal_eps_aus_gewinn_v1', QUARTAL_EPS_TOLERANZ=0.02, QUARTAL_EPS_ABSCHLUSS_MAX_TAGE=456, QUARTAL_EPS_GEGENPROBE=0.1;
/**
 * ROIC-Quartals-EPS als Lückenfüller (roic_quartal_eps_v1, seit 20.12.2026, P41, Entscheidung des Nutzers „Nur Lücke füllen“).
 * Fehlt im Vier-Quartals-Fenster bei genau einem Quartal sowohl das berichtete EPS als auch der Quartalsgewinn von Yahoo,
 * gilt das verwässerte Quartals-EPS aus dem Pipeline-Block quartal_roic (roic_quartal_v1), nur für die Prüfung der
 * Gewinnbasis (nie für KGV oder Fair Value) und nur wenn:
 * – Notierung gleich, ISIN der Notierung gleich der ISIN der ROIC-Notierung, Quell-URL und sha256 vorhanden;
 * – Block höchstens QUARTAL_MAX_AGE_DAYS alt, Währung von Block und Zeilen gleich der Yahoo-Quartale;
 * – genau eine ROIC-Zeile mit Stichtag ±ROIC_QUARTAL_TAGE zum fehlenden Quartal;
 * – kein Split seit Beginn des ältesten Quartals, kein offener Befund der Split-Prüfung;
 * – Gegenprobe: mindestens ROIC_QUARTAL_MIN_PROBEN übrige Quartale des Fensters mit geliefertem Yahoo-EPS, und ROIC trifft
 *   jedes davon auf ±ROIC_QUARTAL_GEGENPROBE (Bezug wie bei quartal_eps_aus_gewinn_v1: größerer Wert aus |EPS| und
 *   |Jahres-EPS| ÷ 4).
 * Mehr als eine Lücke bleibt offen: Dann fehlt die Gegenprobe an genügend Quartalen. Ein Yahoo-Wert wird nie ersetzt.
 * Messung 20.12.2026: 130 von 1.756 Dateien haben genau eine Lücke, meist das jüngste Quartal.
 */
export const ROIC_QUARTAL_METHOD='roic_quartal_eps_v1', ROIC_QUARTAL_BLOCK_METHOD='roic_quartal_v1', ROIC_QUARTAL_TAGE=7, ROIC_QUARTAL_GEGENPROBE=0.05, ROIC_QUARTAL_MIN_PROBEN=2;
const ROIC_QUARTAL_URL='https://api.roic.ai/v3.0.0/fundamental/income-statement/';
type QuartalsBasis={verhaeltnis:number,bereinigt:number,berichtet:number,quartale:string[],abgeleitet:string[],roic:string[],roicQuelle?:Row};
export function roicQuartal(s:Row,qi:Row,quartale:string[],luecke:string,geliefert:Map<string,number>,now:number):{eps:number,proben:number,quelle:Row}|{grund:string}{
 const b=s?.quartal_roic,id=b?.inputIdentity;
 if(!b||b.method!==ROIC_QUARTAL_BLOCK_METHOD)return {grund:'kein geprüfter ROIC-Quartalsblock'};
 if(!id||id.listing_symbol!==s.symbol||typeof id.isin!=='string'||!/^[A-Z]{2}[A-Z0-9]{9}[0-9]$/.test(id.isin)||id.isin!==id.roic_isin)return {grund:'Identität der ROIC-Notierung nicht belegt'};
 if(typeof b.source_url!=='string'||!b.source_url.startsWith(ROIC_QUARTAL_URL)||typeof b.sha256!=='string'||!/^[0-9a-f]{64}$/.test(b.sha256))return {grund:'Herkunft des ROIC-Blocks fehlt'};
 if(!age(b.as_of,now,QUARTAL_MAX_AGE_DAYS*DAY))return {grund:'ROIC-Quartale veraltet'};
 if(b.currency!==qi.currency||id.currency!==qi.currency)return {grund:'Währung von ROIC und Yahoo-Quartalen verschieden'};
 const zeilen=(Array.isArray(b.quartale)?b.quartale:[]).filter((z:Row)=>z?.currency===qi.currency&&finite(z?.eps_diluted)&&Number.isFinite(Date.parse(String(z?.quarter_end))));
 const zu=(q:string)=>zeilen.filter((z:Row)=>Math.abs(Date.parse(z.quarter_end)-Date.parse(q))<=ROIC_QUARTAL_TAGE*DAY);
 const t=zu(luecke);
 if(t.length!==1)return {grund:t.length?'ROIC-Quartal mehrdeutig':`ROIC liefert kein EPS für ${luecke}`};
 if(splitEpsOffen(s))return {grund:'Split-Prüfung offen'};
 const ab=Math.min(...quartale.map(q=>Date.parse(q)))-92*DAY;
 if((Array.isArray(s.splits)?s.splits:[]).some((x:Row)=>{const d=Date.parse(String(x?.date??''));return !Number.isFinite(d)||(d>ab&&d<=now);}))return {grund:'Split im Zeitraum'};
 const je=s?.annual?.fields?.eps_trailing,bezug=finite(je)?Math.abs(je)/4:0;
 const proben=quartale.filter(q=>q!==luecke&&geliefert.has(q)).map(q=>({y:geliefert.get(q) as number,r:zu(q)})).filter(p=>p.r.length===1).map(p=>({y:p.y,r:p.r[0].eps_diluted as number}));
 if(proben.length<ROIC_QUARTAL_MIN_PROBEN)return {grund:`Gegenprobe an weniger als ${ROIC_QUARTAL_MIN_PROBEN} Quartalen möglich`};
 if(proben.some(p=>Math.abs(p.r-p.y)>ROIC_QUARTAL_GEGENPROBE*Math.max(Math.abs(p.y),bezug)))return {grund:`Gegenprobe verfehlt: ROIC weicht in einem übrigen Quartal mehr als ${Math.round(ROIC_QUARTAL_GEGENPROBE*100)} % vom Yahoo-EPS ab`};
 return {eps:t[0].eps_diluted,proben:proben.length,quelle:{method:ROIC_QUARTAL_METHOD,quartale:[luecke],roic_stichtag:t[0].quarter_end,gegenprobe:proben.length,as_of:b.as_of,source_url:b.source_url,sha256:b.sha256}};
}
function aktienzahlFuerQuartale(s:Row,qi:Row,quartale:string[],now:number,proben:{eps:number,gewinn:number}[]):{aktien:number}|{grund:string}{
 const a=s?.annual,f=a?.fields??{},sh=f.weighted_shares,ni=f.net_income,eps=f.eps_trailing,ende=Date.parse(String(a?.end??''));
 if(!finite(sh)||sh<=0||!finite(ni)||!finite(eps)||eps===0||!Number.isFinite(ende))return {grund:'Jahresabschluss ohne Gewinn, EPS oder Aktienzahl'};
 if(Math.abs(ni/sh-eps)>Math.abs(eps)*QUARTAL_EPS_TOLERANZ)return {grund:'Gewinn ÷ Aktienzahl trifft das Jahres-EPS nicht'};
 if(a.currency!==qi.currency)return {grund:'Währung von Abschluss und Quartalen verschieden'};
 if(now-ende>QUARTAL_EPS_ABSCHLUSS_MAX_TAGE*DAY)return {grund:'Jahresabschluss zu alt'};
 if(splitEpsOffen(s))return {grund:'Split-Prüfung offen'};
 const aeltestes=Math.min(...quartale.map(q=>Date.parse(q)))-92*DAY,ab=Math.min(aeltestes,ende);
 if((Array.isArray(s.splits)?s.splits:[]).some((x:Row)=>{const t=Date.parse(String(x?.date??''));return !Number.isFinite(t)||(t>ab&&t<=now);}))return {grund:'Split im Zeitraum'};
 if(!proben.length)return {grund:'kein Quartal mit geliefertem EPS zur Gegenprobe'};
 const bezug=Math.abs(eps)/4;
 if(proben.some(p=>Math.abs(p.gewinn/sh-p.eps)>QUARTAL_EPS_GEGENPROBE*Math.max(Math.abs(p.eps),bezug)))return {grund:'Gegenprobe am gelieferten Quartals-EPS verfehlt (z. B. mehrere Aktiengattungen)'};
 return {aktien:sh};
}
/**
 * Gewinn je Aktie des Anbieters ohne eigenen Jahresabschluss (eps_ohne_abschluss_v1, seit 28.12.2026, P79).
 * Fehlt der Jahresabschluss, bleibt sonst das EPS des Kursanbieters ungeprüft stehen (Octave: 11,57 SEK, während die Firma
 * für die letzten Quartale 1,9 Mrd. $ Verlust meldet). Zeigen die Quartale der letzten zwölf Monate einen Verlust, ist ein
 * positives EPS widerlegt und bleibt offen. Es braucht mindestens drei Quartale; fehlt das vierte, muss der Verlust größer
 * sein als das beste gemeldete Quartal, damit die Lücke das Ergebnis nicht drehen kann. Nur diese Richtung: Ein Verlust-EPS
 * bei Quartalsgewinnen macht eine Firma nicht zu günstig.
 */
export const EPS_OHNE_ABSCHLUSS_METHODE='eps_ohne_abschluss_v1';
export function epsOhneAbschlussPruefen(f:Row,s:Row|null|undefined,now=Date.now(),symbol=''):void{
 if(f.annual_supplement_applied||!finite(f.eps_trailing)||f.eps_trailing<=0)return;
 const qi=s?.quartal_ist;
 if(!s||s.symbol!==symbol||!qi||qi.method!=='yahoo_quarterly_actuals_v1'||!age(qi.as_of,now,QUARTAL_MAX_AGE_DAYS*DAY))return;
 const alle=(Array.isArray(qi.quartale)?qi.quartale:[]).filter((q:Row)=>finite(q?.net_income_common)&&Number.isFinite(Date.parse(String(q.quarter_end)))&&Date.parse(q.quarter_end)<=now);
 if(!alle.length)return;
 const neu=Math.max(...alle.map((q:Row)=>Date.parse(q.quarter_end)));
 if(now-neu>QUARTAL_MAX_END_DAYS*DAY)return;
 const jeStichtag=new Map<string,number>(alle.filter((q:Row)=>neu-Date.parse(q.quarter_end)<330*DAY).map((q:Row)=>[q.quarter_end,q.net_income_common]));
 const w=[...jeStichtag.values()];
 if(w.length<3||w.length>4)return;
 const summe=w.reduce((a,b)=>a+b,0),puffer=w.length===4?0:Math.max(0,...w);
 if(summe+puffer>=0)return;
 f.eps_pruefung=`EPS offen: Anbieter nennt ${f.eps_trailing.toFixed(2).replace('.',',')}, die letzten ${w.length} gemeldeten Quartale ergeben aber einen Verlust von ${Math.round(-summe/1e6).toLocaleString('de-DE')} Mio. ${qi.currency??''}; kein eigener Jahresabschluss (${EPS_OHNE_ABSCHLUSS_METHODE})`;
 f.eps_trailing=null;f.pe_trailing=null;f.eps_trailing_comparable=false;
}
export function quartalsBasis(s:Row|null|undefined,now=Date.now()):QuartalsBasis|{grund:string}{
 const su=s?.surprises,qi=s?.quartal_ist;
 if(!su||su.method!=='yahoo_earnings_history_v1'||!su.usable||!qi||qi.method!=='yahoo_quarterly_actuals_v1'||!qi.usable)return {grund:'Quartalszahlen fehlen'};
 if(!age(su.as_of,now,QUARTAL_MAX_AGE_DAYS*DAY)||!age(qi.as_of,now,QUARTAL_MAX_AGE_DAYS*DAY))return {grund:'Quartalszahlen veraltet'};
 const ist=new Map<string,number>(),gewinn=new Map<string,number>();
 for(const q of (Array.isArray(qi.quartale)?qi.quartale:[])){
  if(typeof q?.quarter_end!=='string')continue;
  if(finite(q.eps_diluted))ist.set(q.quarter_end,q.eps_diluted);
  if(finite(q.net_income_common))gewinn.set(q.quarter_end,q.net_income_common);
 }
 const qs=(Array.isArray(su.quarters)?su.quarters:[]).filter((q:Row)=>typeof q?.quarter_end==='string'&&Number.isFinite(Date.parse(q.quarter_end))).sort((a:Row,b:Row)=>Date.parse(b.quarter_end)-Date.parse(a.quarter_end)).slice(0,4);
 const KEINE='keine vier Quartale mit bereinigtem und berichtetem EPS';
 if(qs.length<4||qs.some((q:Row)=>!finite(q.eps_actual)))return {grund:KEINE};
 const fehlend=qs.filter((q:Row)=>!(ist.has(q.quarter_end)||gewinn.has(q.quarter_end))).map((q:Row)=>q.quarter_end as string);
 // roic_quartal_eps_v1: genau eine Lücke darf ROIC füllen (Gegenprobe nur am gelieferten Yahoo-EPS).
 let roicQuelle:Row|undefined;
 if(fehlend.length>1)return {grund:KEINE};
 if(fehlend.length===1){
  const r=roicQuartal(s as Row,qi,qs.map((q:Row)=>q.quarter_end),fehlend[0],new Map(ist),now);
  if('grund' in r)return {grund:`${KEINE}; ROIC-Ersatz für ${fehlend[0]} nicht möglich: ${r.grund}`};
  ist.set(fehlend[0],r.eps);roicQuelle=r.quelle;
 }
 const abgeleitet=qs.filter((q:Row)=>!ist.has(q.quarter_end)).map((q:Row)=>q.quarter_end as string);
 if(abgeleitet.length){
  const proben=qs.filter((q:Row)=>ist.has(q.quarter_end)&&gewinn.has(q.quarter_end)).map((q:Row)=>({eps:ist.get(q.quarter_end) as number,gewinn:gewinn.get(q.quarter_end) as number}));
  const az=aktienzahlFuerQuartale(s as Row,qi,qs.map((q:Row)=>q.quarter_end),now,proben);
  if('grund' in az)return {grund:`keine vier Quartale mit bereinigtem und berichtetem EPS; Ableitung aus dem Quartalsgewinn nicht möglich: ${az.grund}`};
  for(const e of abgeleitet)ist.set(e,(gewinn.get(e) as number)/az.aktien);
 }
 if(!age(qs[0].quarter_end,now,QUARTAL_MAX_END_DAYS*DAY))return {grund:'jüngstes Quartal zu alt'};
 const bereinigt=qs.reduce((x:number,q:Row)=>x+q.eps_actual,0),berichtet=qs.reduce((x:number,q:Row)=>x+(ist.get(q.quarter_end) as number),0);
 if(!(bereinigt>0)||!(berichtet>0))return {grund:'Gewinn der letzten vier Quartale ≤ 0'};
 return {verhaeltnis:bereinigt/berichtet,bereinigt,berichtet,quartale:qs.map((q:Row)=>q.quarter_end),abgeleitet,roic:roicQuelle?roicQuelle.quartale:[],...(roicQuelle?{roicQuelle}:{})};
}
const zahl=(x:number,d=2)=>x.toLocaleString('de-DE',{maximumFractionDigits:d,minimumFractionDigits:d});
// quartal_eps_aus_gewinn_v1: Kennzeichnung abgeleiteter Quartale (maschinenlesbar und als Text).
// roic_quartal_eps_v1: Kennzeichnung des ROIC-Quartals (maschinenlesbar mit Herkunft und als Text).
const ableitung=(qb:QuartalsBasis)=>({...(qb.abgeleitet.length?{eps_abgeleitet:{method:QUARTAL_EPS_METHOD,quartale:qb.abgeleitet}}:{}),...(qb.roicQuelle?{eps_roic:qb.roicQuelle}:{})});
const ableitungText=(qb:QuartalsBasis)=>(qb.abgeleitet.length?`. Berichtetes EPS für ${qb.abgeleitet.join(', ')} abgeleitet (Quartalsgewinn ÷ verwässerte Aktienzahl des letzten Jahresabschlusses, ${QUARTAL_EPS_METHOD}), weil die Quelle es nicht liefert`:'')
 +(qb.roicQuelle?`. Berichtetes EPS für ${qb.roic.join(', ')} von ROIC (${ROIC_QUARTAL_METHOD}, Stand ${String(qb.roicQuelle.as_of).slice(0,10)}), weil Yahoo es nicht liefert; Gegenprobe an ${qb.roicQuelle.gegenprobe} übrigen Quartalen höchstens ${Math.round(ROIC_QUARTAL_GEGENPROBE*100)} % Abweichung`:'');
/** Geschäftsjahresende der Schätzung aus dem Abschluss (geschaeftsjahr_abschluss_v1, seit 31.12.2026, P115, Entscheidung des Nutzers;
 *  Pipeline geschaeftsjahr_ersatz.py): nur wenn Yahoo weder das letzte noch das nächste Geschäftsjahresende nennt. Die App prüft erneut:
 *  Stichtag gleich dem Abschluss derselben Datei, Abruf gleich dem der Datei, Abschluss aus diesem Abruf oder in ihm bestätigt, beide
 *  Jahre 1 und 2 Jahre später. Ist das laufende Jahr beendet, braucht es einen Nachweis (vorjahr_beleg),
 *  dass die Quelle noch nicht weitergerückt ist: Vorjahres-Ist auf GJ_VORJAHR_TOLERANZ gleich dem Abschluss, einem Stand bis zum
 *  Jahresende oder einem Stand, in dem Yahoo dieses Jahresende selbst nannte.
 *  Ungültig → Block unbrauchbar mit Grund, Daten entfernt. Blöcke ohne Kennzeichnung bleiben unverändert. */
export const GJ_ERSATZ_METHODE='geschaeftsjahr_abschluss_v1',GJ_VORJAHR_TOLERANZ=0.005;
export function schaetzungGeprueft(s:Row|null|undefined,name:'estimates'|'revenue_estimates',now=Date.now()):Row|null{
 const b=s?.[name],q=b?.geschaeftsjahr_ersatz;
 if(!q)return b??null;
 const a=s!.annual,ende=Date.parse(String(a?.end??'')),p0=b.periods?.['0y'],p1=b.periods?.['+1y'];
 const jahre=(x:unknown,n:number)=>{const t=(Date.parse(String(x))-ende)/DAY;return t>=365*n-1&&t<=365*n+2;};
 const aktuell=typeof s!.retrieved_at==='string'&&q.abruf===s!.retrieved_at&&(s!.annual_retrieved_at===s!.retrieved_at||(s!.annual_bestaetigung?.bestaetigt_am===s!.retrieved_at&&s!.annual_bestaetigung?.stichtag===a?.end));
 let ok=q.methode===GJ_ERSATZ_METHODE&&Number.isFinite(ende)&&a.period_type==='annual'&&q.abschluss_ende===a.end&&aktuell&&jahre(p0?.fiscal_end,1)&&jahre(p1?.fiscal_end,2);
 if(ok&&Date.parse(p0.fiscal_end)<=now-DAY){
  const v=name==='estimates'?p0.year_ago_eps:p0.year_ago_revenue,w=name==='estimates'?a.fields?.eps_trailing:a.fields?.revenue;
  const g=q.vorjahr_beleg,gleich=(x:unknown,y:unknown)=>finite(x)&&finite(y)&&x*y>0&&Math.abs(x-y)<=GJ_VORJAHR_TOLERANZ*Math.max(Math.abs(x),Math.abs(y));
  ok=(b.currency===a.currency&&gleich(v,w))||(gleich(v,g?.wert)&&g.jahresende===p0.fiscal_end&&Number.isFinite(Date.parse(g.stand))
   &&(g.art==='anbieterdatum'||(g.art==='vor_jahresende'&&Date.parse(g.stand)<=Date.parse(g.jahresende))));
 }
 if(ok)return b;
 return {...b,usable:false,reason:'Geschäftsjahresende nennt der Anbieter nicht; Ersatz aus dem Jahresabschluss nicht belegt',geschaeftsjahr_ersatz:null,
  periods:Object.fromEntries(Object.entries(b.periods??{}).map(([k,p])=>[k,{...(p as Row),fiscal_end:null}]))};
}
export function applyForwardEstimate(f:Row,s:Row|null|undefined,now=Date.now(),symbol?:string|null):void{
 delete f.eps_forward_no_profit;delete f.eps_forward_basis;delete f.eps_forward_uebergang;delete f.geschaeftsjahr_ersatz;
 const open=(reason:string)=>{delete f.eps_forward;delete f.eps_forward_estimate;delete f.eps_forward_check;f.eps_forward_source=null;f.eps_forward_method=null;f.eps_forward_status=reason;};
 const e=schaetzungGeprueft(s,'estimates',now);
 if(!s||s.schema!==1||(symbol!=null&&s.symbol!==symbol))return open('Keine Konsensschätzung für diese Notierung');
 if(!e||e.method!==ESTIMATE_SOURCE_METHOD)return open('Konsensschätzung fehlt (noch nicht im geprüften Format)');
 if(!e.usable)return open('Konsensschätzung unvollständig: '+(e.reason??'ohne Grund'));
 if(!age(e.as_of,now,ESTIMATE_MAX_AGE_DAYS*DAY))return open('Konsensschätzung veraltet oder ungültig datiert');
 if(e.geschaeftsjahr_ersatz)f.geschaeftsjahr_ersatz=`Geschäftsjahresende der Schätzung aus dem Jahresabschluss ${e.geschaeftsjahr_ersatz.abschluss_ende} abgeleitet (${GJ_ERSATZ_METHODE}): Yahoo nennt derzeit keines`;
 const p0=e.periods?.['0y'],p1=e.periods?.['+1y'];
 if(!finite(p0?.avg)||!finite(p1?.avg))return open('Konsens für laufendes oder nächstes Geschäftsjahr fehlt');
 if(!(finite(p0.analysts)&&p0.analysts>=FORWARD_MIN_ANALYSTS&&finite(p1.analysts)&&p1.analysts>=FORWARD_MIN_ANALYSTS))return open(`Weniger als ${FORWARD_MIN_ANALYSTS} Analysten je Geschäftsjahr`);
 const end0=Date.parse(p0.fiscal_end),end1=Date.parse(p1.fiscal_end);
 if(!Number.isFinite(end0)||!Number.isFinite(end1)||end1<=end0)return open('Geschäftsjahresende der Schätzung fehlt');
 const uebergang=end0<=now,seitEnde=Math.floor((now-end0)/DAY);
 if(uebergang){
  if(seitEnde>UEBERGANG_MAX_TAGE)return open(`Laufendes Geschäftsjahr seit mehr als ${UEBERGANG_MAX_TAGE} Tagen abgelaufen, Konsens noch nicht fortgeschrieben`);
  if(end1<=now||end1-end0<VORJAHR_TAGE_MIN*DAY||end1-end0>VORJAHR_TAGE_MAX*DAY)return open('Laufendes Geschäftsjahr abgelaufen, Folgejahr der Schätzung nicht eindeutig');
  if(konsensFortgeschrieben(s,p0,end0))return open('Laufendes Geschäftsjahr abgelaufen; Konsens offenbar schon fortgeschrieben, Geschäftsjahresende der Quelle aber nicht');
 }
 const w0=Math.max(0,Math.min(1,(end0-now)/(365*DAY)));
 const ntm=w0*p0.avg+(1-w0)*p1.avg;
 const b=s.share_basis;
 if(b?.kind==='ADR'&&sharesPerUnit(b)!==1)return open('ADR: Aktienbasis der Konsensschätzung ungeklärt');
 let scale=unitRate(e.currency,f.currency);
 if(scale===null){
  const fx=s.fx,base=['GBp','GBX'].includes(f.currency)?'GBP':f.currency;
  if(!fx||fx.base!=='EUR'||!age(fx.observed_at,now,7*DAY)||fx.source_url!=='https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml')return open(`Schätzung in ${e.currency}, Notierung in ${f.currency}: kein aktueller EZB-Kurs`);
  const from=fx.rates?.[e.currency],to=fx.rates?.[base];
  if(!finite(from)||from<=0||!finite(to)||to<=0)return open(`Schätzung in ${e.currency}, Notierung in ${f.currency}: Kurs fehlt`);
  scale=to/from*(base===f.currency?1:100);
 }
 const value=ntm*scale,t=f.eps_trailing;
 // Seit 17.11.2026 vor der EPS-Prüfung: Ein geprüfter Konsens ohne erwarteten Gewinn ist eine Aussage für sich
 // (value-inputs.ts: schlechteste Note für Forward-KGV und PEG), auch wenn das berichtete EPS ≤ 0 ist.
 if(!(value>0)){open('Konsens erwartet keinen Gewinn');f.eps_forward_no_profit=true;return;}
 if(!(finite(t)&&t>0))return open('Prognose nicht prüfbar: berichtetes EPS fehlt oder ≤ 0');
 // Seit 16.11.2026 (Entscheidung des Nutzers): über Faktor 2 gültig, wenn das Vorjahres-Ist der Analysten zum berichteten
 // EPS passt (± FORWARD_BASIS_TOLERANCE, gleiche Gewinnbasis, nicht bereinigt) und der Konsens höchstens
 // FORWARD_MAX_GROWTH-mal so hoch ist (Micron: Ist 75,52 zu 74,33 berichtet, Konsens 182 = ×2,4).
 // Im Übergang zählt das Vorjahres-Ist nicht mehr, sobald der Abschluss des abgelaufenen Jahres übernommen ist (dann zwei Jahre Abstand).
 const yaPasst=!uebergang||!(Math.abs(Date.parse(f.supplement_annual_end)-end0)<=UEBERGANG_STICHTAG_TAGE*DAY);
 const ya=yaPasst&&finite(p0.year_ago_eps)&&p0.year_ago_eps>0?p0.year_ago_eps*scale:null;
 let check='faktor_2';
 if(Math.max(value/t,t/value)>FORWARD_MAX_FACTOR){
  const sameBasis=ya!==null&&Math.max(ya/t,t/ya)<=1+FORWARD_BASIS_TOLERANCE;
  if(sameBasis){
   if(Math.max(value/ya!,ya!/value)>FORWARD_MAX_GROWTH)return open(`Konsens mehr als das ${FORWARD_MAX_GROWTH}-Fache des Vorjahres-Ist (gleiche Gewinnbasis); als Prognose nicht übernommen`);
   check='gleiche_basis_bis_3fach';
  }else{
   if(yaPasst&&scale!==1&&finite(p0.year_ago_eps)&&p0.year_ago_eps>0){
    const roh=p0.year_ago_eps/t,um=p0.year_ago_eps*scale/t,ab=(x:number)=>Math.max(x,1/x);
    if(ab(roh)*KONSENS_WAEHRUNG_FAKTOR<ab(um))return open(`Konsenswährung vermutlich falsch gekennzeichnet: als ${e.currency} gemeldet, das Vorjahres-Ist passt aber ohne Umrechnung zum berichteten EPS in ${f.currency} (×${zahl(roh)} statt ×${zahl(um)} nach Umrechnung); Prognose offen, bis die Währung belegt ist`);
   }
   // Seit 14.12.2026 (konsens_quartalsbasis_v1): gültig, wenn die letzten vier Quartale bereinigt und berichtet dieselbe Basis zeigen.
   const qb=quartalsBasis(s,now),basis='Konsens weicht mehr als Faktor '+FORWARD_MAX_FACTOR+' vom berichteten EPS ab, und das Vorjahres-Ist der Analysten passt nicht zum berichteten EPS';
   if('grund' in qb)return open(`${basis}; Gewinnbasis der letzten vier Quartale nicht prüfbar (${qb.grund})`);
   if(Math.max(qb.verhaeltnis,1/qb.verhaeltnis)>QUARTAL_BASIS_MAX)return open(`${basis}; auch in den letzten vier Quartalen liegt der bereinigte Gewinn beim ${zahl(qb.verhaeltnis)}-Fachen des berichteten (dauerhaft bereinigte Gewinnbasis)`);
   // Konsens gegen das bereinigte Ist der letzten vier Quartale (gleiche Quelle und Währung wie die Schätzung).
   if(Math.max(ntm/qb.bereinigt,qb.bereinigt/ntm)>FORWARD_MAX_GROWTH)return open(`${basis}; Konsens mehr als das ${FORWARD_MAX_GROWTH}-Fache des bereinigten Ist der letzten vier Quartale`);
   check='quartale_gleiche_basis';
   f.eps_forward_basis={method:QUARTAL_BASIS_METHOD,verhaeltnis:qb.verhaeltnis,quartale:qb.quartale,scoreContribution:0,...ableitung(qb),
    hinweis:`Prognose trotz Abweichung über Faktor ${FORWARD_MAX_FACTOR} zum Jahres-EPS übernommen: In den letzten vier Quartalen (bis ${qb.quartale[0]}) liegen bereinigter und berichteter Gewinn gleichauf (×${zahl(qb.verhaeltnis)}); die Abweichung im Geschäftsjahr gilt als Einmaleffekt`+ableitungText(qb)};
  }
 }
 if(check!=='quartale_gleiche_basis'){
  // Hinweis bei gültiger Prognose, wenn die Analysten dauerhaft auf bereinigter Basis rechnen (nur Anzeige).
  const qb=quartalsBasis(s,now);
  if(!('grund' in qb)&&qb.verhaeltnis>QUARTAL_BASIS_MAX)f.eps_forward_basis={method:QUARTAL_BASIS_METHOD,verhaeltnis:qb.verhaeltnis,quartale:qb.quartale,scoreContribution:0,...ableitung(qb),
   hinweis:`Bereinigte Gewinnbasis: In den letzten vier Quartalen (bis ${qb.quartale[0]}) liegt das Analysten-Ist beim ${zahl(qb.verhaeltnis)}-Fachen des berichteten Gewinns. Forward-KGV und PEG wirken dadurch günstiger als der berichtete Gewinn; zählt nicht in die Bewertung`+ableitungText(qb)};
 }
 f.eps_forward=value;f.eps_forward_method=FORWARD_METHOD;f.eps_forward_status=null;f.eps_forward_check=check;
 // Bereinigtes Ist ÷ berichtetes EPS (sondereffekt_vorjahr_v1, P51): einheitenfrei, nur wenn das Vorjahr der Schätzung nachweislich der
 // übernommene Jahresabschluss ist (laufendes Jahr endet VORJAHR_TAGE_MIN bis _MAX Tage später). Genutzt in valuation.ts epsBasis.
 const vorjahrTage=(Date.parse(p0.fiscal_end)-Date.parse(f.supplement_annual_end))/86400000;
 const istVerhaeltnis=ya!==null&&f.annual_supplement_applied===true&&vorjahrTage>=VORJAHR_TAGE_MIN&&vorjahrTage<=VORJAHR_TAGE_MAX?ya/t:null;
 f.eps_forward_estimate={check,year_ago_eps:ya,ist_verhaeltnis:istVerhaeltnis,ist_periode:istVerhaeltnis===null?null:f.supplement_annual_end,weight_0y:Math.round(w0*1000)/1000,avg_0y:p0.avg,avg_1y:p1.avg,analysts_0y:p0.analysts,analysts_1y:p1.analysts,currency:e.currency,as_of:e.as_of,fiscal_end_0y:p0.fiscal_end,fiscal_end_1y:p1.fiscal_end,
  // Ende der zwölf Monate, für die die Prognose gilt (P92): gewichtetes Mittel beider Geschäftsjahresenden.
  ziel_ende:new Date(w0*end0+(1-w0)*end1).toISOString().slice(0,10),source_url:e.source_url};
 if(uebergang)f.eps_forward_uebergang={method:UEBERGANG_METHOD,fiscal_end_0y:p0.fiscal_end,fiscal_end_1y:p1.fiscal_end,tage:seitEnde,max_tage:UEBERGANG_MAX_TAGE,scoreContribution:0,
  hinweis:`Übergang nach dem Jahresende: Das Geschäftsjahr bis ${String(p0.fiscal_end).slice(0,10)} ist abgelaufen, die Quelle führt es noch als laufendes. Bis zur Umstellung, höchstens ${UEBERGANG_MAX_TAGE} Tage, zählt als Prognose allein die Schätzung für das Folgejahr`};
 f.eps_forward_source=`Analystenkonsens ${uebergang?`für das Geschäftsjahr bis ${String(p1.fiscal_end).slice(0,10)}`:'12 Monate'} (${e.source}; ${uebergang?'abgelaufenes Jahr zählt nicht':`${Math.round(w0*100)} % laufendes, ${100-Math.round(w0*100)} % nächstes Geschäftsjahr`}; ${p0.analysts}/${p1.analysts} Analysten; Stand ${String(e.as_of).slice(0,10)}`+(check==='faktor_2'?')':check==='quartale_gleiche_basis'?`; über Faktor 2 zum Jahres-EPS, letzte vier Quartale gleiche Gewinnbasis, höchstens ×${FORWARD_MAX_GROWTH} des Quartals-Ist)`:`; über Faktor 2 zum berichteten EPS, gleiche Gewinnbasis wie das Vorjahres-Ist, höchstens ×${FORWARD_MAX_GROWTH})`);
}

// Analystenempfehlungen (seit 17.11.2026, Entscheidung des Nutzers): einzige Quelle für App und Screener ist der
// Yahoo-Empfehlungstrend des laufenden Monats aus der geprüften Ergänzungsdatei derselben Notierung. Vorher nahm die App
// Finnhub, der Screener (ohne Finnhub-Schlüssel in GitHub) Yahoo; das Analystenvotum fehlte im Abgleich bei 50/50 Titeln.
// Ersetzt mitgelieferte Werte; ohne gültigen, höchstens ANALYST_MAX_AGE_DAYS alten Block bleibt das Votum offen.
export const ANALYST_SOURCE_METHOD='yahoo_recommendations_0m_v1', ANALYST_MAX_AGE_DAYS=7;
export function applyAnalystRatings(f:Row,s:Row|null|undefined,now=Date.now(),symbol?:string|null):void{
 const open=(reason:string)=>{delete f.analyst_buy;delete f.analyst_hold;delete f.analyst_sell;f.analyst_source=null;f.analyst_method=null;f.analyst_status=reason;};
 const a=s?.analysts;
 if(!s||s.schema!==1||(symbol!=null&&s.symbol!==symbol))return open('Keine Analystenempfehlungen für diese Notierung');
 if(!a||a.method!==ANALYST_SOURCE_METHOD)return open('Analystenempfehlungen fehlen (noch nicht im geprüften Format)');
 if(!a.usable)return open('Analystenempfehlungen unvollständig: '+(a.reason??'ohne Grund'));
 if(!age(a.as_of,now,ANALYST_MAX_AGE_DAYS*DAY))return open('Analystenempfehlungen veraltet oder ungültig datiert');
 const n=['strong_buy','buy','hold','sell','strong_sell'].map(k=>a[k]);
 if(!n.every(x=>finite(x)&&x>=0&&Number.isInteger(x)))return open('Empfehlungszahlen ungültig');
 const [sb,b,h,se,ss]=n as number[];
 if(sb+b+h+se+ss===0)return open('Keine Analystenempfehlungen');
 f.analyst_buy=sb+b;f.analyst_hold=h;f.analyst_sell=se+ss;f.analyst_method=ANALYST_SOURCE_METHOD;f.analyst_status=null;
 f.analyst_source=`${a.source}, laufender Monat, Stand ${String(a.as_of).slice(0,10)}: ${sb+b} Kauf, ${h} Halten, ${se+ss} Verkauf`;
}

// Gewinnüberraschungen (seit 17.11.2026, Entscheidung des Nutzers): einzige Quelle für App und Screener ist Yahoos
// earnings_history aus der geprüften Ergänzungsdatei derselben Notierung (Prozent, von der Pipeline aus Ist und
// Schätzung gerechnet). Vorher nahm die App Finnhub, der Screener hatte keine. Genutzt im 12M-Kursziel (±2 % aufs EPS)
// und im Katalysator. Ohne gültigen Block bleiben die Felder offen.
export const SURPRISE_SOURCE_METHOD='yahoo_earnings_history_v1', SURPRISE_MAX_AGE_DAYS=7, SURPRISE_MAX_QUARTER_AGE_DAYS=200, SURPRISE_MIN_QUARTERS=2;
export function applyEarningsSurprises(f:Row,s:Row|null|undefined,now=Date.now(),symbol?:string|null):void{
 const open=(reason:string)=>{delete f.surprise_median;delete f.surprise_beat_quote;delete f.surprise_n;f.surprise_source=null;f.surprise_method=null;f.surprise_status=reason;};
 const b=s?.surprises;
 if(!s||s.schema!==1||(symbol!=null&&s.symbol!==symbol))return open('Keine Gewinnüberraschungen für diese Notierung');
 if(!b||b.method!==SURPRISE_SOURCE_METHOD)return open('Gewinnüberraschungen fehlen (noch nicht im geprüften Format)');
 if(!b.usable)return open('Gewinnüberraschungen unvollständig: '+(b.reason??'ohne Grund'));
 if(!age(b.as_of,now,SURPRISE_MAX_AGE_DAYS*DAY))return open('Gewinnüberraschungen veraltet oder ungültig datiert');
 const q=(Array.isArray(b.quarters)?b.quarters:[]).filter((x:Row)=>x&&typeof x.quarter_end==='string'&&Number.isFinite(Date.parse(x.quarter_end))&&finite(x.surprise_pct))
  .sort((x:Row,y:Row)=>String(y.quarter_end).localeCompare(String(x.quarter_end))).slice(0,8);
 if(q.length<SURPRISE_MIN_QUARTERS)return open(`Weniger als ${SURPRISE_MIN_QUARTERS} Quartale mit Überraschung`);
 const newest=Date.parse(q[0].quarter_end);
 if(newest>now||now-newest>SURPRISE_MAX_QUARTER_AGE_DAYS*DAY)return open('Jüngstes Quartal zu alt oder in der Zukunft');
 const sp:number[]=q.map((x:Row)=>x.surprise_pct as number),sorted=[...sp].sort((a,c)=>a-c);
 f.surprise_median=sorted[Math.floor(sorted.length/2)];f.surprise_beat_quote=sp.filter((x:number)=>x>0).length/sp.length;f.surprise_n=sp.length;
 f.surprise_method=SURPRISE_SOURCE_METHOD;f.surprise_status=null;
 f.surprise_source=`${b.source}, ${sp.length} Quartale bis ${q[0].quarter_end}, Stand ${String(b.as_of).slice(0,10)}`;
}

/**
 * Operating-Leasing (us_operating_lease_v1, seit 23.11.2026, Entscheidung des Nutzers nach Messung):
 * Unter US-GAAP mindert die Miete bereits Cashflow und EBITDA; enthält „Total Debt“ die Leasingverbindlichkeit zusätzlich,
 * zählt sie in DCF, EPV und EV/EBITDA doppelt. Nur wenn die Pipeline „enthalten“ belegt und alles zum übernommenen
 * Jahresabschluss passt (Stichtag, USD ohne Umrechnung, gleiche Gesamtschulden ±0,1 %, Leasing > 0 und höchstens die Gesamtschulden;
 * seit 24.11.2026 auch gleich, z. B. Chipotle ohne Finanzschulden: 5,08 von 5,08 Mrd $ sind Leasing),
 * rechnet die Bewertung mit Nettoschulden ohne Leasing. Nettoschulden/EBITDA (Bilanz, Risiko) behält das Leasing;
 * net_debt_mit_leasing trägt den ursprünglichen Wert für den Risikoscore. Sonst bleibt alles wie bisher.
 */
export const LEASE_METHOD='us_operating_lease_v2';
/** v2 seit 01.12.2026 (Entscheidung des Nutzers nach Messung): Finanzschulden zuerst aus den Bilanzposten inklusive
 *  Finanzierungsleasing; die Pipeline schreibt die alte Abgrenzung als finanzschulden_ohne_finanzleasing mit. Ordnet die alte
 *  Abgrenzung eindeutig „nicht enthalten“ ein, gilt das Leasing nicht als enthalten (Widerspruch bleibt offen).
 *  v1-Dateien gelten bis zum nächsten Pipeline-Lauf weiter nach den v1-Regeln. */
export const LEASE_METHODS=['us_operating_lease_v1','us_operating_lease_v2'];
/** Einordnung wie operating_lease.einordnung in der Pipeline. */
export function leaseEinordnung(td:number,schulden:number,lw:number):'enthalten'|'nicht_enthalten'|'offen'{
 if(!finite(td)||!finite(schulden)||!finite(lw)||lw<=0)return 'offen';
 const mit=Math.abs(td-schulden-lw),ohne=Math.abs(td-schulden);
 if(Math.min(mit,ohne)>LEASE_ERKLAER_ANTEIL*lw)return 'offen';
 return mit<ohne?'enthalten':'nicht_enthalten';
}
/** Seit 28.11.2026 (Entscheidung des Nutzers): Der ungeklärte Rest der Gesamtschulden darf höchstens halb so groß sein wie das
 *  Leasing (Pipeline: operating_lease.ERKLAER_ANTEIL). Vorher genügte „näher an“ (Invesco: Rest 7,55 Mrd bei 0,41 Mrd Leasing). */
export const LEASE_ERKLAER_ANTEIL=0.5;
export function applyOperatingLease(f:Row,s:Row,a:Row,fields:Row,annualScale:number,now=Date.now()):void{
 const l=s?.operating_lease;
 if(!l||!LEASE_METHODS.includes(l.method))return;
 const alt=l.method==='us_operating_lease_v2'?l.finanzschulden_ohne_finanzleasing:null;
 const td=fields.total_debt,lw=l.operating_lease_liability?.wert;
 const grund=l.einordnung!=='enthalten'?null
  :annualScale!==1||a.currency!=='USD'||l.currency!=='USD'?'Abschluss nicht in USD ohne Umrechnung'
  :l.end!==a.end?'Stichtag des Leasings passt nicht zum Jahresabschluss'
  :!finite(td)||!finite(l.total_debt)||Math.abs(l.total_debt-td)>Math.max(Math.abs(td),1)*0.001?'Gesamtschulden passen nicht zur Leasingprüfung'
  :!finite(lw)||lw<=0||lw>td*1.001?'Leasingbetrag außerhalb des Bereichs'
  :!finite(l.finanzschulden_sec?.wert)||l.finanzschulden_sec.wert<0||Math.abs(td-l.finanzschulden_sec.wert-lw)>LEASE_ERKLAER_ANTEIL*lw?'Gesamtschulden durch Finanzschulden und Leasing nicht erklärt'
  :alt!=null&&(!finite(alt.wert)||alt.wert<0||leaseEinordnung(td,alt.wert,lw)==='nicht_enthalten')?'Finanzschulden mit und ohne Finanzierungsleasing führen zu verschiedenen Einordnungen'
  :typeof l.source_url!=='string'||!/^https:\/\/data\.sec\.gov\//.test(l.source_url)||typeof l.sha256!=='string'||!/^[0-9a-f]{64}$/.test(l.sha256)?'Herkunft der Leasingangabe fehlt'
  :!finite(f.net_debt)?'Nettoschulden fehlen':'';
 if(grund===null)return;
 if(grund){f.leasing_status=`Operating-Leasing nicht herausgerechnet: ${grund}.`;return;}
 f.net_debt_mit_leasing=f.net_debt;
 f.net_debt=f.net_debt-lw;
 f.leasing_bereinigt={method:l.method,betrag:lw,tag:l.operating_lease_liability.tag,accession:l.operating_lease_liability.accession??null,end:l.end,source_url:l.source_url,sha256:l.sha256};
 f.leasing_status=`Bewertung ohne Operating-Leasing (${(lw/1e9).toLocaleString('de-DE',{maximumFractionDigits:2})} Mrd USD, SEC 10-K zum ${l.end}): Die Miete mindert unter US-GAAP bereits Cashflow und EBITDA. Nettoschulden/EBITDA und Risikoscore enthalten das Leasing weiter.`;
 f.supplement_status+=' · '+f.leasing_status;
}

/** Finanzlage-Kennzahlen aus einem Jahresabschluss. Nur Verhältnisse; fehlt ein Posten oder ist ein Nenner ≤ 0, bleibt die
 *  Kennzahl weg (kein Platzhalter). Zinsdeckung und Eigenkapitalquote seit 29.11.2026 neu (nur Finanzlage-Anzeige). */
export const FINANZLAGE_ABSCHLUSS_METHOD='finanzlage_abschluss_v1', ROIC_STEUERFAKTOR=0.79;
export function finanzlageAusAbschluss(x:Row):Record<string,number>{
 const v=(k:string)=>finite(x?.[k])?x[k] as number:null,fl:Record<string,number>={};
 const rev=v('revenue'),ni=v('net_income'),ebit=v('ebit'),ebitda=v('ebitda'),ek=v('equity'),ta=v('total_assets'),tl=v('total_liabilities'),td=v('total_debt'),ocf=v('operating_cashflow'),zins=v('interest_expense');
 if(ni!==null&&rev!==null&&rev>0)fl.profit_margin=ni/rev;
 if(ebitda!==null&&rev!==null&&rev>0)fl.ebitda_margin=ebitda/rev;
 if(ebit!==null&&ek!==null&&td!==null&&ek+td>0)fl.roic=ebit*ROIC_STEUERFAKTOR/(ek+td);
 if(td!==null&&ek!==null&&ek>0)fl.debt_to_equity=td/ek;
 if(td!==null&&ta!==null&&ta>0)fl.debt_to_capital=td/ta;
 if(td!==null&&ebit!==null&&ebit>0)fl.debt_to_ebit=td/ebit;
 if(ocf!==null&&tl!==null&&tl>0)fl.cf_to_liab=ocf/tl;
 if(ebit!==null&&zins!==null&&zins>0)fl.zinsdeckung=ebit/zins;
 if(ek!==null&&ta!==null&&ta>0)fl.eigenkapitalquote=ek/ta;
 return fl;
}

/**
 * EBITDA offen bei Abschreibung auf eine aufgegebene Sparte (ebitda_sparte_v1, seit 23.12.2026, P50, Entscheidung des Nutzers).
 * Die Anbieter rechnen EBITDA = operativer Gewinn (nur fortgeführt) + alle Abschreibungen (auch auf die verkaufte Sparte). Das EBITDA ist
 * dann zu hoch (DSM-Firmenich 2025: 3.849 statt berichtet 1.772 Mio. EUR). Nachweis nur, wenn alle drei Punkte zutreffen:
 * – Verlust aufgegebener Bereiche ≥ SPARTE_VERLUST_MIN des Umsatzes im jüngsten Jahr,
 * – Abschreibungsanteil steigt um ≥ SPARTE_DA_PLUS und auf ≥ SPARTE_DA_FAKTOR × Vorjahr,
 * – die operative Marge fällt um weniger als die Hälfte dieses Anstiegs. Steht die Abschreibung im operativen Gewinn (K+S, Sobi), ist
 *   die Rückrechnung richtig und das EBITDA bleibt.
 */
export const EBITDA_SPARTE_METHOD='ebitda_sparte_v1', SPARTE_VERLUST_MIN=0.05, SPARTE_DA_PLUS=0.05, SPARTE_DA_FAKTOR=1.5;
export function ebitdaSpartePruefen(f:Row):void{
 const h=[...(Array.isArray(f.phase_history)?f.phase_history:[])].sort((a:Row,b:Row)=>a.year-b.year),n=h[h.length-1],v=h[h.length-2];
 if(!n||!v||n.year!==v.year+1||!finite(f.ebitda)||![n.discontinued,n.revenue,n.daShare,v.daShare,n.operatingMargin,v.operatingMargin].every(finite)||n.revenue<=0||v.daShare<=0)return;
 const verlust=-n.discontinued/n.revenue,plus=n.daShare-v.daShare;
 if(verlust<SPARTE_VERLUST_MIN||plus<SPARTE_DA_PLUS||n.daShare<SPARTE_DA_FAKTOR*v.daShare||v.operatingMargin-n.operatingMargin>=plus/2)return;
 const pct=(x:number)=>(x*100).toFixed(1).replace('.',',')+' %';
 f.ebitda_offen={methode:EBITDA_SPARTE_METHOD,jahr:n.year,ebitda_quelle:f.ebitda,verlust_anteil:verlust,da_anteil:n.daShare,da_anteil_vorjahr:v.daShare,
  grund:`EBITDA ${n.year} enthält vermutlich eine Abschreibung auf eine aufgegebene Sparte (Abschreibungen ${pct(v.daShare)} → ${pct(n.daShare)} vom Umsatz, Verlust der Sparte ${pct(verlust)})`};
 for(const k of ['ebitda','ev_ebitda','net_debt_ebitda','ebitda_margin'])f[k]=null;
 // Seit 23.12.2026 (P53) auch die Anbieterzeile des Risikoscores und des Belastungstests.
 if(f.risk_financial&&finite(f.risk_financial.ebitda))f.risk_financial={...f.risk_financial,ebitda:null};
}
