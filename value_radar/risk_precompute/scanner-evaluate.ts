// Scanner-Werte aus dem App-Rechenweg (evaluateStock). Eingabe: JSON {universe:[Zeilen], funds:{ticker: fund}},
// Ausgabe: JSON {ticker: Felder|{error}}. Peers wie in der App: selectPeers ueber das (identitaetsgepruefte) Universum.
// Bilanz als Rang im Profil (financial-health.ts): erster Durchgang sammelt die Rohwerte aller frisch gerechneten Titel
// (ergaenzt um uebernommene Zeilen aus dem App-Rechenweg), zweiter Durchgang rechnet mit dieser Verteilung.
// Aufruf aus export_cf.py ueber ts_bewertung.py; gebaut im Workflow precompute-3tage mit esbuild.
import {scannerFields} from './src/lib/scanner-evaluation';
import {selectPeers} from './src/lib/peer-selection';
import {safeUniverse} from './src/lib/listing-identity';
import {financialHealth,healthProfile,type HealthDistribution} from './src/lib/financial-health';
import {evaluateStock} from './src/lib/evaluation';
import {riskForward,type RvDaten} from './risk-forward';
import {jahresreiheOffen} from './jahresreihe-offen';
import {kbvFuerLuecken} from './kbv-roic-luecken';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
const [input,output]=process.argv.slice(2);
const data=JSON.parse(fs.readFileSync(input,'utf8')) as {universe?:Record<string,unknown>[];funds:Record<string,any>};
const universe=safeUniverse(Array.isArray(data.universe)?data.universe:[]),byTicker=new Map(universe.map(r=>[String(r.ticker),r]));
const coverageOf=(fund:any)=>fund._risk_coverage&&typeof fund._risk_coverage==='object'?fund._risk_coverage:null;
const raw=new Map<string,{raw:number;profile:string}>();
for(const r of universe)if(r.scanner_method==='ts-evaluate-v1'&&typeof r.health_raw==='number'&&Number.isFinite(r.health_raw)&&typeof r.health_profile==='string')raw.set(String(r.ticker),{raw:r.health_raw,profile:r.health_profile});
for(const [ticker,fund] of Object.entries(data.funds??{})){
 raw.delete(ticker);
 try{const h=financialHealth(fund,coverageOf(fund)),p=healthProfile(h);if(h.score!==null&&p)raw.set(ticker,{raw:h.score,profile:p});}catch{}
}
const dist:HealthDistribution={};
for(const v of raw.values())(dist[v.profile]??=[]).push(v.raw);
const out:Record<string,unknown>={};
// Seit 21.12.2026 (P42): Ein unaufgelöster Zinsverweis (bewertung_eingaben_v1 speichert die Zinsdatei einmal und je Titel
// nur "zinsen") darf nicht still zur US-Konstante führen. Eingaben nur über ts_bewertung.eingaben_laden.
// Vorwärtstest des Risikoscores (risiko_vorwaerts_v1, seit 21.12.2026, P22): nur mit RISK_FORWARD_DATA (Ordner daten), den
// ts_bewertung.py im zweiten Durchgang setzt. Rechnet riskConstruct mit Fund und Bewertung aus evaluateStock (wie scannerFields)
// und schreibt das Ergebnis unter risiko_vorwaerts; die Bewertungsfelder bleiben unberührt.
const RV_DIR=process.env.RISK_FORWARD_DATA||'';
const lies=(name:string)=>{try{return JSON.parse(fs.readFileSync(path.join(RV_DIR,name),'utf8'))}catch{return null}};
const rv:RvDaten|null=RV_DIR?{risk:lies('cf_risk.json'),manifest:lies('cf_risk_app_manifest.json'),fuehrung:lies('cf_fuehrung_recht.json'),now:Date.now(),
 shard:(hash:string)=>{try{const b=fs.readFileSync(path.join(RV_DIR,'risk_app',hash+'.json'));return crypto.createHash('sha256').update(b).digest('hex')===hash?JSON.parse(b.toString('utf8')):null}catch{return null}}}:null;
const ZINS_VERWEIS='Zinsverweis nicht aufgelöst (_rates = "zinsen"): Eingaben über ts_bewertung.eingaben_laden laden';
for(const [ticker,fund] of Object.entries(data.funds??{})){
 if(typeof fund?._rates==='string'){out[ticker]={error:ZINS_VERWEIS};continue;}
 try{
  const row=byTicker.get(ticker);
  const peers=row?selectPeers({...row,...Object.fromEntries(['sector','industry','currency','isin','sub_industry'].filter(k=>fund[k]).map(k=>[k,fund[k]]))},universe):null;
  out[ticker]=scannerFields(fund,peers,coverageOf(fund),dist);
  // Leere Jahre der Kennzahlen-Tabelle (P96), nur Messung: Die Jahresreihe entsteht erst in evaluateStock. Ein Fehler hier
  // lässt die Bewertung unberührt (Feld fehlt = nicht geprüft).
  let e:ReturnType<typeof evaluateStock>|null=null;
  try{e=evaluateStock({...fund},null,peers,coverageOf(fund),dist);(out[ticker] as Record<string,unknown>).jahresreihe_offen=jahresreiheOffen(e.fund as Record<string,any>);}catch{}
  // KBV aus ROIC für Jahre, in denen es der Tabelle fehlt (kbv_roic_v1, P109), nur für tabellen-luecken.ts.
  try{const k=kbvFuerLuecken(fund);if(k)(out[ticker] as Record<string,unknown>).kbv_roic=k;}catch{}
  if(rv){try{const listing=String(row?.listing_symbol||fund._listing_symbol||'');e??=evaluateStock({...fund},null,peers,coverageOf(fund),dist);
   (out[ticker] as Record<string,unknown>).risiko_vorwaerts=riskForward(listing,e.fund as Record<string,any>,e.fv,row??null,peers??[],rv);
  }catch(err){(out[ticker] as Record<string,unknown>).risiko_vorwaerts={error:String(err).slice(0,200)}}}
 }catch(e){out[ticker]={error:String(e).slice(0,200)}}
}
fs.writeFileSync(output,JSON.stringify(out));
