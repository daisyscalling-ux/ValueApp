import {listingMatches} from '../src/lib/listing-identity';
type Row=Record<string,any>;
const ROOT='https://raw.githubusercontent.com/daisyscalling-ux/ValueApp/main/value_radar/daten/';
export function selectCoverage(data:Row|null,symbol:string,now=Date.now()){
 const age=now-Date.parse(data?.generatedAt);
 if(data?.schema!==1||!Number.isFinite(age)||age<0||age>36*3600000||!Array.isArray(data.stocks))return null;
 const key=symbol.trim().toUpperCase();
 const exact=data.stocks.filter((r:Row)=>r.symbol===key);
 const matches=exact.length?exact:data.stocks.filter((r:Row)=>typeof r.symbol==='string'&&listingMatches(r.symbol,key));
 if(matches.length!==1)return null;
 const row=matches[0],b=row.domains?.balance;
 if(row.domains?.identity?.state!=='available'||!b||!['available','partial','context_only','missing'].includes(b.state)||!['bank','insurer','specialist_financial','corporate','unclassified'].includes(b.profile))return null;
 return {symbol:key,snapshotSymbol:row.symbol,generatedAt:data.generatedAt,balance:b,sector:row.domains?.sector||null,news:row.domains?.news||null,reviewedRisk:row.domains?.reviewedRisk||null};
}
async function boundedText(response:Response,limit:number){
 if(!response.ok||Number(response.headers.get('content-length'))>limit)return null;
 const reader=response.body?.getReader();if(!reader)return null;const chunks:Uint8Array[]=[];let length=0;
 try{while(true){const part=await reader.read();if(part.done)break;length+=part.value.length;if(length>limit){await reader.cancel();return null;}chunks.push(part.value);}}finally{reader.releaseLock();}
 const bytes=new Uint8Array(length);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.length;}return bytes;
}
const decode=(b:Uint8Array)=>JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(b));
export function selectManifest(manifest:Row|null,symbol:string,now=Date.now()){
 const age=now-Date.parse(manifest?.generatedAt);
 if(manifest?.schema!==1||manifest.format!=='risk-app-shards-v1'||!Number.isFinite(age)||age<0||age>36*3600000||!manifest.listings||!manifest.shards)return null;
 const key=symbol.trim().toUpperCase(),symbols=Object.keys(manifest.listings);
 const matching=Object.hasOwn(manifest.listings,key)?[key]:symbols.filter(s=>listingMatches(s,key));
 if(matching.length!==1)return null;
 const bucket=manifest.listings[matching[0]],hash=manifest.shards[bucket];
 if(typeof hash!=='string'||!/^[0-9a-f]{64}$/.test(hash))return null;
 return {hash,snapshotSymbol:matching[0],generatedAt:manifest.generatedAt};
}
export function createCoverageLoader(){
 let manifest:Row|null=null,until=0,loading:Promise<Row|null>|null=null;
 const cache=new Map<string,{data:Row|null,until:number}>(),pending=new Map<string,Promise<Row|null>>();
 return async function(symbol:string,fetcher:typeof fetch=fetch){
  const now=Date.now();
  if(now>=until){
   if(!loading)loading=(async()=>{try{const bytes=await boundedText(await fetcher(ROOT+'cf_risk_app_manifest.json',{signal:AbortSignal.timeout(8000)}),500000);return bytes?decode(bytes):null;}catch{return null;}})();
   manifest=await loading;until=now+(manifest?300000:30000);loading=null;
  }
  const target=selectManifest(manifest,symbol,now);if(!target)return null;
  let cached=cache.get(target.hash),data=cached&&cached.until>now?cached.data:null;
  if(!cached||cached.until<=now){
   if(!pending.has(target.hash))pending.set(target.hash,(async()=>{try{
    const bytes=await boundedText(await fetcher(ROOT+'risk_app/'+target.hash+'.json',{signal:AbortSignal.timeout(8000)}),2000000);if(!bytes)return null;
    const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))).map(b=>b.toString(16).padStart(2,'0')).join('');if(digest!==target.hash)return null;
    const parsed=decode(bytes);return parsed.generatedAt===target.generatedAt?parsed:null;
   }catch{return null;}})());
   try{data=await pending.get(target.hash)!;}finally{pending.delete(target.hash);}
   cache.delete(target.hash);cache.set(target.hash,{data,until:now+(data?300000:30000)});
   while(cache.size>4)cache.delete(cache.keys().next().value!);
  }else{cache.delete(target.hash);cache.set(target.hash,cached);}
  return selectCoverage(data,symbol,now);
 };
}
export const riskCoverage=createCoverageLoader();
