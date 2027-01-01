import unittest,datetime as dt
from export_fundamentals import native_risk_annual
from export_fundamentals import eps_halten,EPS_HALTEN_METHODE,_eps_wiederherstellung,yahoo_annual,sec_annual,yahoo_symbol,preserve_annual,enrich_matching_annual,stichtag_aelter,select_registered_rows,annual_diagnostics,corrected_london_retry
NOW=dt.date(2026,10,15)
class Tests(unittest.TestCase):
 def test_native_risk_statement_is_independent_of_valuation_changes(self):
  annual={'end':'2026-06-30','source':'Yahoo annual statements','fields':{'total_debt':50,'eps_trailing':2},'field_sources':{'total_debt':{'end':'2026-06-30'}}}
  risk=native_risk_annual(annual,'NASDAQ:TEST')
  annual['fields']['eps_trailing']=4;annual['field_sources']['total_debt']['end']='2025-06-30'
  self.assertEqual(risk['fields']['eps_trailing'],2)
  self.assertEqual(risk['field_sources']['total_debt']['end'],'2026-06-30')
  self.assertEqual(risk['symbol'],'NASDAQ:TEST');self.assertEqual(risk['purpose'],'standalone_balance_risk_context')
  self.assertIsNone(native_risk_annual(None,'NASDAQ:TEST'))
 def test_london_correction_retries_only_changed_mapping_once(self):
  row={'listing_symbol':'LSE:RR.'};failure={'reason':'provider_or_identity'}
  self.assertTrue(corrected_london_retry(row,failure))
  self.assertFalse(corrected_london_retry(row,{**failure,'mapped_symbol':'RR.L'}))
  self.assertFalse(corrected_london_retry(row,{'reason':'timeout'}))
  self.assertFalse(corrected_london_retry({'listing_symbol':'NASDAQ:MSFT'},failure))
  self.assertFalse(corrected_london_retry({'listing_symbol':'LSE:INVALID/.'},failure))
 def test_nordic_share_class_mapping_and_immediate_retry_after_fix(self):
  for listing,expected in [('STO:ATCO_A','ATCO-A.ST'),('STO:VOLV_B','VOLV-B.ST'),('CPH:NOVO_B','NOVO-B.CO'),('STO:INDU_C','INDU-C.ST'),('HEL:UPM','UPM.HE'),('HEL:ORNBV','ORNBV.HE')]:
   self.assertEqual(yahoo_symbol({'listing_symbol':listing}),expected)
  self.assertEqual(yahoo_symbol({'listing_symbol':'HEL:NDA_FI'}),'NDA-FI.HE')
  self.assertEqual(yahoo_symbol({'listing_symbol':'STO:NDA_FI'}),'NDA_FI.ST','nur Helsinki')
  self.assertEqual(yahoo_symbol({'listing_symbol':'HEL:ABC_SE'}),'ABC_SE.HE','nur die Laenderlinie FI')
  self.assertTrue(corrected_london_retry({'listing_symbol':'HEL:NDA_FI'},{'reason':'provider_or_identity','mapped_symbol':'NDA_FI.HE'}))
  failure={'reason':'provider_or_identity','mapped_symbol':'ATCO_A.ST'}
  self.assertTrue(corrected_london_retry({'listing_symbol':'STO:ATCO_A'},failure))
  self.assertFalse(corrected_london_retry({'listing_symbol':'STO:ATCO_A'},{**failure,'mapped_symbol':'ATCO-A.ST'}))
  self.assertFalse(corrected_london_retry({'listing_symbol':'STO:ATCO_A'},{**failure,'reason':'timeout'}))
 def test_hongkong_codes_have_at_least_four_digits(self):
  for listing,expected in [('HKEX:700','0700.HK'),('HKEX:5','0005.HK'),('HKEX:1211','1211.HK'),('HKEX:0700','0700.HK'),('HKG:80700','80700.HK'),('TSE:7203','7203.T')]:
   self.assertEqual(yahoo_symbol({'listing_symbol':listing}),expected)
  with self.assertRaises(ValueError):yahoo_symbol({'listing_symbol':'HKEX:ABC'})
  failure={'reason':'provider_or_identity','mapped_symbol':'700.HK'}
  self.assertTrue(corrected_london_retry({'listing_symbol':'HKEX:700'},failure),'nach der Korrektur sofort neu versuchen')
  self.assertFalse(corrected_london_retry({'listing_symbol':'HKEX:700'},{**failure,'mapped_symbol':'0700.HK'}))
 def test_london_terminal_dot_is_not_doubled_and_classes_remain(self):
  for listing,expected in [('LSE:RR.','RR.L'),('LSE:NG.','NG.L'),('LSE:AV.','AV.L'),('LSE:TW.','TW.L'),('NYSE:BRK.B','BRK-B')]:
   self.assertEqual(yahoo_symbol({'listing_symbol':listing}),expected)
 def test_reported_cashflow_and_capex_labels_keep_provenance(self):
  date='2026-06-30';frames={'income':{date:{'Total Revenue':100}},'cashflow':{date:{'Cash Flowsfromusedin Operating Activities Direct':-10,'Capital Expenditure Reported':-4}}}
  a=yahoo_annual(frames,{'symbol':'TEST','financialCurrency':'USD'},NOW)
  self.assertEqual(a['fields']['operating_cashflow'],-10);self.assertEqual(a['fields']['capex'],-4)
  self.assertEqual(a['field_sources']['capex']['provider_field'],'Capital Expenditure Reported')
  self.assertEqual(a['field_sources']['operating_cashflow']['end'],date)
  frames['cashflow'][date].update({'Operating Cash Flow':20,'Capital Expenditure':-8})
  a=yahoo_annual(frames,{'symbol':'TEST'},NOW)
  self.assertEqual(a['fields']['operating_cashflow'],20);self.assertEqual(a['fields']['capex'],-8)
 def test_reported_aliases_never_mix_years_or_infer_missing_totals(self):
  date='2026-06-30'
  frames={'income':{date:{'Total Revenue':100}},'cashflow':{date:{'Free Cash Flow':10,'Net PPE Purchase And Sale':-4,'Cash Flow From Continuing Operating Activities':20,'Capital Expenditure Reported':3},'2025-06-30':{'Cash Flowsfromusedin Operating Activities Direct':30,'Capital Expenditure Reported':-5}}}
  a=yahoo_annual(frames,{'symbol':'TEST'},NOW)
  self.assertIsNone(a['fields']['operating_cashflow']);self.assertIsNone(a['fields']['capex'])
 def test_same_period_partial_refresh_retains_verified_fields_without_redating(self):
  import copy
  old={'retrieved_at':'2026-10-10T00:00:00+00:00','annual':{'end':'2026-06-30','period_type':'annual','currency':'USD','source':'Yahoo annual statements','fields':{'revenue':100,'net_income':10,'total_debt':25}}}
  new={'retrieved_at':'2026-10-15T00:00:00+00:00','issues':[],'annual':{**old['annual'],'fields':{'revenue':100,'net_income':10,'total_debt':None}}}
  result=preserve_annual(copy.deepcopy(new),old)
  self.assertEqual(result['annual']['fields']['total_debt'],25)
  self.assertEqual(result['annual']['field_sources']['total_debt']['retrieved_at'],old['retrieved_at'])
  for change in [{'currency':'EUR'},{'end':'2026-07-31'},{'fields':{'revenue':100,'net_income':12}}]:
   altered=copy.deepcopy(new);altered['annual'].update(change)
   self.assertIsNone(preserve_annual(altered,old)['annual']['fields'].get('total_debt'))
  later=copy.deepcopy(new);later['retrieved_at']='2026-10-18T00:00:00+00:00'
  self.assertIsNone(preserve_annual(later,result)['annual']['fields']['total_debt'])
 def test_supplemental_balance_and_interest_fields_are_reported_not_inferred(self):
  date='2026-06-30'
  frames={'income':{date:{'Total Revenue':100,'Interest Expense':3,'Net Interest Income':7,'Total Liabilities Net Minority Interest':999}},'balance':{date:{'Total Liabilities Net Minority Interest':80,'Interest Expense':999}}}
  a=yahoo_annual(frames,{'symbol':'TEST','financialCurrency':'USD'},NOW)
  self.assertEqual(a['fields']['total_liabilities'],80)
  self.assertEqual(a['fields']['interest_expense'],3)
  self.assertEqual(a['fields']['net_interest_income'],7)
  frames['balance']={}
  a=yahoo_annual(frames,{'symbol':'TEST','financialCurrency':'USD'},NOW)
  self.assertIsNone(a['fields']['total_liabilities'])
 def test_statement_isolation_and_component_provenance(self):
  date='2026-06-30'
  frames={'income':{date:{'Total Revenue':100,'Operating Cash Flow':None}},'balance':{date:{'Current Debt And Capital Lease Obligation':3,'Long Term Debt And Capital Lease Obligation':7,'Operating Cash Flow':None}},'cashflow':{date:{'Operating Cash Flow':15,'Purchase Of PPE':-4,'Purchase Of Intangibles':-2,'Total Revenue':None}}}
  a=yahoo_annual(frames,{'symbol':'TEST','financialCurrency':'USD'},NOW)
  self.assertEqual(a['fields']['revenue'],100)
  self.assertEqual(a['fields']['operating_cashflow'],15)
  self.assertEqual(a['fields']['total_debt'],10)
  self.assertEqual(a['fields']['capex'],-6)
  self.assertEqual(a['field_sources']['capex']['end'],date)
  self.assertEqual(len(a['field_sources']['capex']['components']),2)
  frames['balance'][date]['Total Debt']=0
  frames['cashflow'][date]['Capital Expenditure']=-9
  a=yahoo_annual(frames,{'symbol':'TEST','financialCurrency':'USD'},NOW)
  self.assertEqual(a['fields']['total_debt'],0)
  self.assertEqual(a['fields']['capex'],-9)
  self.assertEqual(a['field_sources'],{})
 def test_components_require_complete_same_date_and_valid_signs(self):
  date='2026-06-30'
  for missing in [None,float('nan'),4]:
   frames={'income':{date:{'Total Revenue':100}},'cashflow':{date:{'Purchase Of PPE':-4,'Purchase Of Intangibles':missing,'Free Cash Flow':10,'Operating Cash Flow':10}}}
   self.assertIsNone(yahoo_annual(frames,{'symbol':'TEST'},NOW)['fields']['capex'])
  frames={'income':{date:{'Total Revenue':100}},'balance':{date:{'Current Debt And Capital Lease Obligation':3},'2025-06-30':{'Long Term Debt And Capital Lease Obligation':7}},'cashflow':{date:{'Purchase Of PPE':-4},'2025-06-30':{'Purchase Of Intangibles':-2}}}
  a=yahoo_annual(frames,{'symbol':'TEST'},NOW)
  self.assertIsNone(a['fields']['total_debt']);self.assertIsNone(a['fields']['capex'])
 def test_diagnostics_distinguish_missing_revenue_and_fiscal_period(self):
  frames={'income':{'2025-09-30':{'Total Revenue':None}}}
  info={'lastFiscalYearEnd':int(dt.datetime(2026,9,30,tzinfo=dt.timezone.utc).timestamp())}
  result=annual_diagnostics(None,frames,info,NOW)
  self.assertIn('latest_income_revenue_missing',result['reason_codes'])
  self.assertIn('table_behind_provider_fiscal_end',result['reason_codes'])
  self.assertEqual(result['selected_annual_end'],None)
 def test_diagnostics_do_not_label_missing_cashflow_as_complete(self):
  annual={'end':'2026-06-30','fields':{'eps_trailing':5,'total_debt':0,'cash':0,'operating_cashflow':50}}
  result=annual_diagnostics(annual,{}, {},NOW)
  self.assertEqual(result['state'],'partial');self.assertEqual(result['missing_fields'],['capex'])
  annual['fields']['capex']=0
  self.assertEqual(annual_diagnostics(annual,{}, {},NOW)['state'],'available')
  self.assertEqual(annual_diagnostics(None,{}, {},NOW)['reason_codes'],['income_table_empty'])
 def test_failed_or_older_response_preserves_original_observation_age(self):
  old={'annual':{'end':'2026-06-30'},'retrieved_at':'2026-10-01'}
  for annual in [None,{'end':'2025-06-30'}]:
   d=preserve_annual({'annual':annual,'retrieved_at':'2026-10-15','issues':[]},old)
   self.assertEqual(d['annual']['end'],'2026-06-30');self.assertEqual(d['annual_retrieved_at'],'2026-10-01')
 def test_stichtag_5253_wochen(self):
  """Seit 16.12.2026 (stichtag_5253_v1): SEC-Stichtag einige Tage vor dem Yahoo-Monatsende gilt als dasselbe Jahr."""
  self.assertFalse(stichtag_aelter('2025-12-27','2025-12-31'))
  self.assertFalse(stichtag_aelter('2026-01-25','2026-01-31'),'NVDA: 6 Tage')
  self.assertFalse(stichtag_aelter('2025-12-31','2025-12-27'),'neuerer Stichtag ist nie älter')
  self.assertTrue(stichtag_aelter('2026-06-22','2026-06-30'),'8 Tage: anderes Jahr oder Fehler, nicht übernehmen')
  self.assertTrue(stichtag_aelter('2025-09-30','2026-09-26'),'Vorjahr')
  self.assertTrue(stichtag_aelter('2025-12-31','2026-1-5'),'ungültiges Datum: Textvergleich wie bisher')
  self.assertFalse(stichtag_aelter('2026-1-5','2025-12-31'))
 def test_sec_block_mit_5253_stichtag_verdraengt_yahoo_monatsende(self):
  old={'retrieved_at':'2026-12-10T00:00:00+00:00','annual':{'end':'2025-12-31','period_type':'annual','currency':'USD','source':'Yahoo annual statements','fields':{'revenue':100,'net_income':10,'eps_trailing':None}}}
  sec={'end':'2025-12-27','period_type':'annual','currency':'USD','source':'SEC companyfacts / US-GAAP','fields':{'revenue':100,'net_income':10,'eps_trailing':2.5}}
  d=preserve_annual({'annual':sec,'retrieved_at':'2026-12-16T00:00:00+00:00','issues':[]},old)
  self.assertEqual(d['annual']['end'],'2025-12-27');self.assertEqual(d['annual']['fields']['eps_trailing'],2.5)
  self.assertNotIn('Retained prior annual block; refresh did not provide newer statements',d['issues'])
  zu_alt={**sec,'end':'2025-12-22'}
  d=preserve_annual({'annual':zu_alt,'retrieved_at':'2026-12-16T00:00:00+00:00','issues':[]},old)
  self.assertEqual(d['annual']['end'],'2025-12-31','9 Tage: alter Block bleibt')
 def test_reject_old_tables_behind_info(self):
  frames={'income':{'2025-08-31':{'Total Revenue':37378,'Diluted EPS':7.59}}}
  self.assertIsNone(yahoo_annual(frames,{'symbol':'MU','lastFiscalYearEnd':1788393600},NOW))
 def test_currency_period_and_no_profile_eps_override(self):
  a=yahoo_annual({'income':{'2026-08-31':{'Total Revenue':100,'Diluted EPS':5},'2025-08-31':{'Total Revenue':80,'Diluted EPS':4}}},{'symbol':'MU','financialCurrency':'USD','trailingEps':500},NOW)
  self.assertEqual(a['fields']['eps_trailing'],5);self.assertEqual(a['fields']['revenue_growth'],.25);self.assertEqual(a['currency'],'USD')
 def test_listing_mapping(self):
  self.assertEqual(yahoo_symbol({'listing_symbol':'XETR:SAP'}),'SAP.DE')
  self.assertEqual(yahoo_symbol({'listing_symbol':'TSE:7203'}),'7203.T')
  with self.assertRaises(ValueError):yahoo_symbol({'listing_symbol':'UNKNOWN:SAP'})
 def test_new_exchange_mappings_and_ambiguous_venues(self):
  for listing,ticker,expected in [('OTC:TCEHY','TCEHY','TCEHY'),('BME:IBE','IBE.MC','IBE.MC'),('HEL:NOKIA','NOKIA.HE','NOKIA.HE'),('EURONEXT:SHELL','SHELL.AS','SHELL.AS'),('EURONEXT:MC','MC.PA','MC.PA')]:
   self.assertEqual(yahoo_symbol({'listing_symbol':listing,'ticker':ticker}),expected)
  for ticker in ['SHELL','OTHER.AS','SHELL.DE']:
   with self.assertRaises(ValueError):yahoo_symbol({'listing_symbol':'EURONEXT:SHELL','ticker':ticker})
 def test_enrichment_requires_exact_period_currency_and_matching_earnings(self):
  import copy
  a={'end':'2026-09-03','period_type':'annual','currency':'USD','fields':{'revenue':100,'eps_trailing':5}}
  b={**a,'source':'Issuer','source_url':'https://example.com/report','fields':{'revenue':100,'eps_trailing':5,'total_debt':30}}
  merged=enrich_matching_annual(copy.deepcopy(a),b)
  self.assertEqual(merged['fields']['total_debt'],30)
  self.assertEqual(merged['field_sources']['total_debt']['source'],'Issuer')
  for bad in [{**b,'end':'2025-09-03'},{**b,'currency':'EUR'},{**b,'fields':{**b['fields'],'eps_trailing':6}}]:
   self.assertNotIn('total_debt',enrich_matching_annual(copy.deepcopy(a),bad)['fields'])
 def test_new_request_persists_after_failure_and_returns_in_daily_run(self):
  index={'listings':{},'attempts':{}}
  requested=select_registered_rows([],index,' nasdaq:new ')
  self.assertEqual(requested[0]['listing_symbol'],'NASDAQ:NEW')
  # No successful snapshot is needed for enrollment to survive.
  self.assertEqual(select_registered_rows([],index,'')[0]['listing_symbol'],'NASDAQ:NEW')
 def test_missing_secondary_eps_allows_verified_balance_not_share_fields(self):
  a={'end':'2026-06-30','period_type':'annual','currency':'USD','fields':{'revenue':100,'net_income':20,'eps_trailing':5}}
  b={**a,'source':'Yahoo annual statements','fields':{'revenue':100,'net_income':20,'eps_trailing':None,'total_debt':30,'weighted_shares':999,'capex':-8}}
  result=enrich_matching_annual(a,b)
  self.assertEqual(result['fields']['total_debt'],30)
  self.assertEqual(result['fields']['capex'],-8)
  self.assertEqual(result['fields']['eps_trailing'],5)
  self.assertNotIn('weighted_shares',result['fields'])
  self.assertEqual(result['field_sources']['total_debt']['matched_fields'],['revenue','net_income'])
  self.assertNotIn('total_debt',result['missing_fields'])
 def test_income_anchor_does_not_transfer_eps_or_accept_conflicting_anchors(self):
  import copy
  a={'end':'2026-06-30','period_type':'annual','currency':'USD','fields':{'revenue':100,'net_income':20}}
  b={**a,'fields':{'revenue':100,'net_income':20,'eps_trailing':5,'total_debt':30}}
  result=enrich_matching_annual(copy.deepcopy(a),b)
  self.assertNotIn('eps_trailing',result['fields'])
  self.assertEqual(result['fields']['total_debt'],30)
  for changes in [{'net_income':25},{'net_income':None},{'revenue':101}]:
   bad={**b,'fields':{**b['fields'],**changes}}
   self.assertNotIn('total_debt',enrich_matching_annual(copy.deepcopy(a),bad)['fields'])
  # Seit 02.12.2026: abweichendes EPS (Rundung, Split-Basis) blockiert nicht mehr, wenn Umsatz und Gewinn gleich sind;
  # EPS und Aktienzahl werden dann nicht übernommen.
  a['fields']['eps_trailing']=4
  r=enrich_matching_annual(a,b)
  self.assertEqual(r['fields']['total_debt'],30);self.assertEqual(r['fields']['eps_trailing'],4)
  self.assertEqual(r['field_sources']['total_debt']['matched_fields'],['revenue','net_income'])
 def test_abgleich_gewinn_plus_umsatz_oder_eps_seit_02_12_2026(self):
  import copy
  a={'end':'2025-12-31','period_type':'annual','currency':'USD','source':'SEC','fields':{'revenue':23279,'net_income':7000,'eps_trailing':4.12}}
  y={'end':'2025-12-31','period_type':'annual','currency':'USD','source':'Yahoo','source_url':'https://finance.yahoo.com/quote/MO/','fields':
     {'revenue':20139,'net_income':7000,'eps_trailing':4.12,'total_debt':26000,'cash':3000,'capex':-200,'gross_profit':14000,'ebit':11000,'ebitda':11500,'weighted_shares':1700,'revenue_growth':0.01}}
  r=enrich_matching_annual(copy.deepcopy(a),y)
  # Umsatz anders abgegrenzt (Altria mit/ohne Verbrauchsteuern): nur umsatzunabhängige Beträge, EPS-Felder wegen gleichem EPS
  self.assertEqual((r['fields']['total_debt'],r['fields']['cash'],r['fields']['capex']),(26000,3000,-200))
  for k in ('gross_profit','ebit','ebitda'):self.assertNotIn(k,r['fields'],k)
  # Seit dem Umsatz-Ersatz (15,6 % Abweichung, Gewinn und EPS gleich): Gesamtumsatz und Wachstum der Zweitquelle
  self.assertEqual((r['fields']['revenue'],r['fields']['revenue_growth']),(20139,0.01))
  # unter 10 % Abweichung bleibt der Umsatz der Primärquelle
  self.assertEqual(enrich_matching_annual(copy.deepcopy(a),{**y,'fields':{**y['fields'],'revenue':22000}})['fields']['revenue'],23279)
  self.assertEqual(r['fields']['weighted_shares'],1700,'EPS gleich: Aktienzahl zulässig')
  self.assertEqual(r['field_sources']['total_debt']['matched_fields'],['eps_trailing','net_income'])
  # EPS gerundet (2,36/2,37) und 52/53-Wochen-Stichtag (4 Tage): Umsatz und Gewinn gleich
  b={'end':'2025-06-27','period_type':'annual','currency':'USD','fields':{'revenue':100,'net_income':20,'eps_trailing':2.36}}
  z={'end':'2025-06-30','period_type':'annual','currency':'USD','source':'Yahoo','source_url':'https://x','fields':{'revenue':100,'net_income':20,'eps_trailing':2.37,'total_debt':30,'ebit':25}}
  r=enrich_matching_annual(copy.deepcopy(b),z)
  self.assertEqual((r['fields']['total_debt'],r['fields']['ebit']),(30,25))
  self.assertEqual(r['field_sources']['total_debt']['end'],'2025-06-27');self.assertEqual(r['field_sources']['total_debt']['quelle_stichtag'],'2025-06-30')
  self.assertEqual(r['fields']['eps_trailing'],2.36)
  # Negativfälle: Gewinn verschieden, Stichtag > 7 Tage, nur Gewinn gleich, andere Währung
  for bad in [{**z,'fields':{**z['fields'],'net_income':21}},{**z,'end':'2025-07-08'},{**z,'fields':{**z['fields'],'revenue':120,'eps_trailing':2.6}},{**z,'currency':'EUR'},{**z,'end':'kein Datum'}]:
   self.assertNotIn('total_debt',enrich_matching_annual(copy.deepcopy(b),bad)['fields'],str(bad.get('end'))+str(bad['fields'].get('net_income')))
  # Ohne Gewinn gilt die alte Regel: exakter Stichtag, Umsatz und EPS gleich
  c={'end':'2025-06-30','period_type':'annual','currency':'USD','fields':{'revenue':100,'eps_trailing':2.36}}
  self.assertNotIn('total_debt',enrich_matching_annual(copy.deepcopy(c),{**z,'fields':{**z['fields'],'net_income':None}})['fields'],'EPS 2,37 ≠ 2,36 streng')
  self.assertEqual(enrich_matching_annual(copy.deepcopy(c),{**z,'fields':{**z['fields'],'net_income':None,'eps_trailing':2.36}})['fields']['total_debt'],30)
  self.assertNotIn('total_debt',enrich_matching_annual(copy.deepcopy(c),{**z,'end':'2025-06-27','fields':{**z['fields'],'net_income':None,'eps_trailing':2.36}})['fields'],'Stichtag exakt')
 def test_umsatz_ersatz_seit_02_12_2026(self):
  import copy
  from export_fundamentals import UMSATZ_ERSATZ_METHODE
  # Camden: SEC nur ASC-606-Umsatz (13 Mio), Yahoo Gesamtumsatz 1,57 Mrd; Gewinn und EPS gleich
  a={'end':'2025-12-31','period_type':'annual','currency':'USD','source':'SEC companyfacts / US-GAAP','fields':{'revenue':12.967e6,'net_income':384.462e6,'eps_trailing':3.54,'revenue_growth':0.817}}
  y={'end':'2025-12-31','period_type':'annual','currency':'USD','source':'Yahoo annual statements','source_url':'https://finance.yahoo.com/quote/CPT/financials/','fields':{'revenue':1573.544e6,'net_income':384.462e6,'eps_trailing':3.54,'revenue_growth':0.02,'total_debt':3.9e9,'ebit':0.289e9}}
  r=enrich_matching_annual(copy.deepcopy(a),y)
  self.assertEqual(r['fields']['revenue'],1573.544e6);self.assertEqual(r['fields']['revenue_growth'],0.02)
  q=r['field_sources']['revenue'];self.assertEqual((q['derivation'],q['ersetzter_wert'],q['ersetzte_quelle']),(UMSATZ_ERSATZ_METHODE,12.967e6,'SEC companyfacts / US-GAAP'))
  self.assertAlmostEqual(q['abweichung'],12.967/1573.544-1,4);self.assertIn('10 %',q['grund'])
  self.assertEqual(r['fields']['total_debt'],3.9e9);self.assertNotIn('ebit',r['fields'],'EBIT hängt an der Umsatzabgrenzung: nicht übernommen')
  self.assertEqual(r['fields']['eps_trailing'],3.54)
  # ohne Wachstum der Zweitquelle: SEC-Wachstum (zum Teilumsatz) fällt weg
  r=enrich_matching_annual(copy.deepcopy(a),{**y,'fields':{k:v for k,v in y['fields'].items() if k!='revenue_growth'}})
  self.assertNotIn('revenue_growth',r['fields']);self.assertNotIn('revenue_growth',r.get('field_sources',{}))
  # Negativ: Abweichung ≤ 10 % (Chevron 2,5 %), EPS verschieden, Gewinn verschieden, Stichtag > 7 Tage
  for bad,grund in [({**y,'fields':{**y['fields'],'revenue':a['fields']['revenue']*1.09}},'≤10 %'),({**y,'fields':{**y['fields'],'eps_trailing':3.70}},'EPS'),
                    ({**y,'fields':{**y['fields'],'net_income':400e6}},'Gewinn'),({**y,'end':'2026-01-09'},'Stichtag')]:
   self.assertEqual(enrich_matching_annual(copy.deepcopy(a),bad)['fields']['revenue'],12.967e6,grund)
 def test_umsatz_ersatz_wird_nicht_zurueckgenommen_29_12_2026(self):
  import copy
  from export_fundamentals import UMSATZ_ERSATZ_METHODE
  sec={'end':'2025-12-31','period_type':'annual','currency':'USD','source':'SEC companyfacts / US-GAAP','fields':{'revenue':12.967e6,'net_income':384.462e6,'eps_trailing':3.54,'revenue_growth':0.817}}
  y={'end':'2025-12-31','period_type':'annual','currency':'USD','source':'Yahoo annual statements','source_url':'https://finance.yahoo.com/quote/CPT/financials/','fields':{'revenue':1573.544e6,'net_income':384.462e6,'eps_trailing':3.54,'revenue_growth':0.02}}
  stand=lambda annual,tag:{'retrieved_at':f'2026-12-{tag:02d}T12:00:00+00:00','issues':[],'annual':annual}
  voll=lambda:enrich_matching_annual(copy.deepcopy(sec),copy.deepcopy(y))
  # Fehlerfall: Der vorige Stand trägt den SEC-Teilumsatz; er darf den Gesamtumsatz nicht wieder ersetzen
  d1=preserve_annual(stand(voll(),2),stand(copy.deepcopy(sec),1))
  q=d1['annual']['field_sources']['revenue']
  self.assertEqual((d1['annual']['fields']['revenue'],d1['annual']['fields']['revenue_growth']),(1573.544e6,0.02))
  self.assertEqual((q['derivation'],q['source'],q['ersetzter_wert']),(UMSATZ_ERSATZ_METHODE,'Yahoo annual statements',12.967e6))
  # Zweitquelle fehlt am nächsten Tag: Ersatz bleibt, mit ursprünglicher Quelle und Abrufzeit
  d2=preserve_annual(stand(copy.deepcopy(sec),3),d1);q=d2['annual']['field_sources']['revenue']
  self.assertEqual((d2['annual']['fields']['revenue'],d2['annual']['fields']['revenue_growth']),(1573.544e6,0.02))
  self.assertEqual((q['derivation'],q['source'],q['ersetzter_wert'],q['retrieved_at']),(UMSATZ_ERSATZ_METHODE,'Yahoo annual statements',12.967e6,'2026-12-02T12:00:00+00:00'))
  # Das Halten verlängert sich nicht selbst: 7 Tage nach dem Abruf der Zweitquelle gilt wieder der SEC-Umsatz
  d3=preserve_annual(stand(copy.deepcopy(sec),8),d2);self.assertEqual(d3['annual']['fields']['revenue'],1573.544e6)
  d4=preserve_annual(stand(copy.deepcopy(sec),10),d3);self.assertEqual(d4['annual']['fields']['revenue'],12.967e6)
  self.assertNotIn('revenue',d4['annual'].get('field_sources',{}))
  # Gleiche Quelle ist keine Zweitquelle: Ein korrigierter SEC-Umsatz bleibt gegen den alten SEC-Wert stehen
  neu=copy.deepcopy(sec);neu['fields']['revenue']=20e6
  self.assertEqual(preserve_annual(stand(neu,2),stand(copy.deepcopy(sec),1))['annual']['fields']['revenue'],20e6)
 def test_eps_halten_seit_03_12_2026(self):
  import copy
  neu=lambda **o:{'symbol':'XETR:HEN3','splits':[],'issues':['Current annual statements available; diluted EPS missing, earnings multiple excluded'],
   'annual_diagnostics':{'selected_annual_end':'2025-12-31','missing_fields':['eps_trailing'],'state':'partial'},
   'annual':{'end':'2025-12-31','currency':'EUR','source':'Yahoo annual statements','fields':{'net_income':2035e6,'revenue':20.5e9}},**o}
  alt={'retrieved_at':'2026-12-01T13:59:35+00:00','annual_retrieved_at':'2026-12-01T13:59:35+00:00','annual':{'end':'2025-12-31','currency':'EUR','source':'Yahoo annual statements','source_url':'https://finance.yahoo.com/quote/HEN3.DE/financials/','fields':{'net_income':2035e6,'eps_trailing':4.92,'weighted_shares':414407280}}}
  d=eps_halten(neu(),alt,{})
  self.assertEqual((d['annual']['fields']['eps_trailing'],d['annual']['fields']['weighted_shares']),(4.92,414407280))
  q=d['annual']['field_sources']['eps_trailing'];self.assertEqual((q['derivation'],q['retrieved_at'],q['herkunft']),(EPS_HALTEN_METHODE,'2026-12-01T13:59:35+00:00','vorheriger Abruf'))
  self.assertNotIn('eps_trailing',d['annual']['missing_fields']);self.assertEqual(d['annual_diagnostics']['state'],'available')
  self.assertFalse(any('diluted EPS missing' in i for i in d['issues']))
  # Weitergabe: der gehaltene Wert behält Abrufzeit und Herkunft im nächsten Lauf
  d2=eps_halten(neu(),{'annual':copy.deepcopy(d['annual']),'retrieved_at':'2026-12-02T20:00:00+00:00'},{})
  self.assertEqual(d2['annual']['field_sources']['eps_trailing']['retrieved_at'],'2026-12-01T13:59:35+00:00')
  # Wiederherstellung, wenn die vorige Datei kein EPS mehr hat
  wh={'XETR:HEN3':{'end':'2025-12-31','currency':'EUR','net_income':2035e6,'eps_trailing':4.92,'weighted_shares':414407280,'retrieved_at':'2026-12-01T13:59:35+00:00','source':'Yahoo annual statements','source_url':'https://x','commit':'880d4e5f7c'}}
  ohne={'annual':{**alt['annual'],'fields':{'net_income':2035e6}}}
  self.assertEqual(eps_halten(neu(),ohne,wh)['annual']['field_sources']['eps_trailing']['herkunft'],'Wiederherstellung aus Daten-Commit 880d4e5f7c')
  # Negativfälle: anderer Stichtag, andere Währung, anderer Gewinn, Split nach dem Abruf, Anbieter liefert wieder EPS
  for kaputt,grund in [({'annual':{**alt['annual'],'end':'2024-12-31'}},'Stichtag'),({'annual':{**alt['annual'],'currency':'USD'}},'Währung'),
                       ({'annual':{**alt['annual'],'fields':{**alt['annual']['fields'],'net_income':2100e6}}},'Gewinn')]:
   self.assertNotIn('eps_trailing',eps_halten(neu(),{**alt,**kaputt},{})['annual']['fields'],grund)
  self.assertNotIn('eps_trailing',eps_halten(neu(splits=[{'date':'2026-12-02','ratio':2.0}]),alt,{})['annual']['fields'],'Split nach Abruf')
  self.assertEqual(eps_halten(neu(splits=[{'date':'2024-06-10','ratio':2.0}]),alt,{})['annual']['fields']['eps_trailing'],4.92,'alter Split stört nicht')
  frisch=neu();frisch['annual']['fields']['eps_trailing']=5.0
  self.assertEqual(eps_halten(frisch,alt,{})['annual']['fields']['eps_trailing'],5.0,'Anbieterwert hat Vorrang')
  self.assertGreater(len(_eps_wiederherstellung()),700,'Wiederherstellungsdatei geladen')
 def test_enrichment_preserves_existing_debt_and_rejects_negative_debt(self):
  import copy
  a={'end':'2026-06-30','period_type':'annual','currency':'USD','fields':{'revenue':100,'net_income':20,'total_debt':0}}
  b={**a,'fields':{'revenue':100,'net_income':20,'total_debt':30}}
  self.assertEqual(enrich_matching_annual(copy.deepcopy(a),b)['fields']['total_debt'],0)
  del a['fields']['total_debt'];b['fields']['total_debt']=-1
  self.assertNotIn('total_debt',enrich_matching_annual(a,b)['fields'])
 def test_registry_migration_dedup_and_new_universe_precedence(self):
  index={'listings':{'NASDAQ:OLD':'NASDAQ_OLD.json'},'registered':{'EURONEXT:SHELL':{'listing_symbol':'EURONEXT:SHELL','ticker':'SHELL'}}}
  rows=select_registered_rows([{'listing_symbol':'EURONEXT:SHELL','ticker':'SHELL.AS'}],index,'')
  self.assertEqual(len(rows),2)
  self.assertEqual(next(r for r in rows if r['listing_symbol']=='EURONEXT:SHELL')['ticker'],'SHELL.AS')
  with self.assertRaises(ValueError):select_registered_rows([],index,'Unknown Company')
 def test_missing_eps_keeps_current_financial_statements(self):
  a=yahoo_annual({'income':{'2026-03-31':{'Total Revenue':100,'Net Income':20}}},{'symbol':'TEST','financialCurrency':'GBP'},NOW)
  self.assertEqual(a['fields']['revenue'],100)
  self.assertIsNone(a['fields']['eps_trailing'])
  self.assertIn('eps_trailing',a['missing_fields'])
 def test_sec_requires_same_accession_and_annual_duration(self):
  def fact(v,acc='A',start='2025-09-01'):return {'val':v,'start':start,'end':'2026-08-31','filed':'2026-10-01','form':'10-K','accn':acc}
  data={'cik':123,'facts':{'us-gaap':{'Revenues':{'units':{'USD':[fact(100)]}},'EarningsPerShareDiluted':{'units':{'USD/shares':[fact(5)]}},'NetIncomeLoss':{'units':{'USD':[fact(10,'B')]}}}}}
  self.assertIsNone(sec_annual(data,'123',NOW))
  data['facts']['us-gaap']['NetIncomeLoss']['units']['USD'][0]['accn']='A'
  self.assertEqual(sec_annual(data,'123',NOW)['fields']['eps_trailing'],5)
  self.assertIsNone(sec_annual(data,'999',NOW))
  data['facts']['us-gaap']['Revenues']['units']['USD'][0]['start']='2026-06-01'
  self.assertIsNone(sec_annual(data,'123',NOW))

 def test_sec_revenue_growth_from_same_filing_and_tag(self):
  # Micron 10-K GJ 2026 mit Vorjahresvergleich (Umsatz 37,4 -> 133,2 Mrd. USD)
  def fact(v,end,start,acc='A'):return {'val':v,'start':start,'end':end,'filed':'2026-10-01','form':'10-K','accn':acc}
  cur=lambda v:fact(v,'2026-08-31','2025-09-01')
  g={'Revenues':{'units':{'USD':[cur(133.188e9),fact(37.378e9,'2025-08-28','2024-08-30')]}},
     'EarningsPerShareDiluted':{'units':{'USD/shares':[cur(74.33)]}},'NetIncomeLoss':{'units':{'USD':[cur(84.969e9)]}}}
  r=sec_annual({'cik':123,'facts':{'us-gaap':g}},'123',NOW)
  self.assertAlmostEqual(r['fields']['revenue_growth'],133.188/37.378-1)
  self.assertEqual(r['field_sources']['revenue_growth']['derivation'],'same_filing_prior_year')
  # Vorjahr aus anderer Einreichung oder mit anderem Tag zaehlt nicht
  g['Revenues']['units']['USD'][1]['accn']='B'
  self.assertNotIn('revenue_growth',sec_annual({'cik':123,'facts':{'us-gaap':g}},'123',NOW)['fields'])
  g['Revenues']['units']['USD'].pop(1)
  g['RevenueFromContractWithCustomerExcludingAssessedTax']={'units':{'USD':[fact(37.0e9,'2025-08-28','2024-08-30')]}}
  self.assertNotIn('revenue_growth',sec_annual({'cik':123,'facts':{'us-gaap':g}},'123',NOW)['fields'])


