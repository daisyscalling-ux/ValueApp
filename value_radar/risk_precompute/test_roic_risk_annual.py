import copy
import datetime as dt
import unittest
import urllib.error
from roic_risk_annual import identity,normalize,run,safe_error,supplement_credit

NOW=dt.datetime(2026,10,24,12,tzinfo=dt.timezone.utc)
ROW={'listing_symbol':'NASDAQ:MSFT','ticker':'MSFT','isin':'US5949181045','currency':'USD'}
def payloads():
 base={'symbol':ROW['listing_symbol'],'period_type':'annual','period_end_date':'2026-06-30','currency':'USD','fx_applied':False}
 return {k:{'data':[{**base,**fields}]} for k,fields in {
  'balance':{'bs_tot_asset':100,'bs_cash_near_cash_item':20,'bs_eqty_bef_minority_int_detailed':40,'bs_st_borrow':0,'bs_lt_borrow':30},
  'cashflow':{'cf_cash_from_oper':10,'cf_cap_expenditures':-3},'income':{'is_net_income':8}}.items()}
def coverage(now=NOW):return {'generatedAt':now.isoformat(),'stocks':[{'symbol':ROW['listing_symbol'],'domains':{'balance':{'state':'partial'}}}]}
def fetch(symbol,endpoint,timeout):return payloads()[{'balance-sheet':'balance','cash-flow':'cashflow','income-statement':'income'}[endpoint]]
class Tests(unittest.TestCase):
 def test_numeric_evidence_cache_keeps_provenance_not_secrets(self):
  from roic_statement_cache import pack,unpack
  p=payloads();p['balance']['apikey']='do-not-store';p['balance']['data'][0]['apikey']='do-not-store'
  p['balance']['data'][0]['bs_future_field']=123
  cached=pack(p,ROW['listing_symbol'],NOW.isoformat())
  self.assertNotIn('do-not-store',str(cached))
  record={'retrievedAt':NOW.isoformat(),'statementEvidence':cached}
  self.assertEqual(unpack(record,ROW['listing_symbol'],NOW)['balance']['data'][0]['bs_future_field'],123)
  cached['payloads']['balance']['data'][0]['bs_tot_asset']=999
  self.assertIsNone(unpack(record,ROW['listing_symbol'],NOW))
 def test_legacy_partial_capture_once_without_bypassing_error_backoff(self):
  from financial_supply_policy import decision,fingerprint
  balance={'state':'partial','reason':'missing_capex'}
  at=(NOW-dt.timedelta(days=1)).isoformat()
  attempt={'at':at,'inputIdentity':identity(ROW),'coverageSignature':fingerprint(ROW,balance)}
  record={'inputIdentity':identity(ROW),'retrievedAt':at,'annual':{'fields':{'total_assets':100}}}
  self.assertEqual(decision(ROW,balance,record,attempt,NOW)['reason'],'capture_statement_evidence')
  attempt['evidenceVersion']='risk-statement-evidence-v1'
  self.assertFalse(decision(ROW,balance,record,attempt,NOW)['due'])
  attempt.pop('evidenceVersion');attempt['error']='http_402'
  self.assertNotEqual(decision(ROW,balance,record,attempt,NOW)['reason'],'capture_statement_evidence')
 def test_evidence_reprocess_without_fetch_or_timestamp_renewal(self):
  s=run({'kandidaten':[ROW]},coverage(),{},fetch,NOW)
  old_time=s['stocks'][ROW['listing_symbol']]['retrievedAt']
  s['stocks'][ROW['listing_symbol']]['parserVersion']='old'
  s['stocks'][ROW['listing_symbol']]['annual']['fields']['total_assets']=None
  def forbidden(*args):self.fail('Cache replay must not fetch')
  result=run({'kandidaten':[ROW]},coverage(),s,forbidden,NOW)
  self.assertEqual(result['report']['reprocessed_without_network'],1)
  self.assertEqual(result['stocks'][ROW['listing_symbol']]['retrievedAt'],old_time)
  self.assertEqual(result['stocks'][ROW['listing_symbol']]['annual']['fields']['total_assets'],100)
 def test_stale_wrong_identity_and_retimestamped_evidence_rejected(self):
  from roic_statement_cache import pack,unpack
  r={'retrievedAt':NOW.isoformat(),'statementEvidence':pack(payloads(),ROW['listing_symbol'],NOW.isoformat())}
  self.assertIsNone(unpack(r,'NYSE:OTHER',NOW))
  self.assertIsNone(unpack(r,ROW['listing_symbol'],NOW+dt.timedelta(days=8)))
  r['retrievedAt']=(NOW+dt.timedelta(hours=1)).isoformat()
  self.assertIsNone(unpack(r,ROW['listing_symbol'],NOW+dt.timedelta(hours=1)))
 def credit_inputs(self,total=30):
  p=payloads();b=p['balance']['data'][0];b['id']='fnd_verified';b['bs_st_borrow']=None
  c={'data':[{**b,'short_and_long_term_debt':total}]}
  return p,c
 def test_credit_total_fills_missing_maturity_with_provenance(self):
  p,c=self.credit_inputs();a=supplement_credit(normalize(ROW,p,NOW),c,p['balance'],NOW)
  self.assertEqual(a['fields']['total_debt'],30)
  self.assertEqual(a['field_sources']['total_debt']['period_record_id'],'fnd_verified')
  self.assertEqual(a['creditDebtCheck']['state'],'available')
 def test_credit_explicit_zero_never_inferred_from_null(self):
  for total,expected in [(0,0),(None,None),(False,None),('0',None),(-1,None),(float('nan'),None)]:
   p,c=self.credit_inputs(total);p['balance']['data'][0]['bs_lt_borrow']=None;c['data'][0]['bs_lt_borrow']=None
   a=supplement_credit(normalize(ROW,p,NOW),c,p['balance'],NOW);self.assertEqual(a['fields']['total_debt'],expected)
 def test_credit_identity_period_currency_and_conversion_must_match(self):
  for change in [{'id':'other'},{'id':None},{'symbol':'NYSE:OTHER'},{'currency':'EUR'},{'period_end_date':'2025-06-30'},{'period_type':'ttm'},{'fx_applied':True}]:
   p,c=self.credit_inputs();c['data'][0].update(change)
   self.assertIsNone(supplement_credit(normalize(ROW,p,NOW),c,p['balance'],NOW)['fields']['total_debt'])
 def test_credit_conflicts_and_partial_debt_above_total_are_rejected(self):
  for change in [{'bs_lt_borrow':33},{'short_and_long_term_debt':25},{'short_and_long_term_debt':40,'bs_st_borrow':2},{'bs_st_borrow':-1}]:
   p,c=self.credit_inputs();c['data'][0].update(change)
   a=supplement_credit(normalize(ROW,p,NOW),c,p['balance'],NOW)
   self.assertIsNone(a['fields']['total_debt']);self.assertEqual(a['creditDebtCheck']['state'],'conflict')
 def test_credit_never_overwrites_complete_balance_debt(self):
  p=payloads();a=normalize(ROW,p,NOW);before=copy.deepcopy(a)
  self.assertEqual(supplement_credit(a,{},p['balance'],NOW),before)
 def test_optional_credit_timeout_preserves_new_statement_and_redacts(self):
  p,c=self.credit_inputs()
  def f(symbol,endpoint,timeout):
   if endpoint=='ratios/credit':raise TimeoutError('secret-key')
   return p[{'balance-sheet':'balance','cash-flow':'cashflow','income-statement':'income'}[endpoint]]
  r=run({'kandidaten':[ROW]},coverage(),{},f,NOW)
  self.assertEqual(r['report']['updated'],1)
  self.assertEqual(r['stocks'][ROW['listing_symbol']]['annual']['fields']['total_assets'],100)
  self.assertEqual(r['attempts'][ROW['listing_symbol']]['creditError'],'provider_unavailable')
  self.assertNotIn('secret-key',str(r))
 def test_optional_credit_retrieved_once_for_missing_debt_only(self):
  p,c=self.credit_inputs();calls=[]
  def f(symbol,endpoint,timeout):
   calls.append(endpoint)
   return c if endpoint=='ratios/credit' else p[{'balance-sheet':'balance','cash-flow':'cashflow','income-statement':'income'}[endpoint]]
  r=run({'kandidaten':[ROW]},coverage(),{},f,NOW)
  self.assertEqual(calls.count('ratios/credit'),1);self.assertEqual(r['report']['credit_available'],1)
  self.assertEqual(r['stocks'][ROW['listing_symbol']]['annual']['fields']['total_debt'],30)
 def test_optional_credit_rate_limit_stops_after_preserving_statement(self):
  p,c=self.credit_inputs()
  def f(symbol,endpoint,timeout):
   if endpoint=='ratios/credit':raise urllib.error.HTTPError('redacted',429,'limited',None,None)
   return p[{'balance-sheet':'balance','cash-flow':'cashflow','income-statement':'income'}[endpoint]]
  r=run({'kandidaten':[ROW]},coverage(),{},f,NOW)
  self.assertEqual(r['report']['credit_http_429'],1);self.assertEqual(r['report']['updated'],1)
 def test_optional_credit_access_error_not_repeated_for_every_company(self):
  other={**ROW,'listing_symbol':'NYSE:TEST'};calls=[]
  def f(symbol,endpoint,timeout):
   calls.append((symbol,endpoint))
   if endpoint=='ratios/credit':raise urllib.error.HTTPError('redacted',402,'subscription',None,None)
   p,_=self.credit_inputs()
   for table in p.values():table['data'][0]['symbol']=symbol
   return p[{'balance-sheet':'balance','cash-flow':'cashflow','income-statement':'income'}[endpoint]]
  r=run({'kandidaten':[ROW,other]},coverage(),{},f,NOW)
  self.assertEqual(r['report']['updated'],2)
  self.assertEqual(sum(endpoint=='ratios/credit' for _,endpoint in calls),1)
  self.assertTrue(all(v['annual']['fields']['total_assets']==100 for v in r['stocks'].values()))

 def test_migration_of_cached_empty_record_runs_despite_yesterdays_success(self):
  s=run({'kandidaten':[ROW]},coverage(),{},fetch,NOW)
  s['stocks'][ROW['listing_symbol']]['annual']['fields']={k:None for k in s['stocks'][ROW['listing_symbol']]['annual']['fields']}
  s['attempts'][ROW['listing_symbol']].pop('normalizationVersion',None)
  result=run({'kandidaten':[ROW]},coverage(),s,fetch,NOW)
  self.assertEqual(result['report']['updated'],1);self.assertEqual(result['stocks'][ROW['listing_symbol']]['annual']['fields']['total_assets'],100)
  self.assertEqual(result['attempts'][ROW['listing_symbol']]['normalizationVersion'],'nonempty-annual-v1')

 def test_empty_new_year_selects_actually_returned_older_period(self):
  p=payloads();p['balance']['data'].insert(0,{'symbol':ROW['listing_symbol'],'period_type':'annual','period_end_date':'2026-09-30','currency':'USD','fx_applied':False})
  a=normalize(ROW,p,NOW);self.assertEqual(a['end'],'2026-06-30');self.assertEqual(a['fields']['total_assets'],100);self.assertEqual(a['skippedEmptyPeriods'],['2026-09-30'])
 def test_empty_only_response_retains_old_record_without_redating(self):
  first=run({'kandidaten':[ROW]},coverage(),{},fetch,NOW)
  before=copy.deepcopy(first['stocks'][ROW['listing_symbol']])
  later=NOW+dt.timedelta(days=8)
  def empty(symbol,endpoint,timeout):return {'data':[{'symbol':symbol,'period_type':'annual','period_end_date':'2026-09-30','currency':'USD','fx_applied':False}]}
  r=run({'kandidaten':[ROW]},coverage(later),first,empty,later)
  self.assertEqual(r['stocks'][ROW['listing_symbol']],before);self.assertEqual(r['attempts'][ROW['listing_symbol']]['error'],'empty_statement_values')
 def test_real_partial_new_period_not_hidden_by_old_complete_statement(self):
  p=payloads();p['balance']['data'].insert(0,{'symbol':ROW['listing_symbol'],'period_type':'annual','period_end_date':'2026-09-30','currency':'USD','fx_applied':False,'bs_tot_asset':120})
  a=normalize(ROW,p,NOW);self.assertEqual(a['end'],'2026-09-30');self.assertIsNone(a['fields']['capex']);self.assertEqual(a['fields']['total_assets'],120)

 def test_preventive_target_is_downloaded_and_daily_cooldown_applies(self):
  c=coverage();c['stocks'][0]['domains']['balance'].update(state='available',source='Yahoo annual statements',refreshDue=True)
  state=run({'kandidaten':[ROW]},c,{},fetch,NOW)
  self.assertEqual(state['report']['updated'],1)
  second=run({'kandidaten':[ROW]},c,state,lambda *a:self.fail('cooldown'),NOW)
  self.assertEqual(second['report'].get('updated',0),0)

 def test_values_and_provenance(self):
  a=normalize(ROW,payloads(),NOW)
  self.assertEqual(a['fields'],{'total_assets':100,'cash':20,'equity':40,'net_income':8,'operating_cashflow':10,'revenue':None,'total_debt':30,'capex':3})
  self.assertEqual(a['field_sources']['total_debt']['components']['bs_st_borrow'],0)
  for s in a['field_sources'].values():self.assertEqual((s['end'],s['currency']),('2026-06-30','USD'))
 def test_debt_requires_both_and_no_inferred_zero(self):
  for v in [None,-1,'0',True,float('nan')]:
   p=payloads();p['balance']['data'][0]['bs_st_borrow']=v
   self.assertIsNone(normalize(ROW,p,NOW)['fields']['total_debt'])
 def test_capex_aggregates_and_components(self):
  for extra,expected in [({'cf_acquis_fxd_and_intang_detailed':-4},4),({'cf_purchase_of_fixed_prod_assets':-4,'cf_acquisition_of_intang_assets':0},4),({'cf_purchase_of_fixed_prod_assets':-4},4),({'cf_purchase_of_fixed_prod_assets':3},None),({'cf_acquisition_of_intang_assets':-4},None),({'cf_cash_from_inv':-4},None),({'cf_purchase_of_fixed_prod_assets':-4,'cf_acquisition_of_intang_assets':1},None)]:
   p=payloads();r=p['cashflow']['data'][0];r.pop('cf_cap_expenditures');r.update(extra)
   self.assertEqual(normalize(ROW,p,NOW)['fields']['capex'],expected)
 def test_capex_ppe_only_is_flagged(self):
  # Entscheidung 16.11.2026: Sachanlagenkaeufe allein, wenn die Zeile fuer immaterielle Werte fehlt; gekennzeichnet.
  p=payloads();r=p['cashflow']['data'][0];r.pop('cf_cap_expenditures');r.update(cf_purchase_of_fixed_prod_assets=-4)
  src=normalize(ROW,p,NOW)['field_sources']['capex']
  self.assertEqual(src['derivation'],'ppe_only_intangibles_not_reported');self.assertEqual(src['components']['intangibles'],'not_reported')
  p=payloads();r=p['cashflow']['data'][0];r.pop('cf_cap_expenditures');r.update(cf_purchase_of_fixed_prod_assets=-4,cf_acquisition_of_intang_assets=-1)
  self.assertEqual(normalize(ROW,p,NOW)['field_sources']['capex']['derivation'],'negative_cash_outflow_to_positive_spend')
 def test_capex_invalid_positive_is_not_abs(self):
  p=payloads();p['cashflow']['data'][0].update(cf_cap_expenditures=3,cf_acquis_fxd_and_intang_detailed=-4)
  self.assertIsNone(normalize(ROW,p,NOW)['fields']['capex'])
 def test_explicit_zero_is_preserved(self):
  p=payloads();p['cashflow']['data'][0]['cf_cap_expenditures']=0
  self.assertEqual(normalize(ROW,p,NOW)['fields']['capex'],0)
 def test_reject_wrong_balance_identity_period_currency_or_conversion(self):
  for change in [{'symbol':'NYSE:OTHER'},{'period_type':'quarterly'},{'fx_applied':True},{'fx_applied':None},{'currency':'US'},{'period_end_date':'2027-01-01'},{'period_end_date':'2024-01-01'}]:
   p=payloads();p['balance']['data'][0].update(change)
   with self.assertRaisesRegex(ValueError,'eligible_balance_missing'):normalize(ROW,p,NOW)
 def test_cashflow_must_match_period_and_reporting_currency(self):
  for change in [{'period_end_date':'2025-06-30'},{'currency':'EUR'},{'symbol':'NYSE:OTHER'}]:
   p=payloads();p['cashflow']['data'][0].update(change)
   self.assertIsNone(normalize(ROW,p,NOW)['fields']['operating_cashflow'])
 def test_newest_balance_not_older_complete_period(self):
  p=payloads();p['balance']['data'].append({**p['balance']['data'][0],'period_end_date':'2026-09-30'})
  a=normalize(ROW,p,NOW);self.assertEqual(a['end'],'2026-09-30');self.assertIsNone(a['fields']['capex'])
 def test_conflicting_same_period_rejected(self):
  p=payloads();p['balance']['data'].append({**p['balance']['data'][0],'bs_tot_asset':999})
  with self.assertRaisesRegex(ValueError,'conflicting_statement_period'):normalize(ROW,p,NOW)
 def test_run_checkpoint_and_cooldown(self):
  saves=[];s=run({'kandidaten':[ROW]},coverage(),{},fetch,NOW,checkpoint=lambda s:saves.append(copy.deepcopy(s)))
  self.assertEqual(len(saves),1);self.assertEqual(s['report']['updated'],1)
  s=run({'kandidaten':[ROW]},coverage(),s,lambda *a:self.fail('cooldown'),NOW)
  self.assertEqual(s['report']['cooldown'],1)
 def test_refresh_success_even_if_coverage_complete(self):
  s=run({'kandidaten':[ROW]},coverage(),{},fetch,NOW);later=NOW+dt.timedelta(days=8)
  s=run({'kandidaten':[ROW]},{'generatedAt':later.isoformat(),'stocks':[]},s,fetch,later)
  self.assertEqual(s['report']['updated'],1)
 def test_identity_change_purges_previous_and_duplicate_conflicts_block(self):
  s=run({'kandidaten':[ROW]},coverage(),{},fetch,NOW)
  changed={**ROW,'isin':'invalid'}
  s=run({'kandidaten':[changed]},coverage(),s,lambda *a:self.fail('identity'),NOW)
  self.assertFalse(s['stocks']);self.assertEqual(s['report']['identity_blocked'],1)
  s=run({'kandidaten':[ROW,changed]},coverage(),{},lambda *a:self.fail('duplicate'),NOW)
  self.assertEqual(s['report']['conflicting_listings'],1);self.assertFalse(s['stocks'])
 def test_other_markets_deferred_and_expired_reference_blocked(self):
  for row in [{**ROW,'listing_symbol':'GPW:MSFT'},{**ROW,'listing_reference_status':'expired'}]:
   c=coverage();c['stocks'][0]['symbol']=row['listing_symbol']
   s=run({'kandidaten':[row]},c,{},lambda *a:self.fail('blocked'),NOW)
   self.assertNotIn('attempted',s['report'])
 def test_stale_coverage_no_fetch(self):
  s=run({'kandidaten':[ROW]},coverage(NOW-dt.timedelta(days=3)),{},lambda *a:self.fail('stale'),NOW)
  self.assertEqual(s['report']['stopped'],'coverage_missing_or_stale')
 def test_failure_preserves_old_date_and_redacts(self):
  s=run({'kandidaten':[ROW]},coverage(),{},fetch,NOW);later=NOW+dt.timedelta(days=8)
  def fail(*a):raise TimeoutError('secret-token-must-not-appear')
  s=run({'kandidaten':[ROW]},coverage(later),s,fail,later)
  self.assertEqual(s['stocks'][ROW['listing_symbol']]['retrievedAt'],NOW.isoformat())
  self.assertEqual(s['attempts'][ROW['listing_symbol']]['error'],'provider_unavailable')
  self.assertNotIn('secret-token',str(s))
 def test_auth_and_rate_errors_stop_remaining_requests(self):
  for code in [401,402,403,429]:
   calls=[]
   def fail(*a):calls.append(a);raise urllib.error.HTTPError('https://example/?apikey=secret',code,'secret',{},None)
   s=run({'kandidaten':[ROW]},coverage(),{},fail,NOW)
   self.assertEqual(len(calls),1);self.assertEqual(s['report']['http_'+str(code)],1);self.assertNotIn('secret',str(s))
 def test_budget_no_requests(self):
  s=run({'kandidaten':[ROW]},coverage(),{},lambda *a:self.fail('budget'),NOW,budget=0)
  self.assertEqual(s['report']['budget_reached'],1)
 # P108, 30.12.2026: Der Umsatz fehlte bei allen Titeln, der FCF-Ersatz des Cashflow-Puffers blieb leer (Reddit).
 def test_revenue_with_provenance(self):
  p=payloads();p['income']['data'][0]['is_sales_revenue_turnover']=50;a=normalize(ROW,p,NOW)
  self.assertEqual(a['fields']['revenue'],50)
  self.assertEqual((a['field_sources']['revenue']['provider_field'],a['field_sources']['revenue']['end'],a['field_sources']['revenue']['currency']),('is_sales_revenue_turnover','2026-06-30','USD'))
 def test_revenue_open_when_missing_or_other_period_or_currency(self):
  self.assertIsNone(normalize(ROW,payloads(),NOW)['fields']['revenue'])
  for k,v in (('period_end_date','2025-06-30'),('currency','EUR')):
   p=payloads();p['income']['data'][0].update({'is_sales_revenue_turnover':50,k:v});a=normalize(ROW,p,NOW)
   self.assertIsNone(a['fields']['revenue'],k);self.assertNotIn('revenue',a['field_sources'])
 def test_revenue_is_held_back_for_finance_and_real_estate(self):
  p=payloads();p['income']['data'][0]['is_sales_revenue_turnover']=50
  for x in ({'sector':'Finance','industry':'Real estate investment trusts'},{'sector':'Finance','industry':'Real estate development'},{'sector':'Finance','industry':'Major banks'},{'sector':'Finance','industry':'Insurance brokers'}):
   a=normalize({**ROW,**x},p,NOW);self.assertIsNone(a['fields']['revenue']);self.assertIn('P108',a['revenueHeld'])
  for x in ({'sector':'Commercial services','industry':'Financial publishing/Services'},{'sector':'Finance','industry':'Insurance brokers/Services'}):
   a=normalize({**ROW,**x},p,NOW);self.assertEqual(a['fields']['revenue'],50);self.assertNotIn('revenueHeld',a)
  a=normalize({**ROW,'sector':'Technology services','industry':'Internet software/Services'},p,NOW)
  self.assertEqual(a['fields']['revenue'],50);self.assertNotIn('revenueHeld',a)
 def test_finance_pattern_matches_the_app(self):
  import pathlib,re as r
  app=(pathlib.Path(__file__).parent/'src/lib/finanz-klasse.ts').read_text()
  from roic_risk_annual import FINANCE,DIENST
  from risk_construct_coverage import IMMOBILIEN
  for name,p in (('FINANZ',FINANCE),('DIENST',DIENST),('IMMOBILIEN',IMMOBILIEN)):self.assertEqual(r.search('const '+name+r'=/(.+)/i;',app).group(1),p.pattern,name)
 def test_period_with_revenue_only_counts_as_empty(self):
  p=payloads();neu={'symbol':ROW['listing_symbol'],'period_type':'annual','period_end_date':'2026-09-30','currency':'USD','fx_applied':False}
  p['balance']['data'].insert(0,dict(neu));p['income']['data'].insert(0,{**neu,'is_sales_revenue_turnover':50})
  a=normalize(ROW,p,NOW);self.assertEqual(a['end'],'2026-06-30');self.assertEqual(a['skippedEmptyPeriods'],['2026-09-30'])
 def test_records_of_the_old_parser_get_revenue_without_network(self):
  p=payloads();p['income']['data'][0]['is_sales_revenue_turnover']=50
  s=run({'kandidaten':[ROW]},coverage(),{},lambda sym,e,t:p[{'balance-sheet':'balance','cash-flow':'cashflow','income-statement':'income'}[e]],NOW)
  r=s['stocks'][ROW['listing_symbol']];r['parserVersion']='annual-risk-parser-v2';del r['annual']['fields']['revenue']
  s=run({'kandidaten':[ROW]},coverage(),s,lambda *a:self.fail('kein Abruf'),NOW)
  self.assertEqual(s['stocks'][ROW['listing_symbol']]['annual']['fields']['revenue'],50)
if __name__=='__main__':unittest.main()
