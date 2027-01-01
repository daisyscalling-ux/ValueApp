import assert from 'node:assert/strict';import {historyBalances} from './export-history-backfill';import {assessBalance} from './balance-profile';
const now=Date.parse('2026-10-31T12:00:00Z'),ts=new Date(now).toISOString();
const row={listing_symbol:'NYSE:EX',ticker:'EX',isin:'US0378331005',currency:'USD',industry:'Software',metadata_asof:ts};
const identity=Object.fromEntries(['listing_symbol','ticker','isin','currency','security_type','share_class'].map(k=>[k,(row as any)[k]]));
const a={symbol:'NYSE:EX',purpose:'standalone_balance_risk_context',source:'ROIC v3 annual statements',end:'2020-12-31',period_type:'annual',currency:'USD',fields:{total_assets:100,total_debt:20,cash:10,operating_cashflow:15,capex:5,equity:40,net_income:8}};
const u={kandidaten:[row]},coverage={stocks:[{symbol:'NYSE:EX',domains:{identity:{state:'available'}}}]};
const cache={schema:1,method:'roic-annual-history-v1',stocks:{'NYSE:EX':{inputIdentity:identity,retrievedAt:ts,annuals:[a]}}};
const out=historyBalances(u,coverage,cache,now);assert.equal(out.stocks['NYSE:EX'].balances[0].metrics.netDebtAssets.value,.1);assert.equal(out.stocks['NYSE:EX'].balances[0].metrics.fcfAssets.value,.1);
assert.equal(assessBalance(row,a,ts,true,now).state,'missing');
assert.equal(Object.keys(historyBalances(u,coverage,{...cache,stocks:{'NYSE:EX':{...cache.stocks['NYSE:EX'],inputIdentity:{...identity,isin:'other'}}}},now).stocks).length,0);
assert.equal(Object.keys(historyBalances({kandidaten:[row,row]},coverage,cache,now).stocks).length,0);
assert.equal(Object.keys(historyBalances(u,{stocks:[]},cache,now).stocks).length,0);
assert.equal(Object.keys(historyBalances(u,coverage,{...cache,stocks:{'NYSE:EX':{...cache.stocks['NYSE:EX'],retrievedAt:'2026-01-01'}}},now).stocks).length,0);
// Mehrjaehrige Cash-Conversion (13.11.2026): drei aufeinanderfolgende Jahre noetig, Summe FCF / Summe Gewinn
const years=['2023-12-31','2024-12-31','2025-12-31'].map((end,i)=>({...a,end,fields:{...a.fields,operating_cashflow:15+i,capex:5,net_income:8+i}}));
const cc=historyBalances(u,coverage,{...cache,stocks:{'NYSE:EX':{...cache.stocks['NYSE:EX'],annuals:years}}},now).stocks['NYSE:EX'].cashConversion;
assert.deepEqual(cc.periods.map((p:any)=>p.capex),[5,5,5],'Investitionen je Jahr für den Abgleich mit Yahoo (P95)');assert.equal(cc.state,'available');assert.equal(cc.years,3);assert.ok(Math.abs(cc.raw-(10+11+12)/(8+9+10))<1e-12);
assert.equal(historyBalances(u,coverage,{...cache,stocks:{'NYSE:EX':{...cache.stocks['NYSE:EX'],annuals:years.slice(1)}}},now).stocks['NYSE:EX'].cashConversion.state,'missing');
assert.equal(historyBalances(u,coverage,{...cache,stocks:{'NYSE:EX':{...cache.stocks['NYSE:EX'],annuals:years.map(y=>({...y,source:'Yahoo'}))}}},now).stocks['NYSE:EX'],undefined,'other source not used');
console.log('Historical evaluation isolated from current annual freshness; identity, duplicates and cache age verified');
assert.equal(Object.keys(historyBalances(u,coverage,{...cache,stocks:{'NYSE:EX':{...cache.stocks['NYSE:EX'],annuals:[a,{...a,fields:{...a.fields,total_assets:200}}]}}},now).stocks).length,0);
// Behaltenes Jahr (roic_jahr_bestand_v1, P125): zählt für die Cash-Conversion, trägt aber sein eigenes Abrufdatum.
const behalten=historyBalances(u,coverage,{...cache,stocks:{'NYSE:EX':{...cache.stocks['NYSE:EX'],annuals:[{...years[0],bestand:'roic_jahr_bestand_v1',retrievedAt:'2026-08-01T00:00:00.000Z'},...years.slice(1)]}}},now).stocks['NYSE:EX'];
assert.equal(behalten.cashConversion.years,3);assert.deepEqual(behalten.balances.map((b:any)=>b.period),['2024-12-31','2025-12-31'],'Abruf älter als 45 Tage zählt nicht als frische Beobachtung');