class ReferenceTests(unittest.TestCase):
 def test_ecb_cross_rates_and_dates(self):
  from reference_data import parse_ecb
  xml='<Envelope><Cube time="2026-10-15"><Cube currency="USD" rate="1.2"/><Cube currency="GBP" rate="0.8"/></Cube></Envelope>'
  result=parse_ecb(xml,NOW)
  self.assertAlmostEqual(result['rates']['GBP']/result['rates']['USD'],2/3)
  for bad in [xml.replace('2026-10-15','2027-10-15'),xml.replace('2026-10-15','2025-10-15'),xml.replace('1.2','NaN'),xml.replace('1.2','-1')]:
   with self.assertRaises(ValueError):parse_ecb(bad,NOW)
 def test_sec_total_revenue_before_contract_revenue(self):
  # Leasing-/Mietgeschaeft: ASC-606-Umsatz ist nur ein Teil des Gesamtumsatzes (United Rentals 2025: 3.695 vs. 16.099 Mio. USD).
  now=dt.date(2026,11,11)
  fact=lambda v:{'val':v,'end':'2025-12-31','start':'2025-01-01','filed':'2026-01-29','form':'10-K','accn':'0001067701-26-000010'}
  g={'Revenues':{'units':{'USD':[fact(16099e6)]}},'RevenueFromContractWithCustomerExcludingAssessedTax':{'units':{'USD':[fact(3695e6)]}},
     'EarningsPerShareDiluted':{'units':{'USD/shares':[fact(38.69)]}},'NetIncomeLoss':{'units':{'USD':[fact(2494e6)]}}}
  r=sec_annual({'cik':1067701,'facts':{'us-gaap':g}},'1067701',now)
  self.assertEqual(r['fields']['revenue'],16099e6)
  del g['Revenues']
  r=sec_annual({'cik':1067701,'facts':{'us-gaap':g}},'1067701',now)
  self.assertEqual(r['fields']['revenue'],3695e6,'contract revenue only when no total is reported')

 def test_sec_revenue_including_assessed_tax_last(self):
  # Jacobs/Hormel melden nur RevenueFromContractWithCustomerIncludingAssessedTax (seit 14.12.2026). Vorher kein SEC-Abschluss.
  now=dt.date(2026,12,14)
  fact=lambda v,end='2026-10-02',start='2025-09-27',form='10-K':{'val':v,'end':end,'start':start,'filed':'2026-11-20','form':form,'accn':'0001628280-26-075495'}
  g={'RevenueFromContractWithCustomerIncludingAssessedTax':{'units':{'USD':[fact(15776851000),fact(12029783000,'2025-09-26','2024-09-28')]}},
     'EarningsPerShareDiluted':{'units':{'USD/shares':[fact(5.31)]}},'NetIncomeLoss':{'units':{'USD':[fact(642e6)]}}}
  r=sec_annual({'cik':52988,'facts':{'us-gaap':g}},'52988',now)
  self.assertEqual(r['end'],'2026-10-02');self.assertEqual(r['fields']['revenue'],15776851000)
  self.assertAlmostEqual(r['fields']['revenue_growth'],15776851000/12029783000-1)
  self.assertEqual(r['field_sources']['revenue_growth']['tag'],'RevenueFromContractWithCustomerIncludingAssessedTax')
  # Rangfolge: Gesamtumsatz und ASC 606 ohne Steuern gehen vor
  for tag,v in (('Revenues',16e9),('RevenueFromContractWithCustomerExcludingAssessedTax',15.5e9),('SalesRevenueNet',15.6e9)):
   h={**g,tag:{'units':{'USD':[fact(v)]}}}
   self.assertEqual(sec_annual({'cik':52988,'facts':{'us-gaap':h}},'52988',now)['fields']['revenue'],v,tag)
  # Negativ: falsche CIK, Quartalsbericht, zu kurze Periode, fremde Einreichungsart
  self.assertIsNone(sec_annual({'cik':1,'facts':{'us-gaap':g}},'52988',now))
  for kaputt in (dict(form='10-Q'),dict(start='2026-07-04'),dict(form='8-K')):
   h={**g,'RevenueFromContractWithCustomerIncludingAssessedTax':{'units':{'USD':[fact(15776851000,**kaputt)]}}}
   self.assertIsNone(sec_annual({'cik':52988,'facts':{'us-gaap':h}},'52988',now),kaputt)

 def test_sec_mapping_exact_exchange_and_ambiguous_identity(self):
  from reference_data import sec_listing_map
  m=sec_listing_map({'fields':['cik','ticker','exchange'],'data':[[1,'ABC','Nasdaq'],[2,'ABC','NYSE'],[3,'BAD','NYSE'],[4,'BAD','NYSE']]})
  self.assertEqual(m,{'NASDAQ:ABC':'1','NYSE:ABC':'2'})



