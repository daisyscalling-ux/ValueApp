/**
 * kennzahlen-je-aktie.ts - Bewertung je Aktie in der Einzelanalyse (seit 26.11.2026, Wunsch des Nutzers).
 * Je Geschäftsjahr: KGV, KBV, Graham-Zahl (KGV × KBV; Graham sah ≤ 22,5 als günstig; seit 06.12.2026 ohne Färbung), Gewinn je Aktie, Gewinn,
 * Gewinnwachstum, Dividende je Aktie und Dividendenrendite. Dazu aktuell: KGV, KBV, Graham-Zahl, PEG und Forward-KGV für
 * die nächsten zwei Geschäftsjahre (Analystenkonsens). Nur Anzeige, kein Score (scoreContribution 0).
 * Daten: Pipeline-Block per_share (yahoo_annual_per_share_v1) und estimates (consensus_0y_1y_v1) derselben Ergänzungsdatei.
 * Prüfungen: Methode, Stichtage, Alter, Wertebereiche; Verhältnisse nur, wenn Abschluss- und Kurswährung dieselbe Einheit
 * haben (GBP/GBp umgerechnet). ADR mit abweichender Aktienbasis: Forward-KGV offen. Fehlendes bleibt offen mit Grund.
 */
import type {PegWachstum} from './value-inputs';
import { unitRate, sharesPerUnit, epsBerichtGueltig, EPS_BERICHT_METHODE } from './fundamental-supplement';
import {JAHRESTAUSCH_METHODE} from './jahrestausch';
export const PER_SHARE_METHOD='yahoo_annual_per_share_v1', ESTIMATES_METHOD='consensus_0y_1y_v1';
export const GRAHAM_GRENZE=22.5, PER_SHARE_MAX_ALTER_TAGE=550, ESTIMATES_MAX_ALTER_TAGE=7;
/** Höchstens so viele Geschäftsjahre (seit 26.11.2026 mit Archiv, vorher 6). Herkunft je Jahr: Yahoo-Lieferung oder Archiv. */
export const PER_SHARE_MAX_JAHRE=20, PER_SHARE_HERKUNFT=['yahoo','archiv','sec','edinet'] as const;
/** Ältere japanische Jahre aus EDINET (seit 27.11.2026, Pipeline edinet_per_share_export_v1): Block mit Abgleich (≥ 1 Jahr, ≤ 2 %),
 *  je Jahr JPY, docID, EDINET-Adresse, Split-Faktor > 0 oder offen. Buchwert je Aktie kommt direkt (fields.bvps). */
export const EDINET_PER_SHARE_METHOD='edinet_per_share_export_v1';
/** Ältere US-Jahre aus SEC-10-K (seit 27.11.2026, Pipeline sec_annual_per_share_v1). Beim Lesen geprüft: Block mit Methode,
 *  Prüfsumme und Abgleich (mindestens 1 Jahr, höchstens 2 % Abweichung), je Jahr USD, Accession, SEC-Adresse, Split-Faktor. */
export const SEC_PER_SHARE_METHOD='sec_annual_per_share_v1', SEC_PS_TOLERANZ=0.02;
/** EPS aus früherem Yahoo-Abruf (seit 12.12.2026, Pipeline per_share_eps_frueher_v1): Yahoo liefert das verwässerte EPS seit
 *  01.12.2026 nicht mehr. Gültig nur in Yahoo- oder Archivjahren mit Methode und Lieferdatum; sonst bleibt das EPS offen. */
export const PS_EPS_FRUEHER_METHOD='per_share_eps_frueher_v1';
/** Lücken aus dem eigenen Bestand (jahr_aus_bestand_v1, seit 29.12.2026, P96): Fehlt im Yahoo- oder Archivjahr Gewinn, Eigenkapital oder EPS,
 *  zählt der geprüfte Jahresabschluss derselben Datei (Stichtag ±7 Tage, gleiche Währung), aber nur, wenn er in sich stimmig ist:
 *  EPS × Aktien trifft den Gewinn (±10 %, Spielraum für Verwässerung und Vorzugsdividenden). Das schließt falsche Aktienbasen aus
 *  (Hitachi Construction: Split 3:1; Medline: EPS nur seit dem Börsengang). Fehlt der Gewinn, muss der SEC-Wert das EPS bestätigen (±2 %).
 *  Ältere Jahre: SEC-Wert aus dem früheren Abgleich mit Yahoo, bestätigt durch Gewinn ÷ Aktien des Jahres oder, ohne Gewinn, durch den
 *  Abschluss (gleiche Aktienbasis). Vorhandene Werte werden nie ersetzt. */
