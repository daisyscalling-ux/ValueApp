/**
 * cash-conversion.ts - Mehrjaehrige Cash-Conversion fuer den DCF (seit 13.11.2026, Entscheidung des Nutzers).
 * Conversion = Summe(operativer Cashflow - Investitionen) / Summe(Jahresueberschuss) ueber 3 bis 5 aufeinanderfolgende
 * Geschaeftsjahre aus der geprueften ROIC-Historie (cf_roic_history.json), nur bei positiver Gewinnsumme, nach oben begrenzt auf 1,5.
 * Keine Untergrenze (Entscheidung des Nutzers 13.11.2026): eine Untergrenze haette investitionsstarke Firmen beschoenigt.
 * Wert <= 0 (Summe freier Cashflow nicht positiv): DCF bleibt offen (valuation.ts, fcfBasis), kein Rueckfall auf ein Einzeljahr.
 * Die Pipeline rechnet (export-history-backfill.ts), App und Scanner pruefen beim Lesen erneut (verifiedCashConversion).
 * Identische Kopie unter ValueApp/value_radar/risk_precompute/src/lib.
 */
import {finanzKlasse} from './finanz-klasse';
export const CASH_CONVERSION_METHOD='sum_fcf_over_sum_net_income_v1';
export const CC_MIN_YEARS=3,CC_MAX_YEARS=5,CC_MAX=1.5,CC_MAX_AGE_DAYS=550;
type Row=Record<string,any>;
const DAY=86400000;
const finite=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
const dateOnly=(v:unknown):v is string=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v));
/** capex: Investitionen des Jahres als positive Ausgabe (seit 30.12.2026, P95), für den Abgleich mit Yahoo. */
export type CashConversionPeriod={end:string;fcf:number;netIncome:number;capex?:number};
export type CashConversion={state:'available';method:string;value:number;raw:number;clamped:boolean;years:number;currency:string;sumFcf:number;sumNetIncome:number;periods:CashConversionPeriod[]}|{state:'missing';method:string;reason:string};

function check(periods:CashConversionPeriod[],now:number):{raw:number;sumFcf:number;sumNetIncome:number}|string{
 if(periods.length<CC_MIN_YEARS)return 'Weniger als drei geprüfte Geschäftsjahre.';
 if(periods.length>CC_MAX_YEARS)return 'Mehr als fünf Geschäftsjahre.';
 for(let i=0;i<periods.length;i++){
  const p=periods[i];
  if(!dateOnly(p.end)||!finite(p.fcf)||!finite(p.netIncome))return 'Ungültiges Geschäftsjahr.';
  if(i>0){const gap=(Date.parse(p.end)-Date.parse(periods[i-1].end))/DAY;if(gap<300||gap>430)return 'Geschäftsjahre nicht aufeinanderfolgend.';}
 }
 const last=Date.parse(periods[periods.length-1].end);
 if(last>now||now-last>CC_MAX_AGE_DAYS*DAY)return 'Letztes Geschäftsjahr älter als 550 Tage.';
 const sumFcf=periods.reduce((s,p)=>s+p.fcf,0),sumNetIncome=periods.reduce((s,p)=>s+p.netIncome,0);
 if(!(sumNetIncome>0))return 'Gewinnsumme nicht positiv; Conversion nicht aussagekräftig.';
 return {raw:sumFcf/sumNetIncome,sumFcf,sumNetIncome};
}

/** Aus den geprueften Jahresabschluessen (aelteste zuerst oder beliebig sortiert). */
export function cashConversionFromAnnuals(annuals:Row[],now=Date.now()):CashConversion{
 const miss=(reason:string):CashConversion=>({state:'missing',method:CASH_CONVERSION_METHOD,reason});
 const usable=(annuals||[]).filter(a=>a&&dateOnly(a.end)&&finite(a.fields?.operating_cashflow)&&finite(a.fields?.capex)&&a.fields.capex>=0&&finite(a.fields?.net_income));
 const currencies=new Set(usable.map(a=>a.currency));
 if(currencies.size>1)return miss('Geschäftsjahre in unterschiedlichen Währungen.');
 const ends=usable.map(a=>a.end);if(new Set(ends).size!==ends.length)return miss('Geschäftsjahr doppelt.');
 const periods=usable.sort((a,b)=>a.end.localeCompare(b.end)).slice(-CC_MAX_YEARS).map(a=>({end:a.end,fcf:a.fields.operating_cashflow-a.fields.capex,netIncome:a.fields.net_income,capex:a.fields.capex}));
 const r=check(periods,now);if(typeof r==='string')return miss(r);
 const value=Math.min(CC_MAX,r.raw);
 return {state:'available',method:CASH_CONVERSION_METHOD,value,raw:r.raw,clamped:value!==r.raw,years:periods.length,currency:String([...currencies][0]??''),sumFcf:r.sumFcf,sumNetIncome:r.sumNetIncome,periods};
}