class IdentityTests(unittest.TestCase):
 def test_exact_venue_and_share_class(self):
  from listing_identity import listing_matches,select_listing
  for query,bad in [('PKO.WA','NYSE:PKO'),('MBK.WA','ASX:MBK'),('SSNLF','NYSE:SSNI'),('BRK-B','NYSE:BRK.A'),('PBR-A','NYSE:ABR-PB'),('ALPHA.AT','MYX:ALPHA'),('UNKNOWN.ZZ','NYSE:UNKNOWN')]:
   self.assertFalse(listing_matches(query,bad))
   self.assertIsNone(select_listing(query,[{'symbol':bad,'is_primary':True}]))
  for query,good in [('PKO.WA','GPW:PKO'),('A5G.IR','EURONEXT:A5G'),('BRK-B','NYSE:BRK.B'),('SSNLF','OTC:SSNLF')]:self.assertTrue(listing_matches(query,good))
 def test_repaired_listing_does_not_inherit_wrong_company_metadata(self):
  index={}
  rows=select_registered_rows([{'ticker':'PKO.WA','listing_symbol':'NYSE:PKO','cik':'999','isin':'USWRONG','name':'Wrong company'}],index,'')
  self.assertEqual(rows,[{'ticker':'PKO.WA','listing_symbol':'GPW:PKO'}])
  self.assertEqual(index['identity_rejected']['PKO.WA']['rejected_listing'],'NYSE:PKO')

