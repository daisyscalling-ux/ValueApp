/**
 * scanner-evaluation.ts - Scanner-Werte aus demselben Rechenweg wie die Einzelanalyse (evaluateStock).
 * Die Pipeline (ValueApp, export_cf.py) ruft diese Funktion seit 13.11.2026 fuer jede Zeile von
 * cf_universum.json auf; vorher rechnete sie mit einer eigenen Python-Fassung (Abweichungen siehe
 * BEWERTUNG_RISIKODATEN.md). Identische Kopie unter ValueApp/value_radar/risk_precompute/src/lib.
 */
import { mitRoicAbschluss } from './roic-abschluss';
import {valueTrapPruefung} from './value-trap';
import {istFinanzwert} from './scores';
import {evaluateStock} from './evaluation';
import {laenderDeckel,LAENDERDECKEL_GRUND,LAENDERDECKEL_METHODE} from './laenderaufschlag';
import {analystTarget,eigenerAnteil,FV_EIGEN_MIN_KAUF,fcfBasis,reverseDcfImpliedGrowth,reverseDcfInput,fairesKgv,fairesKgvTeile,ungehebelteEkr,investitionsanteil,epsBasis,dcfZerlegung,istReit,kursCashflow,evUmsatz,FV_REGELN_VERSION,type Fund} from './valuation';
import {valuationDataCheck} from './valuation-data';
import type {HealthDistribution} from './financial-health';
import {EPS_OHNE_ABSCHLUSS_METHODE} from './fundamental-supplement';

export const SCANNER_METHOD='ts-evaluate-v1';
type Row=Record<string,any>;
const r1=(v:unknown)=>typeof v==='number'&&Number.isFinite(v)?Math.round(v*10)/10:null;
const r2=(v:unknown)=>typeof v==='number'&&Number.isFinite(v)?Math.round(v*100)/100:null;

/**
 * Erwartungslücke als Kontext (seit 15.11.2026, Entscheidung des Nutzers: nur anzeigen, scoreContribution 0).
 * Wie im Risikoscore (risk-construct.ts, valuationMetrics): Reverse DCF (vom Kurs vorausgesetztes Cashflow-Wachstum)
 * minus Umsatzwachstum des letzten Geschäftsjahres. Banken, Versicherer und Spezialfinanzierer: eigenes Finanzmodell in
 * der Risikokarte, hier offen. Kein Einfluss auf Quantum, Composite, Fair Value oder Urteil: unkalibriert, und hohe
 * Investitionen drücken den freien Cashflow (kapitalintensive Firmen erschienen sonst systematisch zu teuer).
 */
/** v2 seit 13.12.2026 (reverse_dcf_fcfe_v1): Reverse DCF auf Eigenkapitalebene wie der DCF. */
/** v4 seit 14.12.2026 (dcf_fcff_v1): gemeldeter FCF (vor Zinsen) mit WACC gegen Börsenwert + Nettoschulden. */
export const EXPECTATION_GAP_METHOD='reverse_dcf_minus_revenue_growth_v4';
export function expectationGap(fund:Fund&Row,profile:string|null,blocked:boolean){
 const base={method:EXPECTATION_GAP_METHOD,scoreContribution:0 as const};
 if(blocked)return {...base,status:'Bewertungsdaten gesperrt'};
 if(profile==='bank'||profile==='insurer'||profile==='specialist_financial')return {...base,status:'Finanzmodell: siehe Risikokarte der Einzelanalyse'};
 const inp=reverseDcfInput(fund);
 // Seit 14.12.2026 (fcf_capex_nachweis_v1): Fehlt der Investitionsnachweis des gemeldeten FCF, steht dieser Grund im Status.
 if(!inp){const g=fcfBasis(fund).grund;return {...base,status:g?g+'; Reverse DCF nicht anwendbar':'Weder Gewinn × geprüfte Cash-Conversion noch berichteter freier Cashflow positiv, Reverse DCF nicht anwendbar'};}
 const implied=reverseDcfImpliedGrowth(inp.fund,undefined,inp.ebene),g=fund.revenue_growth;
 if(typeof implied!=='number'||!Number.isFinite(implied))return {...base,status:'Reverse DCF liefert kein eindeutiges vorausgesetztes Wachstum'};
 if(typeof g!=='number'||!Number.isFinite(g)||g<=-0.9||g>=5)return {...base,status:'Gültiges Umsatzwachstum fehlt'};
 return {...base,status:null,implied_growth:r1(implied*100),revenue_growth:r1(g*100),gap_pp:r1((implied-g)*100),cashflow_basis:inp.quelle};
}

