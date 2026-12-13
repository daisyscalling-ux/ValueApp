/**
 * finanzsparte.ts - Konzerne mit eigener Finanzierungssparte (seit 22.11.2026, Entscheidung des Nutzers).
 * Bei Fahrzeug- und Maschinenherstellern mit Kunden- und Händlerfinanzierung enthalten die Nettoschulden das
 * Finanzierungsgeschäft (VW 157 Mrd €), der freie Cashflow aber nicht dessen Ertrag; das Wachstum der
 * Finanzierungsforderungen drückt zudem den operativen Cashflow. Segmentdaten zum Herausrechnen fehlen. Der DCF bleibt
 * deshalb offen (valuation.ts, dcfSperre); die übrigen Methoden tragen den Fair Value.
 * Zuordnung kuratiert je Gesellschaft über die ISIN (alle Aktiengattungen derselben Gesellschaft; ein ähnlicher Name zählt
 * nicht), mit Prüfdatum und Ablauf. Abgelaufene Prüfung: Eintrag gilt nicht, der DCF rechnet wie zuvor.
 * Quelle: Segmentberichterstattung der Geschäftsberichte 2025 (eigener Finanzdienstleistungs-Bereich mit eigener
 * Refinanzierung); verlinkt ist die Investor-Relations-Seite der Gesellschaft.
 * Identische Kopie unter ValueApp/value_radar/risk_precompute/src/lib.
 */
export const FINANZSPARTE_METHOD='captive_finance_curated_v1';
export const FINANZSPARTE_REVIEWED_ON='2026-11-22',FINANZSPARTE_REVIEW_EXPIRES='2027-11-22';
/** Segmentwerte aus dem Geschäftsbericht (captive_finance_segment_v1, seit 13.12.2026, Entscheidung des Nutzers).
 *  Ohne sie zögen EV/EBITDA und Ertragswert die Schulden des Finanzierungsgeschäfts ab (Nissan 8,9 × Börsenwert) und fielen
 *  aus oder würden winzig; nur Sperren hob 12 von 18 Fair Values und senkte keinen (13.12., Grundsatz 8). Mit Segmentwerten
 *  gilt: Eigenkapitalwert = Multiple × EBITDA des Industriegeschäfts − Nettoschulden des Industriegeschäfts + Eigenkapital der
 *  Finanzsparte zum Buchwert. Beträge in Einheiten der Berichtswährung (nicht Millionen), Nettoschulden positiv = Schulden,
 *  negativ = Nettoliquidität. Konzernwerte stammen aus demselben Bericht und liefern die Anteile des Industriegeschäfts.
 *  `fundstelle`: Seite oder Tabelle im Bericht. `sha256`: Prüfsumme des abgerufenen Dokuments. */
export type SegmentWerte={periode_ende:string;waehrung:string;nettoschulden_industrie:number;ebitda_industrie:number;ebit_industrie:number;
 ebitda_konzern:number;ebit_konzern:number;ek_finanzsparte:number;source_url:string;sha256:string;fundstelle:string;reviewed_on:string;review_expires:string;
 /** Berichtszeitraum in Monaten (Standard 12); nur für den Abgleich mit dem Jahres-EBITDA, die Anteile sind zeitraumgleich. */
 monate?:number;
 /** Gesetzt, wenn die Nettoschulden nicht als Kennzahl berichtet, sondern aus der Segmentbilanz abgeleitet sind (Herleitung). */
 nettoschulden_abgeleitet?:string};