class CashHistoryTests(unittest.TestCase):
 def test_years_with_ocf_capex_and_net_income_only(self):
  from export_fundamentals import yahoo_cash_history,CASH_HISTORY_METHOD
  inc={'2026-08-31T00:00:00.000':{'Net Income':85.0},'2025-08-31T00:00:00.000':{'Net Income':8.5},'2024-08-31T00:00:00.000':{'Net Income':0.8},'2023-08-31T00:00:00.000':{'Net Income':-5.8}}
  cf={'2026-08-31T00:00:00.000':{'Operating Cash Flow':89.7,'Capital Expenditure':-30.7},
      '2025-08-31T00:00:00.000':{'Operating Cash Flow':17.5,'Purchase Of PPE':-15.0,'Purchase Of Intangibles':-0.9},
      '2024-08-31T00:00:00.000':{'Operating Cash Flow':8.5,'Net Investing Cash Flow':-8.4},
      '2023-08-31T00:00:00.000':{'Operating Cash Flow':1.6,'Capital Expenditure':2.0}}
  h=yahoo_cash_history({'income':inc,'cashflow':cf},{'financialCurrency':'USD','symbol':'MU'})
  self.assertEqual(h['method'],CASH_HISTORY_METHOD)
  self.assertEqual([a['end'] for a in h['annuals']],['2025-08-31','2026-08-31'],'net investing flow and positive capex never used')
  self.assertEqual(h['annuals'][1]['fields'],{'operating_cashflow':89.7,'capex':30.7,'net_income':85.0})
  self.assertAlmostEqual(h['annuals'][0]['fields']['capex'],15.9);self.assertEqual(h['annuals'][0]['capex_derivation'],'sum_of_reported_components')
  self.assertEqual(yahoo_cash_history({},{'financialCurrency':'USD','symbol':'X'})['annuals'],[])