/** Kauf-Urteil wie bisher in der Pipeline: Abschlag UND Qualitaet UND keine Value-Trap, nur auf geprueften Daten. */
/** Seit 29.11.2026 (Entscheidung des Nutzers): widersprechen sich die Methoden (streuungWarnung), höchstens „beobachten“. */
/** Seit 13.12.2026 (kauf_einstieg_v1, Entscheidung des Nutzers): „kauf“ nur, wenn der Kurs höchstens beim angezeigten Einstieg
 *  liegt (Fair Value × (1 − Sicherheitsabschlag)). Vorher reichte ein Abstand von 10 %; 37 von 105 „kauf“-Titeln lagen über
 *  ihrem Einstieg (Median 10 % darüber). Fehlt Kurs oder Einstieg, kein „kauf“. Liegt der Kurs darüber, höchstens „beobachten“. */
export const KAUF_METHODE='kauf_einstieg_v1';
export function unterEinstieg(kurs:number|null|undefined,einstieg:number|null|undefined):boolean|null{
 if(typeof kurs!=='number'||typeof einstieg!=='number'||!Number.isFinite(kurs)||!Number.isFinite(einstieg)||kurs<=0||einstieg<=0)return null;
 return kurs<=einstieg;
}
/** Seit 14.12.2026 (kauf_gegenprobe_v1, Entscheidung des Nutzers): „kauf“ nur, wenn der Kurs auch beim Einstieg ohne Kursanker
 *  (Fair Value ohne Kursband und Medianabstand, fv_ohne_kursanker_v1, × (1 − Sicherheitsabschlag)) höchstens dort liegt.
 *  Befund 14.12. (1.314 Titel): Das Kursband hebt den Fair Value bei 326 Titeln um mehr als 10 % und senkt ihn nur bei 44;
 *  5 von 66 „kauf“ hingen daran. Fair Value und Einstieg bleiben unverändert; ohne prüfbaren Wert ohne Anker kein „kauf“. */
export const KAUF_GEGENPROBE_METHODE='kauf_gegenprobe_v1';
export function einstiegOhneAnker(ohne:{wert?:unknown}|null|undefined,margin:unknown):number|null{
 const w=ohne?.wert;
 if(typeof w!=='number'||!Number.isFinite(w)||w<=0||typeof margin!=='number'||!Number.isFinite(margin)||margin<0||margin>=1)return null;
 return Math.round(w*(1-margin)*100)/100;
}
/** Seit 31.12.2026 (kauf_analystenziel_v1, P121, Entscheidung des Nutzers): „kauf“ nur, wenn auch das geprüfte Analystenziel
 *  (analystTarget, wie im Fair Value) mindestens KAUF_ANALYST_MIN_PCT über dem Kurs liegt. Befund 31.12.: Der Fair Value liegt im
 *  Median aller Titel bei 0,89 des Kurses, bei den 40 „kauf“-Titeln aber beim 1,31-Fachen des Analystenziels: Die Kaufliste
 *  sammelt die größten Fehleinschätzungen. Fair Value und Einstieg bleiben unverändert; ohne Analystenziel kein „kauf“.
 *  Die Grenze entspricht dem Mindestabstand zum Fair Value; gesetzt, nicht kalibriert. */
export const KAUF_ANALYST_METHODE='kauf_analystenziel_v1',KAUF_ANALYST_MIN_PCT=10;
export function analystenAbstand(kurs:unknown,ziel:unknown):number|null{
 if(typeof kurs!=='number'||typeof ziel!=='number'||!Number.isFinite(kurs)||!Number.isFinite(ziel)||kurs<=0||ziel<=0)return null;
 return Math.round((ziel/kurs-1)*1e6)/1e4;
}
/** Seit 31.12.2026 (kauf_eigenes_gewicht_v1, P116, Entscheidung des Nutzers): „kauf“ nur, wenn die eigenen Methoden mindestens die
 *  Hälfte des Gewichts tragen (eigenerAnteil, valuation.ts). null: kein Analystenziel im Kern, die Hürde entfällt. */