export type FinanzsparteEintrag={name:string;isins:string[];sparte:string;source_url:string;segment?:SegmentWerte};
export const FINANZSPARTEN:FinanzsparteEintrag[]=[
 {name:'Volkswagen AG',isins:['DE0007664039','DE0007664005'],sparte:'Volkswagen Financial Services',source_url:'https://www.volkswagen-group.com/de/investor-relations',
  segment:{"periode_ende": "2025-12-31", "waehrung": "EUR", "nettoschulden_industrie": -34497000000, "ebitda_industrie": 32102000000, "ebit_industrie": 5279000000, "ebitda_konzern": 46340000000, "ebit_konzern": 8868000000, "ek_finanzsparte": 45717000000, "source_url": "https://annualreport2025.volkswagen-group.com/_assets/downloads/entire-vw-ar25.pdf", "sha256": "6f3f1b606fe771020dad30685ad0140114e0f23fd6f0921bd47f0975e07d4338", "fundstelle": "Geschäftsbericht 2025 (Gesamtdokument): S. 117 (Operatives Ergebnis Konzern 8.868, Automobile 5.279), S. 121 (Abschreibungen Konzern 37.472, Automobile 26.823; Netto-Liquidität Automobile 34.497), S. 125 (Eigenkapital Finanzdienstleistungen 45.717); Industriegeschäft = Konzernbereich Automobile", "reviewed_on": "2026-12-13", "review_expires": "2027-12-13"}},
 {name:'Bayerische Motoren Werke AG',isins:['DE0005190003','DE0005190037'],sparte:'Segment Finanzdienstleistungen',source_url:'https://www.bmwgroup.com/de/investor-relations.html',
  segment:{"periode_ende": "2025-12-31", "waehrung": "EUR", "nettoschulden_industrie": -44388000000, "ebitda_industrie": 15105000000, "ebit_industrie": 6437000000, "ebitda_konzern": 25405000000, "ebit_konzern": 10186000000, "ek_finanzsparte": 16444000000, "source_url": "https://www.bmwgroup.com/en/report/2025/downloads/BMW-Group-Report-2025-en.pdf", "sha256": "7a7fd36bf7f274e776ef7eda30d3cda4335a99cbb45f097ae5e8268ccf7759e7", "fundstelle": "BMW Group Report 2025: S. 73 (Net financial assets Automotive 44.388), S. 271 (EBIT Konzern 10.186, Automobile 6.259, Motorräder 178), S. 349 (Abschreibungen Konzern 15.219, Automobile 8.510, Motorräder 158), S. 274 (Eigenkapital Finanzdienstleistungen 16.444); Industriegeschäft = Automobile + Motorräder", "reviewed_on": "2026-12-13", "review_expires": "2027-12-13"}},
 {name:'Mercedes-Benz Group AG',isins:['DE0007100000'],sparte:'Mercedes-Benz Mobility',source_url:'https://group.mercedes-benz.com/investoren/',
  segment:{"periode_ende": "2025-12-31", "waehrung": "EUR", "nettoschulden_industrie": -32162000000, "ebitda_industrie": 13972000000, "ebit_industrie": 5130000000, "ebitda_konzern": 20941000000, "ebit_konzern": 5820000000, "ek_finanzsparte": 12053000000, "source_url": "https://group.mercedes-benz.com/documents/investors/reports/annual-report/mercedes-benz/mercedes-benz-annual-report-2025-incl-combined-management-report-mbg-ag.pdf", "sha256": "14a69ab18bdaee49d9314ffe21aa88fafb0d954ab25518e2eac0cb444cd19da7", "fundstelle": "Annual Report 2025: S. 54 (EBIT Konzern 5.820, Industriegeschäft 5.130), S. 61 (Netto-Liquidität Industriegeschäft 32.162), S. 365 (Abschreibungen Konzern 15.121, Financial Services 6.279), S. 66 (Eigenkapital Financial Services 12.053); Industriegeschäft = Konzern − Mercedes-Benz Financial Services", "reviewed_on": "2026-12-13", "review_expires": "2027-12-13"}},
 {name:'Daimler Truck Holding AG',isins:['DE000DTR0CK8'],sparte:'Financial Services',source_url:'https://www.daimlertruck.com/investoren',
  segment:{"periode_ende": "2025-12-31", "waehrung": "EUR", "nettoschulden_industrie": -7670000000, "ebitda_industrie": 4300000000, "ebit_industrie": 2788000000, "ebitda_konzern": 4754000000, "ebit_konzern": 2945000000, "ek_finanzsparte": 2965000000, "source_url": "https://www.daimlertruck.com/fileadmin/user_upload/documents/investors/reports/annual-reports/2025/daimler-truck-ir-annual-report-2025-incl-combined-management-report-dth-ag.pdf", "sha256": "318e89c02f4f27200bb07465090885d71f200401c912ebc8eebf0bafd24be4ac", "fundstelle": "Annual Report 2025: S. 53 (EBIT fortgeführte und aufgegebene Bereiche 2.945, Industriegeschäft 2.788), S. 277 (Abschreibungen Summe 1.809, Financial Services 297), S. 60 (Netto-Liquidität Industriegeschäft 7.670, B.17), S. 63 (Eigenkapital Financial Services 2.965); Industriegeschäft = Konzern − Financial Services, einschließlich Trucks Asia (aufgegebener Bereich)", "reviewed_on": "2026-12-13", "review_expires": "2027-12-13"}},
 {name:'Porsche AG',isins:['DE000PAG9113'],sparte:'Porsche Financial Services',source_url:'https://investorrelations.porsche.com/'},
 {name:'General Motors Company',isins:['US37045V1008'],sparte:'GM Financial',source_url:'https://investor.gm.com/'},
 {name:'Ford Motor Company',isins:['US3453708600'],sparte:'Ford Credit',source_url:'https://shareholder.ford.com/',
  segment:{"periode_ende": "2026-06-30", "waehrung": "USD", "nettoschulden_industrie": 300000000, "ebitda_industrie": 7053000000, "ebit_industrie": 4784000000, "ebitda_konzern": 10072000000, "ebit_konzern": 6324000000, "ek_finanzsparte": 14600000000, "source_url": "https://s205.q4cdn.com/882619693/files/doc_financials/2026/q2/Ford-Q2-2026-10-Q-Report.pdf", "sha256": "a4c91d83fb84e99637e140dc4ab2a3a7fba5e716392b1c82381642fa28a7a645", "fundstelle": "Form 10-Q Q2 2026, erstes Halbjahr: S. 34 (Segment-EBIT gesamt 6.324, Ford Blue 3.077, Model e −1.696, Ford Pro 3.403; Abschreibungen gesamt 3.748, Ford Blue 1.491, Model e 93, Ford Pro 685), S. 45 (Company excluding Ford Credit: Cash Net of Debt −0,3 Mrd.), S. 52 (Eigenkapital Ford Credit 14,6 Mrd.); Industriegeschäft = Ford Blue + Model e + Ford Pro; Konzern-EBIT = Summe der Segmentergebnisse", "reviewed_on": "2026-12-13", "review_expires": "2027-12-13", "monate": 6}},
 {name:'Stellantis N.V.',isins:['NL00150001Q9'],sparte:'Financial Services',source_url:'https://www.stellantis.com/en/investors'},
 {name:'Toyota Motor Corp.',isins:['JP3633400001'],sparte:'Financial Services',source_url:'https://global.toyota/en/ir/',
  segment:{"periode_ende": "2026-03-31", "waehrung": "JPY", "nettoschulden_industrie": -10296060000000, "ebitda_industrie": 4395643000000, "ebit_industrie": 2923556000000, "ebitda_konzern": 6158735000000, "ebit_konzern": 3766216000000, "ek_finanzsparte": 6644162000000, "source_url": "https://global.toyota/pages/global_toyota/ir/library/sec/20-F_202603_final.pdf", "sha256": "d87fcafd973de0774c79b887e104688faad2170112bd2754ec923567e5616483", "fundstelle": "Form 20-F März 2026: S. 86 (Betriebsergebnis Nicht-Finanzgeschäft 2.923.556, Konzern 3.766.216), S. 92 (Abschreibungen Nicht-Finanzgeschäft 1.472.087, Finanzgeschäft 920.432), S. 97–98 (Segmentbilanz; Eigenkapital Finanzgeschäft = 53.741.709 − 47.097.547); Industriegeschäft = Nicht-Finanzgeschäft", "reviewed_on": "2026-12-13", "review_expires": "2027-12-13", "nettoschulden_abgeleitet": "Toyota berichtet keine Nettoliquidität des Industriegeschäfts; abgeleitet aus der Segmentbilanz des Nicht-Finanzgeschäfts: Finanzschulden kurz- und langfristig (976.235 + 1.823.843) − Zahlungsmittel (9.885.097) − sonstige kurzfristige finanzielle Vermögenswerte (3.211.041)"}},
 {name:'Honda Motor Co., Ltd.',isins:['JP3854600008'],sparte:'Financial Services',source_url:'https://global.honda/en/investors/'},
 {name:'Nissan Motor Co., Ltd.',isins:['JP3672400003'],sparte:'Sales Financing',source_url:'https://www.nissan-global.com/EN/IR/',
  segment:{"periode_ende": "2026-03-31", "waehrung": "JPY", "nettoschulden_industrie": -1170400000000, "ebitda_industrie": 8015000000, "ebit_industrie": -239937000000, "ebitda_konzern": 686290000000, "ebit_konzern": 58005000000, "ek_finanzsparte": 1839066000000, "source_url": "https://www2.nissan-global.com/EN/IR/FINANCIAL_RESULTS/ASSETS/FR/2025/PDF/fr2025.pdf", "sha256": "91c1fb7586d906a21e9ec773df189379329997fc8c17bc6fa2cc701ad2b827b7", "fundstelle": "Securities Report FY2025 (engl. Übersetzung): S. 143 (Betriebsergebnis Konzern 58.005, Automobile & Eliminierungen −239.937; Abschreibungen Konzern 628.285, Automobile 247.952), S. 39 (Nettoliquidität Automobile 1.170,4 Mrd.), S. 142 (Reinvermögen Absatzfinanzierung 1.839.066); Industriegeschäft = Automobile & Eliminierungen", "reviewed_on": "2026-12-13", "review_expires": "2027-12-13"}},
 {name:'Renault SA',isins:['FR0000131906'],sparte:'Mobilize Financial Services',source_url:'https://www.renaultgroup.com/en/finance/'},
 {name:'Iveco Group NV',isins:['NL0015000LU4'],sparte:'Financial Services',source_url:'https://www.ivecogroup.com/investors'},
 {name:'Yamaha Motor Co., Ltd.',isins:['JP3942800008'],sparte:'Financial Services',source_url:'https://global.yamaha-motor.com/ir/'},
 {name:'Deere & Company',isins:['US2441991054'],sparte:'Financial Services (John Deere Financial)',source_url:'https://investor.deere.com/',
  segment:{"periode_ende": "2025-11-02", "waehrung": "USD", "nettoschulden_industrie": 2613000000, "ebitda_industrie": 6186000000, "ebit_industrie": 4906000000, "ebitda_konzern": 8249000000, "ebit_konzern": 6020000000, "ek_finanzsparte": 7069000000, "source_url": "https://s22.q4cdn.com/253594569/files/doc_financials/2025/ar/2025-Deere-Company-Annual-Report.pdf", "sha256": "1bba60fc568296376a035e29d78933dbb03a4c27f4c14a43bff9caba03315c37", "fundstelle": "Annual Report 2025: S. 84 (Segment-Betriebsergebnis gesamt 6.020, PPA 2.671, SAT 1.207, CF 1.028; Abschreibungen gesamt 2.229), S. 45–46 (Bilanz Equipment Operations, Eigenkapital Financial Services 7.069, Abschreibungen Equipment Operations 1.280); Industriegeschäft = Equipment Operations (PPA, SAT, CF); Konzern-EBIT = Summe der Segment-Betriebsergebnisse", "reviewed_on": "2026-12-13", "review_expires": "2027-12-13", "nettoschulden_abgeleitet": "Deere berichtet keine Nettoliquidität des Maschinengeschäfts; abgeleitet aus der Bilanz der Equipment Operations: kurz- und langfristige Finanzschulden (414 + 8.756) − Zahlungsmittel (6.340) − Wertpapiere (217); Forderungen gegen Financial Services nicht gezählt"}},
 {name:'Caterpillar, Inc.',isins:['US1491231015'],sparte:'Financial Products (Cat Financial)',source_url:'https://investors.caterpillar.com/'},
 {name:'PACCAR Inc.',isins:['US6937181088'],sparte:'Financial Services (PACCAR Financial)',source_url:'https://investors.paccar.com/'},
 {name:'Volvo AB',isins:['SE0000115420','SE0000115446'],sparte:'Volvo Financial Services',source_url:'https://www.volvogroup.com/en/investors.html'},
];
export const SEGMENT_METHOD='captive_finance_segment_v1';
/** Höchstalter des Berichtsstichtags: Geschäftsjahr plus 6 Monate bis zur Veröffentlichung des nächsten Berichts. */
export const SEGMENT_MAX_ALTER_TAGE=550;
/** Grenzen der Anteile des Industriegeschäfts am Konzern (EBITDA und EBIT aus demselben Bericht). */
export const SEGMENT_ANTEIL_MIN=0.05,SEGMENT_ANTEIL_MAX=1.5;
export type SegmentGeprueft=SegmentWerte&{method:string;anteil_ebitda:number;anteil_ebit:number|null};
export type Finanzsparte={method:string;name:string;sparte:string;isin:string;source_url:string;reviewed_on:string;review_expires:string;
 segment:SegmentGeprueft|null;segment_grund:string|null};
