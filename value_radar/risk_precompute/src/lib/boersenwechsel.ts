// Abschlüsse nach einem Börsenwechsel (boersenwechsel_v1, seit 02.01.2027, P109). ROIC führt Kurs und Profil sofort unter der neuen
// Notierung, die Abschlüsse aber weiter unter der alten (General Motors: NYSE bis 16.11.2026, Kraft Heinz: NASDAQ bis 11.09.2026).
// Ohne Abschlüsse blieb der Fair Value offen. Die Zeilen der alten Notierung gelten nur, wenn die neue keinen Unternehmenswert hat, ISIN
// und CIK beider Profile gleich sind und die alte nicht mehr gehandelt wird. Dieselbe Regel steht in der Pipeline (roic.py).
type Row=Record<string,any>;
export const BOERSENWECHSEL_METHODE='boersenwechsel_v1',WECHSEL_BOERSEN=['NYSE','NASDAQ','NYSEAMERICAN'];
/** Gesetzt: ab 3 Tagen ohne Kurs gilt die alte Notierung als beendet; nach 400 Tagen sind ihre Abschlüsse zu alt. */
export const WECHSEL_MIN_TAGE=3,WECHSEL_MAX_TAGE=400;
export type Boersenwechsel={methode:string;symbol:string;frueher:string;isin:string;cik:string;letzter_kurs:string};
const erste=(x:any):Row|null=>Array.isArray(x)?x[0]??null:Array.isArray(x?.data)?x.data[0]??null:x&&typeof x==='object'&&!('data' in x)?x:null;
/** true nur bei einer Antwort ohne Zeilen; ein Ausfall (null) ist kein Beleg für fehlende Abschlüsse. */
export const ohneZeilen=(x:any)=>Array.isArray(x)?!x.length:Array.isArray(x?.data)&&!x.data.length;
export const teile=(s:unknown):[string,string]=>{const t=String(s??''),i=t.indexOf(':');return i<0?['','']:[t.slice(0,i),t.slice(i+1)]};
export function frueherePaare(symbol:string):string[]{const [b,k]=teile(symbol);return WECHSEL_BOERSEN.includes(b)&&k?WECHSEL_BOERSEN.filter(x=>x!==b).map(x=>x+':'+k):[]}
export function boersenwechselBeleg(symbol:string,frueher:string,neu:{profil:any;kurs:any},alt:{profil:any;kurs:any}):Boersenwechsel|null{
 const p=erste(neu.profil),q=erste(neu.kurs),p0=erste(alt.profil),q0=erste(alt.kurs);
 if(!p?.isin||!p.cik||p0?.isin!==p.isin||p0?.cik!==p.cik||!q?.currency||q0?.currency!==q.currency)return null;
 const tage=(Date.parse(String(q.date).slice(0,10))-Date.parse(String(q0?.date).slice(0,10)))/86400000;
 return tage>=WECHSEL_MIN_TAGE&&tage<=WECHSEL_MAX_TAGE?{methode:BOERSENWECHSEL_METHODE,symbol,frueher,isin:p.isin,cik:p.cik,letzter_kurs:String(q0!.date).slice(0,10)}:null;
}
/** Zeilen der alten Notierung unter der heutigen, jede mit ihrer Herkunft (symbol_quelle). */
export function umschreiben(x:any,w:Boersenwechsel):unknown{
 const l:Row[]=Array.isArray(x)?x:Array.isArray(x?.data)?x.data:[];
 return {data:l.filter(z=>z?.symbol===w.frueher).map(z=>({...z,symbol:w.symbol,symbol_quelle:w.frueher}))};
}
/** Prüft eine gelieferte Aussage beim Lesen erneut; null, wenn sie nicht zu dieser Notierung gehört. */
export function boersenwechselPruefen(x:unknown,symbol:unknown,isin:unknown):Boersenwechsel|null{
 const w=x as Boersenwechsel|null|undefined;
 return w?.methode===BOERSENWECHSEL_METHODE&&w.symbol===symbol&&!!isin&&w.isin===isin&&frueherePaare(w.symbol).includes(w.frueher)&&/^\d{4}-\d{2}-\d{2}$/.test(w.letzter_kurs)?w:null;
}
export const boersenwechselText=(w:Boersenwechsel|null|undefined):string|null=>w?.methode===BOERSENWECHSEL_METHODE
 ?`Abschlusszahlen von ROIC stehen noch unter der früheren Notierung ${w.frueher} (Börsenwechsel, letzter Kurs dort ${w.letzter_kurs.split('-').reverse().join('.')}); ISIN und Firmennummer sind gleich.`:null;