export const KAUF_EIGEN_METHODE='kauf_eigenes_gewicht_v1';
export const eigenZuKlein=(a:number|null|undefined):boolean=>typeof a==='number'&&a<FV_EIGEN_MIN_KAUF-1e-9;
/** Seit 14.12.2026 (value_mindestabdeckung_v1, Entscheidung des Nutzers): ohne Bewertungskategorie (weniger als 3 von 5
 *  Kennzahlen oder keine) kein „kauf“, höchstens „beobachten“. */
export function kaufUrteil(x:{blocked:boolean;fvOffen?:boolean;fallback:boolean;upside:number|null;quality:number|null;composite:number|null;valueTrap:boolean;streuungWarnung?:boolean;kurs:number|null;einstieg:number|null;einstiegOhneAnker:number|null;analystenziel:number|null;bewertungOffen:boolean;eigenerAnteil:number|null;laenderDeckel:boolean}):'kauf'|'beobachten'|'meiden'|'Daten prüfen'{
 if(x.blocked||x.fvOffen)return 'Daten prüfen';
 const belastbar=!x.fallback,comp=x.composite??0;
 const kauf=belastbar&&x.upside!==null&&x.upside>=10&&(x.quality??0)>=55&&comp>=55&&!x.valueTrap&&unterEinstieg(x.kurs,x.einstieg)===true;
 const knapp=belastbar&&x.upside!==null&&x.upside>=0&&comp>=50&&!kauf;
 return kauf&&(x.streuungWarnung||x.bewertungOffen!==false||unterEinstieg(x.kurs,x.einstiegOhneAnker)!==true||(analystenAbstand(x.kurs,x.analystenziel)??-Infinity)<KAUF_ANALYST_MIN_PCT||eigenZuKlein(x.eigenerAnteil)||x.laenderDeckel)?'beobachten':kauf?'kauf':knapp?'beobachten':'meiden';
}
/** Alle übrigen Bedingungen für „kauf“ erfüllt, nur das Analystenziel fehlt oder liegt zu tief. */
export const nurAnalystenziel=(x:Parameters<typeof kaufUrteil>[0]):boolean=>kaufUrteil(x)==='beobachten'&&kaufUrteil({...x,analystenziel:x.kurs===null?null:x.kurs*2})==='kauf';
/** Alle übrigen Bedingungen für „kauf“ erfüllt, nur das eigene Gewicht ist zu klein. */
export const nurEigenesGewicht=(x:Parameters<typeof kaufUrteil>[0]):boolean=>eigenZuKlein(x.eigenerAnteil)&&kaufUrteil({...x,eigenerAnteil:null})==='kauf';
/** Kennzahlen der Universumszeile aus derselben Bewertung (zeile_wie_bewertung_v1, seit 02.01.2027, P137). Die Bewertung nutzt diese
 *  Werte nur von ROIC oder aus dem geprüften Abschluss, wo möglich über vier Quartale. Die Zeile entstand davor und zeigte sonst
 *  ungekennzeichnet Yahoo oder den Jahresstand: 201 Bruttomargen (93 mit 0 % als Platzhalter), 569 Mal Nettoschulden/EBITDA.
 *  Fehlt der Wert, bleibt er offen, mit Grund. Nicht die EBITDA-Marge: Ohne Schuldenangabe löscht die
 *  Bewertung das EBITDA für die EV-Methoden (Arista), die Marge ist trotzdem richtig. */