class SplitTests(unittest.TestCase):
 def test_recent_splits_with_date_and_ratio_failure_gives_empty(self):
  # Ohne pandas (Testumgebung von fundamentals-daily): Zeitstempel mit to_pydatetime wie bei yfinance.
  from export_fundamentals import recent_splits
  class Ts(dt.datetime):
   def to_pydatetime(self):return self
  class Splits(dict):pass
  class T: splits=Splits({Ts(2025,11,3,tzinfo=dt.timezone.utc):2.39,Ts(2026,6,24,tzinfo=dt.timezone.utc):1/3,Ts(2015,1,2,tzinfo=dt.timezone.utc):4.0})
  self.assertEqual(recent_splits(T()),[{'date':'2025-11-03','ratio':2.39},{'date':'2026-06-24','ratio':0.333333}])
  class Bad:
   @property
   def splits(self):raise RuntimeError('down')
  self.assertEqual(recent_splits(Bad()),[])

class EstimateTests(unittest.TestCase):
 # Micron 14.11.2026: lastFiscalYearEnd 2026-09-03, nextFiscalYearEnd 2027-09-03
 INFO={'financialCurrency':'USD','lastFiscalYearEnd':1788393600,'nextFiscalYearEnd':1819929600}
 TABLE={'0y':{'avg':176.50168,'low':161,'high':214.7,'yearAgoEps':75.52,'numberOfAnalysts':36},'+1y':{'avg':207.76048,'low':136,'high':335.5,'yearAgoEps':176.5,'numberOfAnalysts':36}}
 def test_both_fiscal_years_with_analysts_currency_and_fiscal_end(self):
  from export_fundamentals import consensus_estimates,ESTIMATE_METHOD
  e=consensus_estimates(self.TABLE,self.INFO,'MU',dt.datetime(2026,11,14,tzinfo=dt.timezone.utc))
  self.assertEqual((e['method'],e['usable'],e['currency']),(ESTIMATE_METHOD,True,'USD'))
  self.assertEqual(e['periods']['0y']['fiscal_end'],'2027-09-03');self.assertEqual(e['periods']['+1y']['analysts'],36)
  self.assertEqual(e['source_url'],'https://finance.yahoo.com/quote/MU/analysis/');self.assertNotIn('eps_forward',e,'no blended value; the app computes and checks it')
 def test_incomplete_blocks_marked_unusable(self):
  from export_fundamentals import consensus_estimates
  for info,table,reason in [({**self.INFO,'financialCurrency':None},self.TABLE,'Waehrung'),
                            ({**self.INFO,'nextFiscalYearEnd':None},self.TABLE,'Geschaeftsjahresende'),
                            ({**self.INFO,'nextFiscalYearEnd':1788393600},self.TABLE,'Geschaeftsjahresende'),
                            (self.INFO,{'0y':self.TABLE['0y']},'Konsens'),(self.INFO,{},'Konsens')]:
   e=consensus_estimates(table,info,'MU');self.assertFalse(e['usable']);self.assertIn(reason,e['reason'])

