/**
 * EBITDA operativ gerechnet (ebitda_operativ_v1, seit 25.12.2026, P71, Entscheidung des Nutzers).
 * ROIC leitet das EBITDA bei einem Teil der Titel aus dem Ergebnis vor Steuern ab; Wertminderungen und andere Einmalposten sind dann
 * abgezogen (Hasbro 2025: 182 statt 1.229 Mio. USD, Wertminderung 1.022). Eindeutig falsch als operative Größe ist der Wert, wenn er
 * unter dem operativen Ergebnis derselben ROIC-Zeile liegt. Nur dann gilt: operatives Ergebnis + Abschreibungen, beides von ROIC,
 * gleicher Stichtag, gleiche Währung. Das EBIT folgt derselben Quelle, sonst wäre der Abstand EBITDA − EBIT keine Abschreibung.
 * Die Margenreihe der Zyklusmitte wird für dieselben Jahre gleich gerechnet, soweit ROIC die Zeilen liefert (3 Jahre).
 * Identische Kopie unter ValueApp/value_radar/risk_precompute/src/lib.
 */
type Row=Record<string,any>;
export const EBITDA_OPERATIV_METHODE='ebitda_operativ_v1',EBITDA_OPERATIV_TOLERANZ=0.001;
const num=(v:unknown):number|null=>typeof v==='number'&&Number.isFinite(v)?v:null;
const tag=(v:unknown):string|null=>/^\d{4}-\d{2}-\d{2}/.test(String(v??''))?String(v).slice(0,10):null;
const waehrung=(z:Row):string|null=>{const w=z.currency??z.reporting_currency;return typeof w==='string'&&w?w:null;};
const zeilen=(x:unknown):Row[]=>{const d=Array.isArray(x)?x:(x as Row|null)?.data??(x as Row|null)?.results??(x as Row|null)?.rows;return Array.isArray(d)?d.filter(z=>z&&typeof z==='object'&&(z.period_type===undefined||z.period_type===null||z.period_type==='annual')):[];};
export type OperativJahr={jahr:number;ende:string;waehrung:string;umsatz:number;ebit:number;abschreibung:number;ebitda_quelle:number|null;wertminderung:number|null};
/** Geschäftsjahre mit operativem Ergebnis und Abschreibungen aus Zeilen mit gleichem Stichtag und gleicher Währung. */
export function operativReihe(income:unknown,cashflow:unknown):OperativJahr[]{
 const cf=zeilen(cashflow),out:OperativJahr[]=[];
 for(const i of zeilen(income)){
  const ende=tag(i.period_end_date),w=waehrung(i),jahr=num(Number(i.fiscal_year)),c=ende&&w?cf.find(z=>tag(z.period_end_date)===ende&&waehrung(z)===w):undefined;
  const umsatz=num(i.is_sales_revenue_turnover)??num(i.is_sales_and_services_revenues),ebit=num(i.is_oper_income),abschreibung=num(c?.cf_depr_amort);
  // Ohne ausgewiesene Abschreibung bleibt der Quellenwert; über 100 % vom Umsatz ist ein Einheitenfehler.
  if(!ende||!w||!jahr||!c||umsatz===null||umsatz<=0||ebit===null||abschreibung===null||abschreibung<=0||Math.abs(ebit+abschreibung)>umsatz||out.some(z=>z.jahr===jahr))continue;
  out.push({jahr,ende,waehrung:w,umsatz,ebit,abschreibung,ebitda_quelle:num(i.ebitda),wertminderung:num(c.cf_asset_impairment_charge)});
 }
 return out;
}
const unterEbit=(ebitda:number|null,ebit:number)=>ebitda!==null&&ebitda<ebit-Math.abs(ebit)*EBITDA_OPERATIV_TOLERANZ;
export type EbitdaOperativ={methode:typeof EBITDA_OPERATIV_METHODE;ende:string;waehrung:string;ebitda:number;ebit:number;ebitda_quelle:number;wertminderung:number|null;
 /** Geschäftsjahre der Reihe, in denen der Quellenwert ebenfalls unter dem operativen Ergebnis liegt (mit dem jüngsten). */ betroffen:number;geprueft:number;margen:Record<string,number>};