export const BESTAND_METHODE='jahr_aus_bestand_v1', BESTAND_STIMMIG=0.10, BESTAND_TAGE=7;
type Row=Record<string,any>;
const f=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
const pos=(v:unknown):v is number=>f(v)&&v>0;
const datum=(v:unknown):v is string=>typeof v==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v));
export type JahrJeAktie={ende:string;jahr:number;kurs:number|null;kursDatum:string|null;eps:number|null;gewinn:number|null;gewinnWachstum:number|null;
 kgv:number|null;kbv:number|null;graham:number|null;dividende:number|null;rendite:number|null;
 /** Archiviertes Jahr: Datum der letzten Lieferung durch Yahoo (per_share_archive_v1), sonst null. */
 archiv:string|null;
 /** Jahr aus einem SEC-10-K: Accession, sonst null. */
 sec:string|null;
 /** Jahr aus einem EDINET-Jahresbericht: docID, sonst null. */
 edinet:string|null;
 /** EPS aus früherem Yahoo-Abruf (per_share_eps_frueher_v1): Lieferdatum, sonst null. */
 epsFrueher:string|null;
 /** EPS aus dem Geschäftsbericht (eps_geschaeftsbericht_v1, seit 21.12.2026): Fundstelle, sonst null. */
 epsBericht:string|null;
 /** Aus dem geprüften Jahresabschluss derselben Datei ergänzt (jahr_aus_bestand_v1). */
 ausAbschluss:('eps'|'gewinn'|'eigenkapital')[];
 /** EPS aus dem SEC-Abgleich ergänzt (jahr_aus_bestand_v1). */
 epsSec:boolean};
export type JeAktie={status:'ok'|'offen';grund:string;abschlussWaehrung:string;kursWaehrung:string;jahre:JahrJeAktie[];
 aktuell:{kgv:number|null;kbv:number|null;graham:number|null;peg:number|null;pegWachstum:PegWachstum|null};prognose:{jahr:string;jahrNum:number|null;/** Ende des Geschäftsjahres laut Konsens (seit 25.12.2026). */ende?:string|null;eps:number;kgv:number|null;analysten:number|null}[];hinweise:string[]};

