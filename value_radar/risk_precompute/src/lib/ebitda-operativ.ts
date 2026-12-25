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
/** Vor applySupplement: setzt EBITDA, EBIT und ihre Margen der ROIC-Zeile. Risikoscore und Belastungstest lesen weiter risk_financial. */
export function ebitdaOperativVorbereiten(f:Row):void{
 const o=ebitdaOperativ(f.risk_financial,f.ebitda_operativ_reihe);
 delete f.ebitda_operativ;
 if(!o)return;
 f.ebitda_operativ=o;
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
 if(num(f.ebitda)===null)delete f.ebitda_operativ;
 const o=f.ebitda_operativ as EbitdaOperativ|undefined,c=f._cyclicality,rows=c?.history?.rows;
 if(o?.methode!==EBITDA_OPERATIV_METHODE||!Array.isArray(rows))return;
 f._cyclicality={...c,history:{...c.history,rows:rows.map((r:Row)=>{const m=o.margen[String(r?.year)];
  return num(m)===null||num(r.ebitda_margin)===null?r:{...r,ebitda_margin:m,ebitda:num(r.revenue)===null?r.ebitda:m*r.revenue};})}};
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
