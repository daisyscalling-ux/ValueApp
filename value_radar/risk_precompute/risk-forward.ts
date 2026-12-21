// Vorwärtstest des Risikoscores (risiko_vorwaerts_v1, seit 21.12.2026, P22, Entscheidung des Nutzers „Vorwärtstest Gesamtmodell“).
// Rechnet den vollen Score (riskConstruct, alle fünf Blöcke) im Bewertungslauf mit denselben Eingaben, die die Einzelanalyse
// in der App zusammenstellt (src/risk_view.ts): Kurshistorie und Marktvergleich aus cf_risk.json (selectPreparedRisk),
// Branchenprüfung aus den risk_app-Teilen (selectManifest, selectCoverage, SHA-256 geprüft), höchstens fünf Peer-Historien,
// Führung und Recht (frAuszug, checkFuehrungRecht), Bewertung und Fund aus evaluateStock. Keine eigene Rechnung, keine
// Änderung am Score: Das Ergebnis ist ein datierter Stand, der später gegen den Kursverlauf ausgewertet wird.
// Abweichung zur App: Die App lädt eine fehlende oder alte Historie live bei ROIC nach; hier bleibt sie offen (Grund im Stand).
import {riskConstruct} from './src/lib/risk-construct';
import {marketCountry} from './src/lib/risk-context';
import {checkFuehrungRecht,frAuszug} from './src/lib/fuehrung-recht';
import {selectPreparedRisk} from './worker/risk-precompute';
import {selectCoverage,selectManifest} from './worker/risk-coverage';
import {marketProxy} from './worker/risk-benchmark';
import type {FairValueResult} from './src/lib/valuation';
type Row=Record<string,any>;
export const RV_METHOD='risiko_vorwaerts_v1';
export const RV_PEER_HISTORIES=5;   // wie risk_view.ts: peerRows.slice(0,5)
export type RvDaten={risk:Row|null;manifest:Row|null;shard:(hash:string)=>Row|null;fuehrung:unknown;now:number};
const up=(v:unknown)=>String(v??'').trim().toUpperCase();
const r1=(v:unknown)=>typeof v==='number'&&Number.isFinite(v)?Math.round(v*10)/10:null;
/** Referenzzeile wie /api/peers: Universumszeile, darüber Ticker und Name der Anfrage, Sektor und Branche klein geschrieben. */
export function referenceRow(row:Row|null,fund:Row):Row{
 const t:Row={...(row??{}),ticker:up(fund.ticker),name:String(fund.name||'')};
 if(fund.sector)t.sector=String(fund.sector).toLowerCase();if(fund.industry)t.industry=String(fund.industry).toLowerCase();
 for(const k of ['currency','country','isin','sub_industry'])if(fund[k])t[k]=String(fund[k]);
 return t;
}
/** Branchenprüfung wie /api/risk-coverage: Manifest, Teil mit passender Prüfsumme und gleichem Stand, dann selectCoverage. */
export function coverageFor(d:RvDaten,listing:string):Row|null{
 const target=selectManifest(d.manifest,listing,d.now);if(!target)return null;
 const shard=d.shard(target.hash);if(!shard||shard.generatedAt!==target.generatedAt)return null;
 return selectCoverage(shard,listing,d.now);
}
export function riskForward(listing:string,fund:Row,valuation:FairValueResult|undefined,universeRow:Row|null,peers:Row[],d:RvDaten){
 const sym=up(listing),offen:string[]=[];
 if(!/^[A-Z0-9_-]+:[A-Z0-9._-]+$/.test(sym))return {method:RV_METHOD,listing:sym,error:'Notierung ungültig'};
 // In der App ist fund.ticker die Notierung (risk-history prüft d.symbol===fund.ticker); der Scanner führt den Yahoo-Ticker.
 const f={...fund,ticker:sym};
 const history=selectPreparedRisk(d.risk,sym,false,d.now);if(!history)offen.push('Kurshistorie nicht vorbereitet oder älter als 36 h');
 const coverage=coverageFor(d,sym);if(!coverage)offen.push('Branchenprüfung fehlt oder älter als 36 h');
 const country=marketCountry(f,universeRow),proxy=country?marketProxy(country):'';
 const market=proxy?selectPreparedRisk(d.risk,proxy,true,d.now):null;if(!market)offen.push(country?'Marktvergleich nicht vorbereitet':'Land der Notierung unbekannt');
 const peerRows=peers.slice(0,RV_PEER_HISTORIES);
 const peerHistories=peerRows.map(p=>{const s=up(p.listing_symbol||p.ticker);return s.includes(':')?selectPreparedRisk(d.risk,s,false,d.now):null}).filter((x):x is Row=>!!x);
 const gov=checkFuehrungRecht(d.fuehrung?frAuszug(d.fuehrung,sym):null,{listing:up(fund._listing_symbol||sym),isin:fund.isin,currency:String(fund._native_currency??fund.currency??'')},d.now);
 const r=riskConstruct({history,fund:f,now:d.now,market,peerHistories,coverage,valuation,reference:referenceRow(universeRow,fund),peerRows:peers,governance:gov.daten});
 return {
  method:RV_METHOD,listing:sym,version:r.version,profile:r.profile,score:r.partialScore,baseScore:r.baseScore,surcharge:r.surcharge,coverage:r.coverage,
  blocks:Object.fromEntries(r.blocks.map(b=>[b.block,{score:b.score,filled:b.filled}])),
  eventPoints:r.eventPoints,governancePoints:r.governancePoints,
  vol:r1(typeof history?.statistics?.vol==='number'?history.statistics.vol*100:null),observations:r.observations??null,
  historyRetrievedAt:history?.retrievedAt??null,marketProxy:market?proxy:null,peerHistories:peerHistories.length,peerRows:peerRows.length,
  coverageGeneratedAt:coverage?.generatedAt??null,offen,
 };
}