/** Prüft die ROIC-Zeile (risk_financial) gegen die Reihe; null, wenn der Quellenwert plausibel oder nichts Vergleichbares da ist. */
export function ebitdaOperativ(rf:Row|null|undefined,reihe:unknown):EbitdaOperativ|null{
 const xs=Array.isArray(reihe)?reihe as OperativJahr[]:[],q=num(rf?.ebitda),z=xs.find(x=>x.ende===tag(rf?.asof)&&x.waehrung===rf?.currency);
 if(!z||q===null||!unterEbit(q,z.ebit))return null;
 const gleich=xs.filter(x=>x.waehrung===z.waehrung&&x.ende<=z.ende);
 return {methode:EBITDA_OPERATIV_METHODE,ende:z.ende,waehrung:z.waehrung,ebitda:z.ebit+z.abschreibung,ebit:z.ebit,ebitda_quelle:q,wertminderung:z.wertminderung,
  betroffen:gleich.filter(x=>unterEbit(x===z?q:x.ebitda_quelle,x.ebit)).length,geprueft:gleich.length,
  margen:Object.fromEntries(gleich.map(x=>[x.jahr,Math.round((x.ebit+x.abschreibung)/x.umsatz*1e6)/1e6]))};
}
/** Vor applySupplement: setzt EBITDA, EBIT und ihre Margen der ROIC-Zeile. risk_financial.ebitda bleibt der
 *  Quellenwert; die Angaben daneben braucht der Risikoscore (ebitdaRisiko). */
export function ebitdaOperativVorbereiten(f:Row):void{
 const o=ebitdaOperativ(f.risk_financial,f.ebitda_operativ_reihe);
 delete f.ebitda_operativ;
 if(!o){if(f.risk_financial?.ebitda_operativ){f.risk_financial={...f.risk_financial};delete f.risk_financial.ebitda_operativ;}return;}
 f.ebitda_operativ=o;f.risk_financial={...f.risk_financial,ebitda_operativ:o};
 // Im Scanner kann f.ebitda von Yahoo stammen; ersetzt wird nur der Wert derselben ROIC-Zeile.
 const e=num(f.ebitda);if(e===null||Math.abs(e-o.ebitda_quelle)>0.01*Math.abs(o.ebitda_quelle))return;
 const umsatz=num(f.revenue);
 f.ebitda=o.ebitda;f.ebit=o.ebit;
 if(umsatz&&umsatz>0){f.operating_margin=o.ebit/umsatz;f.ebitda_margin=o.ebitda/umsatz;}
 delete f.ev_ebitda;delete f.net_debt_ebitda;
 if(num(f.net_debt)!==null&&f.ebitda>0)f.net_debt_ebitda=f.net_debt/f.ebitda;
}
/** Nach applySupplement: ohne EBITDA (z. B. Nettoschulden offen, vertauschte Jahre) keine Kennzeichnung.
 *  Margenreihe der Zyklusmitte für dieselben Jahre gleich rechnen (Kopie, Eingabe bleibt unverändert). Ältere Jahre bleiben wie geliefert. */
export function zyklusReiheOperativ(f:Row):void{
 zyklusReiheBericht(f);
 if(num(f.ebitda)===null)delete f.ebitda_operativ;
 const o=f.ebitda_operativ as EbitdaOperativ|undefined,c=f._cyclicality,rows=c?.history?.rows;
 if(!Array.isArray(rows))return;
 if(o?.methode!==EBITDA_OPERATIV_METHODE){zyklusVorjahreOperativ(f,rows);return;}
 f._cyclicality={...c,history:{...c.history,rows:rows.map((r:Row)=>{const m=o.margen[String(r?.year)];
  return num(m)===null||num(r.ebitda_margin)===null?r:{...r,ebitda_margin:m,ebitda:num(r.revenue)===null?r.ebitda:m*r.revenue};})}};
}
/**
 * EBITDA für Risikoscore und Belastungstest (ebitda_risiko_v1, seit 25.12.2026, P74, Konstrukt 0.20, Entscheidung des Nutzers).
 * Ein betroffenes Geschäftsjahr: operativ wie in der Bewertung. Zwei oder drei: nur die Wertminderung kommt zurück (kein Geldabfluss),
 * höchstens bis zum operativen Wert; wiederkehrende Kosten für Umbau oder Rechtsstreit zählen weiter als Risiko.
 * Prüft beim Lesen erneut: Methode, Zahlen, Reihenfolge der Werte, Zahl der Jahre, Alter; sonst null und damit der Quellenwert.
 */
