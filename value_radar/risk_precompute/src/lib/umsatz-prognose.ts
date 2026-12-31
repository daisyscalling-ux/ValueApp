/**
 * umsatz-prognose.ts - Umsatzkonsens für die zwei kommenden Geschäftsjahre in der Kennzahlen-Tabelle (umsatz_prognose_v1,
 * seit 25.12.2026, P73, Wunsch des Nutzers). Nur Anzeige, scoreContribution 0.
 * Quelle: Ergänzungsdatei revenue_estimates (Yahoo), schon für dieselbe Notierung geprüft (_je_aktie_quelle).
 *
 * Regeln (Messung 25.12.2026, 1.310 vergleichbare Titel):
 * - Methode, nutzbar, höchstens 7 Tage alt, Währung der Tabelle; das laufende Jahr endet 365 ± 20 Tage nach dem letzten Abschluss.
 * - Vorjahresumsatz laut Yahoo höchstens 3 % neben dem Abschluss: gezeigt (925 Titel).
 * - Sonst offen: Meist misst der Konsens anders (Zinsüberschuss statt Gesamterträge, Umsatz ohne Tabaksteuer). Neben dem Ist
 *   sähe das wie ein Einbruch aus (Imperial Brands −68 %).
 * - Ausnahme Yen-Abschluss ohne Finanz- und Immobilienwerte: Yahoo liefert dort falsche Vorjahreswerte (Inpex 9 % des Ist),
 *   die Schätzung selbst passt (189 Titel, Median +10 % zum Ist; geprüfte Titel +7 %). Gezeigt mit Kennzeichnung, wenn sie
 *   beim 0,7- bis 2-Fachen des Ist liegt.
 */
import {istFinanzwert} from './scores';
export const UMSATZ_PROGNOSE_METHODE='umsatz_prognose_v1', UP_KONSENS_METHODE='consensus_revenue_trend_0y_1y_v1';
export const UP_MAX_ALTER_TAGE=7, UP_ABGLEICH=0.03, UP_GJ_TAGE=20, UP_JPY_SPANNE=[0.7,2] as const;
type Row=Record<string,any>;
export type UmsatzJahr={n:1|2;wert:number;tief:number|null;hoch:number|null;analysten:number|null};
export type UmsatzPrognose={methode:typeof UMSATZ_PROGNOSE_METHODE;jahre:UmsatzJahr[];vorjahrFalsch:boolean;grund:string|null;stand:string|null};
export type LetztesJahr={ende:string;umsatz:number|null;waehrung:string};
const pos=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v)&&v>0;
const TAG=86400000;
/** Finanz- und Immobilienwerte messen den Umsatz im Konsens anders; ohne Sektor nicht entscheidbar, also wie Finanzwert. */
const ohneYenRegel=(fund:Row)=>{const s=String(fund.sector??'');return !s||istFinanzwert(s,fund)||/real estate|immobil/i.test(s)};
/** Yen-Ausnahme: Vorjahreswert der Quelle falsch, Schätzung aber beim 0,7- bis 2-Fachen des Ist. Auch für „Eigene Schätzung“ (P76). */
export const yenAusnahme=(waehrung:unknown,verhaeltnis:number,fund:Row|null|undefined):boolean=>
 !!fund&&waehrung==='JPY'&&!ohneYenRegel(fund)&&verhaeltnis>=UP_JPY_SPANNE[0]&&verhaeltnis<=UP_JPY_SPANNE[1];