const zahl=(x:unknown):x is number=>typeof x==='number'&&Number.isFinite(x);
const tag=(x:unknown)=>typeof x==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(x)?Date.parse(x+'T00:00:00Z'):NaN;
/** Prüft die Segmentwerte: Herkunft, Prüfung, Alter, Währung, Wertebereiche. Liefert die geprüften Werte oder einen Grund. */
export function segmentPruefen(s:SegmentWerte|undefined,waehrung:unknown,now=Date.now()):{segment:SegmentGeprueft|null;grund:string|null}{
 const offen=(grund:string)=>({segment:null,grund});
 if(!s)return offen('Segmentwerte der Finanzsparte fehlen');
 if(typeof s.source_url!=='string'||!/^https:\/\//.test(s.source_url)||typeof s.sha256!=='string'||!/^[0-9a-f]{64}$/.test(s.sha256)||!s.fundstelle)return offen('Herkunft der Segmentwerte unvollständig (Quelle, Prüfsumme oder Fundstelle)');
 const rv=tag(s.reviewed_on),re=tag(s.review_expires),pe=tag(s.periode_ende);
 if(!Number.isFinite(rv)||!Number.isFinite(re)||now<rv-86400000||now>re+86400000-1)return offen(`Prüfung der Segmentwerte abgelaufen oder ungültig (bis ${s.review_expires})`);
 if(!Number.isFinite(pe)||pe>now)return offen('Berichtsstichtag der Segmentwerte ungültig');
 if((now-pe)/86400000>SEGMENT_MAX_ALTER_TAGE)return offen(`Segmentwerte zu alt: Stichtag ${s.periode_ende}, höchstens ${SEGMENT_MAX_ALTER_TAGE} Tage`);
 if(typeof waehrung!=='string'||s.waehrung!==waehrung)return offen(`Währungskonflikt: Segmentwerte in ${s.waehrung}, Kennzahlen in ${typeof waehrung==='string'?waehrung:'unbekannt'}`);
 if(s.monate!==undefined&&!(Number.isInteger(s.monate)&&s.monate>=3&&s.monate<=12))return offen('Berichtszeitraum der Segmentwerte ungültig (3–12 Monate)');
 if(s.nettoschulden_abgeleitet!==undefined&&!(typeof s.nettoschulden_abgeleitet==='string'&&s.nettoschulden_abgeleitet.length>=20))return offen('Herleitung der abgeleiteten Nettoschulden fehlt');
 if(![s.nettoschulden_industrie,s.ebitda_industrie,s.ebit_industrie,s.ebitda_konzern,s.ebit_konzern,s.ek_finanzsparte].every(zahl))return offen('Segmentwerte unvollständig');
 if(s.ebitda_industrie<=0||s.ebitda_konzern<=0)return offen('EBITDA des Industriegeschäfts oder des Konzerns ≤ 0');
 if(s.ebit_industrie>s.ebitda_industrie)return offen('Segmentwerte widersprüchlich: EBIT über EBITDA im Industriegeschäft');
 if(s.ek_finanzsparte<0)return offen('Eigenkapital der Finanzsparte negativ');
 const ae=s.ebitda_industrie/s.ebitda_konzern;
 if(ae<SEGMENT_ANTEIL_MIN||ae>SEGMENT_ANTEIL_MAX)return offen(`Anteil des Industriegeschäfts am EBITDA ${Math.round(ae*100)} % außerhalb ${SEGMENT_ANTEIL_MIN*100}–${SEGMENT_ANTEIL_MAX*100} %`);
 const ab=s.ebit_konzern>0&&s.ebit_industrie>0?s.ebit_industrie/s.ebit_konzern:null;
 const abOk=ab!==null&&ab>=SEGMENT_ANTEIL_MIN&&ab<=SEGMENT_ANTEIL_MAX?ab:null;
 return {segment:{...s,method:SEGMENT_METHOD,anteil_ebitda:ae,anteil_ebit:abOk},grund:null};
}
/** Zuordnung über die exakte ISIN; nur bis zum Ablauf der Prüfung. `waehrung`: Währung der Kennzahlen (Prüfung der Segmentwerte). */
export function finanzsparte(isin:unknown,now=Date.now(),waehrung?:unknown):Finanzsparte|null{
 if(typeof isin!=='string'||!/^[A-Z]{2}[A-Z0-9]{9}\d$/.test(isin))return null;
 const ab=Date.parse(FINANZSPARTE_REVIEW_EXPIRES+'T23:59:59Z'),seit=Date.parse(FINANZSPARTE_REVIEWED_ON);
 if(!(now<=ab&&now>=seit-86400000))return null;
 const e=FINANZSPARTEN.find(x=>x.isins.includes(isin));
 if(!e)return null;
 const sp=segmentPruefen(e.segment,waehrung,now);
 return {method:FINANZSPARTE_METHOD,name:e.name,sparte:e.sparte,isin,source_url:e.source_url,reviewed_on:FINANZSPARTE_REVIEWED_ON,review_expires:FINANZSPARTE_REVIEW_EXPIRES,
  segment:sp.segment,segment_grund:sp.grund};
}
