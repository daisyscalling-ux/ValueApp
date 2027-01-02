import { mitRoicAbschluss } from './roic-abschluss';
import {classifyPlaybook,fairValue,kursziel12m,analystTarget,epsBasis,eigenerAnteil,mindestgewichtText,METHODEN_HERKUNFT,istReit,normalisierenSektor,type Fund,type FairValueResult,type WachstumErwartung} from './valuation';
import {pruefeScannerStand,nurEingabenFehlen,fvAusScannerStand,zielAusScannerStand,type StandHerkunft} from './scanner-stand';
import {vierQuartale,gegenlauf,VIER_QUARTALE_METHODE,vierQuartaleFinanz,vqEinmaleffekt,einmalgewinnVorgabe,EG_DECKEL,EG_VERSORGER,einmalgewinnJahr,ohneEinmalgewinnJahr,einmalgewinnJahrVorgabe,EJ_ZYKLIKER,EJ_FINANZ,EJ_EPS,EJ_OFFEN} from './vier-quartale';
import {pfadVorgabe,pfadWaehlen,wachstumErwartung,wachstumVorgabe,wachstumWaehlen} from './wachstum-erwartung';
import {scoreStock,quantumScore} from './scoring';
import {altmanZ,istFinanzwert,type Row} from './scores';
import {scoresPlus} from './scores_plus';
import {fundInEur,type EurRate} from './currency';
import {peerFundsFromRows} from './peer-valuation';
import {verifiedCashConversion,cashConversionFromSupplement,fcffAbgleichVorbereiten,fcffAbleitenVorbereiten,capexBerichtEintrag,capexBerichtOffen,capexBerichtReihe,capexBerichtRoic,gewinnKnick,capexAbgleich,capexAbgleichText} from './cash-conversion';
import {finanzsparte} from './finanzsparte';
import {normalizeMarketCap,convertReportCurrency,bruttomargePruefen} from './valuation-data';
import {epsOhneAbschlussPruefen, applyForwardEstimate,applySupplement,applyAnalystRatings,applyEarningsSurprises,ebitdaSpartePruefen,nettoschuldenZeilePruefen,schaetzungGeprueft,FORWARD_METHOD} from './fundamental-supplement';
import {applyValueInputs} from './value-inputs';
import {historyFromRoicRaw,HISTORY_FIELDS,ROIC_RAW_METHOD} from './roic';
import {jahrestauschBeleg,jahrestauschRoic} from './jahrestausch';
import {laenderaufschlag,laenderaufschlagOffen,LAENDERAUFSCHLAG,LAENDERAUFSCHLAG_METHODE} from './laenderaufschlag';
import {boersenwechselPruefen} from './boersenwechsel';
import {gesamtzahlStichtag,konzernaktien,konzernaktienQuartale,konzernaktienRoic,konzernaktienZeile} from './konzernaktien';
import {ebitdaOperativVorbereiten,zyklusReiheOperativ,abschreibungPruefen} from './ebitda-operativ';
import {financialHealth,healthProfile,healthRank,type HealthDistribution} from './financial-health';
export const FINANZWERT_BILANZ_METHOD='finanzwert_bilanz_offen_v1';
export const FINANZWERT_BILANZ_GRUND='Bilanz offen: keine passende Bilanzkennzahl für Banken, Versicherer und REITs (Einlagen und Rückstellungen sind keine Schulden im üblichen Sinn)';

/** One evaluation path; scoring always uses the native statement units. */
/** peerRows: Universumszeilen aus selectPeers (Einzelanalyse: /api/peers; Pipeline: dieselbe Auswahl). Ohne Peers wie bisher. */
/** riskCoverage: vorberechnete Bilanzpruefung der Risikopipeline ({balance,...}; Einzelanalyse /api/risk-coverage,
 *  Scanner cf_risk_coverage.json). Ohne sie rechnet die Bilanz-Kategorie wie bisher. */
/** healthDistribution: Rohwerte der Bilanz je Profil im Universum (Rang statt absoluter Skala). */
/** KGV, KBV und EV/EBITDA zum aktuellen Kurs (seit 20./21.11.2026, QA-Befunde F1/F2). Ohne übernommenen Jahresabschluss kam pe_trailing aus
 *  ROIC-multiples (pe_ratio) und war das KGV zum Geschäftsjahresende; Peer-Vergleich und Checkliste zeigten es als aktuelles
 *  KGV. Der ROIC-Wert bleibt als pe_year_end (bzw. pb_year_end) erhalten. Ohne positive Basis bleibt der ROIC-Wert und trägt
 *  pe_trailing_basis bzw. pb_basis „Geschäftsjahresende“ (das KBV ist Eingang der Bankbewertung und soll nicht wegfallen). */