export function kennzahlenJeAktie(sup:Row|null|undefined,fund:Row,now=Date.now()):JeAktie{
 // In der EUR-Anzeige (fundInEur) zählen Kurs und Währung der Notierung, nicht die umgerechnete Anzeige.
 const fx=f(fund._fx)&&fund._fx>0?fund._fx:null,nativ=typeof fund._native_currency==='string'&&fund._native_currency?fund._native_currency:null;
 const kursW=String(nativ??fund.currency??''),kursNativ=pos(fund.price)?(nativ&&fx?fund.price/fx:fund.price):null,hinweise:string[]=[];
 const aktuell={kgv:pos(fund.pe_trailing)?fund.pe_trailing:null,kbv:pos(fund.pb)?fund.pb:null,graham:null as number|null,peg:pos(fund.value_inputs?.peg)?fund.value_inputs.peg:null,pegWachstum:(fund.value_inputs?.peg_wachstum??null) as PegWachstum|null};
 if(aktuell.kgv!==null&&aktuell.kbv!==null)aktuell.graham=aktuell.kgv*aktuell.kbv;
 const out:JeAktie={status:'offen',grund:'',abschlussWaehrung:'',kursWaehrung:kursW,jahre:[],aktuell,prognose:[],hinweise};
 // Forward-KGV aus dem Konsens (nächste zwei Geschäftsjahre)
 const e=sup?.estimates;
 if(e?.method===ESTIMATES_METHOD&&Number.isFinite(Date.parse(e.as_of))&&now-Date.parse(e.as_of)<=ESTIMATES_MAX_ALTER_TAGE*86400000&&now>=Date.parse(e.as_of)-3600000){
  const sc=unitRate(e.currency,kursW),basis=sup?.share_basis,adr=!!basis&&sharesPerUnit(basis)!==1;   // nur 1:1-Anteile
  if(sc===null)hinweise.push(`Forward-KGV offen: Schätzung in ${e.currency}, Kurs in ${kursW}.`);
  else if(adr)hinweise.push('Forward-KGV offen: Notierung ist kein 1:1-Anteil (ADR); Schätzung je Stammaktie.');
  else for(const k of ['0y','+1y']){const p=e.periods?.[k];if(!f(p?.avg)||p.avg===0)continue;const eps=p.avg*sc;   // erwarteter Verlust: Gewinn je Aktie gezeigt, KGV offen (seit 25.12.2026, vorher fehlte die Spalte)
   out.prognose.push({jahr:datum(p.fiscal_end)?'GJ '+p.fiscal_end.slice(0,4)+'e':k,jahrNum:datum(p.fiscal_end)?Number(p.fiscal_end.slice(0,4)):null,ende:datum(p.fiscal_end)?p.fiscal_end:null,eps,kgv:kursNativ!==null&&eps>0?kursNativ/eps:null,analysten:f(p.analysts)?p.analysts:null})}
 }else if(e)hinweise.push('Forward-KGV offen: Analystenkonsens fehlt oder ist älter als 7 Tage.');
 const b=sup?.per_share;
 if(!b||b.method!==PER_SHARE_METHOD||!Array.isArray(b.jahre)){out.grund='Kennzahlen je Geschäftsjahr fehlen in der Ergänzungsdatei (nächster fundamentals-daily-Lauf).';return out}
 // Herkunft prüfen (seit 26.11.2026): unbekannte Herkunft oder Archivjahr ohne Lieferdatum wird verworfen, nicht angepasst.
 const sb=b.sec,secOk=!!sb&&sb.method===SEC_PER_SHARE_METHOD&&typeof sb.sha256==='string'&&sb.sha256.length>0&&f(sb.abgleich?.jahre)&&sb.abgleich.jahre>=1
  &&f(sb.abgleich?.max_abweichung)&&sb.abgleich.max_abweichung>=0&&sb.abgleich.max_abweichung<=SEC_PS_TOLERANZ;
 const secJahr=(j:Row)=>secOk&&j.currency==='USD'&&/^\d{10}-\d{2}-\d{6}$/.test(String(j.sec?.accession??''))&&String(j.sec?.source_url??'').startsWith('https://www.sec.gov/Archives/edgar/data/')&&pos(j.sec?.split_faktor);
 const eb=b.edinet,edinetOk=!!eb&&eb.method===EDINET_PER_SHARE_METHOD&&f(eb.abgleich?.jahre)&&eb.abgleich.jahre>=1&&f(eb.abgleich?.max_abweichung)&&eb.abgleich.max_abweichung>=0&&eb.abgleich.max_abweichung<=SEC_PS_TOLERANZ;
 const edinetJahr=(j:Row)=>edinetOk&&j.currency==='JPY'&&/^S[0-9A-Z]{7}$/.test(String(j.edinet?.docID??''))&&String(j.edinet?.source_url??'').startsWith('https://disclosure2.edinet-fsa.go.jp/')
  &&(j.edinet?.split_faktor===null||pos(j.edinet?.split_faktor))&&(j.edinet?.split_faktor!==null||(j.fields?.eps_diluted==null&&j.fields?.bvps==null));
 if(typeof b.edinet_status==='string'&&b.edinet_status)hinweise.push(`Keine EDINET-Jahre: ${b.edinet_status}.`);
 const gueltig=(j:Row)=>(j?.herkunft==='edinet'&&edinetJahr(j))||j?.herkunft===undefined||j.herkunft==='yahoo'||(j.herkunft==='archiv'&&Number.isFinite(Date.parse(j.zuletzt_geliefert)))||(j.herkunft==='sec'&&secJahr(j));
 if(typeof b.sec_status==='string'&&b.sec_status)hinweise.push(`Keine SEC-Jahre: ${b.sec_status}.`);
 const verworfen=b.jahre.filter((j:Row)=>datum(j?.end)&&!gueltig(j)).length;
 if(verworfen)hinweise.push(`${verworfen} Geschäftsjahr(e) verworfen: Herkunft unbekannt, Archivjahr ohne Lieferdatum oder SEC-/EDINET-Jahr ohne gültigen Nachweis.`);
 const jahre=b.jahre.filter((j:Row)=>datum(j?.end)&&gueltig(j)).sort((x:Row,y:Row)=>x.end.localeCompare(y.end)).slice(-PER_SHARE_MAX_JAHRE);
 if(!jahre.length){out.grund='Keine gültigen Geschäftsjahre.';return out}
 if(now-Date.parse(jahre.at(-1).end)>PER_SHARE_MAX_ALTER_TAGE*86400000){out.grund='Letztes Geschäftsjahr älter als 550 Tage.';return out}
 const abW=String(jahre.at(-1).currency??'');out.abschlussWaehrung=abW;
 const an=sup?.annual,af=an?.fields??{},nahe=(x:unknown,y:string)=>datum(x)&&Math.abs(Date.parse(x)-Date.parse(y))<=BESTAND_TAGE*86400000;
 const secEps=(ende:string):number|null=>{if(!secOk)return null;const t=Object.entries((sb.abgleich.je_jahr??{}) as Row).filter(([e,v])=>nahe(e,ende)&&f(v));return t.length===1?t[0][1] as number:null;};
 const passt=(eps:unknown,aktien:unknown,gewinn:unknown)=>f(eps)&&pos(aktien)&&f(gewinn)&&gewinn!==0&&Math.abs(eps*aktien/gewinn-1)<=BESTAND_STIMMIG;
 const gleichesEps=(x:unknown,y:unknown)=>f(x)&&f(y)&&y!==0&&Math.abs(x/y-1)<=SEC_PS_TOLERANZ;
 const anker=datum(an?.end)&&an.currency==='USD'&&gleichesEps(af.eps_trailing,secEps(an.end));   // SEC-Wert und Abschluss auf gleicher Aktienbasis
 let vorher:number|null=null,vorherEnde:string|null=null;const epsVerworfen:number[]=[],getauscht:number[]=[];
 for(const j of jahre){
  const fl=j.fields??{},k=j.kurs??{};
  const kurs=pos(k.schluss)&&datum(k.datum)&&Math.abs(Date.parse(j.end)-Date.parse(k.datum))<=7*86400000?k.schluss:null;
  const kw=String(k.waehrung??kursW),sc=unitRate(j.currency,kw);   // Abschluss → Kurswährung, nur Einheiten (GBP/GBp)
  // Gehaltenes EPS (seit 12.12.2026): Kennzeichnung beim Lesen prüfen; ungültig → EPS offen, Jahr bleibt.
  const qe=j.feld_quellen?.eps_diluted,yahooJahr=j.herkunft===undefined||j.herkunft==='yahoo'||j.herkunft==='archiv';
  const bericht=yahooJahr&&qe?.derivation===EPS_BERICHT_METHODE&&epsBerichtGueltig(qe,j.end,now);
  const tausch=yahooJahr&&j.currency==='JPY'&&qe?.derivation===JAHRESTAUSCH_METHODE&&/^S[0-9A-Z]{7}$/.test(String(qe.docID??''));
  if((tausch||j.feld_quellen?.net_income?.derivation===JAHRESTAUSCH_METHODE)&&j.currency==='JPY')getauscht.push(Number(j.end.slice(0,4)));
  const qeOk=qe==null||bericht||tausch||(yahooJahr&&qe.derivation===PS_EPS_FRUEHER_METHOD&&typeof qe.zuletzt_geliefert==='string'&&datum(qe.zuletzt_geliefert.slice(0,10)));
  if(!qeOk&&f(fl.eps_diluted))epsVerworfen.push(Number(j.end.slice(0,4)));
  let eps:number|null=f(fl.eps_diluted)&&qeOk?fl.eps_diluted:null,gewinn:number|null=f(fl.net_income)?fl.net_income:null,equity=fl.equity;
  const ausAbschluss:JahrJeAktie['ausAbschluss']=[];let epsSec=false;
  if(yahooJahr&&an&&an.currency===j.currency&&nahe(an.end,j.end)&&(passt(af.eps_trailing,af.weighted_shares??fl.shares,af.net_income)||(!f(af.net_income)&&anker))){
   if(fl.eps_diluted==null&&f(af.eps_trailing)){eps=af.eps_trailing;ausAbschluss.push('eps')}
   if(gewinn===null&&f(af.net_income)){gewinn=af.net_income;ausAbschluss.push('gewinn')}
   if(equity==null&&f(af.equity)){equity=af.equity;ausAbschluss.push('eigenkapital')}
  }
  if(eps===null&&fl.eps_diluted==null&&yahooJahr&&j.currency==='USD'){const se=secEps(j.end);if(se!==null&&(gewinn!==null?passt(se,fl.shares,gewinn):anker)){eps=se;epsSec=true}}
  // Buchwert je Aktie direkt (EDINET, seit 27.11.2026), sonst Eigenkapital ÷ Aktien.
  const bvps=pos(fl.bvps)?fl.bvps:pos(equity)&&pos(fl.shares)?equity/fl.shares:null;
  const kgv=kurs!==null&&sc!==null&&eps!==null&&eps>0?kurs/(eps*sc):null;
  const kbv=kurs!==null&&sc!==null&&bvps!==null?kurs/(bvps*sc):null;
  const dps=f(k.dividende_je_aktie)&&k.dividende_je_aktie>=0?k.dividende_je_aktie:null;
  out.jahre.push({ende:j.end,jahr:Number(j.end.slice(0,4)),kurs,kursDatum:kurs!==null?k.datum:null,eps,gewinn,gewinnWachstum:gewinn!==null&&vorher!==null&&vorher>0&&vorherEnde!==null&&Math.abs(Date.parse(j.end)-Date.parse(vorherEnde)-365*86400000)<=35*86400000?gewinn/vorher-1:null,
   kgv:kgv!==null&&kgv<1000?kgv:null,kbv:kbv!==null&&kbv<1000?kbv:null,graham:kgv!==null&&kbv!==null&&kgv<1000&&kbv<1000?kgv*kbv:null,dividende:dps,rendite:dps!==null&&kurs!==null?dps/kurs:null,archiv:j.herkunft==='archiv'?String(j.zuletzt_geliefert).slice(0,10):null,sec:j.herkunft==='sec'?String(j.sec.accession):null,edinet:j.herkunft==='edinet'?String(j.edinet.docID):null,epsFrueher:eps!==null&&qe!=null&&!bericht&&!epsSec&&!ausAbschluss.includes('eps')?String(qe.zuletzt_geliefert).slice(0,10):null,epsBericht:eps!==null&&bericht&&!epsSec&&!ausAbschluss.includes('eps')?String(qe.seite):null,ausAbschluss,epsSec});
  vorher=gewinn;vorherEnde=j.end;
  if(sc===null&&kurs!==null)hinweise.push(`GJ ${j.end.slice(0,4)}: Abschluss in ${j.currency}, Kurs in ${kw}; KGV und KBV offen.`);
 }
 const arch=out.jahre.filter((j)=>j.archiv);
 const sj=out.jahre.filter((j)=>j.sec);
 if(sj.length)hinweise.push(`GJ ${sj[0].jahr}–${sj.at(-1)!.jahr} aus SEC-Jahresberichten (10-K, kursiv): Gewinn je Aktie und Aktienzahl auf die heutige Aktienbasis umgerechnet (Splits laut Yahoo); abgeglichen mit Yahoo in ${sb.abgleich.jahre} Jahr(en), höchste Abweichung ${(sb.abgleich.max_abweichung*100).toFixed(1).replace('.',',')} %.`);
 const ej=out.jahre.filter((j)=>j.edinet);
 if(ej.length)hinweise.push(`GJ ${ej[0].jahr}–${ej.at(-1)!.jahr} aus EDINET-Jahresberichten (有価証券報告書, Fünfjahresübersicht, kursiv): Gewinn je Aktie und Buchwert je Aktie über das berichtete KGV auf die heutige Aktienbasis umgerechnet; abgeglichen mit Yahoo in ${eb.abgleich.jahre} Jahr(en), höchste Abweichung ${(eb.abgleich.max_abweichung*100).toFixed(1).replace('.',',')} %.`+(Array.isArray(eb.offen)&&eb.offen.length?` Je Aktie offen: ${eb.offen.slice(0,6).map((x:unknown)=>String(x)).join('; ')}${eb.offen.length>6?' …':''}.`:''));
 const fr=out.jahre.filter((j)=>j.epsFrueher);
 if(fr.length)hinweise.push(`Gewinn je Aktie ${fr.map((j)=>`GJ ${j.jahr}`).join(', ')} aus früherem Yahoo-Abruf (zuletzt geliefert ${[...new Set(fr.map((j)=>j.epsFrueher))].join(', ')}, kursiv): Yahoo liefert das verwässerte EPS seit 01.12.2026 nicht mehr; übernommen nur bei gleichem Jahresgewinn und ohne Split seit dem Abruf.`);
 const gb=out.jahre.filter((j)=>j.epsBericht);
 if(gb.length)hinweise.push(`Gewinn je Aktie ${gb.map((j)=>`GJ ${j.jahr}`).join(', ')} aus dem Geschäftsbericht (verwässert, Aktionärsanteil, kursiv): Der Anbieter liefert kein EPS; übernommen nur bei gleicher ISIN und Währung und gleichem Jahresgewinn (±2 %).`);
 const NAMEN={eps:'Gewinn je Aktie',gewinn:'Gewinn',eigenkapital:'Eigenkapital'} as const;
 for(const x of out.jahre)if(x.ausAbschluss.length)hinweise.push(`${x.ausAbschluss.map((k)=>NAMEN[k]).join(', ')} GJ ${x.jahr} aus dem geprüften Jahresabschluss (${String(an?.source??'Ergänzungsdatei')}, kursiv): Die Jahresreihe von Yahoo hat hier eine Lücke.`);
 const es=out.jahre.filter((x)=>x.epsSec);
 if(es.length)hinweise.push(`Gewinn je Aktie ${es.map((x)=>`GJ ${x.jahr}`).join(', ')} aus SEC-Jahresberichten (10-K, kursiv): Yahoo liefert ihn nicht mehr; früher mit Yahoo abgeglichen.`);
 if(getauscht.length)hinweise.push(`Gewinn und Gewinn je Aktie GJ ${getauscht.join(', ')} berichtigt: Der Anbieter hat die Geschäftsjahre vertauscht (Beleg: EDINET-Bericht).`);
 if(epsVerworfen.length)hinweise.push(`Gewinn je Aktie GJ ${epsVerworfen.join(', ')} offen: Kennzeichnung ungültig (früherer Abruf oder Geschäftsbericht).`);
 if(arch.length)hinweise.push(`Aus dem Archiv (Yahoo liefert nur vier Geschäftsjahre): ${arch.map((j)=>`GJ ${j.jahr}, zuletzt geliefert ${j.archiv}`).join('; ')}.`);
 out.status='ok';return out;
}
/** Kurslage aus der Kursstatistik (risk-statistics.ts): RSI 14 und Abstand zum SMA 200. */
export function kurslageText(st:Row|null|undefined):{rsi:string;sma:string}|null{
 if(!st||st.error)return null;
 const rsi=f(st.rsi14)&&st.rsi14>=0&&st.rsi14<=100?st.rsi14:null,ab=f(st.sma200Abstand)?st.sma200Abstand:null;
 if(rsi===null&&ab===null)return null;
 return {rsi:rsi===null?'RSI 14: offen':`RSI 14: ${rsi.toLocaleString('de-DE',{maximumFractionDigits:0})} (${rsi>=70?'überkauft':rsi<=30?'überverkauft':'neutral'})`,
  sma:ab===null?'SMA 200: offen':`Kurs ${Math.abs(ab*100).toLocaleString('de-DE',{maximumFractionDigits:1})} % ${ab>=0?'über':'unter'} dem 200-Tage-Durchschnitt`};
}