export const ZEILE_METHODE='zeile_wie_bewertung_v1';
export function zeileKennzahlen(f:Row){
 const proz=(v:unknown)=>typeof v==='number'?r1(v*100):null,werte={gross_margin:proz(f.gross_margin),roe:proz(f.roe),ev_ebitda:r1(f.ev_ebitda),pb:r2(f.pb),
  net_debt_ebitda:r2(f.net_debt_ebitda),revenue_growth:proz(f.revenue_growth)},offen:Record<string,string>={};
 if(werte.gross_margin===null)offen.gross_margin=typeof f.bruttomarge_offen==='string'&&f.bruttomarge_offen?f.bruttomarge_offen:'Geprüfte Quelle nennt keinen Bruttogewinn (bei Banken und Versicherern üblich)';
 if(werte.roe===null)offen.roe='Geprüfte Quelle nennt keine Eigenkapitalrendite (oft bei negativem oder sehr kleinem Eigenkapital)';
 if(werte.net_debt_ebitda===null)offen.net_debt_ebitda='Nettoschulden oder positives EBITDA nicht geprüft verfügbar';
 return {methode:ZEILE_METHODE,werte,offen};
}
/** Alle übrigen Bedingungen für „kauf“ erfüllt, nur der Deckel für China und Hongkong greift (kauf_laenderdeckel_v1, seit 02.01.2027, P132). */
export const nurLaenderdeckel=(x:Parameters<typeof kaufUrteil>[0]):boolean=>x.laenderDeckel&&kaufUrteil({...x,laenderDeckel:false})==='kauf';
/** meiden_grund_v1 (seit 23.12.2026, Entscheidung des Nutzers, P54 Paket 5 C1): teilt „meiden“ nach dem Grund auf, mit denselben
 *  ungerundeten Werten und Schwellen wie kaufUrteil. Nur Anzeige und Filter, das Urteil bleibt gleich; null bei jedem anderen Urteil.
 *  „nicht_belastbar“: Rückfall-Fair-Value, Upside oder Firmenprofil offen (fehlend ist nicht schwach). */
export const MEIDEN_GRUND_METHODE='meiden_grund_v1';
export type MeidenGrund='zu_teuer'|'schwach'|'beides'|'nicht_belastbar';
export function meidenGrund(x:Parameters<typeof kaufUrteil>[0]):MeidenGrund|null{
 if(kaufUrteil(x)!=='meiden')return null;
 if(x.fallback||x.upside===null||x.composite===null)return 'nicht_belastbar';
 const teuer=x.upside<0,schwach=x.composite<50;
 return teuer&&schwach?'beides':teuer?'zu_teuer':schwach?'schwach':'nicht_belastbar';
}

/** Angezeigter Upside wie bisher: Modellwert, bei gedeckeltem Fair Value das gepruefte Analystenziel. */
export function displayUpside(fund:Fund&Row,fv:{upside_pct:number|null;capped:boolean}):number|null{
 if(fv.capped){const t=analystTarget(fund);if(t&&fund.price)return Math.round((t/fund.price-1)*1000)/10;}
 return fv.upside_pct;
}