/**
 * Gewinnknick (seit 22.11.2026, Entscheidung des Nutzers): Liegt der Jahresüberschuss des letzten Geschäftsjahres im
 * Conversion-Fenster unter CC_KNICK (50 %) des Fenster-Durchschnitts, ist „Gewinn × Conversion“ nicht belastbar
 * (Sonderabschreibungen ziehen die Basis auf fast null: ON Semi 0,12 statt Ø 1,3 Mrd). Der DCF bleibt dann offen.
 * Gerechnet innerhalb derselben geprüften Reihe (eine Währung), daher ohne Umrechnung. Kein Ersatz durch den Durchschnitt:
 * Das würde nur Firmen im Abschwung anheben (Verzerrung), für alle Titel würde es Wachstumsfirmen abwerten (Median −14 %).
 */
export const CC_KNICK=0.5;
export type GewinnKnick={quote:number;letzterGewinn:number;schnitt:number;jahre:number;bis:string};
export function gewinnKnick(c:CashConversion):GewinnKnick|null{
 if(c.state!=='available'||!c.periods.length)return null;
 const schnitt=c.sumNetIncome/c.periods.length,last=c.periods[c.periods.length-1];
 if(!(schnitt>0)||!finite(last.netIncome))return null;
 const quote=last.netIncome/schnitt;
 return quote<CC_KNICK?{quote,letzterGewinn:last.netIncome,schnitt,jahre:c.periods.length,bis:last.end}:null;
}

/** Erneute Pruefung beim Lesen: Methode, Jahre, Abstand, Alter, Summen und Begrenzung werden nachgerechnet. */
export function verifiedCashConversion(x:unknown,now=Date.now()):(CashConversion&{state:'available'})|null{
 const c=x as Row;
 if(!c||c.state!=='available'||c.method!==CASH_CONVERSION_METHOD||!Array.isArray(c.periods))return null;
 const r=check(c.periods,now);if(typeof r==='string')return null;
 const value=Math.min(CC_MAX,r.raw);
 if(Math.abs(r.raw-c.raw)>1e-9||Math.abs(value-c.value)>1e-9||c.years!==c.periods.length||c.clamped!==(value!==r.raw))return null;
 return c as CashConversion&{state:'available'};
}

/**
 * Ersatzquelle (seit 16.11.2026, Entscheidung des Nutzers): Liefert ROIC keine drei vollständigen Geschäftsjahre,
 * gilt die Yahoo-Jahreshistorie derselben Ergänzungsdatei (export_fundamentals.yahoo_cash_history). Gleiche Methode,
 * gleiche Prüfung (3–5 aufeinanderfolgende Jahre, eine Währung, ≤ 550 Tage, Deckel 1,5); gekennzeichnet über origin.
 */
export const CASH_HISTORY_SUPPLEMENT_METHOD='yahoo_annual_cash_history_v1';
/**
 * Fehlendes jüngstes Geschäftsjahr aus EDINET (cash_edinet_v1, seit 28.12.2026, P91, Entscheidung des Nutzers). Die Pipeline
 * (cash_edinet.py) legt es als eigenen Block neben die Yahoo-Jahre; hier erneut geprüft: ISIN, JPY, volles Jahr, Anschluss an
 * das letzte Yahoo-Jahr, Bericht mit Prüfsumme und gleicher Gewinn im letzten gemeinsamen Jahr (1 %). Nur EDINET, nicht SEC:
 * deren Investitionen enthalten nur Sachanlagen und ließen Firmen zu gut aussehen.
 */