export function aktuelleMultiples(f:Record<string,any>):void{
 const p=f.price,ok=(v:unknown):v is number=>typeof v==='number'&&Number.isFinite(v);
 if(!ok(p)||p<=0)return;
 for(const [m,basis,jahr] of [['pe_trailing','eps_trailing','pe_year_end'],['pb','book_value_ps','pb_year_end']] as const){
  const b=f[basis];
  if(ok(b)&&b>0){const neu=p/b;if(ok(f[m])&&Math.abs(f[m]/neu-1)>0.005&&f[jahr]===undefined)f[jahr]=f[m];f[m]=neu;}
  else if(ok(f[m]))f[m+'_basis']='Geschäftsjahresende (ROIC), kein aktueller '+(basis==='eps_trailing'?'Gewinn je Aktie':'Buchwert je Aktie');
 }
 // EV/EBITDA zum aktuellen Kurs (seit 21.11.2026, Entscheidung des Nutzers nach QA-Befund F2: 830 Titel mit ROIC-Wert zum
 // Geschäftsjahresende). Geht mit 40 % in die EV/EBITDA-Methode ein (multipleEvEbitda). ROIC-Wert bleibt als ev_ebitda_year_end.
 const mc=f.market_cap,nd=f.net_debt,eb=f.ebitda;
 // Ohne Umrechnung (report_fx_status) stünden Börsenwert und Abschluss in zwei Währungen (waehrung_offen_v1, P79).
 if(!f.report_fx_status&&ok(mc)&&mc>0&&ok(nd)&&ok(eb)&&eb>0){const neu=(mc+nd)/eb;if(neu>0){if(ok(f.ev_ebitda)&&Math.abs(f.ev_ebitda/neu-1)>0.005&&f.ev_ebitda_year_end===undefined)f.ev_ebitda_year_end=f.ev_ebitda;f.ev_ebitda=neu;}}
 else if(ok(f.ev_ebitda))f.ev_ebitda_basis='Geschäftsjahresende (ROIC), aktueller Wert nicht berechenbar';
}
type Lauf={fund:Fund&Record<string,any>;playbook:ReturnType<typeof classifyPlaybook>;liveValue:FairValueResult};
/** Bewertet mit dem Jahresabschluss und, wenn geprüft möglich, mit den letzten vier Quartalen (vier_quartale_v1, P60).
 *  vorgabe: Wahl des Scannerstands (App); null im Scanner und bei Live-Rechnung, dann entscheidet der Gegenlauf-Schutz. */