/** EPS des Anbieters durch Quartalsverluste widerlegt (eps_ohne_abschluss_v1): Auch die Zeile zeigt dann kein altes EPS und KGV. */
const epsOffen=(f:Row)=>typeof f.eps_pruefung==='string'&&f.eps_pruefung.includes(EPS_OHNE_ABSCHLUSS_METHODE);
export function scannerFields(input:Fund&Row,peerRows:Row[]|null=null,riskCoverage:Row|null=null,healthDistribution:HealthDistribution|null=null){
 const e=evaluateStock({...input},null,peerRows,riskCoverage,healthDistribution),fv=e.fv,cats=e.scores.category_scores as Record<string,number>;
 // Prüfung auf dem bewerteten Fund (Börsenwert, Berichtswährung und Prognose bereits normalisiert wie in der Einzelanalyse).
 const norm=e.fund as Fund&Row;
 // Gewinnstichtag der ROIC-Zeile als Rohdaten-Ersatz: dieselben Periodenprüfungen wie in der Einzelanalyse.
 const check=input.valuation_data??valuationDataCheck(norm,norm.income_period?{income:[{period_end_date:norm.income_period,period_type:'annual',currency:norm.income_currency}]}:undefined),blocked=!!check.blocked;
 const upside=blocked?null:displayUpside(e.fund as Fund&Row,fv);
 const composite=blocked?null:e.scores.composite;
 const urteilWerte={blocked,fvOffen:!!(fv.offen_grund||fv.kern_ausfall?.offen),fallback:fv.used_fallback,upside,quality:cats.quality??null,composite,valueTrap:!!e.scores.value_trap,streuungWarnung:fv.streuung_warnung===true,kurs:blocked?null:(norm.price??null),einstieg:blocked?null:(fv.entry_price??null),einstiegOhneAnker:blocked?null:einstiegOhneAnker(fv.ohne_kursanker,fv.margin_of_safety),analystenziel:blocked?null:analystTarget(norm),bewertungOffen:typeof cats.valuation!=='number',eigenerAnteil:eigenerAnteil(fv.core_methods,fv.wirksame_gewichte),laenderDeckel:laenderDeckel(norm)};
 return {
  scanner_method:SCANNER_METHOD,fv_regeln:FV_REGELN_VERSION,playbook:e.playbook,lifecycle_phase:fv.lifecycle?.id??null,
  composite:composite===null?null:Math.round(composite),
  fair_value:blocked?null:r2(fv.fair_value),upside:r1(upside),entry:blocked?null:r2(fv.entry_price),
  quantum:blocked?null:e.q.score,target_12m:blocked?null:r2(e.kz?.ziel),
  valuation_issues:blocked?check.issues:fv.offen_grund?[fv.offen_grund]:fv.kern_ausfall?.offen?[fv.kern_ausfall.grund]:[],
  fv_kern_ausfall:fv.kern_ausfall?{methode:'fv_kernausfall_v1',...fv.kern_ausfall}:null,
  // Zyklusmitte (zyklus_mitte_v1, seit 11.12.2026): Basis, Verschiebung und Schutzregel für Scanner und Messung.
  fv_zyklus_mitte:fv.zyklus_mitte??null,fv_kbv_zyklus:fv.kbv_zyklus??null,fv_kbv_finanz:fv.kbv_finanz??null,fv_industrie:fv.industrie??null,fv_reit_cashflow:fv.reit_cashflow??null,kurs_cashflow:istReit(e.fund)?kursCashflow(e.fund):null,
  // EV/Umsatz (ev_umsatz_v1, seit 16.12.2026): Peer-Wert jeder Zeile; Kontext der wachsenden Verlustbringer, scoreContribution 0.
  ev_umsatz:evUmsatz(e.fund),fv_umsatz_kontext:fv.umsatz_kontext??null,fv_korrektur_schutz:fv.korrektur_schutz??null,fv_rueckgang_schutz:fv.rueckgang_schutz??null,fv_basis:norm.fv_basis??null,ebitda_offen:e.fund.ebitda_offen??null,
  bruttomarge_offen:(e.fund as Row).bruttomarge_offen??null,   // bruttomarge_pruefung_v1, seit 23.12.2026
  // Abschreibungskorrektur des EV/EBITDA-Ankers (ev_ebitda_abschreibung_v1, seit 13.12.2026).
  fv_ev_abschreibung:fv.ev_abschreibung??null,
  // Fair Value ohne Kursanker (fv_ohne_kursanker_v1, seit 13.12.2026): nur Kontext, scoreContribution 0.
  fv_ohne_kursanker:blocked?null:(fv.ohne_kursanker??null),nettoschulden_pruefung:(e.fund as Row).nettoschulden_pruefung??null,schulden_verdacht:(e.fund as Row).schulden_verdacht??null,
  market_cap:r2(norm.market_cap),market_cap_source:norm.market_cap_source??null,share_count_basis:norm.share_count_basis??null,
  annual_supplement_applied:!!norm.annual_supplement_applied,supplement_annual_end:norm.supplement_annual_end??null,supplement_retained_fields:norm.supplement_retained_fields??null,buchwert_basis:norm.buchwert_basis??null,stammkapital:norm.stammkapital??null,fv_substanzwert:fv.substanzwert??null,ebitda_basis:norm.ebitda_basis??null,ebitda_operativ:norm.ebitda_operativ??null,ebitda_ohne_abschreibung:norm.ebitda_ohne_abschreibung??null,
  expectation_gap:expectationGap(norm,(e.scores as Row)._health_profile??null,blocked),
  // Umgerechnete Kennzahlen für Anzeige und Peers der Universumszeile (nur wenn umgerechnet; sonst bleiben die Pipeline-Werte).
  report_fx:norm.report_fx??null,report_fx_status:norm.report_fx_status??null,
  report_converted:(norm.report_fx||norm.annual_supplement_applied||norm.report_fx_status||epsOffen(norm))?{eps_trailing:r2(norm.eps_trailing),book_value_ps:r2(norm.book_value_ps),pe:r1(norm.pe_trailing),pb:r2(norm.pb),ev_ebitda:r1(norm.ev_ebitda)}:null,
  zeile_kennzahlen:zeileKennzahlen(norm),
  eps_forward:typeof e.fund.eps_forward==='number'?Math.round(e.fund.eps_forward*10000)/10000:null,eps_forward_method:e.fund.eps_forward_method??null,
  eps_forward_source:e.fund.eps_forward_source??null,eps_forward_status:e.fund.eps_forward_status??null,eps_forward_check:e.fund.eps_forward_check??null,eps_forward_basis:e.fund.eps_forward_basis??null,eps_forward_uebergang:e.fund.eps_forward_uebergang??null,
  peer_count:e.peerCount,composite_peer_metrics:Object.entries((e.scores as Row).metric_source??{}).filter(([,v])=>v==='peers').map(([k])=>k).sort(),
  ev_ebitda_anchor:fv.ev_ebitda_anchor?.source??null,
  health_source:(e.scores as Row)._health_source??null,health_raw:(e.scores as Row)._health_raw??null,health_profile:(e.scores as Row)._health_profile??null,health_parts:((e.scores as Row)._health_risk?.parts??[]).map((p:Row)=>p.name),
  cash_conversion:typeof e.fund.cash_conversion==='number'?Math.round(e.fund.cash_conversion*1000)/1000:null,cash_conversion_source:e.fund.cash_conversion_source??null,cash_conversion_origin:e.fund.cash_conversion_origin??null,fv_confidence:fv.confidence,fv_reliable:fv.reliable,
  // Grund der Verlässlichkeit (fv_verlaesslichkeit_grund_v1, seit 13.12.2026): Ursache, Treiber, fehlende Methoden.
  fv_verlaesslichkeit_grund:fv.verlaesslichkeit_grund??null,
  // Diagnose (seit 16.11.2026, keine Rechenwirkung): Eingang, Teilnote und Massstab je Bewertungskennzahl sowie die
  // Teile der Katalysator-Note, damit der Abgleich App gegen Screener die Ursache einer Composite-Abweichung zeigt.
  // Seit 17.11.2026: Forward-KGV, PEG und FCF-Rendite aus value-inputs.ts (gleiche Methode in App und Screener); die Peers
  // der Universumszeilen lesen sie von hier. Offene Kennzahlen mit Grund, schlechteste Note mit Grund.
  value_inputs:(()=>{const v=(e.fund as Row).value_inputs;return v?{method:v.method,pe_forward:r2(v.pe_forward),peg:r2(v.peg),peg_methode:v.peg_methode??null,peg_wachstum:v.peg_wachstum??null,fcf_yield:typeof v.fcf_yield==='number'?Math.round(v.fcf_yield*10000)/10000:null,open:v.open,worst:v.worst}:null})(),
  eps_forward_no_profit:e.fund.eps_forward_no_profit===true,
  fcff_abgleich:((e.fund as Row).fcff_abgleich?.aktuell)??null,
  fcff_abgeleitet:((e.fund as Row).fcff_abgeleitet)??null,
  capex_bericht:((e.fund as Row).capex_bericht)??null,
  konzernaktien:((e.fund as Row).konzernaktien)??null,
  fundament_notierung:((e.fund as Row).fundament_notierung)??null,
  score_diagnostics:{value:Object.fromEntries(['ev_ebitda','pb','pe_forward','peg','fcf_yield'].map(k=>[k,{input:typeof (e.scores as Row)._inputs?.[k]==='number'?r2((e.scores as Row)._inputs[k]):null,score:(e.scores as Row).breakdown?.[k]??null,basis:(e.scores as Row).metric_source?.[k]??((e.scores as Row).metric_open?.[k]?'open':null),open:(e.scores as Row).metric_open?.[k]??null}])),
   catalyst:((e.scores as Row)._catalyst_teile??[]).map(([n,v]:[string,number])=>[n,v]),
   // Seit 17.11.2026: Teilziele des 12M-Kursziels, damit der Abgleich App gegen Screener die Ursache zeigt.
   // Seit 19.11.2026: Methodenwerte des Fair Value (Kern und Rohwerte), damit der Abgleich Abweichungen je Methode zeigt.
   fv_methods:{core:Object.fromEntries(Object.entries(fv.core_methods??{}).map(([k,v])=>[k,r2(v)])),values:fv.method_values??{},weights:fv.wirksame_gewichte??fv.method_weights??{}},
   // Seit 20.11.2026: Eingänge des fairen KGV (fairesKgv) und Verlässlichkeit des Fair Value, damit der Abgleich App gegen
   // Screener die Abweichung beim begründeten KGV (10 von 49 Titeln im Bundle-Compare v6) einem Feld zuordnet.
   kgv_inputs:(()=>{const f=e.fund as Row,n=(v:unknown)=>typeof v==='number'&&Number.isFinite(v)?Math.round(v*10000)/10000:null,b=epsBasis(e.fund);
    return {preset:fv.playbook??null,faires_kgv:n(fairesKgv(e.fund,fv.playbook)),eps:n(b.eps),eps_source:b.source,free_cashflow:n(f.free_cashflow),net_debt_ebitda:n(f.net_debt_ebitda),
     current_ratio:n(f.current_ratio),uroe:n(ungehebelteEkr(e.fund as any)),roe:n(f.roe),gross_margin:n(f.gross_margin),revenue_growth:n(f.revenue_growth),earnings_growth:n(f.earnings_growth),
     wachstum:n(fairesKgvTeile(e.fund,fv.playbook).g),wachstum_quelle:fairesKgvTeile(e.fund,fv.playbook).g_quelle,wachstum_huerde:n(fairesKgvTeile(e.fund,fv.playbook).huerde),wachstum_faktor:n(fairesKgvTeile(e.fund,fv.playbook).wachstum_faktor),net_income:n(f.net_income),total_assets:n(f.total_assets),operating_cashflow:n(f.operating_cashflow),
     capex_share:n(investitionsanteil(e.fund).wert),capex_share_source:investitionsanteil(e.fund).quelle,capex_share_period:investitionsanteil(e.fund).periode}})(),
   // Seit 22.11.2026 (Messung US-Abstand, Entscheidung des Nutzers): Eingänge und Teilwerte des DCF je Titel.
   dcf_inputs:(()=>{const z=dcfZerlegung(e.fund,fv.playbook),n=(v:unknown,k=10000)=>typeof v==='number'&&Number.isFinite(v)?Math.round(v*k)/k:null,m=(v:unknown)=>typeof v==='number'&&Number.isFinite(v)?Math.round(v):null;
    return {wert:n(z.wert,100),grund:z.grund,fcf_basis:m(z.fcf_basis),fcf_quelle:z.fcf_quelle,conversion:n(z.conversion),g1:n(z.g1),g2:n(z.g2),g1_quelle:z.g1_quelle,g_term:n(z.g_term),g_term_quelle:z.g_term_quelle,
     rf:n(z.rf),rf_quelle:z.rf_quelle,beta:n(z.beta),re:n(z.re),wacc_roh:n(z.wacc_roh),untergrenze:n(z.untergrenze),r:n(z.r),r_bindung:z.r_bindung,fremdanteil:n(z.fremdanteil),
     pv_explizit:m(z.pv_explizit),pv_endwert:m(z.pv_endwert),nettoschulden:m(z.nettoschulden),aktien:m(z.aktien)}})(),
   fv_check:{reliable:fv.reliable??null,confidence:fv.confidence??null,ziel_fv_gewicht:typeof fv.ziel_fv_gewicht==='number'?fv.ziel_fv_gewicht:null,eigene_spanne:fv.eigene_spanne??null,n_core:Object.keys(fv.core_methods??{}).length,fallback:fv.used_fallback??null},
   target:e.kz?{fundamental:r2(e.kz.ziel_fundamental),analyst:r2(e.kz.ziel_analyst),momentum:r2(e.kz.ziel_momentum),eps:r2(e.kz.eps_annahme),kgv:r1(e.kz.kgv_annahme),kgv_hist:r1(e.kz.kgv_hist),zyklus_faktor:e.kz.zyklus_faktor??null}:null},
  roic_history_status:(e.fund as Row).roic_history_status??null,
  eps_pruefung:norm.eps_pruefung??null,eps_basis:fv.eps_basis?.source??null,
  terminal_growth:fv.terminal_growth?{value:fv.terminal_growth.value,source:fv.terminal_growth.source}:null,
  fv_steuersatz:fv.steuersatz?{value:fv.steuersatz.wert,source:fv.steuersatz.quelle,land:fv.steuersatz.land,year:fv.steuersatz.jahr,method:fv.steuersatz.methode}:null,
  fv_wachstum:fv.wachstum?{value:Math.round(fv.wachstum.g*10000)/10000,source:fv.wachstum.quelle,method:fv.wachstum.methode}:null,
  // Umsatzerwartung (wachstum_erwartung_v1, P112): angewandt, Schutz oder Grund; Beträge in Handelswährung.
  fv_wachstum_erwartung:(x=>x?{...x,g:x.g===null?null:Math.round(x.g*10000)/10000,bisher:x.bisher===null?null:Math.round(x.bisher*10000)/10000,
   ...(x.einzeln?{einzeln:x.einzeln.map(v=>Math.round(v*10000)/10000)}:{}),...(x.pfad?{pfad:{...x.pfad,werte:x.pfad.werte.map(v=>Math.round(v*10000)/10000)}}:{})}:null)(e.fund.wachstum_erwartung),
  risk_free:fv.risk_free?{value:fv.risk_free.value,source:fv.risk_free.source,currency:fv.risk_free.currency,as_of:fv.risk_free.as_of}:null,
  momentum:r1(cats.momentum),quality:r1(cats.quality),value:r1(cats.valuation),growth:r1(cats.growth),catalyst:r1(cats.catalyst),health:r1(cats.health),
  cat_neutral:(e.scores as Row).cat_neutral??{},value_trap:!!e.scores.value_trap,vt_warnung:e.q.value_trap_warnung??[],
  // Value-Trap-Prüfung (value_trap_signale_v1, seit 03.12.2026): nur Anzeige und Messung, ändert das Urteil nicht.
  value_trap_pruefung:(()=>{const v=valueTrapPruefung({upside:blocked?null:upside,momentum:cats.momentum??null,profil:(e.scores as Row)._health_profile??null,finanzwert:istFinanzwert(norm.sector as string|undefined,norm as Row),quelle:mitRoicAbschluss(input._fundamental_supplement??null)});
   return {method:v.method,scoreContribution:0,anzahl:v.anzahl,offen:v.offen,billig:v.billig,verdacht:v.verdacht,warnungen:v.signale.filter(x=>x.status==='warnung').map(x=>x.id),text:v.text}})(),
  kauf_urteil:kaufUrteil(urteilWerte),
  // kauf_analystenziel_v1 (seit 31.12.2026, P121): „nur_daran“ = ohne diese Hürde wäre es „kauf“ (Messung).
  kauf_analystenziel:{method:KAUF_ANALYST_METHODE,abstand_pct:r1(analystenAbstand(urteilWerte.kurs,urteilWerte.analystenziel)),nur_daran:nurAnalystenziel(urteilWerte)},
  // kauf_eigenes_gewicht_v1 (seit 31.12.2026, P116): Anteil der eigenen Methoden am Gewicht; „nur_daran“ = ohne diese Hürde „kauf“.
  kauf_eigenes_gewicht:{method:KAUF_EIGEN_METHODE,anteil:urteilWerte.eigenerAnteil===null?null:Math.round(urteilWerte.eigenerAnteil*1000)/1000,nur_daran:nurEigenesGewicht(urteilWerte)},
  // Hongkong (P132): Länderaufschlag im Zins und Deckel „höchstens beobachten“; „nur_daran“ = ohne den Deckel „kauf“.
  laenderaufschlag:(l=>l?{...l,fv_mit:r2(l.fv_mit),fv_ohne:r2(l.fv_ohne)}:null)(norm.laenderaufschlag),
  kauf_laenderdeckel:urteilWerte.laenderDeckel?{method:LAENDERDECKEL_METHODE,grund:LAENDERDECKEL_GRUND,nur_daran:nurLaenderdeckel(urteilWerte)}:null,
  // Grund für „meiden“ aus denselben ungerundeten Werten (meiden_grund_v1, seit 23.12.2026): nur Anzeige.
  meiden_grund:meidenGrund(urteilWerte),
  // Seit 29.11.2026: Streuung der Methoden (höchster ÷ niedrigster Wert ohne Analystenziel), ab 4 Hinweis und kein „kauf“.
  fv_streuung:fv.methoden_streuung??null,fv_streuung_warnung:fv.streuung_warnung===true,
 };
}