export const CASH_EDINET_METHODE='cash_edinet_v1',CASH_EDINET_TOLERANZ=0.01;
const CASH_EDINET_ABLEITUNGEN=['gross_ppe_plus_intangibles','reported_gross_ppe_and_intangibles_total'];
export function edinetJahr(h:Row,isin:unknown,now=Date.now()):Row|null{
 const e=h?.edinet as Row,f=e?.fields,letzt=[...(h?.annuals??[])].filter((a:Row)=>dateOnly(a?.end)).sort((a:Row,b:Row)=>a.end.localeCompare(b.end)).pop() as Row|undefined;
 if(!e||e.method!==CASH_EDINET_METHODE||!letzt||typeof isin!=='string'||!/^JP/.test(isin)||e.isin!==isin||e.currency!=='JPY'||letzt.currency!=='JPY')return null;
 if(!dateOnly(e.start)||!dateOnly(e.end)||Date.parse(e.end)>now)return null;
 const tage=(Date.parse(e.end)-Date.parse(e.start))/DAY,abstand=(Date.parse(e.end)-Date.parse(letzt.end))/DAY;
 if(tage<330||tage>400||abstand<300||abstand>430)return null;
 if(!/^S[0-9A-Z]{7}$/.test(String(e.docID))||!/^[0-9a-f]{64}$/.test(String(e.sha256))||!/^https:\/\/disclosure2?\.edinet-fsa\.go\.jp\//.test(String(e.source_url))||!CASH_EDINET_ABLEITUNGEN.includes(e.capex_derivation))return null;
 if(!finite(f?.operating_cashflow)||!finite(f?.capex)||f.capex<0||!finite(f?.net_income))return null;
 const v=e.gewinn_vergleich,yahoo=letzt.fields?.net_income;
 if(!v||v.end!==letzt.end||!finite(v.edinet)||!finite(yahoo)||Math.abs(v.edinet-yahoo)>Math.max(Math.abs(v.edinet),Math.abs(yahoo),1)*CASH_EDINET_TOLERANZ)return null;
 return {end:e.end,currency:'JPY',fields:f};
}
export function cashConversionFromSupplement(history:unknown,now=Date.now(),isin:unknown=null):(CashConversion&{origin:string;edinetBericht?:string})|null{
 const h=history as Row;
 if(!h||h.method!==CASH_HISTORY_SUPPLEMENT_METHOD||!Array.isArray(h.annuals))return null;
 const jahr=edinetJahr(h,isin,now);
 if(jahr)return {...cashConversionFromAnnuals([...h.annuals,jahr],now),origin:'yahoo_edinet_history',edinetBericht:String(h.edinet.docID)};
 return {...cashConversionFromAnnuals(h.annuals,now),origin:'yahoo_annual_history'};
}

/**
 * Abgleich der Investitionen mit Yahoo (capex_abgleich_v1, seit 30.12.2026, P95, Entscheidung des Nutzers).
 * Befund: ROIC meldet bei einigen Titeln nur einen Restposten der Investitionen (NiSource 2025: 0,37 statt 3,16 Mrd. $) oder genau
 * das Doppelte (RWE 2024: 18,8 statt 9,4 Mrd. €). Weicht in einem gemeinsamen Geschäftsjahr die Investitionssumme um mehr als
 * CAPEX_ABWEICHUNG des operativen Cashflows (Yahoo) ab, zählt die ganze Yahoo-Reihe, in beide Richtungen. Hat Yahoo keine drei
 * Jahre, bleibt die Conversion offen: Welche Quelle stimmt, ist dann nicht belegt. Die Grenze ist gesetzt, nicht kalibriert.
 * Ohne gespeicherte Investitionen (Stand vor dem 30.12.2026), gemeinsames Jahr oder gleiche Währung gilt ROIC wie bisher.
 */
export const CAPEX_ABGLEICH_METHODE='capex_abgleich_v1',CAPEX_ABWEICHUNG=0.10;
export type CapexAbweichung={method:typeof CAPEX_ABGLEICH_METHODE;end:string;currency:string;roic:number;yahoo:number;anteil:number;jahre:number;verglichen:number};
export function capexAbgleich(roic:(CashConversion&{state:'available'})|null,history:unknown):CapexAbweichung|null{
 const h=history as Row;
 if(!roic||!h||h.method!==CASH_HISTORY_SUPPLEMENT_METHOD||!Array.isArray(h.annuals))return null;
 let max:CapexAbweichung|null=null,jahre=0,verglichen=0;
 for(const p of roic.periods){
  const y=h.annuals.filter((a:Row)=>a?.end===p.end),f=y[0]?.fields;
  if(y.length!==1||!roic.currency||y[0].currency!==roic.currency||!finite(p.capex)||p.capex<0||!finite(f?.capex)||f.capex<0||!finite(f?.operating_cashflow)||f.operating_cashflow===0)continue;
  verglichen++;
  const anteil=(p.capex-f.capex)/Math.abs(f.operating_cashflow);
  if(Math.abs(anteil)<=CAPEX_ABWEICHUNG)continue;
  jahre++;
  if(!max||Math.abs(anteil)>Math.abs(max.anteil))max={method:CAPEX_ABGLEICH_METHODE,end:p.end,currency:roic.currency,roic:p.capex,yahoo:f.capex,anteil,jahre:0,verglichen:0};
 }
 return max?{...max,jahre,verglichen}:null;
}
/** Hinweistext ohne Semikolon: Die Einzelanalyse schneidet die Quelle dort ab. */
export function capexAbgleichText(a:CapexAbweichung):string{
 const mrd=(v:number)=>(v/1e9).toLocaleString('de-DE',{minimumFractionDigits:2,maximumFractionDigits:2});
 return `Investitionen in ${a.jahre} von ${a.verglichen} Jahren abweichend, am stärksten ${a.end.slice(0,4)}: ROIC ${mrd(a.roic)}, Yahoo ${mrd(a.yahoo)} Mrd. ${a.currency}`;
}

/**
 * Freier Cashflow vor Zinsen mit den Investitionen aus Yahoo (fcff_abgleich_v1, seit 30.12.2026, P107, Entscheidung des Nutzers).
 * Befund: ROIC rechnet FCFF = operativer Cashflow + Zinsaufwand × (1 − Steuersatz) − Investitionen. Bei 35 von 1.105 prüfbaren
 * Titeln fehlen die Investitionen darin ganz (Nestlé, Shell) oder es steht nur ein Teil (AEP). capex_abgleich_v1 und
 * fcf_capex_nachweis_v1 schützen nur den DCF; FCF-Rendite und Cashflow-Puffer im Risikoscore zählten den Wert weiter.
 * Regel: Die im FCFF steckenden Investitionen werden zurückgerechnet. Weichen sie um mehr als CAPEX_ABWEICHUNG des operativen
 * Cashflows von Yahoo ab, treten die Yahoo-Investitionen an ihre Stelle, in beide Richtungen. Voraussetzungen: gleicher Stichtag,
 * gleiche Währung, gleicher operativer Cashflow in beiden Quellen, und der Rest lässt sich durch das ROIC-Feld erklären
 * (keine Investitionen, das gemeldete Feld oder das Feld mit falschem Vorzeichen). Sonst bleibt der ROIC-Wert unverändert.
 * Bei American Water oder CMS ist nur das Einzelfeld falsch, der FCFF aber richtig: Dort greift die Regel nicht.
 */
export const FCFF_ABGLEICH_METHODE='fcff_abgleich_v1',FCFF_GLEICH=0.01;
export type FcffAbgleich={method:typeof FCFF_ABGLEICH_METHODE;ende:string;waehrung:string;fcff_quelle:number;fcff:number;investitionen_quelle:number;investitionen:number};
export function fcffAbgleich(zeile:{ende:unknown;waehrung:unknown;fcff:unknown},roh:{income?:unknown;cashflow?:unknown},history:unknown):FcffAbgleich|null{
 const {ende,waehrung,fcff}=zeile,h=history as Row;
 if(!h||h.method!==CASH_HISTORY_SUPPLEMENT_METHOD||!Array.isArray(h.annuals)||!finite(fcff)||typeof ende!=='string'||!/^\d{4}-\d{2}-\d{2}$/.test(ende)||typeof waehrung!=='string'||!/^[A-Z]{3}$/.test(waehrung))return null;
 const eine=(b:unknown):Row|null=>{const x=(b as Row)?.data??b,z=(Array.isArray(x)?x:[]).filter((r:Row)=>r&&String(r.period_end_date??'').slice(0,10)===ende&&(r.period_type??'annual')==='annual'&&r.currency===waehrung);return z.length===1?z[0]:null;};
 const c=eine(roh.cashflow),g=eine(roh.income),y=h.annuals.filter((a:Row)=>a?.end===ende&&a.currency===waehrung);
 if(!c||!g||y.length!==1)return null;
 const ocf=c.cf_cash_from_oper,feld=c.cf_cap_expenditures,yCapex=y[0].fields?.capex,yOcf=y[0].fields?.operating_cashflow;
 if(!finite(ocf)||!finite(yOcf)||yOcf===0||!finite(yCapex)||yCapex<0||Math.abs(ocf-yOcf)>FCFF_GLEICH*Math.abs(yOcf))return null;
 const zins=finite(g.is_int_expense)?g.is_int_expense:0,vor=g.is_pretax_income,steuer=g.is_inc_tax_exp;
 const satz=finite(steuer)&&finite(vor)&&vor>0?Math.max(0,steuer/vor):0;
 const drin=ocf+zins*(1-satz)-fcff,nah=(v:number)=>Math.abs(drin-v)<=FCFF_GLEICH*Math.abs(ocf);
 if(!nah(0)&&!(finite(feld)&&(nah(feld)||nah(-feld))))return null;
 if(Math.abs(drin-yCapex)<=CAPEX_ABWEICHUNG*Math.abs(yOcf))return null;
 return {method:FCFF_ABGLEICH_METHODE,ende,waehrung,fcff_quelle:fcff,fcff:fcff+drin-yCapex,investitionen_quelle:drin,investitionen:yCapex};
}
export function fcffAbgleichText(a:FcffAbgleich):string{
 const mrd=(v:number)=>(v/1e9).toLocaleString('de-DE',{minimumFractionDigits:2,maximumFractionDigits:2});
 return `FCFF ${a.ende.slice(0,4)} neu gerechnet: Investitionen aus Yahoo ${mrd(a.investitionen)} statt ${mrd(a.investitionen_quelle)} Mrd. ${a.waehrung} im ROIC-Wert`;
}
/** Vor applySupplement und Währungsumrechnung (alles in Berichtswährung): berichtigt die ROIC-Zeile (risk_financial, free_cashflow)
 *  und die Jahre der Kennzahlen-Tabelle. Ein mitgelieferter Vermerk zählt nicht. */
export function fcffAbgleichVorbereiten(f:Row,roh:{income?:unknown;cashflow?:unknown}|null,history:unknown):void{
 delete f.fcff_abgleich;
 if(f.risk_financial?.fcff_abgleich){f.risk_financial={...f.risk_financial};delete f.risk_financial.fcff_abgleich;}
 if(!roh)return;
 const jahre:FcffAbgleich[]=[],rf=f.risk_financial;
 const neu=(ende:unknown,waehrung:unknown,fcff:unknown)=>fcffAbgleich({ende,waehrung,fcff},roh,history);
 const a=rf?neu(rf.asof,rf.currency,rf.fcff):null;
 if(a){
  // Im Scanner kann free_cashflow aus einer anderen Quelle stammen; ersetzt wird nur der Wert derselben ROIC-Zeile.
  if(finite(f.free_cashflow)&&Math.abs(f.free_cashflow-a.fcff_quelle)<=FCFF_GLEICH*Math.abs(a.fcff_quelle))f.free_cashflow=a.fcff;
  f.risk_financial={...rf,fcff:a.fcff,fcff_abgleich:a};
 }
 if(Array.isArray(f.jahresreihe))f.jahresreihe=f.jahresreihe.map((z:Row)=>{const b=neu(z?.ende,z?.waehrung,z?.fcf);if(!b)return z;jahre.push(b);return {...z,fcf:b.fcff};});
 if(a||jahre.length)f.fcff_abgleich={method:FCFF_ABGLEICH_METHODE,aktuell:a,jahre};
}

/**
 * Freier Cashflow vor Zinsen in Verlustjahren und bei Steuerertrag (fcff_abgeleitet_v1, seit 31.12.2026, P109, Entscheidung des Nutzers).
 * Befund: ROIC rechnet FCFF = operativer Cashflow + Zinsaufwand × (1 − Steuersatz) − Investitionen und liefert ohne sinnvollen
 * Steuersatz nichts. Das betraf 77 von 94 Firmen ohne FCFF. Mit der FCF-Rendite fehlte oft die dritte Bewertungskennzahl, die
 * Kategorie zählte dann neutral und verdeckte teure (AMD) wie günstige Bewertungen.
 * Regel: Fehlt der FCFF der jüngsten ROIC-Jahreszeile und war das Ergebnis vor Steuern ≤ 0 oder der Steueraufwand negativ, gilt
 * operativer Cashflow + Zinsaufwand − Investitionen (Steuersatz 0: ohne Steuerlast keine Steuerersparnis aus Zinsen).
 * Voraussetzungen: gleicher Stichtag und gleiche Währung in allen Blöcken; Yahoo bestätigt den operativen Cashflow auf 1 %; die Formel
 * trifft jedes prüfbare Jahr, für das ROIC selbst einen FCFF nennt. Weichen die Investitionen um mehr als CAPEX_ABWEICHUNG des operativen
 * Cashflows von Yahoo ab, zählt Yahoo. Fehlt der Zinsaufwand, nur bei so wenig Schulden, dass 10 % Zins darauf höchstens 1 % des
 * operativen Cashflows wären; der Wert ist dann etwas zu niedrig. Beide Grenzen sind gesetzt, nicht kalibriert.
 * Nicht für Finanz- und Immobilienwerte. Ein vorhandener Wert wird nie überschrieben. Der Risikoscore liest den Wert nicht: Er hat
 * dafür einen eigenen gekennzeichneten Ersatz (fcfSubstitute, risk-construct.ts).
 */
export const FCFF_ABGELEITET_METHODE='fcff_abgeleitet_v1',FCFF_ZINS_VERNACHLAESSIGBAR=0.01,FCFF_ZINS_OBERGRENZE=0.10;
export type FcffAbgeleitet={method:typeof FCFF_ABGELEITET_METHODE;ende:string;waehrung:string;fcff:number;grund:'verlust'|'steuerertrag';operativer_cashflow:number;zinsen:number|null;investitionen:number;investitionen_quelle:'roic'|'yahoo'|'geschaeftsbericht'};
export function fcffAbleitenJahr(ev:Row|null|undefined,roh:{enterprise_value?:unknown;income?:unknown;cashflow?:unknown},history:unknown):FcffAbgeleitet|null{
 const liste=(b:unknown):Row[]=>{const x=(b as Row)?.data??b;return (Array.isArray(x)?x:[]).filter((r:Row)=>r&&(r.period_type??'annual')==='annual');};
 const tag=(r:Row)=>String(r.period_end_date??r.date??'').slice(0,10),h=history as Row;
 if(!ev||finite(ev.ttm_free_cash_flow_firm)||!h||h.method!==CASH_HISTORY_SUPPLEMENT_METHOD||!Array.isArray(h.annuals))return null;
 const ende=tag(ev),waehrung=ev.currency;
 if(!/^\d{4}-\d{2}-\d{2}$/.test(ende)||typeof waehrung!=='string'||!/^[A-Z]{3}$/.test(waehrung))return null;
 const eine=(b:unknown,e:string)=>{const z=liste(b).filter(r=>tag(r)===e&&r.currency===waehrung);return z.length===1?z[0]:null;};
 for(const r of liste(roh.enterprise_value)){const g=eine(roh.income,tag(r)),c=eine(roh.cashflow,tag(r)),w=r.ttm_free_cash_flow_firm;
  if(!g||!c||!finite(w)||!finite(c.cf_cash_from_oper)||!finite(c.cf_cap_expenditures)||!finite(g.is_int_expense)||!finite(g.is_pretax_income)||!finite(g.is_inc_tax_exp))continue;
  if(g.is_pretax_income<=0||g.is_inc_tax_exp<0||g.is_inc_tax_exp>g.is_pretax_income)continue;
  if(Math.abs(c.cf_cash_from_oper+g.is_int_expense*(1-g.is_inc_tax_exp/g.is_pretax_income)-Math.abs(c.cf_cap_expenditures)-w)>FCFF_GLEICH*Math.max(Math.abs(w),Math.abs(c.cf_cash_from_oper)))return null;}
 const g=eine(roh.income,ende),c=eine(roh.cashflow,ende),y=h.annuals.filter((a:Row)=>a?.end===ende&&a.currency===waehrung);
 if(!g||!c||y.length!==1)return null;
 const ocf=c.cf_cash_from_oper,feld=c.cf_cap_expenditures,yo=y[0].fields?.operating_cashflow,yc=y[0].fields?.capex,vor=g.is_pretax_income,steuer=g.is_inc_tax_exp;
 if(!finite(ocf)||!finite(yo)||yo===0||!finite(yc)||yc<0||Math.abs(ocf-yo)>FCFF_GLEICH*Math.abs(yo)||!finite(vor))return null;
 const grund=vor<=0?'verlust':finite(steuer)&&steuer<0?'steuerertrag':null;if(!grund)return null;
 const zins=finite(g.is_int_expense)?g.is_int_expense:null;if(zins!==null&&zins<0)return null;
 if(zins===null&&!(finite(ev.short_and_long_term_debt)&&ev.short_and_long_term_debt>=0&&ev.short_and_long_term_debt*FCFF_ZINS_OBERGRENZE<=FCFF_ZINS_VERNACHLAESSIGBAR*Math.abs(ocf)))return null;
 const roicPasst=finite(feld)&&feld<=0&&Math.abs(-feld-yc)<=CAPEX_ABWEICHUNG*Math.abs(yo),inv=roicPasst?-feld:yc;
 return {method:FCFF_ABGELEITET_METHODE,ende,waehrung,fcff:ocf+(zins??0)-inv,grund,operativer_cashflow:ocf,zinsen:zins,investitionen:inv,investitionen_quelle:y[0].capex_derivation===CAPEX_BERICHT_METHODE?'geschaeftsbericht':roicPasst?'roic':'yahoo'};
}
/** Geprüfte Ausnahmen: Bankgeschäft im operativen Cashflow. Gebunden an die ISIN. Auch nach Ablauf der Prüfung bleibt der Wert offen,
 *  sonst zählten Kundeneinlagen ohne neue Prüfung als freier Cashflow. */
export const FCFF_BANKGESCHAEFT:Record<string,{grund:string;quelle:string;sha256:string;seite:number;periode:string;reviewed_on:string;review_expires:string}>={
 JP3967200001:{grund:'Freier Cashflow offen: Im operativen Cashflow steckt das Bankgeschäft. 2025 kamen 1.420 Mrd. JPY neue Kundeneinlagen der Rakuten Bank hinein, der gesamte operative Cashflow war 424 Mrd. JPY',
  quelle:'https://global.rakuten.com/corp/investors/assets/doc/documents/25Q4tanshin_E.pdf',sha256:'41d6dbc8d55d7ec4bdf08f051846e5a2a7d014405dc6b271a7246928d2319a97',seite:17,periode:'2025-12-31',reviewed_on:'2026-12-31',review_expires:'2027-12-31'},
};
/**
 * Investitionen aus dem Geschäftsbericht (capex_bericht_v1, seit 01.01.2027, P109).
 * Befund, eigener Fehler in fcff_abgeleitet_v1: Bei NextEra nennen Yahoo und ROIC übereinstimmend nur die Investitionen von FPL samt
 * Kernbrennstoff (2025: 9,27 Mrd. $) und lassen die der Tochter NEER aus (15,33 Mrd. $). Beide Quellen bestätigen sich, der Abgleich
 * schlägt deshalb nicht an; der abgeleitete FCFF war +7,8 statt −7,5 Mrd. $.
 * Regel, gebunden an die ISIN: In geprüften Jahren ersetzt die Summe aus dem Bericht die Investitionen beider Quellen, schon in den
 * Rohzeilen. Jedes andere Jahr bleibt offen, auch ein neues, für das der Anbieter einen Wert nennt, und alle nach Ablauf der Prüfung:
 * Die Lücke beim Anbieter besteht weiter und ließe die Firma zu gut aussehen. Der operative Cashflow muss auf 1 % zum Bericht passen.
 */
export const CAPEX_BERICHT_METHODE='capex_bericht_v1';
export type CapexBerichtEintrag={name:string;waehrung:string;luecke:string;jahre:Record<string,{umsatz:number;operativer_cashflow:number;investitionen:number}>;quelle:string;sha256:string;seite:number;beleg:string;reviewed_on:string;review_expires:string};
export const CAPEX_BERICHT:Record<string,CapexBerichtEintrag>={
 US65339F1012:{name:'NextEra Energy',waehrung:'USD',luecke:'Yahoo und ROIC lassen die Investitionen der Tochter NEER aus',
  jahre:{'2025-12-31':{umsatz:27412e6,operativer_cashflow:12485e6,investitionen:24606e6},'2024-12-31':{umsatz:24753e6,operativer_cashflow:13260e6,investitionen:24729e6},'2023-12-31':{umsatz:28114e6,operativer_cashflow:11301e6,investitionen:25113e6}},
  quelle:'https://www.investor.nexteraenergy.com/~/media/Files/N/NEE-IR/NEE%202025%2010-K.pdf',sha256:'17031733a7d77de28ea0b60ba9d8bbfe84e31e92847fad50c16cd35481ba31c3',seite:65,
  beleg:'Operating revenues, Mio. USD 2025/2024/2023: 27.412/24.753/28.114 (Consolidated Statements of Income). Consolidated Statements of Cash Flows: Capital expenditures of FPL 8.719/7.992/9.302, Independent power and other investments of NEER 15.332/16.215/15.565, Nuclear fuel purchases 553/399/185, Other capital expenditures 2/123/61',
  reviewed_on:'2027-01-01',review_expires:'2027-12-31'},
};
export const capexBerichtEintrag=(isin:unknown):CapexBerichtEintrag|null=>typeof isin==='string'&&Object.hasOwn(CAPEX_BERICHT,isin)?CAPEX_BERICHT[isin]:null;
/** Investitionen eines geprüften Jahres oder null (fremdes Jahr, andere Währung, anderer operativer Cashflow, Prüfung abgelaufen). */
export function capexBerichtJahr(e:CapexBerichtEintrag,ende:unknown,waehrung:unknown,ocf:unknown,now=Date.now()):number|null{
 const j=typeof ende==='string'&&Object.hasOwn(e.jahre,ende.slice(0,10))?e.jahre[ende.slice(0,10)]:null;
 if(!j||waehrung!==e.waehrung||!finite(ocf)||!(Date.parse(e.reviewed_on)<=now&&now<Date.parse(e.review_expires)+DAY))return null;
 return Math.abs(ocf-j.operativer_cashflow)<=FCFF_GLEICH*Math.abs(j.operativer_cashflow)?j.investitionen:null;
}
/** ROIC-Rohblöcke mit den Investitionen aus dem Bericht; ohne Eintrag unverändert. */
export function capexBerichtRoic<T extends Row>(raw:T,isin:unknown,now=Date.now()):T{
 const e=capexBerichtEintrag(isin);if(!e||!raw)return raw;
 const liste=(x:any):Row[]=>{const l=Array.isArray(x)?x:x?.data??x?.results;return Array.isArray(l)?l:[];};
 const mit=(x:any,f:(z:Row)=>Row)=>{if(!x)return x;const m=liste(x).map(z=>z&&typeof z==='object'?f(z):z);return Array.isArray(x)?m:Array.isArray(x.data)?{...x,data:m}:Array.isArray(x.results)?{...x,results:m}:x;};
 const tag=(z:Row)=>String(z.period_end_date??z.date??'').slice(0,10);
 const stand=(z:Row|undefined)=>{if(!z||(z.period_type??'annual')!=='annual')return null;const neu=capexBerichtJahr(e,tag(z),z.currency,z.cf_cash_from_oper,now);return neu!==null&&finite(z.cf_cap_expenditures)?{neu,mehr:neu-Math.abs(z.cf_cap_expenditures)}:null;};
 const plus=(z:Row,k:string,s:{mehr:number}|null)=>k in z?{[k]:s&&finite(z[k])?z[k]-s.mehr:null}:{};
 const cf=liste(raw.cashflow);
 return {...raw,
  ...('cashflow' in raw?{cashflow:mit(raw.cashflow,z=>{const s=stand(z);return {...z,cf_cap_expenditures:s?-s.neu:null,...plus(z,'cf_free_cash_flow',s)};})}:{}),
  ...('enterprise_value' in raw?{enterprise_value:mit(raw.enterprise_value,z=>{const p=cf.filter(c=>c&&tag(c)===tag(z)&&c.currency===z.currency&&(c.period_type??'annual')==='annual');return {...z,...plus(z,'ttm_free_cash_flow_firm',p.length===1?stand(p[0]):null)};})}:{}),
 };
}
/** Yahoo-Jahre mit den Investitionen aus dem Bericht; nicht geprüfte Jahre entfallen. Ohne Eintrag unverändert. */
export function capexBerichtReihe(history:unknown,isin:unknown,now=Date.now()):unknown{
 const e=capexBerichtEintrag(isin),h=history as Row;if(!e||!h||!Array.isArray(h.annuals))return history;
 return {...h,annuals:h.annuals.flatMap((a:Row)=>{const neu=capexBerichtJahr(e,a?.end,a?.currency,a?.fields?.operating_cashflow,now);return neu===null?[]:[{...a,fields:{...a.fields,capex:neu},capex_derivation:CAPEX_BERICHT_METHODE}];})};
}
export const capexBerichtOffen=(e:CapexBerichtEintrag)=>`Freier Cashflow offen: ${e.luecke}, und für dieses Geschäftsjahr fehlt der geprüfte Geschäftsbericht`;
export function capexBerichtText(e:CapexBerichtEintrag):string{
 const j=Object.keys(e.jahre).sort(),l=j[j.length-1];
 return `${e.luecke}. Die Investitionen ${j[0].slice(0,4)} bis ${l.slice(0,4)} stammen deshalb aus dem Geschäftsbericht (${l.slice(0,4)}: ${(e.jahre[l].investitionen/1e9).toLocaleString('de-DE',{minimumFractionDigits:2,maximumFractionDigits:2})} Mrd. ${e.waehrung}, geprüft am ${e.reviewed_on.split('-').reverse().join('.')}), andere Jahre bleiben offen`;
}
export function fcffAbgeleitetText(a:FcffAbgeleitet):string{
 const mrd=(v:number)=>(v/1e9).toLocaleString('de-DE',{minimumFractionDigits:2,maximumFractionDigits:2});
 return `Freier Cashflow vor Zinsen ${a.ende.slice(0,4)} abgeleitet, weil ROIC ihn ${a.grund==='verlust'?'bei Verlust vor Steuern':'bei Steuerertrag'} nicht liefert: operativer Cashflow ${mrd(a.operativer_cashflow)} ${a.zinsen===null?'(Zinsaufwand nicht gemeldet, unwesentlich)':'+ Zinsen '+mrd(a.zinsen)} − Investitionen ${mrd(a.investitionen)}${a.investitionen_quelle==='yahoo'?' (Yahoo)':a.investitionen_quelle==='geschaeftsbericht'?' (Geschäftsbericht)':''} = ${mrd(a.fcff)} Mrd. ${a.waehrung}`;
}
/** Freier Cashflow und Risikozeile aus den berichtigten Rohzeilen (capexBerichtRoic); fehlt das Jahr dort, bleibt der Wert offen. */
function capexBerichtVorbereiten(f:Row,e:CapexBerichtEintrag,roh:{enterprise_value?:unknown}|null):void{
 const x=(roh?.enterprise_value as Row)?.data??roh?.enterprise_value,tag=(r:Row)=>String(r.period_end_date??r.date??'').slice(0,10);
 const ev=(Array.isArray(x)?x:[]).filter((r:Row)=>r&&(r.period_type??'annual')==='annual').sort((a:Row,b:Row)=>tag(b).localeCompare(tag(a)))[0];
 const w=finite(ev?.ttm_free_cash_flow_firm)?ev.ttm_free_cash_flow_firm:null;
 f.capex_bericht={method:CAPEX_BERICHT_METHODE,ende:ev?tag(ev):null,waehrung:ev?.currency??null,fcff:w,text:capexBerichtText(e)};
 if(w===null){delete f.free_cashflow;f.fcff_offen=capexBerichtOffen(e);}else f.free_cashflow=w;
 if(f.risk_financial){const rf=f.risk_financial;f.risk_financial={...rf,fcff:w!==null&&rf.asof===tag(ev)&&rf.currency===ev.currency?w:null,capex_bericht:capexBerichtText(e)};}
}
/** Nach fcffAbgleichVorbereiten, vor applySupplement und Währungsumrechnung. Ein mitgelieferter Vermerk zählt nicht. */
export function fcffAbleitenVorbereiten(f:Row,roh:{enterprise_value?:unknown;income?:unknown;cashflow?:unknown}|null,history:unknown):void{
 delete f.fcff_abgeleitet;delete f.fcff_offen;delete f.capex_bericht;
 const bericht=capexBerichtEintrag(f.isin);
 if(bericht)capexBerichtVorbereiten(f,bericht,roh);
 if(!roh||finite(f.free_cashflow)||['finanz','immobilien'].includes(finanzKlasse(f)??''))return;
 const x=(roh.enterprise_value as Row)?.data??roh.enterprise_value,tag=(r:Row)=>String(r.period_end_date??r.date??'');
 const ev=(Array.isArray(x)?x:[]).filter((r:Row)=>r&&(r.period_type??'annual')==='annual').sort((a:Row,b:Row)=>tag(b).localeCompare(tag(a)))[0];
 const a=fcffAbleitenJahr(ev,roh,history);if(!a)return;
 delete f.fcff_offen;
 const bank=FCFF_BANKGESCHAEFT[String(f.isin??'')];if(bank){f.fcff_offen=bank.grund;return;}
 f.free_cashflow=a.fcff;f.fcff_abgeleitet=a;if(f.capex_bericht)f.capex_bericht={...f.capex_bericht,fcff:a.fcff};
}