export const EBITDA_RISIKO_METHODE='ebitda_risiko_v1',EBITDA_RISIKO_MAX_TAGE=550;
export type EbitdaRisiko={methode:typeof EBITDA_RISIKO_METHODE;basis:'operativ'|'wertminderung'|'quelle';ebitda:number;marge:number|null;hinweis:string};
export function ebitdaRisiko(x:unknown,now=Date.now()):EbitdaRisiko|null{
 const o=x as EbitdaOperativ|null|undefined;if(o?.methode!==EBITDA_OPERATIV_METHODE)return null;
 const op=num(o.ebitda),q=num(o.ebitda_quelle),n=num(o.betroffen),g=num(o.geprueft),ende=tag(o.ende),alter=(now-Date.parse(String(ende)))/86400000;
 if(op===null||q===null||q>=op||n===null||g===null||!Number.isInteger(n)||!Number.isInteger(g)||n<1||n>g||!ende||!(alter>=0&&alter<=EBITDA_RISIKO_MAX_TAGE))return null;
 const w=num(o.wertminderung),basis=n===1?'operativ':w!==null&&w>0?'wertminderung':'quelle',ebitda=basis==='operativ'?op:basis==='wertminderung'?Math.min(op,q+w!):q;
 // Marge des Abschlussjahres, auf denselben Umsatz gerechnet. Ohne operatives EBITDA über null kein Umsatz ableitbar.
 const m=num(o.margen?.[Object.keys(o.margen??{}).sort().at(-1)??'']),marge=basis==='quelle'||m===null||m<=0||m>1||op<=0?null:m*ebitda/op;
 const jahre=`${n} von ${g} geprüften Jahren`;
 const hinweis=basis==='operativ'?`EBITDA ohne Einmalposten gerechnet (betroffen ist nur der Abschluss ${ende}, geprüfte Jahre: ${g}).`
  :basis==='wertminderung'?`Einmalposten in ${jahre}: Nur die Wertminderung ist herausgerechnet, übrige Kosten zählen weiter als Risiko. Auch wiederholte Wertminderungen können ein Warnzeichen sein.`
  :`Einmalposten in ${jahre} zählen weiter als Risiko; das EBITDA der Quelle bleibt.`;
 return {methode:EBITDA_RISIKO_METHODE,basis,ebitda,marge,hinweis};
}
/** Für risk_financial: nur, wenn die Angaben zu genau dieser Zeile gehören (Stichtag, Währung, Quellenwert). */
export function ebitdaRisikoZeile(rf:Row|null|undefined,now=Date.now()):EbitdaRisiko|null{
 const o=rf?.ebitda_operativ as EbitdaOperativ|undefined,q=num(rf?.ebitda);
 return o&&q!==null&&q===o.ebitda_quelle&&tag(rf?.asof)===o.ende&&rf?.currency===o.waehrung?ebitdaRisiko(o,now):null;
}
/**
 * Fehlendes ältestes Jahr der Zyklusreihe aus dem Originalbericht anhängen (jahr_bericht_v1, seit 30.12.2026). Nur wenn die
 * lückenlose Reihe weniger als fünf Jahre hat, das Jahr direkt davor liegt, die Quelle dafür keine EBITDA-Marge hat und der
 * Umsatz des Anschlussjahres in Bericht und Reihe auf 1 % gleich ist (selber Geschäftsumfang). Ein vorhandenes Jahr gilt immer.
 */
