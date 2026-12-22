// Vertauschte Geschäftsjahre beim Anbieter (jahrestausch_edinet_v1, seit 22.12.2026, P47; Pipeline fundamental_export/jahrestausch.py).
// Bei Mitsubishi Heavy, JPX und Sompo führen Yahoo und ROIC die Erfolgsrechnung bis März 2026 unter März 2025 und umgekehrt. Die
// Pipeline belegt das über den EDINET-Bericht und berichtigt den Abschluss. Hier wird der Beleg beim Lesen neu gerechnet, danach
// werden die ROIC-Jahreszeilen getauscht. Was beide Jahre mischt (EBITDA, Multiples, Aktienzahl), bleibt offen.
export const JAHRESTAUSCH_METHODE='jahrestausch_edinet_v1',TAUSCH_GEWINN_GLEICH=0.001,TAUSCH_EPS_TOLERANZ=0.02,TAUSCH_VERSCHIEDEN=0.02,TAUSCH_MAX_ALTER_TAGE=30;
type Row=Record<string,any>;
const DAY=86400000,zahl=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
const nah=(a:unknown,b:unknown,t:number)=>zahl(a)&&zahl(b)&&Math.abs(a-b)<=t*Math.max(Math.abs(a),Math.abs(b));
/** Gültiger Beleg derselben Notierung oder null. Vorberechnete Aussagen zählen nicht, alle Vergleiche werden wiederholt. */
export function jahrestauschBeleg(s:Row|null|undefined,now=Date.now()):Row|null{
 const b=s?.jahrestausch;
 if(!b||typeof b!=='object'||b.methode!==JAHRESTAUSCH_METHODE||b.waehrung!=='JPY'||typeof s?.symbol!=='string'||!s.symbol.startsWith('TSE:'))return null;
 const i=b.inputIdentity,e=b.edinet,neu=b.anbieter?.zeile_end,alt=b.anbieter?.zeile_vorjahr;
 if(i?.listing_symbol!==s.symbol||!/^JP[0-9A-Z]{10}$/.test(String(i?.isin??''))||b.end!==s.annual?.end||s.annual?.currency!=='JPY')return null;
 const abstand=(Date.parse(b.end)-Date.parse(b.vorjahr_end))/DAY,alter=(now-Date.parse(b.geprueft_am))/DAY;
 if(!(abstand>=360&&abstand<=370)||!(alter>=-0.01&&alter<=TAUSCH_MAX_ALTER_TAGE))return null;
 if(!/^S[0-9A-Z]{7}$/.test(String(e?.docID??''))||!/^[0-9a-f]{64}$/.test(String(e?.sha256??''))||!String(e?.source_url??'').startsWith('https://disclosure2.edinet-fsa.go.jp/'))return null;
 if(!nah(alt?.net_income,e.net_income,TAUSCH_GEWINN_GLEICH)||!nah(alt?.eps_trailing,e.eps,TAUSCH_EPS_TOLERANZ))return null;
 if(!zahl(neu?.net_income)||nah(neu.net_income,e.net_income,TAUSCH_VERSCHIEDEN))return null;
 if(e.vorjahr_net_income!==null&&!nah(neu.net_income,e.vorjahr_net_income,TAUSCH_GEWINN_GLEICH))return null;
 return b;
}
const IDENT=new Set(['id','symbol','period_type','period_end_date','fiscal_year','period_label','currency','price_currency','fx_applied','object']);
const GEMISCHT=/ebitda|sh_for|num_sh/,EV_TAUSCH=['ttm_net_sales','ttm_oper_inc','ttm_ebit','ttm_net_income'];
/** ROIC-Rohblöcke mit getauschten Erfolgsrechnungen; nur wenn die Zeilen noch zum Beleg passen (sonst hat ROIC berichtigt). */
export function jahrestauschRoic<T extends Row>(raw:T,b:Row|null):T{
 if(!b)return raw;
 const liste=(x:any):Row[]|null=>Array.isArray(x)?x:Array.isArray(x?.data)?x.data:Array.isArray(x?.results)?x.results:null;
 const paar=(x:any)=>{const l=liste(x)??[],f=(d:string)=>l.filter((z)=>z?.period_end_date===d&&(z.period_type??'annual')==='annual');const n=f(b.end),a=f(b.vorjahr_end);return n.length===1&&a.length===1?[n[0],a[0]] as const:null;};
 const inc=paar(raw.income);
 if(!inc||!nah(inc[0].is_net_income,b.anbieter.zeile_end.net_income,TAUSCH_GEWINN_GLEICH)||!nah(inc[1].is_net_income,b.anbieter.zeile_vorjahr.net_income,TAUSCH_GEWINN_GLEICH))return raw;
 const mit=(x:any,neu:(z:Row,partner:Row|null)=>Row)=>{const p=paar(x),l=liste(x);if(!p||!l)return x;const m=l.map((z)=>z===p[0]?neu(z,p[1]):z===p[1]?neu(z,p[0]):z);return Array.isArray(x)?m:Array.isArray(x.data)?{...x,data:m}:{...x,results:m};};
 return {...raw,
  income:mit(raw.income,(z,p)=>Object.fromEntries([...new Set([...Object.keys(z),...Object.keys(p!)])].map((k)=>[k,IDENT.has(k)?z[k]:GEMISCHT.test(k)?null:p![k]]))),
  enterprise_value:mit(raw.enterprise_value,(z,p)=>({...z,...Object.fromEntries(Object.keys(z).filter((k)=>/^ev_to_ttm|ttm_ebitda/.test(k)).map((k)=>[k,null])),...Object.fromEntries(EV_TAUSCH.filter((k)=>k in z||k in p!).map((k)=>[k,p![k]??null]))})),
  multiples:mit(raw.multiples,(z)=>({...z,...Object.fromEntries(Object.keys(z).filter((k)=>/price_earnings|pe_ratio|sales|ebit/.test(k)).map((k)=>[k,null]))})),
 };
}
/** Aus der Erfolgsrechnung abgeleitete ROIC-Felder des falschen Jahres: entfernen, der berichtigte Abschluss setzt sie neu. */
export const TAUSCH_FELDER=['eps_trailing','net_income','revenue','ebit','ebitda','gross_margin','operating_margin','profit_margin','ebitda_margin','roe','roa','roic','revenue_growth','earnings_growth','net_debt_ebitda','ev_ebitda','pe_trailing','ps'];
