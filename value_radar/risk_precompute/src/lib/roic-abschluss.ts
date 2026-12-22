// ROIC-Jahresabschluss als gekennzeichneter Lückenfüller (roic_abschluss_v1, seit 22.12.2026, P36, Entscheidung des Nutzers;
// Pipeline fundamental_export/roic_abschluss.py). Yahoo füllt neue Geschäftsjahre seit Dezember 2026 kaum noch. Der Block
// `annual_roic` steht neben dem gespeicherten Yahoo-Abschluss des Vorjahres. Hier werden alle Prüfungen neu gerechnet; nur dann
// tritt er an dessen Stelle. Das EPS gilt nur belegt (EDINET, Vorjahr oder Freigabeliste auf 1 %), sonst bleibt es offen.
type Row=Record<string,any>;
export const ROIC_ABSCHLUSS_METHODE='roic_abschluss_v1',ROIC_ABSCHLUSS_QUELLE='ROIC v3 annual statements',RA_PROBE_TOLERANZ=0.01,RA_EPS_TOLERANZ=0.01,RA_EDINET_TOLERANZ=0.02,RA_MAX_ALTER_TAGE=7,RA_GJ_MAX_TAGE=460,RA_STICHTAG_TAGE=7;
export const RA_KERN=['revenue','net_income','equity','total_debt','cash','operating_cashflow'] as const;
const DAY=86400000,zahl=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
const nah=(a:unknown,b:unknown,t:number)=>zahl(a)&&zahl(b)&&Math.abs(a-b)<=t*Math.max(Math.abs(a),Math.abs(b));
const tage=(a:unknown,b:unknown)=>(Date.parse(String(a))-Date.parse(String(b)))/DAY;
const SHA=/^[0-9a-f]{64}$/,TAG=/^\d{4}-\d{2}-\d{2}$/;
/** Grund, warum der Block nicht gilt, oder null, wenn alle Prüfungen bestehen. */
export function roicAbschlussFehler(s:Row,now=Date.now()):string|null{
 const b=s.annual_roic,v=s.annual,a=b?.annual;
 if(b?.methode!==ROIC_ABSCHLUSS_METHODE)return 'unbekannte Methode';
 if(b.usable!==true)return typeof b.grund==='string'?b.grund:'ohne Grund';
 const i=b.inputIdentity,f=a?.fields??{},g=v?.fields??{},r=b.vorjahr?.roic??{};
 if(i?.listing_symbol!==s.symbol||!/^[A-Z]{2}[0-9A-Z]{10}$/.test(String(i?.isin??''))||typeof i?.roic_symbol!=='string')return 'Notierung oder ISIN passt nicht';
 if(!SHA.test(String(b.sha256??''))||a?.source!==ROIC_ABSCHLUSS_QUELLE||!String(a?.source_url??'').startsWith('https://www.roic.ai/'))return 'Herkunft nicht belegt';
 const alter=(now-Date.parse(b.as_of))/DAY;
 if(!(alter>=0&&alter<=RA_MAX_ALTER_TAGE))return `Abruf älter als ${RA_MAX_ALTER_TAGE} Tage`;
 if(v?.source!=='Yahoo annual statements'||v.period_type!=='annual'||a.period_type!=='annual'||!TAG.test(String(a.end))||b.end!==a.end||b.vorjahr?.end!==v.end)return 'Abschluss des Vorjahres fehlt oder passt nicht';
 if(!(tage(a.end,v.end)>=343&&tage(a.end,v.end)<=387)||!(Math.abs(tage(s.latest_fiscal_end,a.end))<=RA_STICHTAG_TAGE))return 'nicht das laut Yahoo letzte Geschäftsjahr';
 const gj=(now-Date.parse(a.end))/DAY;if(!(gj>=0&&gj<=RA_GJ_MAX_TAGE))return 'Stichtag außerhalb des Zeitfensters';
 if(typeof a.currency!=='string'||a.currency!==v.currency||i.currency!==a.currency)return 'andere Berichtswährung';
 const fehlt=RA_KERN.filter(k=>!zahl(f[k]));if(fehlt.length)return `Kernfelder fehlen (${fehlt.join(', ')})`;
 if(f.revenue<=0||f.total_debt<=0)return 'Umsatz oder Schulden mit 0 gemeldet';
 const ab=RA_KERN.filter(k=>!nah(r[k],g[k],RA_PROBE_TOLERANZ));if(ab.length)return `Vorjahresprobe nicht bestanden (${ab.join(', ')})`;
 if(s.symbol.startsWith('TSE:')){
  const e=b.edinet;
  if(!e||!/^S[0-9A-Z]{7}$/.test(String(e.docID??''))||!SHA.test(String(e.sha256??''))||!String(e.source_url??'').startsWith('https://disclosure2.edinet-fsa.go.jp/'))return 'EDINET-Beleg fehlt';
  if(!nah(f.net_income,e.net_income,RA_EDINET_TOLERANZ))return 'Gewinn weicht vom EDINET-Bericht ab';
 }
 return null;
}
/** Beleg des EPS neu geprüft (Entscheidung des Nutzers „nur belegtes EPS“). */
export function roicEpsBelegt(s:Row,now=Date.now()):boolean{
 const b=s.annual_roic,e=b?.eps_beleg,v=s.annual;
 if(s.symbol.startsWith('TSE:'))return e?.art==='edinet'&&e.docID===b.edinet?.docID&&b.annual?.field_sources?.eps_trailing?.derivation==='eps_edinet_v1'&&b.annual.field_sources.eps_trailing.docID===e.docID;
 const eigen=zahl(v?.fields?.eps_trailing)&&v.field_sources?.eps_trailing?.derivation!=='eps_roic_v1';
 if(eigen)return e?.art==='vorjahr'&&nah(b.vorjahr?.roic?.eps_trailing,v.fields.eps_trailing,RA_EPS_TOLERANZ);
 return e?.art==='freigabe'&&zahl(e.abweichung)&&Math.abs(e.abweichung)<=RA_EPS_TOLERANZ&&TAG.test(String(e.review_expires))&&now<=Date.parse(e.review_expires)+DAY;
}
/** Ergänzungsdatei mit dem geprüften ROIC-Abschluss an der Stelle des Vorjahres; sonst unverändert (mit Grund in issues). Idempotent. */
export function mitRoicAbschluss<T>(quelle:T,now=Date.now()):T{
 const s=quelle as Row|null|undefined;
 if(!s||typeof s!=='object'||!s.annual_roic||typeof s.symbol!=='string')return quelle;
 const rest:Row={...s};delete rest.annual_roic;
 const fehler=roicAbschlussFehler(s,now);
 if(fehler)return {...rest,issues:[...(s.issues??[]),`Neues Geschäftsjahr nicht aus ROIC übernommen: ${fehler}`]} as T;
 const b=s.annual_roic,a:Row={...b.annual,fields:{...b.annual.fields}};
 let hinweis=String(b.hinweis??'');
 if(zahl(a.fields.eps_trailing)&&!roicEpsBelegt(s,now)){delete a.fields.eps_trailing;hinweis+=' EPS offen: Beleg beim Lesen nicht bestätigt.';}
 delete rest.annual_bestaetigung;
 const issues=(s.issues??[]).filter((x:unknown)=>!/^(No current dated annual|Retained prior annual)/.test(String(x)));
 return {...rest,annual:a,annual_retrieved_at:b.as_of,issues:[...issues,...(b.issues??[])],roic_abschluss:{methode:ROIC_ABSCHLUSS_METHODE,end:a.end,vorjahr_end:b.vorjahr.end,eps_beleg:zahl(a.fields.eps_trailing)?b.eps_beleg.art:null,hinweis}} as T;
}
export const istRoicAbschluss=(a:Row|null|undefined)=>a?.source===ROIC_ABSCHLUSS_QUELLE;