export const JAHR_BERICHT_METHODE='jahr_bericht_v1',JAHR_BERICHT_ABGLEICH=0.01,JAHR_BERICHT_JAHRE=5;
export function zyklusReiheBericht(f:Row):void{
 const b=f.jahr_bericht,c=f._cyclicality,rows=c?.history?.rows;
 if(b?.methode!==JAHR_BERICHT_METHODE||!Array.isArray(rows)||c.history.bericht_jahre)return;
 const nach=rows.filter((r:Row)=>Number.isInteger(r?.year)&&num(r.ebitda_margin)!==null).sort((x:Row,y:Row)=>y.year-x.year);
 let n=0;while(n<nach.length&&(!n||nach[n].year===nach[n-1].year-1))n++;
 const alt=nach[n-1],u=num(alt?.revenue);
 if(!n||n>=JAHR_BERICHT_JAHRE||alt.year-1!==b.jahr||u===null||Math.abs(u/b.anschluss_umsatz-1)>JAHR_BERICHT_ABGLEICH)return;
 const ebitda=b.ebit+b.abschreibungen;
 const neu={year:b.jahr,end:null,revenue:b.umsatz,ebitda,ebitda_margin:ebitda/b.umsatz,operating_margin:b.ebit/b.umsatz,net_margin:b.gewinn/b.umsatz};
 f._cyclicality={...c,history:{...c.history,rows:[...rows.filter((r:Row)=>r?.year!==b.jahr),neu],bericht_jahre:[b.jahr]}};
}
/**
 * Zyklusreihe, wenn nur frühere Jahre betroffen sind (zyklus_operativ_v1, seit 25.12.2026, P75, Entscheidung des Nutzers).
 * Gleicher Auslöser wie oben, je Geschäftsjahr: Quellenwert unter dem operativen Ergebnis. Ersetzt wird nur eine Marge, die zum
 * Quellenwert der ROIC-Zeile passt (dieselbe Zahl); die Jahre stehen in history.operativ_jahre und im Text der Zyklusmitte.
 */
export const ZYKLUS_OPERATIV_METHODE='zyklus_operativ_v1',ZYKLUS_OPERATIV_ABGLEICH=0.005;
function zyklusVorjahreOperativ(f:Row,rows:Row[]):void{
 const c=f._cyclicality;if(c.history.operativ_jahre)return; // bereits gerechnet
 const reihe=Array.isArray(f.ebitda_operativ_reihe)?f.ebitda_operativ_reihe as OperativJahr[]:[],jahre:number[]=[];
 const neu=rows.map(r=>{
  const x=reihe.find(z=>z.jahr===r?.year),m=num(r?.ebitda_margin);
  if(!x||m===null||x.ebitda_quelle===null||!unterEbit(x.ebitda_quelle,x.ebit)||Math.abs(m-x.ebitda_quelle/x.umsatz)>ZYKLUS_OPERATIV_ABGLEICH)return r;
  const op=(x.ebit+x.abschreibung)/x.umsatz;jahre.push(x.jahr);
  return {...r,ebitda_margin:op,ebitda:num(r.revenue)===null?r.ebitda:op*r.revenue};
 });
 if(jahre.length)f._cyclicality={...c,history:{...c.history,rows:neu,operativ_methode:ZYKLUS_OPERATIV_METHODE,operativ_jahre:jahre.sort((a,b)=>a-b)}};
}
/**
 * Abschreibungsanteil am EBITDA aus dem letzten vollständigen ROIC-Abschluss (abschreibung_vorabschluss_v1, seit 25.12.2026, P75).
 * Nur Ersatz für den Abschreibungsfaktor des EV/EBITDA, wenn das aktuelle EBIT fehlt; ersetzt weder EBIT noch EBITDA. Höchstens 550 Tage alt.
 */