class RevenueEstimateTests(unittest.TestCase):
 """Umsatzkonsens und Verlauf des Gewinnkonsenses (seit 28.11.2026, Modul Eigene Schaetzung)."""
 INFO=EstimateTests.INFO
 REV={'0y':{'avg':52.1e9,'low':48e9,'high':56e9,'numberOfAnalysts':30,'yearAgoRevenue':37.4e9},'+1y':{'avg':60.2e9,'low':50e9,'high':70e9,'numberOfAnalysts':28,'yearAgoRevenue':52.1e9}}
 TREND={'0y':{'current':176.5,'30daysAgo':170.1,'90daysAgo':150.0},'+1y':{'current':207.8,'30daysAgo':200.0,'90daysAgo':190.0}}
 def test_umsatz_und_verlauf(self):
  from export_fundamentals import revenue_estimates,REVENUE_ESTIMATE_METHOD
  e=revenue_estimates(self.REV,self.TREND,self.INFO,'MU',dt.datetime(2026,11,28,tzinfo=dt.timezone.utc))
  self.assertEqual((e['method'],e['usable'],e['currency'],e['reason']),(REVENUE_ESTIMATE_METHOD,True,'USD',None))
  p=e['periods']['0y'];self.assertEqual((p['revenue_avg'],p['analysts'],p['year_ago_revenue'],p['eps_30d'],p['eps_90d'],p['fiscal_end']),(52.1e9,30,37.4e9,170.1,150.0,'2027-09-03'))
 def test_offen_mit_grund(self):
  from export_fundamentals import revenue_estimates
  falsch={'0y':{**self.REV['0y'],'avg':60e9},'+1y':self.REV['+1y']}
  neg={'0y':{**self.REV['0y'],'low':-1},'+1y':self.REV['+1y']}
  for info,rev,grund in [({**self.INFO,'financialCurrency':None},self.REV,'Waehrung'),({**self.INFO,'nextFiscalYearEnd':None},self.REV,'Geschaeftsjahresende'),
                         (self.INFO,{'0y':self.REV['0y']},'fehlt'),(self.INFO,{},'fehlt'),(self.INFO,falsch,'ausserhalb'),(self.INFO,neg,'nicht positiv')]:
   e=revenue_estimates(rev,{},info,'MU');self.assertFalse(e['usable']);self.assertIn(grund,e['reason'])
  self.assertIsNone(revenue_estimates(self.REV,{},self.INFO,'MU')['periods']['0y']['eps_30d'],'ohne Verlauf offen, nicht 0')
 def test_tabelle_ausfall(self):
  from export_fundamentals import periodic_table
  class T:
   @property
   def revenue_estimate(self):raise RuntimeError('down')
  self.assertEqual(periodic_table(T(),'revenue_estimate'),{});self.assertEqual(periodic_table(object(),'eps_trend'),{})