function vierQuartaleWaehlen(fund:Fund&Record<string,any>,rechne:(f:Fund&Record<string,any>)=>Lauf,vorgabe:boolean|null,egVorgabe:{begrenzen:boolean;grund:string|null}|null=null):Lauf{
 if(fund.fv_basis?.methode===VIER_QUARTALE_METHODE&&fund.fv_basis.angewandt)return rechne({...fund});   // schon umgestellt
 const s=fund._fundamental_supplement,quelle=s?{...s,aktien_aktuell:s.market?.fields?.shares_out}:fund._je_aktie_quelle;
 const berichtet=epsBasis(fund).source==='reported';
 // Einmalgewinne (einmalgewinn_quartal_v1, P123). egVorgabe: Wahl des Scannerstands oder des Vergleichslaufs, null entscheidet hier.
 const ohne=egVorgabe?egVorgabe.begrenzen?null:egVorgabe.grund:normalisierenSektor(fund.sector,fund.industry)==='Utilities'?EG_VERSORGER:null;
 let {basis,werte}=vierQuartale(fund,quelle,berichtet,Date.now(),ohne);
 if(basis.einmalgewinn?.angewandt&&egVorgabe===null){
  const mit=vierQuartaleWaehlen(fund,rechne,vorgabe,{begrenzen:true,grund:null}),frei=vierQuartaleWaehlen(fund,rechne,vorgabe,{begrenzen:false,grund:EG_DECKEL}),a=mit.liveValue.fair_value,b=frei.liveValue.fair_value;
  // Deckel: Die Regel darf den Fair Value weder heben noch erst erzeugen oder streichen.
  if(typeof a!=='number'||typeof b!=='number'||a>b)return typeof a!=='number'&&typeof b!=='number'?mit:frei;
  if(mit.fund.fv_basis?.einmalgewinn)mit.fund.fv_basis.einmalgewinn.fv_ohne=b;
  return mit;
 }
 const jahr=rechne({...fund});
 // Finanzwerte ohne EBIT (vier_quartale_finanz_v1, seit 30.12.2026, P105): eigene Regel, nur wenn die allgemeine nicht prüfen konnte.
 if(!werte&&jahr.playbook==='financial'&&!vqEinmaleffekt(basis)){
  const konsens=fund.eps_forward_method===FORWARD_METHOD&&typeof fund.eps_forward==='number'?fund.eps_forward:null;
  ({basis,werte}=vierQuartaleFinanz(fund,quelle,berichtet,istReit(jahr.fund),konsens));
 }
 const beimJahr=(grund:string|null,q:Lauf|null=null)=>{jahr.fund.fv_basis={...basis,angewandt:false,grund,...(q?{fv_jahresabschluss:jahr.liveValue.fair_value,fv_vier_quartale:q.liveValue.fair_value}:{})};return jahr;};
 if(!werte)return beimJahr(vorgabe?`${basis.grund}. Der gespeicherte Fair Value nutzt die vier Quartale, die Eingaben hier den Abschluss`:basis.grund);
 if(jahr.playbook==='cyclical')return beimJahr('Zykliker, vier Quartale zeigen den Zyklus und nicht das Niveau');
 if(vorgabe===false)return beimJahr('der Scannerstand rechnet mit dem Jahresabschluss');
 const neu={...fund,...werte};
 if(typeof neu.eps_trailing==='number'&&neu.eps_trailing<=0)delete neu.pe_trailing;
 const quartale=rechne(neu);
 if(quartale.playbook==='cyclical')return beimJahr('mit den vier Quartalen gälte das Zykliker-Modell',quartale);
 if(vorgabe===null&&gegenlauf(jahr.liveValue,quartale.liveValue))return beimJahr('der Fair Value liefe gegen alle eigenen Methoden (Gewichtung von Ausreißern)',quartale);
 quartale.fund.fv_basis={...basis,fv_jahresabschluss:jahr.liveValue.fair_value,fv_vier_quartale:quartale.liveValue.fair_value};
 return quartale;
}
/** Einmalgewinn im Jahresabschluss (einmalgewinn_jahr_v1, seit 01.01.2027, P123), auf dem gewählten Lauf. vorgabe: Wahl des Scannerstands. */
function jahrEinmalgewinnWaehlen(fund:Fund&Record<string,any>,lauf:Lauf,rechne:(f:Fund&Record<string,any>)=>Lauf,vorgabe:{begrenzen:boolean;grund:string|null}|null):Lauf{
 const basis=lauf.fund.fv_basis;
 if(!basis||basis.methode!==VIER_QUARTALE_METHODE||basis.angewandt)return lauf;
 const e=einmalgewinnJahr(fund);if(!e)return lauf;
 const b=lauf.liveValue.fair_value,ohne=(grund:string|null)=>{lauf.fund.fv_basis={...basis,einmalgewinn_jahr:{...e,angewandt:false,grund}};return lauf;};
 const sperre=lauf.playbook==='cyclical'?EJ_ZYKLIKER:lauf.playbook==='financial'||istFinanzwert(fund.sector as string,fund)?EJ_FINANZ:normalisierenSektor(fund.sector,fund.industry)==='Utilities'?EG_VERSORGER
  :epsBasis(lauf.fund).source!=='reported'?EJ_EPS:null;
 if(sperre)return ohne(sperre);
 if(vorgabe&&!vorgabe.begrenzen)return ohne(vorgabe.grund);
 const mit=rechne({...fund,...ohneEinmalgewinnJahr(fund,e)}),a=mit.liveValue.fair_value;
 if(mit.playbook!==lauf.playbook)return ohne(EJ_ZYKLIKER);
 // Deckel: Die Regel darf den Fair Value weder heben noch erst erzeugen oder streichen.
 if(!vorgabe&&(typeof a!=='number'||typeof b!=='number'))return ohne(EJ_OFFEN);
 if(!vorgabe&&a!>b!)return ohne(EG_DECKEL);
 mit.fund.fv_basis={...basis,einmalgewinn_jahr:{...e,angewandt:true,grund:null,fv_ohne:b}};
 return mit;
}
export function evaluateStock(input:Fund & Record<string,any>,eur:EurRate|null=null,peerRows:Record<string,unknown>[]|null=null,riskCoverage:Record<string,any>|null=null,healthDistribution:HealthDistribution|null=null,scannerZeile:Record<string,any>|null=null){
 let fund={...input};
 if(fund._fundamental_supplement)fund._fundamental_supplement=gesamtzahlStichtag(mitRoicAbschluss(fund._fundamental_supplement));
 // Ein Stand für alle (seit 28.11.2026): Nur App-Aufrufe übergeben die Scannerzeile; der Scanner selbst rechnet ohne.
 const scanner=scannerZeile?pruefeScannerStand(scannerZeile,{ticker:input._listing_symbol??input.ticker,isin:input.isin,currency:input.currency}):null;
 // Land aus der Scannerzeile derselben Notierung und ISIN, wenn das Profil keines liefert (seit 25.12.2026, P72): entscheidet bei
 // Immobilienwerten über Zeitwert oder Anschaffungskosten (kbv_immobilien_nav_v1).
 if(scannerZeile&&!/^[A-Z]{2}$/.test(String(fund.country??''))&&/^[A-Z]{2}$/.test(String(scannerZeile.country??''))
  &&scannerZeile.isin&&scannerZeile.isin===fund.isin&&scannerZeile.listing_symbol===(input._listing_symbol??input.ticker)){fund.country=scannerZeile.country;fund.country_quelle='scannerzeile';}
 // Scanner (seit 17.11.2026): Historienfelder aus denselben ROIC-Rohblöcken wie bundleLight (historyFromRoicRaw), vor dem
 // Jahresblock-Schritt wie in der Einzelanalyse. Von der Pipeline mitgelieferte Werte zählen nicht; ohne gültige Blöcke
 // derselben Notierung bleiben KGV-Band, Reihen und Gewinnhistorie offen.
 if('_fundamental_supplement' in fund){
  for(const k of HISTORY_FIELDS)delete fund[k];
  const rr=fund._roic_raw;delete fund._roic_raw;delete fund.fundament_notierung;
  if(rr&&typeof rr==='object'&&rr.method===ROIC_RAW_METHOD&&typeof rr.symbol==='string'&&rr.symbol===fund._supplement_symbol){
   const bw=boersenwechselPruefen(rr.fundament_notierung,rr.symbol,fund.isin);if(bw)fund.fundament_notierung=bw;
   // Aktienzahl von Hongkonger Zweitnotierungen (konzernaktien_hk_v1, P134); mitgelieferte Aussagen zählen nicht.
   delete fund.konzernaktien;const ka=konzernaktien(rr.multiples,fund._fundamental_supplement,rr.symbol);konzernaktienZeile(fund,rr,ka);if(ka)fund.konzernaktien=ka;fund._fundamental_supplement=konzernaktienQuartale(fund._fundamental_supplement,ka);
   const roh=konzernaktienRoic(capexBerichtRoic(jahrestauschRoic(rr,jahrestauschBeleg(fund._fundamental_supplement)),fund.isin),ka),reihe=capexBerichtReihe(fund._fundamental_supplement?.cash_history,fund.isin);Object.assign(fund,historyFromRoicRaw(roh));fcffAbgleichVorbereiten(fund,roh,reihe);fcffAbleitenVorbereiten(fund,roh,reihe);fund.roic_history_status=null;}
  else{delete fund.konzernaktien;const ka=konzernaktien(null,fund._fundamental_supplement,fund._supplement_symbol??fund._listing_symbol);konzernaktienZeile(fund,null,ka);if(ka)fund.konzernaktien=ka;
   fcffAbgleichVorbereiten(fund,null,null);fcffAbleitenVorbereiten(fund,null,null);fund.roic_history_status=!rr?'ROIC-Mehrjahresblöcke fehlen':rr.method!==ROIC_RAW_METHOD?'ROIC-Mehrjahresblöcke in unbekanntem Format':'ROIC-Mehrjahresblöcke gehören zu einer anderen Notierung';}
 }
 // EBITDA unter dem operativen Ergebnis derselben ROIC-Zeile (ebitda_operativ_v1, P71); Einzelanalyse: bereits in bundleLight.
 if('_fundamental_supplement' in fund)ebitdaOperativVorbereiten(fund);
 // Scanner: derselbe Jahresblock-Schritt wie die Einzelanalyse (bundleLight → applySupplement; Entscheidung des Nutzers
 // 16.11.2026). Der ROIC-Gewinnstichtag (income_period) entscheidet, ob der Abschluss der Ergänzungsdatei gleich alt oder neuer ist.
 if('_fundamental_supplement' in fund)applySupplement(fund,{fundamental_supplement:fund._fundamental_supplement,resolved_symbol:fund._supplement_symbol,
  income:fund.income_period?[{period_end_date:fund.income_period,period_type:'annual',currency:fund.income_currency}]:null});
 // Börsenwert = Kurs × Aktienzahl (idempotent; Scanner übergibt die Ergänzungsdatei als _fundamental_supplement).
 normalizeMarketCap(fund,fund._fundamental_supplement??null,Date.now(),fund._supplement_symbol??'');
 // Scanner: Berichtswährung umrechnen und Prognose-EPS nur als geprüfter Konsens (Einzelanalyse: bereits in bundleLight).
 if('_fundamental_supplement' in fund)epsOhneAbschlussPruefen(fund,fund._fundamental_supplement??null,Date.now(),fund._supplement_symbol??'');
 if('_fundamental_supplement' in fund)convertReportCurrency(fund,fund._fundamental_supplement?.fx??null);
 // Nettoschulden-Prüfung B (seit 13.12.2026, nettoschulden_pruefung_v1): Anbieterwert = −Kasse trotz gemeldeter Schulden.
 nettoschuldenZeilePruefen(fund);
 // EBITDA offen bei Abschreibung auf eine aufgegebene Sparte (seit 23.12.2026, ebitda_sparte_v1).
 ebitdaSpartePruefen(fund);
 // Bruttomarge über 100 % offen (seit 23.12.2026, bruttomarge_pruefung_v1).
 bruttomargePruefen(fund);
 if('_fundamental_supplement' in fund)applyForwardEstimate(fund,fund._fundamental_supplement??null,Date.now(),fund._supplement_symbol??'');
 // Scanner: Analystenempfehlungen aus derselben Ergänzungsdatei (Einzelanalyse: bereits in bundleLight).
 if('_fundamental_supplement' in fund)applyAnalystRatings(fund,fund._fundamental_supplement??null,Date.now(),fund._supplement_symbol??'');
 if('_fundamental_supplement' in fund)applyEarningsSurprises(fund,fund._fundamental_supplement??null,Date.now(),fund._supplement_symbol??'');
 zyklusReiheOperativ(fund);
 // Fehlende Abschreibung: Hinweis und Ersatz des Abschreibungsanteils (seit 25.12.2026, P75).
 abschreibungPruefen(fund);
 const peers=peerFundsFromRows(peerRows),peerArg=peers.length?peers:null;
 // Kennzahlen aus Kurs und Abschluss bis zum Fair Value; f wird ergänzt.
 const rechne=(fund:Fund&Record<string,any>)=>{
 aktuelleMultiples(fund);
 // Mehrjaehrige Cash-Conversion aus der geprueften Historie (Pipeline: balance.cashConversion), beim Lesen erneut geprueft.
 // Ersatz aus der Yahoo-Jahreshistorie derselben Ergänzungsdatei, nur wenn ROIC keine gültige Conversion liefert (gekennzeichnet).
 // Scanner: _fundamental_supplement.cash_history; Einzelanalyse: _fundamental_cash_history (bundleLight, Identität geprüft).
 // Seit 30.12.2026 (capex_abgleich_v1, P95): Weichen die Investitionen stark von Yahoo ab, zählt die Yahoo-Reihe statt ROIC.
 // Seit 01.01.2027 (capex_bericht_v1, P109): Mit geprüftem Bericht zählen nur dessen Jahre, die ROIC-Historie trägt denselben Fehler.
 const bericht=capexBerichtEintrag(fund.isin),yahooReihe=capexBerichtReihe(fund._fundamental_supplement?.cash_history??fund._fundamental_cash_history,fund.isin);
 const roicGeprueft=verifiedCashConversion(fund._cash_conversion_history),capexKonflikt=bericht?null:capexAbgleich(roicGeprueft,yahooReihe);
 const roicCc=capexKonflikt||bericht?null:roicGeprueft;
 const supCc=roicCc?null:cashConversionFromSupplement(yahooReihe,Date.now(),fund.isin);
 const cc=roicCc??(supCc?verifiedCashConversion(supCc):null);
 const origin=roicCc?'ROIC, geprüft':'Yahoo-Jahresabschlüsse'+(supCc?.edinetBericht?', letztes Jahr aus EDINET-Bericht '+supCc.edinetBericht:'')+(capexKonflikt?', statt ROIC: '+capexAbgleichText(capexKonflikt):bericht?', Investitionen aus dem Geschäftsbericht':', Ersatz für fehlende ROIC-Historie');
 if(cc){fund.cash_conversion=cc.value;fund.cash_conversion_origin=roicCc?'roic_history':capexKonflikt?'yahoo_capex_abgleich':bericht?'capex_bericht':supCc?.origin??'yahoo_annual_history';fund.cash_conversion_source=cc.years+' Geschäftsjahre bis '+cc.periods[cc.periods.length-1].end+' ('+origin+')'+(cc.clamped?', nach oben begrenzt auf 1,5':'')+(cc.value<=0?'; freier Cashflow in Summe nicht positiv, DCF offen':'');}
 else if(capexKonflikt){fund.cash_conversion=null;fund.cash_conversion_origin='capex_konflikt';fund.cash_conversion_source=capexAbgleichText(capexKonflikt)+'. Yahoo hat keine drei verwendbaren Geschäftsjahre als Ersatz';}
 else if(bericht){fund.cash_conversion=null;fund.cash_conversion_origin='capex_konflikt';fund.cash_conversion_source=capexBerichtOffen(bericht);}
 else{fund.cash_conversion=null;fund.cash_conversion_source=null;fund.cash_conversion_origin=null;}
 // DCF-Sperren (seit 22.11.2026): immer hier neu bestimmt, mitgelieferte Werte zählen nicht (valuation.ts, dcfSperre).
 fund.gewinn_knick=cc&&cc.value>0?gewinnKnick(cc):null;
 fund.finanzsparte=finanzsparte(fund.isin,Date.now(),fund.currency);
 // Forward-KGV, PEG, FCF-Rendite in beiden Wegen aus denselben geprüften Feldern (seit 17.11.2026, value-inputs.ts).
 applyValueInputs(fund);
 const playbook=classifyPlaybook(fund);
 // Finanz- und Zykliker-Modell rechnen keinen DCF: fehlende Cash-Conversion ist dort kein Datenmangel (seit 16.11.2026).
 if(fund.cash_conversion==null&&(playbook==='financial'||playbook==='cyclical')){fund.cash_conversion_origin='not_required';fund.cash_conversion_source='nicht benötigt: '+(playbook==='financial'?'Finanzmodell':'Zykliker-Modell')+' ohne DCF';}
  // Wachstum: kleineres aus Dreijahresumsatz und Umsatzkonsens (wachstum_erwartung_v1, seit 31.12.2026, P112). Immer hier neu bestimmt;
  // mit gültigem Scannerstand gilt dessen Wahl, damit Eingaben, Szenarien und Fair Value zusammenpassen.
  // Danach der Jahrespfad, wenn das zweite erwartete Jahr bremst (wachstum_pfad_v1, seit 31.12.2026, P124).
  const mitWachstum=(e:WachstumErwartung)=>fairValue({...fund,wachstum_erwartung:e},peerArg,playbook);
  const wahl=pfadWaehlen(wachstumWaehlen(wachstumErwartung(fund,fund._fundamental_supplement?{...fund._fundamental_supplement,revenue_estimates:schaetzungGeprueft(fund._fundamental_supplement,'revenue_estimates')}:fund._je_aktie_quelle),scanner?.stand?wachstumVorgabe(scannerZeile):null,mitWachstum),
   playbook,scanner?.stand?pfadVorgabe(scannerZeile):null,mitWachstum);
  fund.wachstum_erwartung=wahl.erwartung;
  return {fund,playbook,liveValue:wahl.wert};
 };
 // Letzte vier Quartale statt Jahresabschluss (vier_quartale_v1, seit 24.12.2026, P60): beide Grundlagen rechnen, eine wählen.
 // Mit gültigem Scannerstand gilt dessen Wahl, damit Eingaben, Szenarien und Fair Value zusammenpassen.
 delete fund._laenderaufschlag_aus;delete fund.laenderaufschlag;fund._fv_laenderrisiko=laenderaufschlagOffen(fund);   // laenderaufschlag_china_v1 (P132): mitgelieferte Aussagen zählen nicht
 delete fund._fv_mindestgewicht;   // mitgelieferter Grund zählt nicht (fv_mindestgewicht_v1)
 const gewaehlt=vierQuartaleWaehlen(fund,rechne,scanner?.stand?scannerZeile?.fv_basis?.methode===VIER_QUARTALE_METHODE&&scannerZeile.fv_basis.angewandt===true:null,
  scanner?.stand?einmalgewinnVorgabe(scannerZeile):null);
 const lauf=jahrEinmalgewinnWaehlen(fund,gewaehlt,rechne,scanner?.stand?einmalgewinnJahrVorgabe(scannerZeile):null);
 fund=lauf.fund;
 const {playbook}=lauf;let {liveValue}=lauf;
 // Länderaufschlag China (laenderaufschlag_china_v1, seit 02.01.2027, P132): Er darf den Fair Value nie erhöhen. Ein niedrigerer Wert einer
 // Methode verschiebt die Gewichte und kann den Mittelwert heben; dann gilt der Wert ohne Aufschlag. Mit gültigem Scannerstand gilt dessen Wahl.
 const auf=laenderaufschlag(fund);
 if(auf&&!auf.abgelaufen){
  const f={...fund,_laenderaufschlag_aus:true},ohne=fairValue(f,peerArg,playbook),mit=liveValue.fair_value,o=ohne.fair_value,vorgabe=scanner?.stand?scannerZeile?.laenderaufschlag:null;
  const aus=vorgabe?.methode===LAENDERAUFSCHLAG_METHODE&&typeof vorgabe.angewandt==='boolean'?!vorgabe.angewandt:mit!==null&&o!==null&&o<mit;
  if(aus){fund=f;liveValue=ohne;}
  fund.laenderaufschlag={methode:LAENDERAUFSCHLAG_METHODE,wert:auf.wert,angewandt:!aus,fv_mit:mit,fv_ohne:o,grund:aus?'Der Aufschlag hätte den Fair Value erhöht (Gewichtung der Methoden), deshalb gilt der niedrigere Wert ohne ihn':null,quelle:LAENDERAUFSCHLAG.url,stand:LAENDERAUFSCHLAG.stand};
 }
 // Mindestgewicht der eigenen Methoden (fv_mindestgewicht_v1, seit 31.12.2026, P116): auf dem Endergebnis, nach allen Schutzregeln und
 // Wahlen, damit kein Vergleichslauf ausweicht. Mit gültigem Scannerstand gilt dessen Ergebnis (dort in pruefeScannerStand geprüft).
 if(!scanner?.stand&&liveValue.fair_value!==null){
  const grund=mindestgewichtText(eigenerAnteil(liveValue.core_methods,liveValue.wirksame_gewichte));
  if(grund){fund._fv_mindestgewicht=grund;liveValue=fairValue(fund,peerArg,playbook);}
 }
 // Scannerstand nur, wenn auch die Live-Prüfung einen Fair Value zulässt (gesperrte Eingänge bleiben offen).
 // Fehlen nur live die Eingaben, gilt er weiter (stand_eingaben_v1, seit 25.12.2026, P72).
 const eingabenFehlen=nurEingabenFehlen(liveValue,scanner?.stand);
 const stand=scanner?.stand&&(liveValue.fair_value!==null||eingabenFehlen)?scanner.stand:null;
 const standHerkunft:StandHerkunft|null=!scannerZeile?null:stand?{quelle:'scanner',zeit:stand.zeit,urteil:stand.kauf_urteil,kurs:stand.price,waehrung:String(scannerZeile.currency??''),...(eingabenFehlen?{hinweis:'Live nicht nachgerechnet: Der Anbieter liefert der App hier nicht alle Eingaben für die Methoden des Scannerlaufs.'}:{})}:{quelle:'live',grund:scanner?.grund??'Live-Prüfung sperrt den Fair Value'};
 const nativeValue=stand?fvAusScannerStand(liveValue,stand,stand.einheit,fund.price??null,METHODEN_HERKUNFT):liveValue;
 fund._fv_wert=nativeValue.fair_value;
  const scores = scoreStock(fund as never, peerArg as never, playbook);
  // Für die Anzeige (Einzelanalyse rendert mit dem Original-Fund, nicht mit dieser Kopie).
  Object.assign(scores,{_value_inputs:fund.value_inputs??null});

  // VERBESSERTE Scores: Bilanz/Momentum/Katalysator mit den reicheren Daten
  // ueberschreiben. Der scoreStock-Kern bleibt, nur diese drei werden ersetzt.
  const akt0 = fund._forensik_akt as Row | undefined;
  const altZforHealth = akt0 ? (altmanZ(akt0, fund.sector as string, fund as Row)?.z ?? null) : null;
  const plus = scoresPlus(fund as Row, altZforHealth);
  if (plus.health !== null) scores.category_scores.health = plus.health;
  if (plus.momentum !== null) scores.category_scores.momentum = plus.momentum;
  // Katalysator: echten Wert ODER aus der Matrix nehmen (null)
  Object.assign(scores,{_catalyst_plus:plus.catalyst,_health_teile:plus.health_teile,_catalyst_teile:plus.catalyst_teile});
  if (plus.catalyst !== null) scores.category_scores.catalyst = plus.catalyst;
  // Bilanz aus den geprueften Finanzkennzahlen des Risikoscores (Block "Finanzielle Verwundbarkeit"), alle Profile.
  const health = financialHealth(fund as Record<string, any>, riskCoverage);
  const hProfile = healthProfile(health), hRank = healthRank(health.score, hProfile, healthDistribution);
  if (hRank) scores.category_scores.health = hRank.score;
  Object.assign(scores, { _health_source: hRank ? 'risiko_rang' : health.score !== null ? 'kennzahlen_ohne_rang' : 'kennzahlen', _health_risk: health, _health_raw: health.score, _health_profile: hProfile, _health_rank_n: hRank?.n ?? null });
  // Finanzwerte ohne Risiko-Rang (seit 30.11.2026, Entscheidung des Nutzers, finanzwert_bilanz_offen_v1): Für Banken,
  // Versicherer und REITs passt keine allgemeine Bilanzkennzahl (Einlagen und Versicherungsrückstellungen sind keine Schulden
  // im üblichen Sinn; ROIC, Cashflow/Verbindlichkeiten, D/E und Nettoschulden/EBITDA verzerren). Bilanz bleibt offen; der
  // Composite verteilt das Gewicht auf die übrigen Bereiche. Vorher Median 43 gegen 52 bei den übrigen Firmen (55 Titel).
  if (!hRank && istFinanzwert(fund.sector as string, fund as Row)) {
    (scores.category_scores as Record<string, number | null>).health = null;
    Object.assign(scores, { _health_source: 'offen_finanzwert', _health_grund: FINANZWERT_BILANZ_GRUND, _health_teile: [] });
  }

  // Composite mit den neuen Werten neu bilden (gleiche Gewichte, aber
  // Katalysator rausnehmen+renormalisieren, wenn keine Signale da).
  let compositeOhneMomentum: number | null = null;
  {
    const W: Record<string, Record<string, number>> = {
      quality:    { valuation: 0.25, quality: 0.25, growth: 0.20, health: 0.15, momentum: 0.10, catalyst: 0.05 },
      cyclical:   { valuation: 0.30, quality: 0.15, growth: 0.15, health: 0.20, momentum: 0.15, catalyst: 0.05 },
      inflection: { valuation: 0.15, quality: 0.20, growth: 0.35, health: 0.10, momentum: 0.15, catalyst: 0.05 },
      financial:  { valuation: 0.30, quality: 0.30, growth: 0.10, health: 0.10, momentum: 0.15, catalyst: 0.05 },
    };
    const w = { ...(W[playbook] ?? W.quality) };
    if (plus.catalyst === null) delete (w as Record<string, number>).catalyst;
    let num = 0, den = 0;
    for (const [k, g] of Object.entries(w)) {
      const v = (scores.category_scores as Record<string, number>)[k];
      if (v !== undefined && v !== null) { num += v * g; den += g; }
    }
    if (den > 0) scores.composite = Math.round(num / den * 10) / 10;
    // Quantum: Firmenprofil ohne Momentum (quantum_momentum_einmal_v1, seit 17.12.2026, P19, Entscheidung des Nutzers).
    // Momentum fließt direkt mit 15 % ins Quantum; im Composite steckt derselbe Wert noch einmal (10–15 %), effektiv
    // waren es 18–19,5 %. Gleiche Gewichte, Momentum herausgenommen und neu normiert; ohne übrige Kategorie offen.
    let n2 = 0, d2 = 0;
    for (const [k, g] of Object.entries(w)) {
      if (k === 'momentum') continue;
      const v = (scores.category_scores as Record<string, number>)[k];
      if (v !== undefined && v !== null) { n2 += v * g; d2 += g; }
    }
    compositeOhneMomentum = d2 > 0 ? Math.round(n2 / d2 * 10) / 10 : null;
  }

 const display=fundInEur(fund,eur) as Fund & Record<string,any>;
 // Scanner-Einheit → Anzeige: Einheitenfaktor (Pfund → Pence 100) × Umrechnung in Euro (seit 28.11.2026; vorher fehlte der Faktor 100).
 const faktor=(stand?.einheit??1)*(display.currency===fund.currency?1:Number(display._fx));
 const fvLive=display.currency===fund.currency?liveValue:fairValue(display,peerArg,playbook);
 const fv=stand&&Number.isFinite(faktor)&&faktor>0?fvAusScannerStand(fvLive,stand,faktor,display.price??null,METHODEN_HERKUNFT):display.currency===fund.currency?nativeValue:fvLive;
 const targetFund={...display};
 // 12M-Ziel: fundamentaler Teil Richtung Fair Value, nur wenn dieser verlässlich ist (seit 17.11.2026).
 // Seit 08.12.2026 (methodenkanten_glatt_v1) mit stetigem Gewicht statt hartem Schalter bei 90 % Spanne.
 targetFund._fv_anker={value:fv.fair_value,reliable:fv.reliable,gewicht:fv.ziel_fv_gewicht};
 // Rückfall für das historische KGV: das KGV zum letzten Geschäftsjahresende (ROIC), nicht das heutige (seit 20.11.2026).
 if(!targetFund.hist_pe_median&&targetFund.pe_year_end)targetFund.hist_pe_median=targetFund.pe_year_end;
 const kzLive=kursziel12m(targetFund,playbook);
 // 12M-Ziel offen bei offenem Fair Value (ziel_fv_offen_v1, seit 13.12.2026, Entscheidung des Nutzers): Ohne Fair Value
 // fehlt der fundamentale Teil; Analystenziel und Marktlage allein ergaben sonst ein Ziel (SanDisk +60 % bei offenem Fair Value).
 const fvOffen=fv.offen_grund??(fv.kern_ausfall?.offen?fv.kern_ausfall.grund:null);
 const zielOffen=fvOffen?`12M-Ziel offen: ${fvOffen.replace(/\.$/,'')}. Analystenziel und Marktlage allein ergeben kein Ziel.`:null;
 const kz=zielOffen?null:stand&&Number.isFinite(faktor)&&faktor>0?zielAusScannerStand(kzLive,stand,faktor,display.price??null):kzLive;
 const analyst=(fund.analyst_buy!==undefined||fund.analyst_hold!==undefined)
  ?{buy:Number(fund.analyst_buy??0),hold:Number(fund.analyst_hold??0),sell:Number(fund.analyst_sell??0)}:null;
 // Wie in der Pipeline (scoring.py, bis 12.11.2026): Analysten-Skepsis = Konsensziel gegen eigenen Fair Value;
 // Trend der Kursziele nur, wenn die Pipeline ihn aus ihrer Historie mitliefert (_analyst_trend).
 const target=analystTarget(display),skepsis=target&&fv.fair_value&&fv.fair_value>0?(target/fv.fair_value-1)*100:null;
 const trend=display._analyst_trend&&typeof display._analyst_trend==='object'?display._analyst_trend:null;
 // Quantum offen bei offenem Fair Value (quantum_fv_offen_v1, seit 13.12.2026, Entscheidung des Nutzers): Ohne Bewertungsteil
 // (40 %) hob die Neugewichtung den Wert (SanDisk 43 -> 72,7), eine fehlende Bewertung darf nicht besser aussehen.
 const q0=quantumScore(compositeOhneMomentum,fv,analyst,scores.category_scores.momentum,null,skepsis,trend);
 const q=fvOffen?{...q0,score:null,offen:'Quantum offen: '+fvOffen}:q0;
 display._fv_wert=fv.fair_value;display._stand_herkunft=standHerkunft;display._composite_live=scores.composite;display._upside_live=fv.upside_pct;
 // Dieselben Peers fuer Szenarien und Bewertungsrisiko (szenarioMatrix), sonst passt Base nicht zum Fair Value.
 display._peer_funds=peerArg;
 return {fund:display,playbook,fv,scores,altZforHealth,kz,zielOffen,q,peerCount:peers.length,standHerkunft};
}