export const DA_ERSATZ_METHODE='abschreibung_vorabschluss_v1',DA_ERSATZ_MAX_TAGE=550;
export type AbschreibungErsatz={methode:typeof DA_ERSATZ_METHODE;ende:string;anteil:number};
export function abschreibungErsatz(reihe:unknown,now=Date.now()):AbschreibungErsatz|null{
 const xs=Array.isArray(reihe)?reihe as OperativJahr[]:[],z=[...xs].sort((a,b)=>b.ende.localeCompare(a.ende))[0];if(!z)return null;
 const alter=(now-Date.parse(z.ende))/86400000;
 if(!(alter>=0&&alter<=DA_ERSATZ_MAX_TAGE)||!(z.ebit>0)||!(z.abschreibung>0))return null;
 return {methode:DA_ERSATZ_METHODE,ende:z.ende,anteil:Math.round(z.abschreibung/(z.ebit+z.abschreibung)*1e4)/1e4};
}
/** ROIC-Abschluss ohne ausgewiesene Abschreibung: EBITDA = operatives Ergebnis (ebitda_ohne_abschreibung_v1, P75). Nur Hinweis. */
export const OHNE_ABSCHREIBUNG_METHODE='ebitda_ohne_abschreibung_v1';
export type OhneAbschreibung={methode:typeof OHNE_ABSCHREIBUNG_METHODE;ende:string};
export function ebitdaOhneAbschreibung(income:unknown,cashflow:unknown):OhneAbschreibung|null{
 const i=zeilen(income).filter(z=>tag(z.period_end_date)).sort((a,b)=>String(b.period_end_date).localeCompare(String(a.period_end_date)))[0];if(!i)return null;
 const ende=tag(i.period_end_date)!,ebit=num(i.is_oper_income),ebitda=num(i.ebitda),c=zeilen(cashflow).find(z=>tag(z.period_end_date)===ende);
 if(ebit===null||ebit<=0||ebitda!==ebit||num(c?.cf_depr_amort)||num(i.is_depr_exp))return null;
 return {methode:OHNE_ABSCHREIBUNG_METHODE,ende};
}
/** Hinweis nur, solange der Fund wirklich mit diesem Wert rechnet (EBITDA = EBIT); setzt den Ersatz des Abschreibungsanteils. */
export function abschreibungPruefen(f:Row,now=Date.now()):void{
 const e=num(f.ebitda),b=num(f.ebit);
 if(f.ebitda_ohne_abschreibung&&!(e!==null&&b!==null&&e>0&&Math.abs(e-b)<=EBITDA_OPERATIV_TOLERANZ*e))delete f.ebitda_ohne_abschreibung;
 delete f.abschreibung_ersatz;
 // Nicht bei EBITDA = EBIT ohne Abschreibung: Dieses EBITDA ist schon zu niedrig, ein Abschlag träfe es doppelt.
 if(e!==null&&e>0&&b===null){const x=abschreibungErsatz(f.ebitda_operativ_reihe,now);if(x)f.abschreibung_ersatz=x;}
}
export function ohneAbschreibungText(x:unknown):string|null{
 const o=x as OhneAbschreibung|null|undefined;
 return o?.methode===OHNE_ABSCHREIBUNG_METHODE&&tag(o.ende)?`Die Quelle weist im Abschluss ${o.ende} keine Abschreibungen aus. Das EBITDA entspricht dort dem operativen Ergebnis und ist damit eher zu niedrig; EV/EBITDA rechnet mit diesem Wert.`:null;
}
/** Satz für „Berechnung und Datenqualität“. */
export function ebitdaOperativText(x:unknown):string|null{
 const o=x as EbitdaOperativ|null|undefined;
 if(o?.methode!==EBITDA_OPERATIV_METHODE||num(o.ebitda)===null||num(o.ebitda_quelle)===null)return null;
 const mio=(v:number)=>(v/1e6).toLocaleString('de-DE',{maximumFractionDigits:0});
 const w=num(o.wertminderung)!==null&&o.wertminderung!>0?`, darunter ${mio(o.wertminderung!)} Mio. Wertminderung`:'';
 return `EBITDA operativ gerechnet: ${mio(o.ebitda)} statt ${mio(o.ebitda_quelle)} Mio. ${o.waehrung} (operatives Ergebnis + Abschreibungen, Abschluss ${o.ende}). Die Quelle zieht Einmalposten ab${w}.`
  +(o.betroffen>1?` Das war in ${o.betroffen} von ${o.geprueft} geprüften Jahren so; wiederkehrende „Einmalkosten“ fehlen damit in der Bewertung, sie kann zu günstig aussehen.`:'');
}