class AnalystTests(unittest.TestCase):
 ROWS=[{'period':'0m','strongBuy':6,'buy':20,'hold':13,'sell':3,'strongSell':3},{'period':'-1m','strongBuy':6,'buy':18,'hold':13,'sell':3,'strongSell':3}]
 def test_current_month_with_source_and_date(self):
  from export_fundamentals import analyst_recommendations,ANALYST_METHOD
  now=dt.datetime(2026,11,17,6,0,tzinfo=dt.timezone.utc)
  a=analyst_recommendations(self.ROWS,'AAPL',now)
  self.assertTrue(a['usable']);self.assertEqual(a['method'],ANALYST_METHOD);self.assertEqual(a['as_of'],now.isoformat())
  self.assertEqual((a['strong_buy'],a['buy'],a['hold'],a['sell'],a['strong_sell']),(6,20,13,3,3))
  self.assertEqual(a['source_url'],'https://finance.yahoo.com/quote/AAPL/analysis/')
 def test_missing_or_invalid_stays_open(self):
  from export_fundamentals import analyst_recommendations
  for rows,reason in [([],'laufenden Monat'),([self.ROWS[1]],'laufenden Monat'),(None,'laufenden Monat'),
                      ([{**self.ROWS[0],'hold':None}],'ungueltig'),([{**self.ROWS[0],'sell':-1}],'ungueltig'),([{**self.ROWS[0],'buy':2.5}],'ungueltig'),
                      ([{'period':'0m','strongBuy':0,'buy':0,'hold':0,'sell':0,'strongSell':0}],'Keine Analysten')]:
   a=analyst_recommendations(rows,'X');self.assertFalse(a['usable']);self.assertIn(reason,a['reason'])

