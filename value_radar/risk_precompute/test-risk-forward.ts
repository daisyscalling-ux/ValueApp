// Tests Vorwärtstest des Risikoscores (risk-forward.ts, risiko_vorwaerts_v1). Testbestand: echte Ausschnitte vom 21.12.2026
// (cf_risk.json: Micron, fünf Peers, SPY; risk_app-Teil mit der Micron-Zeile), fixtures/risiko-vorwaerts.json.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import crypto from 'node:crypto';
import {riskForward,referenceRow,coverageFor,RV_METHOD,type RvDaten} from './risk-forward';
import {riskConstruct} from './src/lib/risk-construct';
import {selectPreparedRisk} from './worker/risk-precompute';
import {selectCoverage} from './worker/risk-coverage';
const fix=JSON.parse(fs.readFileSync('value_radar/risk_precompute/fixtures/risiko-vorwaerts.json','utf8'));
const now=Date.parse(fix.shard.generatedAt)+3600_000;
const sha=(s:string)=>crypto.createHash('sha256').update(s).digest('hex');
const daten=(patch:Partial<RvDaten>={}):RvDaten=>({risk:fix.risk,manifest:fix.manifest,fuehrung:null,now,
 shard:(h:string)=>sha(fix.shardText)===h?JSON.parse(fix.shardText):null,...patch});
const fund={ticker:'MU',name:'Micron Technology, Inc.',sector:'Technology',industry:'Semiconductors',currency:'USD',isin:'US5951121038',country:'US',price:806.37};
const universeRow={ticker:'MU',listing_symbol:'NASDAQ:MU',isin:'US5951121038',currency:'USD',country:'US',sector:'Technology'};
const peers=['NASDAQ:AMD','NASDAQ:NVDA','NASDAQ:INTC','NASDAQ:QCOM','NASDAQ:AVGO','NASDAQ:TXN'].map(s=>({ticker:s.split(':')[1],listing_symbol:s,name:s}));

// 1. Gleiche Eingaben wie risk_view.ts ergeben dasselbe Ergebnis wie riskConstruct direkt.
const r=riskForward('nasdaq:mu',fund,undefined,universeRow,peers,daten()) as any;
assert.equal(r.method,RV_METHOD);assert.equal(r.listing,'NASDAQ:MU');assert.deepEqual(r.offen,[]);
const history=selectPreparedRisk(fix.risk,'NASDAQ:MU',false,now),market=selectPreparedRisk(fix.risk,'SPY',true,now);
const peerHistories=peers.slice(0,5).map(p=>selectPreparedRisk(fix.risk,p.listing_symbol,false,now)).filter(Boolean) as any[];
const coverage=selectCoverage(JSON.parse(fix.shardText),'NASDAQ:MU',now);
const direkt=riskConstruct({history,fund:{...fund,ticker:'NASDAQ:MU'},now,market,peerHistories,coverage,valuation:undefined,reference:referenceRow(universeRow,fund),peerRows:peers,governance:null});
assert.ok(history&&market&&coverage);
assert.equal(r.score,direkt.partialScore);assert.equal(r.coverage,direkt.coverage);assert.equal(r.version,direkt.version);
assert.deepEqual(r.blocks,Object.fromEntries(direkt.blocks.map(b=>[b.block,{score:b.score,filled:b.filled}])));
assert.equal(r.marketProxy,'SPY');assert.equal(r.peerRows,5,'höchstens fünf Peer-Historien wie risk_view.ts');assert.equal(r.peerHistories,peerHistories.length);
assert.equal(r.coverageGeneratedAt,fix.shard.generatedAt);assert.equal(typeof r.vol,'number');

// 2. Kurshistorie älter als 36 h: offen mit Grund, kein Nachladen.
const spaet=riskForward('NASDAQ:MU',fund,undefined,universeRow,peers,daten({now:Date.parse(history!.retrievedAt)+37*3600_000})) as any;
assert.ok(spaet.offen.includes('Kurshistorie nicht vorbereitet oder älter als 36 h'));assert.equal(spaet.historyRetrievedAt,null);
assert.ok(spaet.blocks['Kursrisiko'].filled<r.blocks['Kursrisiko'].filled,'Kursblock nicht befüllt');

// 3. Ungültige Notierung: Fehler statt Rechnung.
for(const s of ['MU','','NASDAQ:','NASDAQ MU'])assert.deepEqual(riskForward(s,fund,undefined,universeRow,peers,daten()),{method:RV_METHOD,listing:s.trim().toUpperCase(),error:'Notierung ungültig'});

// 4. Branchenprüfung: falsche Prüfsumme, anderer Stand, fremde Notierung, altes Manifest.
assert.equal(coverageFor(daten({shard:()=>null}),'NASDAQ:MU'),null);
assert.equal(coverageFor(daten({shard:()=>({...JSON.parse(fix.shardText),generatedAt:'2026-12-20T00:00:00Z'})}),'NASDAQ:MU'),null);
assert.equal(coverageFor(daten(),'NYSE:MU'),null);
assert.equal(coverageFor(daten({now:Date.parse(fix.manifest.generatedAt)+37*3600_000}),'NASDAQ:MU'),null);
const ohne=riskForward('NASDAQ:MU',fund,undefined,universeRow,peers,daten({shard:()=>null})) as any;
assert.ok(ohne.offen.includes('Branchenprüfung fehlt oder älter als 36 h'));assert.equal(ohne.coverageGeneratedAt,null);

// 5. Land unbekannt: kein Marktvergleich, Grund im Stand; Land nur aus der Universumszeile mit gleicher Notierung oder ISIN.
const ohneLand=riskForward('NASDAQ:MU',{...fund,country:''},undefined,{...universeRow,listing_symbol:'NYSE:X',isin:'US0000000000'},peers,daten()) as any;
assert.equal(ohneLand.marketProxy,null);assert.ok(ohneLand.offen.includes('Land der Notierung unbekannt'));
const ausZeile=riskForward('NASDAQ:MU',{...fund,country:''},undefined,universeRow,peers,daten()) as any;
assert.equal(ausZeile.marketProxy,'SPY','Land aus der Universumszeile derselben Notierung');

// 6. Peers ohne Börsenkürzel werden nicht nachgeladen (die App lädt sie live; hier offen).
const ohnePeerNotierung=riskForward('NASDAQ:MU',fund,undefined,universeRow,peers.map(p=>({...p,listing_symbol:undefined})),daten()) as any;
assert.equal(ohnePeerNotierung.peerHistories,0);

// 7. Referenzzeile wie /api/peers: Sektor und Branche klein, Ticker der Anfrage.
assert.deepEqual(referenceRow({ticker:'X',listing_symbol:'NASDAQ:MU',country:'US'},{ticker:'nasdaq:mu',name:'M',sector:'Technology',industry:'Semis',isin:'US5951121038'}),
 {ticker:'NASDAQ:MU',listing_symbol:'NASDAQ:MU',country:'US',name:'M',sector:'technology',industry:'semis',isin:'US5951121038'});

// 8. Führung und Recht: unbekanntes Format zählt nicht (0 Punkte).
const fr=riskForward('NASDAQ:MU',fund,undefined,universeRow,peers,daten({fuehrung:{schema:9}})) as any;
assert.equal(fr.governancePoints,0);
console.log('Vorwärtstest Risikoscore: Gleichlauf mit riskConstruct, Frische, Identität, Branchenprüfung, Land, Peers, Führung geprüft');