/** r: revenue_estimates; ist: letzte Spalte der Tabelle in Anzeigewährung; fund: Sektor, _native_currency, _fx. */
export function umsatzPrognose(r:Row|null|undefined,ist:LetztesJahr,fund:Row,now=Date.now()):UmsatzPrognose{
 const offen=(grund:string):UmsatzPrognose=>({methode:UMSATZ_PROGNOSE_METHODE,jahre:[],vorjahrFalsch:false,grund,stand:null});
 if(!r)return offen('Umsatzkonsens fehlt');
 if(r.method!==UP_KONSENS_METHODE)return offen('Umsatzkonsens in unbekanntem Format');
 if(r.usable!==true)return offen(String(r.reason||'Umsatzkonsens nicht nutzbar').replace('fuer','für').replace('naechstes','nächstes').replace(/Geschaeft/g,'Geschäft').replace('widerspruechlich','widersprüchlich').replace('Waehrung der Schaetzung','Währung der Schätzung').replace('ausserhalb','außerhalb'));
 const at=Date.parse(r.as_of);
 if(!Number.isFinite(at)||at>now+3600000||now-at>UP_MAX_ALTER_TAGE*TAG)return offen(`Umsatzkonsens älter als ${UP_MAX_ALTER_TAGE} Tage`);
 // Anzeige in EUR (fundInEur): Faktor nur, wenn der Konsens in der Handelswährung vorliegt, die auch die Tabelle umgerechnet hat.
 const fx=r.currency===ist.waehrung?1:ist.waehrung==='EUR'&&r.currency===fund._native_currency&&pos(fund._fx)?fund._fx:null;
 if(!r.currency||fx===null)return offen(`Währungskonflikt: Umsatzkonsens in ${r.currency||'unbekannter Währung'}, Tabelle in ${ist.waehrung||'unbekannter Währung'}`);
 const p0=r.periods?.['0y'],p1=r.periods?.['+1y'],t0=Date.parse(p0?.fiscal_end),t1=Date.parse(p1?.fiscal_end),tI=Date.parse(ist.ende);
 if(!Number.isFinite(tI)||!pos(ist.umsatz))return offen('Letzter berichteter Umsatz fehlt, Schätzung nicht prüfbar');
 if(![t0,t1].every(Number.isFinite)||Math.abs((t0-tI)/TAG-365)>UP_GJ_TAGE||Math.abs((t1-t0)/TAG-365)>UP_GJ_TAGE)return offen('Geschäftsjahr der Schätzung schließt nicht an den letzten Abschluss an');
 if(!pos(p0.revenue_avg)||!pos(p1.revenue_avg))return offen('Umsatzkonsens nicht positiv');
 const vorjahr=typeof p0.year_ago_revenue==='number'&&Number.isFinite(p0.year_ago_revenue)?p0.year_ago_revenue*fx/ist.umsatz:null;
 const ok=vorjahr!==null&&Math.abs(vorjahr-1)<=UP_ABGLEICH;let vorjahrFalsch=false;
 if(!ok){
  const v=p0.revenue_avg*fx/ist.umsatz;
  if(yenAusnahme(r.currency,v,fund))vorjahrFalsch=true;
  else if(r.currency==='JPY'&&!ohneYenRegel(fund))return offen(`Vorjahreswert der Konsensquelle falsch und Schätzung beim ${v.toLocaleString('de-DE',{maximumFractionDigits:1})}-Fachen des letzten Umsatzes, nicht prüfbar`);
  else return offen(vorjahr===null?'Vorjahresumsatz im Konsens fehlt, Schätzung nicht prüfbar'
   :`Konsens und Abschluss messen den Umsatz vermutlich verschieden (Vorjahr laut Konsensquelle ${Math.round(vorjahr*100)} % des berichteten Umsatzes)`);
 }
 const jahr=(p:Row,n:1|2):UmsatzJahr=>{const s=pos(p.revenue_low)&&pos(p.revenue_high)&&p.revenue_low<=p.revenue_avg&&p.revenue_avg<=p.revenue_high;
  return {n,wert:p.revenue_avg*fx,tief:s?p.revenue_low*fx:null,hoch:s?p.revenue_high*fx:null,analysten:pos(p.analysts)?p.analysts:null}};
 return {methode:UMSATZ_PROGNOSE_METHODE,jahre:[jahr(p0,1),jahr(p1,2)],vorjahrFalsch,grund:null,stand:String(r.as_of).slice(0,10)};
}