class SurpriseTests(unittest.TestCase):
 TABLE={'2025-12-31T00:00:00.000Z':{'epsActual':2.84,'epsEstimate':2.6708},'2026-09-30T00:00:00.000Z':{'epsActual':2.10,'epsEstimate':1.98483},
        '2026-03-31T00:00:00.000Z':{'epsActual':2.01,'epsEstimate':1.94275},'2026-06-30T00:00:00.000Z':{'epsActual':2.02,'epsEstimate':1.89243}}
 def test_percent_computed_newest_first(self):
  from export_fundamentals import earnings_surprises,SURPRISE_METHOD
  b=earnings_surprises(self.TABLE,'AAPL',dt.datetime(2026,11,17,tzinfo=dt.timezone.utc))
  self.assertTrue(b['usable']);self.assertEqual(b['method'],SURPRISE_METHOD)
  self.assertEqual([q['quarter_end'] for q in b['quarters']],['2026-09-30','2026-06-30','2026-03-31','2025-12-31'])
  self.assertAlmostEqual(b['quarters'][0]['surprise_pct'],(2.10-1.98483)/1.98483*100,places=3,msg='Prozent, nicht Anteil')
  neg=earnings_surprises({'2026-09-30':{'epsActual':-0.5,'epsEstimate':-0.4},'2026-06-30':{'epsActual':1,'epsEstimate':1}},'X')
  self.assertAlmostEqual(neg['quarters'][0]['surprise_pct'],-25.0,msg='Verlust groesser als erwartet: negativ')
 def test_incomplete_quarters_dropped_and_open_below_two(self):
  from export_fundamentals import earnings_surprises
  for table in [{},None,{'2026-09-30':{'epsActual':2,'epsEstimate':1.9}},{'2026-09-30':{'epsActual':2,'epsEstimate':1.9},'2026-06-30':{'epsActual':None,'epsEstimate':1}},
                {'2026-09-30':{'epsActual':2,'epsEstimate':1.9},'2026-06-30':{'epsActual':1,'epsEstimate':0}},{'kaputt':{'epsActual':1,'epsEstimate':1},'2026-09-30':{'epsActual':2,'epsEstimate':1.9}}]:
   b=earnings_surprises(table,'X');self.assertFalse(b['usable']);self.assertIn('Weniger als 2',b['reason'])

if __name__=='__main__':unittest.main()
