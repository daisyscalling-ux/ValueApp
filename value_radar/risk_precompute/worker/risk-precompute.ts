import {historyStatistics,RISK_SCHEMA} from '../src/lib/risk-statistics';
type Row=Record<string,any>;
const DEFAULT='https://raw.githubusercontent.com/daisyscalling-ux/ValueApp/main/value_radar/daten/cf_risk.json';
const memo=new Map<string,{until:number,data:Row|null,pending?:Promise<Row|null>}>();
export function selectPreparedRisk(data:Row|null,symbol:string,proxy=false,now=Date.now()):Row|null{
 if(data?.schema!==RISK_SCHEMA)return null;
 const item=proxy?data.benchmarks?.[symbol]:data.stocks?.[symbol];
 if(!item||item.format!=='risk-summary'||item.schema!==RISK_SCHEMA||!item.currency||!(/^[A-Z0-9_-]+:[A-Z0-9._-]+$/i.test(item.symbol))||(!proxy&&item.symbol!==symbol)||(proxy&&item.proxy!==symbol))return null;
 const age=now-Date.parse(item.retrievedAt);if(!Number.isFinite(age)||age<0||age>36*3600000)return null;
 const stats=historyStatistics(item,now);if(!stats.observations||[stats.es,stats.dd,stats.worst,stats.drawdown].every(v=>v===null))return null;
 return {...item,statistics:stats,dataSource:'github-daily',snapshotPublishedAt:data.generatedAt};
}
export async function preparedRisk(env:{RISK_DATA_URL?:string},symbol:string,proxy=false,fetcher:typeof fetch=fetch){
 const url=env.RISK_DATA_URL||DEFAULT,now=Date.now(),old=memo.get(url);let data:Row|null;
 if(old?.pending)data=await old.pending;
 else if(old&&old.until>now)data=old.data;
 else{const entry:{until:number,data:Row|null,pending?:Promise<Row|null>}={until:0,data:null};memo.set(url,entry);
 entry.pending=(async()=>{try{const r=await fetcher(url,{signal:AbortSignal.timeout(4000)});if(!r.ok)return null;const body=await r.text();if(body.length>5000000)return null;const d=JSON.parse(body);return d.schema===RISK_SCHEMA?d:null}catch{return null}})();
 data=await entry.pending;entry.data=data;entry.until=Date.now()+(data?300000:30000);delete entry.pending;
 }
 return selectPreparedRisk(data,symbol,proxy);
}
