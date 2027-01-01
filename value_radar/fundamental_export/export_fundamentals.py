"""Dated supplemental observations. No calculated fair values, no credentials in output."""
import argparse, datetime as dt, json, math, os, pathlib, re, subprocess, sys, time, urllib.request
from share_basis_rule import ordinary_basis,basis_nachtragen
from listing_identity import listing_matches,SUFFIXES
from reference_data import fetch_ecb,fetch_sec_listings
from queue_policy import order_rows, due, failed as queue_failed, annual_supply_status
from operating_lease import operating_lease
import cash_edinet as CASH_EDINET
from eps_zweitquelle import edinet_einsetzen,roic_einsetzen,roic_zeilen,gewinn_edinet_einsetzen,EDINET_DATEI
import schulden as SCHULDEN
import eps_pruefung as EPS_PRUEFUNG
import split_basis as SPLIT_BASIS
import split_markt as SPLIT_MARKT
import ezb_jahreskurs as EZB_JAHRESKURS
import eps_edinet_jahr as EPS_EDINET_JAHR
import eps_zweitquelle as EPS_ZWEIT
import yahoo_diagnose as YAHOO_DIAGNOSE
import yahoo_bestaetigung as YAHOO_BESTAETIGUNG
import roic_quartale as ROIC_QUARTALE
import aktien_einheit as AKTIEN_EINHEIT
import roic_abschluss as ROIC_ABSCHLUSS
import roic_quartal_guv as ROIC_QUARTAL_GUV
import eps_bericht as EPS_BERICHT
import geschaeftsjahr_ersatz as GESCHAEFTSJAHR_ERSATZ
import buchwert_bericht as BUCHWERT_BERICHT
import substanzwert_bericht as SUBSTANZWERT_BERICHT
import jahr_bericht as JAHR_BERICHT
import umbau_meldung as UMBAU_MELDUNG
import cik_vorgaenger as CIK_VORGAENGER
import jahrestausch as JAHRESTAUSCH
import umsatz_roic as UMSATZ_ROIC
import jahresreihe_ersatz as JAHRESREIHE_ERSATZ
import eigenkapital_bericht as EIGENKAPITAL_BERICHT
import stammkapital as STAMMKAPITAL
UTC=dt.timezone.utc
def stamp(): return dt.datetime.now(UTC).isoformat()
def number(x):
 try:
  n=float(x)
  return n if math.isfinite(n) and not isinstance(x,bool) else None
 except (TypeError,ValueError): return None
def save(path,data):
 path.parent.mkdir(parents=True,exist_ok=True)
 tmp=path.with_suffix('.tmp'); tmp.write_text(json.dumps(data,ensure_ascii=False,allow_nan=False),encoding='utf-8'); tmp.replace(path)
def preserve_annual(data,old):
 # Seit 16.12.2026 (stichtag_5253_v1): mit der Toleranz des Periodenabgleichs, sonst verdrängte der alte Yahoo-Block (Monatsende)
 # den neuen SEC-Block desselben 52/53-Wochen-Jahres (Stichtag einige Tage davor).
 if old and old.get('annual') and (not data.get('annual') or stichtag_aelter(data['annual']['end'],old['annual']['end'])):
  data['annual']=old['annual'];data['annual_retrieved_at']=old.get('annual_retrieved_at',old['retrieved_at']);data['issues'].append('Retained prior annual block; refresh did not provide newer statements')
 else:
  data['annual_retrieved_at']=data['retrieved_at']
  # A partial response must not erase recently verified fields for the same
  # fiscal period. Matching anchors are still mandatory; ages are not reset.
  if old and old.get('annual') and data.get('annual'):
   observed=old.get('annual_retrieved_at',old.get('retrieved_at'))
   try:
    age=dt.datetime.fromisoformat(data['retrieved_at'].replace('Z','+00:00'))-dt.datetime.fromisoformat(observed.replace('Z','+00:00'))
    if dt.timedelta(0)<=age<=dt.timedelta(days=7):
     secondary=json.loads(json.dumps(old['annual']))
     for key in secondary.get('fields',{}):
      secondary.setdefault('field_sources',{}).setdefault(key,{})['retrieved_at']=old['annual'].get('field_sources',{}).get(key,{}).get('retrieved_at',observed)
     # Reject expired retained fields independently of the enclosing response.
     for key,source in secondary.get('field_sources',{}).items():
      try:
       field_age=dt.datetime.fromisoformat(data['retrieved_at'].replace('Z','+00:00'))-dt.datetime.fromisoformat(source['retrieved_at'].replace('Z','+00:00'))
       if (not dt.timedelta(0)<=field_age<=dt.timedelta(days=7)
           or source.get('end',secondary['end'])!=secondary['end']
           or source.get('currency',secondary['currency'])!=secondary['currency']):secondary['fields'].pop(key,None)
      except (ValueError,TypeError,KeyError):secondary['fields'].pop(key,None)
     data['annual']=enrich_matching_annual(data['annual'],secondary)
     diagnostics=data.get('annual_diagnostics')
     if diagnostics and diagnostics.get('selected_annual_end')==data['annual']['end']:
      diagnostics['missing_fields']=[k for k in ('eps_trailing','total_debt','cash','operating_cashflow','capex') if number(data['annual']['fields'].get(k)) is None]
      diagnostics['state']='partial' if diagnostics['missing_fields'] else 'available'
   except (ValueError,TypeError,AttributeError):pass
 return data
# EPS halten (eps_frueherer_abruf_v1, seit 03.12.2026, Entscheidung des Nutzers): Yahoo liefert seit dem 01.12.2026 für Titel
# außerhalb der USA kein verwässertes EPS und keine verwässerte Aktienzahl im Jahresabschluss mehr (825 Abschlüsse). Ohne EPS
# war die Prognose-EPS nicht prüfbar, die KGV-Methoden fielen weg (Henkel FV 67,84 -> 175,85 EUR). Übernommen wird der Wert
# desselben Abschlusses aus dem letzten Abruf mit Wert (vorige Datei, sonst die einmalige Wiederherstellung vom Stand
# 01.12.2026), nur bei gleichem Stichtag, gleicher Währung, gleichem Jahresgewinn (0,1 %) und ohne Split seit jenem Abruf.
# Kein 7-Tage-Limit: ein berichteter Jahreswert ändert sich nicht; er gilt, bis ein neuerer Abschluss kommt. Gekennzeichnet mit
# ursprünglichem Abrufzeitpunkt und Herkunft. Ein Wert, den der Anbieter wieder liefert, hat immer Vorrang.
EPS_HALTEN_METHODE='eps_frueherer_abruf_v1'
EPS_WIEDERHERSTELLUNG=pathlib.Path(__file__).with_name('eps_wiederherstellung_2026-12-01.json')
_EPS_WH=None
def _eps_wiederherstellung():
 global _EPS_WH
 if _EPS_WH is None:
  try:d=json.loads(EPS_WIEDERHERSTELLUNG.read_text(encoding='utf-8'));_EPS_WH=d.get('titel',{}) if d.get('method')=='eps_wiederherstellung_v1' else {}
  except (OSError,ValueError):_EPS_WH={}
 return _EPS_WH
_EDINET=None
def _edinet_doc():
 global _EDINET
 if _EDINET is None:
  try:_EDINET=json.loads(EDINET_DATEI.read_text(encoding='utf-8'))
  except (OSError,ValueError):_EDINET={}
 return _EDINET
def eps_halten(data,old,wiederherstellung=None):
 a=data.get('annual')
 if not a or number(a.get('fields',{}).get('eps_trailing')) is not None:return data
 f=a['fields'];kandidaten=[]
 oa=(old or {}).get('annual')
 if isinstance(oa,dict) and number(oa.get('fields',{}).get('eps_trailing')) is not None:
  q=(oa.get('field_sources') or {}).get('eps_trailing') or {}
  gehalten=q.get('derivation')==EPS_HALTEN_METHODE
  kandidaten.append({'end':oa.get('end'),'currency':oa.get('currency'),'net_income':oa['fields'].get('net_income'),'eps_trailing':oa['fields']['eps_trailing'],
   'weighted_shares':oa['fields'].get('weighted_shares'),'retrieved_at':q.get('retrieved_at') if gehalten else (q.get('retrieved_at') or old.get('annual_retrieved_at') or old.get('retrieved_at')),
   'source':q.get('source',oa.get('source')) if gehalten else oa.get('source'),'source_url':q.get('source_url',oa.get('source_url')) if gehalten else oa.get('source_url'),
   'herkunft':q.get('herkunft','vorheriger Abruf') if gehalten else 'vorheriger Abruf'})
 w=(_eps_wiederherstellung() if wiederherstellung is None else wiederherstellung).get(data.get('symbol'))
 if isinstance(w,dict):kandidaten.append({**w,'herkunft':f"Wiederherstellung aus Daten-Commit {w.get('commit')}"})
 for c in kandidaten:
  try:
   if c.get('end')!=a.get('end') or c.get('currency')!=a.get('currency'):continue
   x,y=number(c.get('net_income')),number(f.get('net_income'))
   if x is None or y is None or abs(x-y)>max(abs(x),abs(y),1)*0.001:continue
   eps=number(c.get('eps_trailing'))
   if eps is None or not isinstance(c.get('retrieved_at'),str):continue
   abruf=c['retrieved_at'][:10]
   if any(isinstance(s,dict) and str(s.get('date',''))>abruf for s in (data.get('splits') or [])):continue
  except (TypeError,ValueError):continue
  quelle={'derivation':EPS_HALTEN_METHODE,'source':c.get('source'),'source_url':c.get('source_url'),'end':a['end'],'currency':a.get('currency'),'retrieved_at':c['retrieved_at'],
          'herkunft':c['herkunft'],'matched_fields':['net_income'],'grund':'Anbieter liefert das verwässerte EPS seit 01.12.2026 nicht mehr; Wert desselben Abschlusses aus einem früheren Abruf'}
  f['eps_trailing']=eps;a.setdefault('field_sources',{})['eps_trailing']=quelle
  if number(f.get('weighted_shares')) is None and number(c.get('weighted_shares')):f['weighted_shares']=c['weighted_shares'];a['field_sources']['weighted_shares']=dict(quelle)
  a['missing_fields']=[k for k in ('eps_trailing','total_debt','operating_cashflow','capex') if f.get(k) is None]
  data['issues']=[i for i in data.get('issues',[]) if 'diluted EPS missing' not in i]+[f"Verwässertes EPS aus früherem Abruf ({c['retrieved_at'][:10]}, {c['herkunft']}); Anbieter liefert es nicht mehr"]
  d=data.get('annual_diagnostics')
  if d and d.get('selected_annual_end')==a['end']:
   d['missing_fields']=[k for k in d.get('missing_fields',[]) if k!='eps_trailing'];d['state']='partial' if d['missing_fields'] else 'available'
  break
 return data
def yahoo_symbol(row):
 symbol=row.get('listing_symbol') or row.get('ticker','')
 if not re.fullmatch(r'[A-Za-z0-9:._^-]+',symbol): raise ValueError('invalid symbol')
 if ':' not in symbol: return symbol
 ex,t=symbol.split(':',1)
 suffix={'NASDAQ':'','NYSE':'','AMEX':'','XETR':'.DE','ETR':'.DE','FRA':'.F','TSE':'.T','TYO':'.T','JPX':'.T','HKEX':'.HK','HKG':'.HK','LSE':'.L','EPA':'.PA','AMS':'.AS','MIL':'.MI','SIX':'.SW','STO':'.ST','TSX':'.TO','ASX':'.AX','OTC':'','BME':'.MC','OSL':'.OL','HEL':'.HE','CPH':'.CO','GPW':'.WA','VIE':'.VI','ATHEX':'.AT','SET':'.BK','MYX':'.KL','ISE':'.IR','DUB':'.IR'}
 if ex=='EURONEXT':
  original=str(row.get('ticker',''))
  if original.rsplit('.',1)[0]==t and original.endswith(('.PA','.AS','.BR','.LS','.IR')): return original
  raise ValueError('ambiguous Euronext venue; original exchange suffix required')
 if ex not in suffix: raise ValueError('unsupported exchange mapping')
 # London commonly publishes RR., NG., etc.; Yahoo uses RR.L, not RR..L.
 if ex=='LSE':t=t.rstrip('.')
 # Nordische Aktiengattungen: STO:ATCO_A / CPH:NOVO_B heissen bei Yahoo ATCO-A.ST / NOVO-B.CO.
 # Seit 23.12.2026 auch die Laenderlinie HEL:NDA_FI -> NDA-FI.HE (P54, eigener Fehler: Nordea fand seit 12.11. keine Datei).
 if ex in ('STO','CPH','HEL'):t=re.sub(r'[_ ]([A-Z]|FI)$' if ex=='HEL' else r'[_ ]([A-Z])$',r'-\1',t)
 # Hongkong (hongkong_kuerzel_v1, seit 02.01.2027, P133, eigener Fehler): Yahoo schreibt mindestens vier Ziffern, HKEX:700 -> 0700.HK.
 if ex in ('HKEX','HKG'):
  if not t.isdigit(): raise ValueError('invalid Hong Kong code')
  t=t.lstrip('0').zfill(4)
 return t.replace('.','-') if ex in ('NASDAQ','NYSE','AMEX','OTC') else t+suffix[ex]

def corrected_london_retry(row,failure):
 symbol=str(row.get('listing_symbol') or row.get('ticker') or '')
 try:mapped=yahoo_symbol(row)
 except ValueError:return False
 # Sofort neu versuchen, wenn sich die Yahoo-Zuordnung seit dem Fehlschlag geaendert hat (z. B. LSE RR..L -> RR.L,
 # nordische Gattungen ATCO_A.ST -> ATCO-A.ST). Aeltere LSE-Fehlschlaege ohne gespeicherte Zuordnung gelten als geaendert.
 if not failure or failure.get('reason') not in ('mapping','provider_or_identity'):return False
 if failure.get('mapped_symbol') is not None:return failure['mapped_symbol']!=mapped
 return symbol.startswith('LSE:') and symbol.endswith('.')
FIELDS={'revenue':'Total Revenue','net_income':'Net Income','eps_trailing':'Diluted EPS','gross_profit':'Gross Profit','ebit':'Operating Income','ebitda':'EBITDA','weighted_shares':'Diluted Average Shares','operating_cashflow':'Operating Cash Flow','capex':'Capital Expenditure','total_debt':'Total Debt','cash':'Cash And Cash Equivalents','total_assets':'Total Assets','equity':'Stockholders Equity','total_liabilities':'Total Liabilities Net Minority Interest','interest_expense':'Interest Expense','net_interest_income':'Net Interest Income'}
def yahoo_annual(frames,info,now=None):
 now=now or dt.datetime.now(UTC).date()
 inc=frames.get('income',{}); candidates=sorted(inc,reverse=True)
 for date in candidates:
  end=dt.date.fromisoformat(date[:10]); age=(now-end).days
  if not 0<=age<=460: continue
  latest=info.get('lastFiscalYearEnd')
  if latest and dt.datetime.fromtimestamp(latest,UTC).date()>end+dt.timedelta(days=35): continue
  # Read each metric from its own statement; a null on another table must
  # never overwrite a reported value. Only the exact fiscal date is used.
  balance=frames.get('balance',{}).get(date,{})
  cashflow=frames.get('cashflow',{}).get(date,{})
  fields={k:number((balance if k in ('total_debt','cash','total_assets','equity','total_liabilities') else cashflow if k in ('operating_cashflow','capex') else inc[date]).get(v)) for k,v in FIELDS.items()}
  source_url='https://finance.yahoo.com/quote/'+info['symbol']+'/financials/'
  field_sources={}
  def reported_alias(key,table,name):
   if fields[key] is not None:return
   value=number(table.get(name))
   if value is None:return
   # Both fields are provider-reported totals, not inferred from FCF or net
   # investing cash flow. Preserve the exact provider label as provenance.
   if key=='capex' and value>0:return
   fields[key]=value
   field_sources[key]={'source':'Yahoo annual statements','source_url':source_url,'end':str(end),'currency':info.get('financialCurrency'),'derivation':'reported_alternative_label','provider_field':name}
  reported_alias('operating_cashflow',cashflow,'Cash Flowsfromusedin Operating Activities Direct')
  reported_alias('capex',cashflow,'Capital Expenditure Reported')
  def component_sum(key,table,names,negative=False):
   if fields[key] is not None: return
   values=[number(table.get(name)) for name in names]
   if any(v is None or (v>0 if negative else v<0) for v in values): return
   fields[key]=sum(values)
   field_sources[key]={'source':'Yahoo annual statements','source_url':source_url,'end':str(end),'currency':info.get('financialCurrency'),'derivation':'sum_of_reported_components','components':dict(zip(names,values))}
  # Both maturities include leases: never mix lease-inclusive and exclusive
  # components or replace an unreported maturity with zero.
  component_sum('total_debt',balance,['Current Debt And Capital Lease Obligation','Long Term Debt And Capital Lease Obligation'])
  # Gross purchases only; net investment cash flow includes disposals and
  # acquisitions and is not a substitute for capital expenditure.
  component_sum('capex',cashflow,['Purchase Of PPE','Purchase Of Intangibles'],negative=True)
  if fields['revenue'] is None or fields['revenue']<=0: continue
  prior=next((inc[d] for d in candidates if 330<=(end-dt.date.fromisoformat(d[:10])).days<=400),None)
  prior_rev=number((prior or {}).get('Total Revenue'))
  if prior_rev and prior_rev>0: fields['revenue_growth']=fields['revenue']/prior_rev-1
  return {'end':str(end),'period_type':'annual','currency':info.get('financialCurrency'),'source':'Yahoo annual statements','source_url':source_url,'published_at':None,'field_sources':field_sources,'missing_fields':[k for k in ('eps_trailing','total_debt','operating_cashflow','capex') if fields.get(k) is None],'fields':fields}
 return None
CASH_HISTORY_METHOD='yahoo_annual_cash_history_v1'
def yahoo_cash_history(frames,info,years=5):
 """Mehrjaehrige Cashflow-Historie fuer die Cash-Conversion (Ersatz, wenn ROIC keine drei vollstaendigen Jahre hat;
 Entscheidung des Nutzers 16.11.2026). Je Geschaeftsjahr nur mit operativem Cashflow, Investitionen (gemeldete Summe oder
 Sachanlagen + Immaterielle; nie Netto-Investitions-Cashflow) und Jahresueberschuss desselben Datums. Investitionen als
 positive Ausgabe. Keine Rechnung hier: die App rechnet und prueft (cash-conversion.ts)."""
 inc,cf=frames.get('income',{}),frames.get('cashflow',{});out=[]
 for date in sorted(set(inc)&set(cf),reverse=True)[:years]:
  c,i=cf.get(date,{}),inc.get(date,{})
  ocf=number(c.get('Operating Cash Flow'));ni=number(i.get('Net Income'))
  capex=number(c.get('Capital Expenditure'));how='reported_total'
  if capex is None:
   capex=number(c.get('Capital Expenditure Reported'));how='reported_alternative_label'
  if capex is None:
   parts=[number(c.get(k)) for k in ('Purchase Of PPE','Purchase Of Intangibles')]
   if all(v is not None and v<=0 for v in parts):capex=sum(parts);how='sum_of_reported_components'
  if ocf is None or ni is None or capex is None or capex>0:continue
  out.append({'end':date[:10],'currency':info.get('financialCurrency'),'fields':{'operating_cashflow':ocf,'capex':-capex,'net_income':ni},'capex_derivation':how})
 return {'method':CASH_HISTORY_METHOD,'source':'Yahoo annual statements','source_url':'https://finance.yahoo.com/quote/'+str(info.get('symbol'))+'/cash-flow/','annuals':sorted(out,key=lambda a:a['end'])}
# Kennzahlen je Aktie und Geschäftsjahr (seit 26.11.2026, Wunsch des Nutzers): Gewinn je Aktie, Gewinn, Eigenkapital,
# Aktienzahl und gezahlte Dividenden aus den Yahoo-Jahresabschlüssen, dazu der unbereinigte Schlusskurs am letzten
# Handelstag bis zum Stichtag und die Dividenden je Aktie im Geschäftsjahr (Kurswährung). Keine Rechnung hier: KGV, KBV,
# Graham-Zahl, Rendite und Wachstum rechnet und prüft die App (kennzahlen-je-aktie.ts). Fehlende Felder bleiben None.
PER_SHARE_METHOD='yahoo_annual_per_share_v1'
# Dividenden seit dem letzten Abschluss (dividende_laufend_v1, seit 31.12.2026, P119, Wunsch des Nutzers): Summe der Ausschüttungen
# je Aktie nach dem letzten Stichtag, höchstens ein Jahr. Nur tatsächlich gezahlte Beträge laut Kurshistorie (Ex-Tag), keine Prognose.
DIVIDENDE_LAUFEND_METHOD='dividende_laufend_v1'
def dividende_laufend(ende,kurse,waehrung):
 if not ende or not kurse or not waehrung:return None
 grenze=(dt.date.fromisoformat(ende)+dt.timedelta(days=365)).isoformat();bis=min(kurse[-1][0],grenze)
 if bis<=ende:return None
 z=[k[2] for k in kurse if ende<k[0]<=bis and number(k[2]) is not None and k[2]>0]
 return {'method':DIVIDENDE_LAUFEND_METHOD,'nach':ende,'bis':bis,'dividende_je_aktie':round(sum(z),6),'zahlungen':len(z),'waehrung':waehrung}
def kennzahlen_jahre(frames,info,kurse,years=4):
 """kurse: Liste (datum 'YYYY-MM-DD', schluss, dividende) aufsteigend, unbereinigt, Kurswährung."""
 inc,bal,cf=frames.get('income',{}),frames.get('balance',{}),frames.get('cashflow',{});out=[]
 for date in sorted(inc,reverse=True)[:years]:
  end=date[:10];i,b,c=inc.get(date,{}),bal.get(date,{}),cf.get(date,{})
  try:e=dt.date.fromisoformat(end)
  except ValueError:continue
  bis=[k for k in kurse if k[0]<=end]
  preis=bis[-1] if bis and (e-dt.date.fromisoformat(bis[-1][0])).days<=7 else None
  start=(e-dt.timedelta(days=365)).isoformat()
  div=[k[2] for k in kurse if start<k[0]<=end and number(k[2]) is not None and k[2]>0]
  paid=number(c.get('Cash Dividends Paid'))
  out.append({'end':end,'currency':info.get('financialCurrency'),
   'fields':{'eps_diluted':number(i.get('Diluted EPS')),'net_income':number(i.get('Net Income')),'equity':number(b.get('Stockholders Equity')),
    'shares':number(b.get('Ordinary Shares Number')) or number(b.get('Share Issued')),'dividends_paid':abs(paid) if paid is not None else None},
   'kurs':{'datum':preis[0] if preis else None,'schluss':number(preis[1]) if preis else None,'dividende_je_aktie':round(sum(div),6) if kurse else None,'waehrung':info.get('currency')}})
 return {'method':PER_SHARE_METHOD,'source':'Yahoo annual statements und Kurshistorie','source_url':'https://finance.yahoo.com/quote/'+str(info.get('symbol'))+'/financials/','jahre':sorted(out,key=lambda x:x['end']),
  'laufend':dividende_laufend(max((x['end'] for x in out),default=None),kurse,info.get('currency'))}
# Archiv der Kennzahlen je Aktie (seit 26.11.2026, Entscheidung des Nutzers): Yahoo liefert nur die letzten vier
# Geschäftsjahre; mit jedem neuen Jahr fiele das älteste weg. Jahre aus der bisherigen Datei, die Yahoo nicht mehr liefert,
# bleiben erhalten und tragen herkunft 'archiv' mit dem Datum der letzten Lieferung. Es wird nie gelöscht. Liefert Yahoo
# einen Stichtag erneut, gilt der neue Wert. Übernommen wird nur bei gleicher Notierung (symbol, yahoo_symbol) und
# gleicher Methode; ein archiviertes Jahr wird nie mit einem gelieferten vermischt.
PER_SHARE_ARCHIVE_METHOD='per_share_archive_v1'
# Ältere Geschäftsjahre aus SEC companyfacts (seit 27.11.2026, Entscheidung des Nutzers): nur US-GAAP-10-K, Abschluss und
# Notierung in USD. Je Stichtag gilt die zuletzt eingereichte Zahl (Anpassungen späterer 10-K). Gewinn je Aktie und Aktienzahl
# werden mit allen Yahoo-Splits nach dem Einreichungsdatum auf die heutige Aktienbasis gebracht, damit sie zum
# split-bereinigten Yahoo-Kurs passen (KGV und KBV hängen davon nicht ab, die Reihe des Gewinns je Aktie schon).
# Abgleich Pflicht: In mindestens SEC_PS_MIN_ABGLEICH Jahren, die auch Yahoo liefert, darf der Gewinn je Aktie höchstens
# SEC_PS_TOLERANZ abweichen; zu abweichenden Jahren siehe ps_abgleich. SEC ergänzt nur Jahre vor dem ältesten Yahoo-Jahr.
SEC_PER_SHARE_METHOD='sec_annual_per_share_v1'
SEC_PS_TOLERANZ=0.02
SEC_PS_MIN_ABGLEICH=1
SEC_PS_MAX_JAHRE=20
SEC_PS_TAGS={'eps_diluted':('EarningsPerShareDiluted','USD/shares',True),'net_income':('NetIncomeLoss','USD',True),
 'equity':('StockholdersEquity','USD',False),'shares':('CommonStockSharesOutstanding','shares',False)}
# Abgleich je Jahr statt Alles-oder-nichts (jahr_stimmig_v1, seit 29.12.2026, P98, Entscheidung des Nutzers). Vorher verwarf ein
# einziges abweichendes Yahoo-Jahr alle Behördenjahre (40 SEC-, 21 EDINET-Titel), auch wenn der Yahoo-Wert der falsche war.
# Ein abweichendes Jahr blockiert nicht mehr, wenn es erklärt ist:
# - 'klein': höchstens PS_ABWEICHUNG_MAX (Neufassung, fortgeführtes Geschäft, Abspaltung), oder
# - 'gewinn': der Yahoo-Wert widerspricht Gewinn ÷ Aktien (Faktor PS_STIMMIG_FAKTOR oder Vorzeichen), der Behördenwert trifft ihn
#   (PS_BELEG_MIN bis PS_BELEG_MAX).
# Alles andere kann eine andere Aktienbasis sein (Honeywell, DuPont) und verwirft den Block wie bisher. Nötig bleibt mindestens
# ein Jahr mit höchstens SEC_PS_TOLERANZ Abweichung oder ein über den Gewinn belegtes Jahr. Nur gleiche Jahre stehen in je_jahr,
# die übrigen getrennt in 'abweichend'.
PS_STIMMIG_METHODE='jahr_stimmig_v1'
# Abspaltungen (abspaltung_stichtag_v1, seit 29.12.2026, P98, eigener Fehler): Yahoo führt sie als Split und bereinigt auch die Kurse
# (eBay/PayPal 2,376). Ein 10-K rechnet Gewinn je Aktie und Aktienzahl nur bei echten Splits zurück, nie bei Abspaltungen. Ihr Faktor
# gilt deshalb für jeden Stichtag davor, egal wann eingereicht wurde. Vorher fehlte er, wenn die letzte Einreichung nach der
# Abspaltung lag (eBay 2013: EPS 2,18 statt 0,92 $, KGV 10,6 statt 25). Echt ist ein Split bei ganzzahligem Verhältnis (auch
# Zusammenlegung) oder einem üblichen Bruch; kleine Aktiendividenden (bis 1,1) zählen dazu.
ABSPALTUNG_METHODE='abspaltung_stichtag_v1'
SPLIT_BRUECHE=(1.5,2.5,1.25,1.2,4/3,5/3,1.1,1.05,1.04,1.03,1.02,1.01,1.005)
def echter_split(r):
 x=max(r,1/r)
 return (x>=1.99 and abs(x-round(x))<=0.002*x) or any(abs(x/b-1)<=0.0002 for b in SPLIT_BRUECHE)
def split_zurueckgerechnet(facts,datum,r):
 """Krummes Verhältnis: Hat der 10-K es zurückgerechnet (Willis Towers Watson 0,3775) oder nicht (Abspaltung)? Entscheidend sind Stichtage, die
 vor und nach dem Datum gemeldet wurden: Liegt EPS vorher ÷ EPS nachher näher am Verhältnis als an 1, war es ein echter Split. Median über die
 Stichtage; ohne solche Stichtage gilt das Verhältnis als Abspaltung."""
 import math
 vor,nach={},{}
 for f in facts.get('EarningsPerShareDiluted',{}).get('units',{}).get('USD/shares',[]):
  try:
   if f.get('form') not in ('10-K','10-K/A') or not 330<=(dt.date.fromisoformat(f['end'])-dt.date.fromisoformat(f['start'])).days<=400:continue
   gemeldet=dt.date.fromisoformat(f['filed']);v=number(f.get('val'))
   if not v or dt.date.fromisoformat(f['end'])>=datum:continue
  except (KeyError,ValueError,TypeError):continue
  ziel=nach if gemeldet>datum else vor
  if f['end'] not in ziel or (gemeldet>ziel[f['end']][0]) == (ziel is vor):ziel[f['end']]=(gemeldet,v)
 q=sorted(math.log(vor[e][1]/nach[e][1]) for e in vor if e in nach and vor[e][1]/nach[e][1]>0)
 if not q:return False
 m=q[len(q)//2];return abs(m-math.log(r))<abs(m)
PS_ABWEICHUNG_MAX=0.25
PS_STIMMIG_FAKTOR=1.6
PS_BELEG_MIN,PS_BELEG_MAX=0.8,1.25
def ps_abgleich(vergleich,yahoo_jahre,quelle):
 """(abgleich, grund). vergleich: [(Stichtag, Abweichung, Behördenwert, Yahoo-Wert)]."""
 yj={j['end']:j.get('fields') or {} for j in yahoo_jahre if isinstance(j.get('end'),str)}
 gleich=[v for v in vergleich if v[1]<=SEC_PS_TOLERANZ];ab={};belegt=0
 for v in vergleich:
  if v[1]<=SEC_PS_TOLERANZ:continue
  e,d,wert,y=v;fl=yj.get(e.isoformat()) or {};ni,sh=number(fl.get('net_income')),number(fl.get('shares'))
  je=ni/sh if ni and sh and sh>0 else None
  if je and not 1/PS_STIMMIG_FAKTOR<=y/je<=PS_STIMMIG_FAKTOR and PS_BELEG_MIN<=wert/je<=PS_BELEG_MAX:grund='gewinn';belegt+=1
  elif d<=PS_ABWEICHUNG_MAX:grund='klein'
  else:return None,f'Gewinn je Aktie GJ {e.year} weicht ab ({quelle} {wert:.4g}, Yahoo {y:.4g})'
  ab[e.isoformat()]={'wert':round(wert,6),'yahoo':y,'grund':grund}
 if len(gleich)<SEC_PS_MIN_ABGLEICH and not belegt:
  if ab:e,_,wert,y=vergleich[0];return None,f'Gewinn je Aktie GJ {e.year} weicht ab ({quelle} {wert:.4g}, Yahoo {y:.4g})'
  return None,'Kein Geschäftsjahr zum Abgleich mit Yahoo'
 out={'jahre':len(gleich),'max_abweichung':round(max((v[1] for v in gleich),default=0.0),6),'je_jahr':{e.isoformat():round(w,6) for e,_,w,_ in gleich}}
 if ab:out.update({'method':PS_STIMMIG_METHODE,'gewinn_belegt':belegt,'abweichend':ab})
 return out,None
# Yahoo-Jahre vor einer Abspaltung (abspaltung_yahoo_v1, seit 29.12.2026, P100, Entscheidung des Nutzers „alles umrechnen“): Yahoo bereinigt den
# Kurs, nicht aber EPS und Aktienzahl; KGV und KBV sind dadurch um den Faktor zu niedrig (17 US-Titel, 46 Jahre). Die Rohwerte bleiben
# unverändert, das Jahr bekommt einen Faktor, den die App nachrechnet und anwendet. Beleg ist der SEC-Wert auf Kursbasis: Yahoo-EPS ÷ SEC-EPS
# muss auf SEC_PS_TOLERANZ den Faktor treffen und besser passen als ohne Faktor; fehlt das Yahoo-EPS, muss SEC-EPS × Faktor den Gewinn ÷ Aktien treffen (ABSPALTUNG_GEWINN)
# und besser als ohne Faktor. Ein Beleg gilt auch für frühere und spätere Jahre, die keine weitere krumme Bereinigung haben.
# Zusammenlegung im selben Schritt (Honeywell 2:1, Yahoo nennt nur das Produkt): ganzzahliges Vielfaches, nur mit zwei Belegjahren.
ABSPALTUNG_YAHOO='abspaltung_yahoo_v1'
ABSPALTUNG_MIN=0.005
ABSPALTUNG_GEWINN=0.10
ABSPALTUNG_VIELFACHE=(2,3,4,5,8,10,1/2,1/3,1/4,1/5,1/8,1/10)
def abspaltung_kennzeichnen(yahoo_jahre,krumm,sec_wert):
 """Setzt j['abspaltung'] in belegten Yahoo-Jahren. krumm: [(Datum, Verhältnis)] ohne echte Splits; sec_wert(Stichtag) → EPS auf Kursbasis."""
 zeilen=[]
 for j in yahoo_jahre:
  j.pop('abspaltung',None)
  try:end=dt.date.fromisoformat(j['end'])
  except (KeyError,TypeError,ValueError):continue
  liste=[(d,r) for d,r in krumm if d>end];f=1.0
  for _,r in liste:f*=r
  if liste and abs(f-1)>ABSPALTUNG_MIN:zeilen.append((j,end,liste,f,sec_wert(end)))
 def beleg(z,k):
  j,_,_,f,s=z;fl=j.get('fields') or {};y,ni,sh=(number(fl.get(x)) for x in ('eps_diluted','net_income','shares'));f*=k
  if not s:return None
  if y is not None:return {'ende':j['end'],'sec':round(s,6),'yahoo':y,'faktor':round(f,6),'art':'eps'} if abs(s*f-y)<=SEC_PS_TOLERANZ*max(abs(s*f),abs(y),0.01) and abs(s*f-y)<abs(s-y) else None
  if k!=1 or not ni or not sh or sh<=0:return None
  mit,ohne=abs(s*f*sh/ni-1),abs(s*sh/ni-1)
  return {'ende':j['end'],'sec':round(s,6),'gewinn_je_aktie':round(ni/sh,6),'faktor':round(f,6),'art':'gewinn'} if mit<=ABSPALTUNG_GEWINN and mit<ohne else None
 for k in (1,)+ABSPALTUNG_VIELFACHE:
  belege=[(z,b) for z in zeilen for b in [beleg(z,k)] if b]
  if len(belege)>=(1 if k==1 else 2):break
 else:return
 for j,end,liste,f,_ in zeilen:
  # Eigenes Jahr zuerst, sonst das nächste Jahr, dessen Beleg alle krummen Bereinigungen dieses Jahres umfasst.
  pass_=[(abs((z[1]-end).days),b) for z,b in belege if set(liste)<=set(z[2])]
  if not pass_:continue
  j['abspaltung']={'method':ABSPALTUNG_YAHOO,'faktor':round(f*k,6),'zusammenlegung':k,'splits':[{'date':d.isoformat(),'ratio':r} for d,r in liste],'beleg':min(pass_,key=lambda x:x[0])[1]}
def _sec_fakten(facts,tag,unit,dauer):
 """{stichtag: fakt} je Stichtag die zuletzt eingereichte 10-K-Zahl; Flussgrößen nur mit Jahresdauer."""
 out={}
 for f in facts.get(tag,{}).get('units',{}).get(unit,[]):
  try:
   if f.get('form') not in ('10-K','10-K/A'):continue
   end=dt.date.fromisoformat(f['end']);filed=dt.date.fromisoformat(f['filed']);v=number(f.get('val'))
   if v is None or not re.fullmatch(r'\d{10}-\d{2}-\d{6}',str(f.get('accn',''))):continue
   if dauer and not 330<=(end-dt.date.fromisoformat(f['start'])).days<=400:continue
  except (KeyError,ValueError,TypeError):continue
  alt=out.get(end)
  if alt is None or filed>alt['filed']:out[end]={'val':v,'filed':filed,'accn':f['accn'],'form':f['form']}
 return out
def sec_jahre_je_aktie(data,cik,kurse,splits,yahoo_jahre,info,sha,stand,heute=None):
 """(jahre, block, grund): SEC-Jahre vor dem ältesten Yahoo-Jahr oder Grund, warum keine."""
 heute=heute or dt.datetime.now(UTC).date()
 if str(data.get('cik','')).lstrip('0')!=str(cik).lstrip('0'):return [],None,'SEC-Identität (CIK) abweichend'
 if info.get('financialCurrency')!='USD' or info.get('currency')!='USD':return [],None,'Abschluss oder Notierung nicht in USD'
 facts=data.get('facts',{}).get('us-gaap',{})
 f={k:_sec_fakten(facts,tag,unit,dauer) for k,(tag,unit,dauer) in SEC_PS_TAGS.items()}
 sp=[(dt.date.fromisoformat(s['date']),s['ratio']) for s in splits if number(s.get('ratio')) and s['ratio']>0]
 # Echte Splits nach Einreichung, Abspaltungen nach Stichtag. Der Abgleich bleibt auf der Basis der Yahoo-Rohwerte (mal belegtem Faktor).
 umgerechnet={(d,r) for d,r in sp if echter_split(r) or split_zurueckgerechnet(facts,d,r)}
 def faktor_jahr(end,filed):
  x=1.0
  for d,r in sp:
   if d>(filed if (d,r) in umgerechnet else end):x*=r
  return x
 def eps_adj(end):
  e=f['eps_diluted'].get(end);return (e['val']/faktor_jahr(end,e['filed']),e) if e else (None,None)
 def sec_am(end):
  nah=[e for e in f['eps_diluted'] if abs((e-end).days)<=7]
  return eps_adj(min(nah,key=lambda e:abs((e-end).days)))[0] if nah else None
 abspaltung_kennzeichnen(yahoo_jahre,[x for x in sp if x not in umgerechnet],sec_am)
 # Abgleich mit Yahoo
 yj={dt.date.fromisoformat(j['end']):j for j in yahoo_jahre if isinstance(j.get('end'),str)}
 vergleich=[]
 for end,j in yj.items():
  # Stichtage dürfen bis 7 Tage abweichen (52/53-Wochen-Jahre: Yahoo 31.01., SEC 29.01.).
  y=number((j.get('fields') or {}).get('eps_diluted'));s=sec_am(end)
  if y is None or s is None:continue
  s*=(j.get('abspaltung') or {}).get('faktor',1)
  ab=abs(s-y)/max(abs(s),abs(y),0.01);vergleich.append((end,ab,s,y))
 abgleich,grund=ps_abgleich(vergleich,yahoo_jahre,'SEC')
 if grund:return [],None,grund
 # SEC-Wert für Yahoo-Jahre ohne EPS (eps_sec_fehlend_v1, seit 01.01.2027, P109: Clorox, ResMed GJ 2025): nur ohne Abspaltungsfaktor und
 # wenn EPS × Aktienzahl den Gewinn auf 10 % trifft. Eigener Schlüssel, je_jahr bleibt der Abgleich gleicher Jahre.
 fehlend={}
 for end,j in yj.items():
  fl=j.get('fields') or {};s,ni,sh=sec_am(end),number(fl.get('net_income')),number(fl.get('shares'))
  if number(fl.get('eps_diluted')) is None and s is not None and ni and sh and not j.get('abspaltung') and abs(s*sh/ni-1)<=0.10:fehlend[end.isoformat()]=round(s,6)
 if fehlend:abgleich['fehlend']=fehlend
 erstes=min(yj) if yj else heute
 out=[]
 for end in sorted(f['eps_diluted'],reverse=True):
  if end>=erstes-dt.timedelta(days=35) or (heute-end).days>365*SEC_PS_MAX_JAHRE:continue
  quelle=f['eps_diluted'][end];eps_faktor=faktor_jahr(end,quelle['filed']);eps=quelle['val']/eps_faktor
  ni=f['net_income'].get(end);eq=f['equity'].get(end);sh=f['shares'].get(end)
  ende=end.isoformat();bis=[k for k in kurse if k[0]<=ende]
  preis=bis[-1] if bis and (end-dt.date.fromisoformat(bis[-1][0])).days<=7 else None
  start=(end-dt.timedelta(days=365)).isoformat()
  div=[k[2] for k in kurse if start<k[0]<=ende and number(k[2]) is not None and k[2]>0]
  out.append({'end':ende,'currency':'USD','herkunft':'sec',
   'fields':{'eps_diluted':round(eps,6),'net_income':ni['val'] if ni else None,'equity':eq['val'] if eq else None,
    'shares':sh['val']*faktor_jahr(end,sh['filed']) if sh else None,'dividends_paid':None},
   'kurs':{'datum':preis[0] if preis else None,'schluss':number(preis[1]) if preis else None,'dividende_je_aktie':round(sum(div),6) if kurse and kurse[0][0]<=start else None,'waehrung':'USD'},
   'sec':{'accession':quelle['accn'],'filed':quelle['filed'].isoformat(),'form':quelle['form'],'split_faktor':round(eps_faktor,6),'abspaltung':ABSPALTUNG_METHODE,
    'source_url':f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{quelle["accn"].replace("-","")}/'}})
 out.sort(key=lambda x:x['end'])
 # je_jahr (seit 06.12.2026): SEC-Wert je abgeglichenem Yahoo-Stichtag, für die EPS-Prüfung (eps_pruefung.py).
 block={'method':SEC_PER_SHARE_METHOD,'cik':str(cik),'sha256':sha,'abgerufen':stand,'jahre':len(out),
  'abgleich':abgleich,'source':'SEC companyfacts / US-GAAP (10-K)'}
 return out,block,None
# Ältere japanische Geschäftsjahre aus EDINET (seit 27.11.2026, Entscheidung des Nutzers; Schritt 2 nach edinet_je_aktie.py).
# Quelle: daten/cf_edinet_je_aktie.json (berichtete Fünfjahresübersichten, edinet_summary_per_share_v1). Aktienbasis je Jahr aus
# dem berichteten KGV: f = KGV × Gewinn je Aktie ÷ Yahoo-Schlusskurs am Stichtag (split-bereinigt). f muss bis auf
# EDINET_FAKTOR_TOLERANZ einem Kandidaten entsprechen: 1 oder dem Produkt der Yahoo-Splits ab einem Split nach dem Stichtag.
# Gemessen an 157 Jahren mit Kurs (27.11.2026): 151 innerhalb 3 %, 6 zwischen 6 und 10 % (TSE:4062, TSE:4751; vermutlich anderer
# Stichtagskurs im Bericht). Kandidaten liegen mindestens 25 % auseinander (4 und 5), 10 % verwechselt keinen Faktor.
# Ohne KGV (Verlust) oder ohne Kurs bleibt das Jahr je Aktie offen; der Gewinn bleibt. Abgleich Pflicht wie bei SEC.
EDINET_PER_SHARE_METHOD='edinet_per_share_export_v1'
EDINET_FAKTOR_TOLERANZ=0.10
EDINET_MAX_ALTER_TAGE=400
def edinet_jahre_je_aktie(eintrag,row,kurse,splits,yahoo_jahre,info,heute=None):
 """(jahre, block, grund) für Jahre vor dem ältesten Yahoo-Jahr."""
 heute=heute or dt.datetime.now(UTC).date()
 sym=row.get('listing_symbol') or row.get('ticker')
 if not isinstance(eintrag,dict) or not eintrag.get('berichte'):return [],None,'Keine EDINET-Fünfjahresübersicht'
 ident=eintrag.get('inputIdentity') or {}
 if ident.get('listing_symbol')!=sym or (row.get('isin') and ident.get('isin')!=row.get('isin')) or ident.get('currency')!='JPY':return [],None,'EDINET-Identität abweichend'
 if info.get('financialCurrency')!='JPY' or info.get('currency')!='JPY':return [],None,'Abschluss oder Notierung nicht in JPY'
 try:alter=(heute-dt.date.fromisoformat(str(eintrag.get('retrievedAt',''))[:10])).days
 except ValueError:alter=None
 if alter is None or not 0<=alter<=EDINET_MAX_ALTER_TAGE:return [],None,f'EDINET-Abruf älter als {EDINET_MAX_ALTER_TAGE} Tage'
 jahre={}
 for b in eintrag['berichte']:  # neuester Bericht zuerst; je Stichtag gilt er
  for j in b.get('jahre',[]):
   if isinstance(j.get('end'),str) and j['end'] not in jahre:jahre[j['end']]=(b,j)
 sp=sorted((dt.date.fromisoformat(x['date']),x['ratio']) for x in splits if number(x.get('ratio')) and x['ratio']>0)
 def kandidaten(ende):
  out=[1.0]
  for i,(d,_) in enumerate(sp):
   if d>ende:
    p=1.0
    for _,r in sp[i:]:p*=r
    out.append(p)
  return out
 def kurs_am(ende):
  e=ende.isoformat();bis=[k for k in kurse if k[0]<=e]
  return bis[-1] if bis and (ende-dt.date.fromisoformat(bis[-1][0])).days<=7 else None
 umgerechnet={}
 for end,(b,j) in jahre.items():
  f=j.get('fields') or {};ende=dt.date.fromisoformat(end)
  eps=number(f.get('eps_diluted'));art='verwässert'
  if eps is None:eps=number(f.get('eps_basic'));art='unverwässert (keine Verwässerung berichtet)'
  per=number(f.get('per'));k=kurs_am(ende);faktor=None;grund=None
  if eps is None or eps<=0 or per is None or per<=0:grund='kein KGV im Bericht (Verlust oder nicht angegeben)'
  elif not k or not number(k[1]):grund='kein Yahoo-Kurs am Stichtag'
  else:
   roh=per*eps/k[1];c=min(kandidaten(ende),key=lambda c:abs(roh/c-1))
   if abs(roh/c-1)<=EDINET_FAKTOR_TOLERANZ:faktor=c
   else:grund=f'Aktienbasis nicht bestimmbar (KGV × Gewinn je Aktie ÷ Kurs = {roh:.3g})'
  umgerechnet[ende]=(b,j,eps,art,faktor,grund,k)
 # Abgleich mit Yahoo (Stichtage bis 7 Tage auseinander)
 vergleich=[]
 for y in yahoo_jahre:
  try:ye=dt.date.fromisoformat(y['end'])
  except (KeyError,TypeError,ValueError):continue
  yv=number((y.get('fields') or {}).get('eps_diluted'))
  nah=[e for e in umgerechnet if abs((e-ye).days)<=7 and umgerechnet[e][4]]
  if yv is None or not nah:continue
  _,_,eps,_,faktor,_,_=umgerechnet[nah[0]];v=eps/faktor
  vergleich.append((ye,abs(v-yv)/max(abs(v),abs(yv),0.01),v,yv))
 abgleich,grund=ps_abgleich(vergleich,yahoo_jahre,'EDINET')
 if grund:return [],None,grund
 erstes=min(dt.date.fromisoformat(y['end']) for y in yahoo_jahre)
 out=[];offen=[]
 for ende in sorted(umgerechnet):
  if ende>=erstes-dt.timedelta(days=35):continue
  b,j,eps,art,faktor,grund,k=umgerechnet[ende];f=j.get('fields') or {}
  start=(ende-dt.timedelta(days=365)).isoformat();e=ende.isoformat()
  div=[x[2] for x in kurse if start<x[0]<=e and number(x[2]) is not None and x[2]>0]
  if grund:offen.append(f'GJ {ende.year}: {grund}')
  out.append({'end':e,'currency':'JPY','herkunft':'edinet',
   'fields':{'eps_diluted':round(eps/faktor,6) if faktor else None,'net_income':number(f.get('net_income')),'equity':None,'shares':None,
    'bvps':round(f['bvps']/faktor,6) if faktor and number(f.get('bvps')) and f['bvps']>0 else None,'dividends_paid':None},
   'kurs':{'datum':k[0] if k else None,'schluss':number(k[1]) if k else None,'dividende_je_aktie':round(sum(div),6) if kurse and kurse[0][0]<=start else None,'waehrung':'JPY'},
   'edinet':{'docID':b['docID'],'edinetCode':b.get('edinetCode'),'standard':j.get('standard') or b.get('standard'),'eps_art':art,'split_faktor':faktor,
    'kgv_bericht':number(f.get('per')),'fileSha256':b.get('fileSha256'),'source_url':'https://disclosure2.edinet-fsa.go.jp/'}})
 block={'method':EDINET_PER_SHARE_METHOD,'quelle':'EDINET 有価証券報告書 (主要な経営指標等の推移)','abgerufen':eintrag.get('retrievedAt'),'jahre':len(out),
  'abgleich':abgleich,'offen':offen}
 return out,block,None
QUELL_HERKUNFT=('sec','edinet')  # Jahre aus Behördenquellen: bei jedem Lauf neu, bei Ausfall samt Block behalten
def per_share_archivieren(data,old):
 neu=data.get('per_share');stand=data.get('retrieved_at')
 if isinstance(neu,dict):
  for j in neu.get('jahre',[]):
   if j.get('herkunft') not in QUELL_HERKUNFT:j['herkunft']='yahoo';j['zuletzt_geliefert']=stand
 alt=(old or {}).get('per_share')
 if not isinstance(alt,dict) or alt.get('method')!=PER_SHARE_METHOD:return data
 # Belegter Abspaltungsfaktor (P100): Fehlt der SEC-Abruf heute, gilt er weiter, solange Rohwerte und Splits gleich sind.
 if isinstance(neu,dict) and 'sec' not in neu and 'sec_status' not in neu and (old.get('symbol'),old.get('yahoo_symbol'),old.get('splits'))==(data.get('symbol'),data.get('yahoo_symbol'),data.get('splits')):
  marken={j.get('end'):j for j in alt.get('jahre',[]) if isinstance(j,dict) and isinstance(j.get('abspaltung'),dict)}
  for j in neu.get('jahre',[]):
   m=marken.get(j.get('end'))
   if m and all((m.get('fields') or {}).get(k)==(j.get('fields') or {}).get(k) for k in ('eps_diluted','net_income','shares')):j['abspaltung']=m['abspaltung']
 if (old.get('symbol'),old.get('yahoo_symbol'))!=(data.get('symbol'),data.get('yahoo_symbol')):
  data.setdefault('issues',[]).append('Archiv der Kennzahlen je Aktie verworfen: Notierung abweichend');return data
 if not isinstance(neu,dict):
  data['per_share']=neu=alt;data.setdefault('issues',[]).append('Kennzahlen je Aktie: Abruf fehlgeschlagen, bisheriger Block behalten')
  return data
 da={j['end'] for j in neu.get('jahre',[]) if isinstance(j,dict) and isinstance(j.get('end'),str)};n=0
 for j in alt.get('jahre',[]):
  if not isinstance(j,dict) or not isinstance(j.get('end'),str):continue
  # SEC-Jahre (seit 27.11.2026) kommen bei jedem Lauf neu; fehlt der SEC-Abruf, bleiben sie unverändert als SEC.
  if j.get('herkunft') in QUELL_HERKUNFT:
   if j['end'] not in da:neu['jahre'].append(j);da.add(j['end'])
   continue
  # Eigene, früher von Yahoo gelieferte Jahre haben Vorrang vor SEC für denselben Stichtag.
  if j['end'] in da:
   if not any(x.get('end')==j['end'] and x.get('herkunft') in QUELL_HERKUNFT for x in neu['jahre']):continue
   neu['jahre']=[x for x in neu['jahre'] if x.get('end')!=j['end']]
  if j.get('herkunft')!='archiv':j={**j,'herkunft':'archiv','zuletzt_geliefert':j.get('zuletzt_geliefert') or old.get('retrieved_at')}
  neu['jahre'].append(j);n+=1;da.add(j['end'])
 neu['jahre'].sort(key=lambda x:x['end'])
 # Behaltene SEC-Jahre brauchen ihren Block (Prüfsumme, Abgleich); ohne neuen SEC-Abruf gilt der bisherige.
 for q in QUELL_HERKUNFT:
  if q not in neu and isinstance(alt.get(q),dict) and any(x.get('herkunft')==q for x in neu['jahre']):neu[q]=alt[q]
 if n:neu['archiv']={'method':PER_SHARE_ARCHIVE_METHOD,'jahre':n}
 return data
# Gewinn je Aktie aus früherem Abruf (seit 12.12.2026; gleiche Regel wie eps_halten für den Jahresabschluss, Entscheidung des
# Nutzers vom 01.12.2026). Yahoo liefert seit 01.12.2026 kein verwässertes EPS mehr. Weil die neue Lieferung desselben Stichtags
# Vorrang vor dem Archiv hat, überschrieb sie den früher gelieferten Wert mit None (eigener Fehler: 1.631 Titel, 6.411
# Geschäftsjahre, z. B. Micron GJ 2023–2026). Übernommen wird ein früher von Yahoo geliefertes EPS nur bei gleicher Notierung,
# gleichem Stichtag, gleicher Abschlusswährung, gleichem Jahresgewinn (0,1 %) und ohne Split nach dem Abruf. Jede Übernahme
# trägt feld_quellen.eps_diluted mit Methode, Lieferdatum und Herkunft; die App prüft das beim Lesen und zeigt einen Hinweis.
PS_EPS_HALTEN_METHODE='per_share_eps_frueher_v1'
PS_EPS_WIEDERHERSTELLUNG=pathlib.Path(__file__).with_name('eps_je_aktie_wiederherstellung_2026-12-01.json')
PS_EPS_GRUND='Yahoo liefert das verwässerte EPS seit 01.12.2026 nicht mehr; Wert desselben Abschlusses aus einem früheren Abruf'
_PS_EPS_WH=None
def _ps_eps_wiederherstellung():
 global _PS_EPS_WH
 if _PS_EPS_WH is None:
  try:d=json.loads(PS_EPS_WIEDERHERSTELLUNG.read_text(encoding='utf-8'));_PS_EPS_WH=d.get('titel',{}) if d.get('method')=='eps_je_aktie_wiederherstellung_v1' else {}
  except (OSError,ValueError):_PS_EPS_WH={}
 return _PS_EPS_WH
def ps_eps_kandidaten(symbol,ys,old,wiederherstellung=None):
 """{stichtag: [kandidat]} aus dem bisherigen Block (Yahoo- und Archivjahre derselben Notierung) und der Wiederherstellung."""
 out={}
 if isinstance(old,dict) and (old.get('symbol'),old.get('yahoo_symbol'))==(symbol,ys):
  alt=old.get('per_share')
  if isinstance(alt,dict) and alt.get('method')==PER_SHARE_METHOD:
   for j in alt.get('jahre') or []:
    if not isinstance(j,dict) or not isinstance(j.get('end'),str) or j.get('herkunft') not in (None,'yahoo','archiv'):continue
    eps=number((j.get('fields') or {}).get('eps_diluted'))
    if eps is None:continue
    q=(j.get('feld_quellen') or {}).get('eps_diluted') or {}
    geh=q.get('derivation')==PS_EPS_HALTEN_METHODE
    # Ersatz aus Geschäftsbericht oder EDINET ist kein Yahoo-Wert (seit 01.01.2027, eigener Fehler: OHB, Genmab falsch gekennzeichnet).
    if q.get('derivation') and not geh:continue
    out.setdefault(j['end'],[]).append({'eps':eps,'net_income':(j.get('fields') or {}).get('net_income'),'currency':j.get('currency'),
     'zuletzt_geliefert':q.get('zuletzt_geliefert') if geh else (j.get('zuletzt_geliefert') or old.get('retrieved_at')),
     'herkunft':q.get('herkunft','vorheriger Abruf') if geh else 'vorheriger Abruf'})
 w=(_ps_eps_wiederherstellung() if wiederherstellung is None else wiederherstellung).get(symbol)
 if isinstance(w,dict) and w.get('yahoo_symbol')==ys:
  for end,c in (w.get('jahre') or {}).items():
   if isinstance(c,dict):out.setdefault(end,[]).append({**c,'herkunft':f"Wiederherstellung aus Daten-Commit {c.get('commit')}"})
 return out
def ps_eps_halten(jahre,kandidaten,splits):
 """Setzt fehlendes eps_diluted in Yahoo- und Archivjahren aus passenden Kandidaten; gibt die Zahl der Übernahmen zurück."""
 n=0
 for j in jahre or []:
  if not isinstance(j,dict) or j.get('herkunft') not in (None,'yahoo','archiv'):continue
  f=j.get('fields')
  if not isinstance(f,dict) or number(f.get('eps_diluted')) is not None:continue
  for c in (kandidaten or {}).get(j.get('end'),[]):
   try:
    if c.get('currency')!=j.get('currency') or not j.get('currency'):continue
    x,y=number(c.get('net_income')),number(f.get('net_income'))
    if x is None or y is None or abs(x-y)>max(abs(x),abs(y),1)*0.001:continue
    eps=number(c.get('eps'))
    if eps is None or not isinstance(c.get('zuletzt_geliefert'),str):continue
    abruf=c['zuletzt_geliefert'][:10];dt.date.fromisoformat(abruf)
    if any(isinstance(s,dict) and str(s.get('date',''))>abruf for s in (splits or [])):continue
   except (TypeError,ValueError,AttributeError):continue
   f['eps_diluted']=eps
   j['feld_quellen']={**(j.get('feld_quellen') or {}),'eps_diluted':{'derivation':PS_EPS_HALTEN_METHODE,'zuletzt_geliefert':c['zuletzt_geliefert'],
    'herkunft':c.get('herkunft'),'matched_fields':['net_income'],'grund':PS_EPS_GRUND}}
   n+=1;break
 return n
def ps_eps_nachtragen(data,old=None,wiederherstellung=None):
 """Ohne Abruf: gespeicherte Dateien aus bisherigem Block und Wiederherstellung ergänzen."""
 ps=data.get('per_share')
 if isinstance(ps,dict) and ps.get('method')==PER_SHARE_METHOD:
  ps_eps_halten(ps.get('jahre'),ps_eps_kandidaten(data.get('symbol'),data.get('yahoo_symbol'),old,wiederherstellung),data.get('splits'))
 return data
# Gesamtumsatz zuerst (11.11.2026): RevenueFromContractWithCustomer... (ASC 606) enthaelt keine Miet-, Leasing-, Zins- oder
# Praemienertraege; bei United Rentals, ADM, GM, REITs und Banken war der Umsatz dadurch bis zu 99 % zu niedrig.
# Umsatz (seit 14.12.2026 auch RevenueFromContractWithCustomerIncludingAssessedTax, zuletzt; Reihenfolge wie
# risk_precompute/sec_revenue_history.CONCEPTS, siehe SEC_UMSATZ.md). Vorher fehlte der Tag: 18 US-Titel (u. a. Jacobs,
# Hormel, Valero) bekamen nie einen SEC-Abschluss, J und HRL blieben dadurch ein Geschäftsjahr zurück.
TAGS={'revenue':['Revenues','RevenueFromContractWithCustomerExcludingAssessedTax','SalesRevenueNet','RevenueFromContractWithCustomerIncludingAssessedTax'],'net_income':['NetIncomeLoss'],'eps_trailing':['EarningsPerShareDiluted'],'gross_profit':['GrossProfit'],'ebit':['OperatingIncomeLoss'],'weighted_shares':['WeightedAverageNumberOfDilutedSharesOutstanding'],'operating_cashflow':['NetCashProvidedByUsedInOperatingActivities'],'capex':['PaymentsToAcquirePropertyPlantAndEquipment'],'cash':['CashAndCashEquivalentsAtCarryingValue'],'total_assets':['Assets'],'equity':['StockholdersEquity']}
def sec_revenue_growth(facts,accn,end):
 """{'value','tag','prior_end'} oder None: aktueller und Vorjahresumsatz mit demselben Tag aus derselben Einreichung."""
 for tag in TAGS['revenue']:
  cur=prior=None;prior_end=None
  for f in facts.get(tag,{}).get('units',{}).get('USD',[]):
   try:
    if f.get('accn')!=accn or f.get('form') not in ('10-K','10-K/A'):continue
    e=dt.date.fromisoformat(f['end']);st=dt.date.fromisoformat(f['start'])
    if not 330<=(e-st).days<=400:continue
    v=number(f.get('val'))
    if v is None:continue
    if e==end:cur=v
    elif 330<=(end-e).days<=400:prior,prior_end=v,str(e)
   except (KeyError,ValueError):continue
  if cur is not None and prior and prior>0 and cur>0:return {'value':cur/prior-1,'tag':tag,'prior_end':prior_end}
 return None
def companyfacts(cik,ua):
 req=urllib.request.Request(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{int(cik):010d}.json',headers={'User-Agent':ua,'Accept':'application/json'})
 with urllib.request.urlopen(req,timeout=12) as response:return response.read()
def sec_abschluss(cik,vorgaenger,laden):
 """SEC-Abschluss der eigenen CIK; liefert sie keinen, der geprüften Vorgängernummer (cik_vorgaenger_v1, seit 27.12.2026, P81)."""
 erster=fehler=None
 for c in [cik]+([str(vorgaenger)] if vorgaenger else []):
  try:roh=laden(c);daten=json.loads(roh);sec=sec_annual(daten,c)
  except Exception as e:fehler=fehler or e;continue
  if sec:return c,roh,daten,sec
  erster=erster or (c,roh,daten,None)
 if erster:return erster
 raise fehler
def sec_annual(data,cik,now=None):
 today=now or dt.datetime.now(UTC).date(); facts=data.get('facts',{}).get('us-gaap',{}); groups={}
 if str(data.get('cik','')).lstrip('0')!=str(cik).lstrip('0'): return None
 for key,tags in TAGS.items():
  unit='USD/shares' if key=='eps_trailing' else 'shares' if key=='weighted_shares' else 'USD'
  for tag in tags:
   for f in facts.get(tag,{}).get('units',{}).get(unit,[]):
    try:
     end=dt.date.fromisoformat(f['end']); filed=dt.date.fromisoformat(f['filed'])
     if f.get('form') not in ('10-K','10-K/A') or not 0<=(today-end).days<=460 or filed>today: continue
     if key not in ('cash','total_assets','equity') and not 330<=(end-dt.date.fromisoformat(f['start'])).days<=400: continue
     g=groups.setdefault((str(end),f['accn'],str(filed)),{})
     if key not in g and number(f.get('val')) is not None: g[key]=number(f['val'])
    except (KeyError,ValueError): continue
 eligible=[(k,v) for k,v in groups.items() if all(x in v for x in ('revenue','eps_trailing','net_income'))]
 if not eligible: return None
 (end,accn,filed),fields=max(eligible,key=lambda x:(x[0][0],x[0][2]))
 # Umsatzwachstum aus dem Vorjahreswert DERSELBEN Einreichung und desselben XBRL-Tags (Vergleichszahlen des 10-K,
 # seit 16.11.2026). Vorher fehlte es bei SEC-Abschluessen ohne passenden Yahoo-Abschluss (68 Titel, u. a. MU, HIG).
 sources={}
 growth=sec_revenue_growth(facts,accn,dt.date.fromisoformat(end))
 if growth:
  fields={**fields,'revenue_growth':growth['value']}
  sources['revenue_growth']={'source':'SEC companyfacts / US-GAAP','derivation':'same_filing_prior_year','tag':growth['tag'],'prior_end':growth['prior_end'],'accession':accn}
 return {'field_sources':sources,'end':end,'published_at':filed,'accession':accn,'period_type':'annual','currency':'USD','source':'SEC companyfacts / US-GAAP','source_url':f'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accn.replace("-","")}/','fields':fields}
# Periodenabgleich zweier Jahresabschlüsse (seit 02.12.2026, Entscheidung des Nutzers nach Messung): Vorher mussten Umsatz,
# EPS und Gewinn auf 0,1 % gleich sein und der Stichtag exakt passen. Bei 75 US-Titeln mit SEC-Abschluss fehlten dadurch die
# Gesamtschulden (Umsatz anders abgegrenzt, z. B. mit Verbrauchsteuern; EPS gerundet 2,36/2,37 oder auf anderer Split-Basis;
# 52/53-Wochen-Jahr). Jetzt: Stichtag ±ABGLEICH_STICHTAG_TAGE, Jahresgewinn gleich (0,1 %) und zusätzlich Umsatz (0,1 %) oder EPS
# (1 Cent oder 0,5 %). Abweichender Umsatz oder EPS blockiert nicht mehr, wird aber nie übernommen: Ohne gleichen Umsatz nur
# umsatzunabhängige Bilanz- und Cashflow-Beträge (ABGLEICH_OHNE_UMSATZ); EPS und Aktienzahl nur bei gleichem EPS.
# Fehlt der Gewinn auf einer Seite, gilt die alte strenge Regel (Umsatz und EPS gleich, Stichtag exakt).
ABGLEICH_STICHTAG_TAGE=7
UMSATZ_ERSATZ_SCHWELLE=0.10
UMSATZ_ERSATZ_METHODE='umsatz_ersatz_gesamtumsatz_v1'
ABGLEICH_OHNE_UMSATZ=('total_debt','cash','total_assets','equity','total_liabilities','operating_cashflow','capex','interest_expense')
# 52/53-Wochen-Jahre (stichtag_5253_v1, seit 16.12.2026): Yahoo führt das Monatsende (31.12.), SEC den echten Stichtag (27.12.).
# Vorher galt der SEC-Abschluss nur bei Stichtag ≥ Yahoo-Stichtag; 33 Titel blieben so auf Yahoo (AAPL, NVDA, PEP, INTC, JNJ, KHC
# u. a.), bei AZO und COST ohne verwässertes EPS. Jetzt gilt dieselbe Toleranz wie im Periodenabgleich (ABGLEICH_STICHTAG_TAGE).
STICHTAG_5253_METHODE='stichtag_5253_v1'
def stichtag_aelter(a,b,toleranz=None):
 """True, wenn Stichtag a mehr als die Toleranz (Tage) vor Stichtag b liegt; ungültiges Datum: Textvergleich wie bisher."""
 toleranz=ABGLEICH_STICHTAG_TAGE if toleranz is None else toleranz
 try:return (dt.date.fromisoformat(str(b)[:10])-dt.date.fromisoformat(str(a)[:10])).days>toleranz
 except (TypeError,ValueError):return str(a)<str(b)
def _gleich(x,y,rel=0.001):return abs(x-y)<=max(abs(x),abs(y),1)*rel
def _eps_gleich(x,y):return abs(x-y)<=0.0100001 or abs(x-y)<=max(abs(x),abs(y))*0.005
def enrich_matching_annual(primary,secondary):
 # Missing EPS must not discard a verified balance sheet. It must also never
 # authorize transfer of per-share fields or share counts across share bases.
 if not primary or not secondary or any(primary.get(k)!=secondary.get(k) for k in ('period_type','currency')): return primary
 try: abstand=abs((dt.date.fromisoformat(str(primary.get('end'))[:10])-dt.date.fromisoformat(str(secondary.get('end'))[:10])).days)
 except (TypeError,ValueError): return primary
 a,b=primary['fields'],secondary['fields']
 v={k:(number(a.get(k)),number(b.get(k))) for k in ('revenue','eps_trailing','net_income')}
 da=lambda k:v[k][0] is not None and v[k][1] is not None
 if da('net_income'):
  if abstand>ABGLEICH_STICHTAG_TAGE or not _gleich(*v['net_income']): return primary
  umsatz=da('revenue') and _gleich(*v['revenue']);eps=da('eps_trailing') and _eps_gleich(*v['eps_trailing'])
  if not (umsatz or eps): return primary
 else:
  # Alte Regel: exakter Stichtag, alle vorhandenen Anker gleich, Umsatz Pflicht
  if abstand!=0 or not da('revenue') or not _gleich(*v['revenue']): return primary
  if not da('eps_trailing') or not _gleich(*v['eps_trailing']): return primary
  umsatz=eps=True
 matches=[k for k,ok in (('revenue',umsatz),('eps_trailing',eps),('net_income',da('net_income'))) if ok]
 # Umsatz-Ersatz (seit 02.12.2026, Entscheidung des Nutzers): Weicht der Umsatz der Primärquelle um mehr als UMSATZ_ERSATZ_SCHWELLE
 # vom Gesamtumsatz der Zweitquelle ab und sind Gewinn UND EPS gleich (Periode doppelt belegt), gilt der Gesamtumsatz der
 # Zweitquelle; Umsatzwachstum ebenso (ohne Zweitwert offen). Gewinn, EPS und Bilanz bleiben. Gemessen 01.12.2026: 7 Titel, u. a.
 # Camden 0,013 statt 1,57 Mrd $ (nur ASC 606 ohne Mieterlöse), American Express 41,3 statt 72,2, Altria 23,3 statt 20,1.
 # Nur eine andere Quelle darf ersetzen, und ein Ersatz wird nie zurückgenommen (Korrektur vom 29.12.2026, eigener Fehler):
 # preserve_annual gleicht danach mit dem vorigen Stand ab. Dessen SEC-Teilumsatz galt als Zweitquelle und ersetzte den
 # gerade eingesetzten Gesamtumsatz wieder (Camden 1.573,5 -> 13,0 Mio $, belegt in den Ständen vom 02. bis 07.12.).
 pq=(primary.get('field_sources') or {}).get('revenue') or {};sq=(secondary.get('field_sources') or {}).get('revenue') or {}
 gehalten=sq.get('derivation')==UMSATZ_ERSATZ_METHODE
 fremd=pq.get('derivation')!=UMSATZ_ERSATZ_METHODE and (sq.get('source') or secondary.get('source'))!=primary.get('source')
 ersetzen=fremd and da('revenue') and da('net_income') and eps and not umsatz and v['revenue'][0]>0 and v['revenue'][1]>0 and abs(v['revenue'][0]/v['revenue'][1]-1)>UMSATZ_ERSATZ_SCHWELLE
 if ersetzen:
  sec_wert,ersatz=v['revenue']
  a['revenue']=ersatz
  if number(b.get('revenue_growth')) is not None:a['revenue_growth']=b['revenue_growth']
  else:a.pop('revenue_growth',None)
  quelle={'source':secondary.get('source'),'source_url':secondary.get('source_url'),'published_at':secondary.get('published_at'),'end':primary['end'],'currency':secondary.get('currency'),
          'matched_fields':matches,'derivation':UMSATZ_ERSATZ_METHODE,'ersetzter_wert':sec_wert,'ersetzte_quelle':primary.get('source'),'abweichung':round(sec_wert/ersatz-1,4),
          'grund':'Umsatz der Primärquelle weicht um mehr als 10 % vom Gesamtumsatz desselben Geschäftsjahres ab (Teilumsatz oder andere Abgrenzung); Gewinn und EPS gleich'}
  if abstand:quelle['quelle_stichtag']=secondary['end']
  # Aus dem vorigen Stand gehalten (höchstens 7 Tage, preserve_annual): ursprüngliche Quelle und Abrufzeit bleiben.
  if gehalten:quelle.update({k:sq[k] for k in ('source','source_url','published_at','quelle_stichtag') if k in sq})
  if sq.get('retrieved_at'):quelle['retrieved_at']=sq['retrieved_at']
  fs=primary.setdefault('field_sources',{});fs['revenue']=quelle
  if 'revenue_growth' in a:fs['revenue_growth']={**quelle,'grund':'Umsatzwachstum zum ersetzten Umsatz'}
  else:fs.pop('revenue_growth',None)
 for key,value in b.items():
  if key not in FIELDS and key!='revenue_growth': continue
  if not umsatz and key not in ABGLEICH_OHNE_UMSATZ+('eps_trailing','weighted_shares'): continue
  if key in ('eps_trailing','weighted_shares') and not eps: continue
  if key in ('total_debt','cash','total_assets') and number(value) is not None and number(value)<0: continue
  if a.get(key) is None and number(value) is not None:
   a[key]=value
   quelle={**secondary.get('field_sources',{}).get(key,{}),'source':secondary.get('source'),'source_url':secondary.get('source_url'),'published_at':secondary.get('published_at'),'end':primary['end'],'currency':secondary.get('currency'),'matched_fields':matches}
   if abstand:quelle['quelle_stichtag']=secondary['end']
   primary.setdefault('field_sources',{})[key]=quelle
 primary['missing_fields']=[k for k in ('eps_trailing','total_debt','operating_cashflow','capex') if a.get(k) is None]
 return primary

def annual_diagnostics(annual,frames,info,now=None):
 now=now or dt.datetime.now(UTC).date()
 latest=max(frames.get('income',{}),default=None)
 required=('eps_trailing','total_debt','cash','operating_cashflow','capex')
 missing=[k for k in required if not annual or number(annual.get('fields',{}).get(k)) is None]
 reasons=[]
 if not annual:
  if not latest: reasons.append('income_table_empty')
  else:
   end=dt.date.fromisoformat(latest[:10]); age=(now-end).days
   if age>460: reasons.append('income_table_older_than_460_days')
   if age<0: reasons.append('income_table_future_dated')
   revenue=number(frames['income'][latest].get('Total Revenue'))
   if revenue is None: reasons.append('latest_income_revenue_missing')
   elif revenue<=0: reasons.append('latest_income_revenue_nonpositive')
   fiscal=info.get('lastFiscalYearEnd')
   if fiscal and dt.datetime.fromtimestamp(fiscal,UTC).date()>end+dt.timedelta(days=35):reasons.append('table_behind_provider_fiscal_end')
  if not reasons:reasons.append('no_eligible_annual_block')
 return {'state':('partial' if missing else 'available') if annual else 'provider_table_empty' if not latest else 'statement_outdated_or_incomplete','latest_income_table_end':latest[:10] if latest else None,'selected_annual_end':annual.get('end') if annual else None,'missing_fields':missing,'reason_codes':reasons}

def native_risk_annual(annual,symbol):
 if not annual:return None
 block=json.loads(json.dumps(annual))
 block.update(symbol=symbol,purpose='standalone_balance_risk_context')
 return block

ESTIMATE_METHOD='consensus_0y_1y_v1'
def consensus_estimates(table,info,ys,now=None):
 """Analystenkonsens je Geschaeftsjahr (Yahoo earnings estimate, 0y = laufendes, +1y = naechstes GJ) mit Analystenzahl,
 Waehrung und Geschaeftsjahresende. Keine Mischung und kein Gate hier: die App rechnet den 12-Monats-Mix und prueft
 (forward-estimate.ts). usable=False mit Grund, wenn der Block unvollstaendig ist."""
 now=now or dt.datetime.now(UTC)
 out={'method':ESTIMATE_METHOD,'source':'Yahoo Finance earnings estimate','source_url':f'https://finance.yahoo.com/quote/{ys}/analysis/',
      'as_of':now.isoformat(),'currency':info.get('financialCurrency'),'periods':{},'usable':False,'reason':None}
 nfy=info.get('nextFiscalYearEnd');lfy=info.get('lastFiscalYearEnd')
 try:
  end0=dt.datetime.fromtimestamp(nfy,UTC).date() if nfy else None
  last=dt.datetime.fromtimestamp(lfy,UTC).date() if lfy else None
 except (TypeError,ValueError,OSError):end0=last=None
 rows=table if isinstance(table,dict) else {}
 end1=end0+dt.timedelta(days=365) if end0 else None
 for key,end in (('0y',end0),('+1y',end1)):
  r=rows.get(key) or {}
  out['periods'][key]={'avg':number(r.get('avg')),'low':number(r.get('low')),'high':number(r.get('high')),'analysts':number(r.get('numberOfAnalysts')),
                       'year_ago_eps':number(r.get('yearAgoEps')),'fiscal_end':end.isoformat() if end else None}
 p0,p1=out['periods']['0y'],out['periods']['+1y']
 if not out['currency']:out['reason']='Waehrung der Schaetzung fehlt'
 elif not end0 or not last or end0<=last:out['reason']='Geschaeftsjahresende fehlt oder widerspruechlich'
 elif p0['avg'] is None or p1['avg'] is None:out['reason']='Konsens fuer laufendes oder naechstes Geschaeftsjahr fehlt'
 else:out['usable']=True
 return out

REVENUE_ESTIMATE_METHOD='consensus_revenue_trend_0y_1y_v1'
def revenue_estimates(revenue,trend,info,ys,now=None):
 """Umsatzkonsens und Verlauf des Gewinnkonsenses je Geschaeftsjahr (seit 28.11.2026, Modul Eigene Schaetzung).
 Aus demselben Yahoo-Abruf wie consensus_estimates (earningsTrend), also ohne weitere Anfrage. Umsatz: Mittel, tief, hoch,
 Analystenzahl, Vorjahresumsatz; Gewinnkonsens heute, vor 30 und vor 90 Tagen. Gleiche Regeln fuer Waehrung und
 Geschaeftsjahresende wie consensus_estimates; usable=False mit Grund, nie geschaetzt."""
 now=now or dt.datetime.now(UTC)
 out={'method':REVENUE_ESTIMATE_METHOD,'source':'Yahoo Finance revenue estimate / EPS trend','source_url':f'https://finance.yahoo.com/quote/{ys}/analysis/',
      'as_of':now.isoformat(),'currency':info.get('financialCurrency'),'periods':{},'usable':False,'reason':None}
 nfy=info.get('nextFiscalYearEnd');lfy=info.get('lastFiscalYearEnd')
 try:
  end0=dt.datetime.fromtimestamp(nfy,UTC).date() if nfy else None
  last=dt.datetime.fromtimestamp(lfy,UTC).date() if lfy else None
 except (TypeError,ValueError,OSError):end0=last=None
 rev=revenue if isinstance(revenue,dict) else {};tr=trend if isinstance(trend,dict) else {}
 end1=end0+dt.timedelta(days=365) if end0 else None
 for key,end in (('0y',end0),('+1y',end1)):
  r=rev.get(key) or {};t=tr.get(key) or {}
  out['periods'][key]={'revenue_avg':number(r.get('avg')),'revenue_low':number(r.get('low')),'revenue_high':number(r.get('high')),
                       'analysts':number(r.get('numberOfAnalysts')),'year_ago_revenue':number(r.get('yearAgoRevenue')),
                       'eps_now':number(t.get('current')),'eps_30d':number(t.get('30daysAgo')),'eps_90d':number(t.get('90daysAgo')),
                       'fiscal_end':end.isoformat() if end else None}
 p0,p1=out['periods']['0y'],out['periods']['+1y']
 if not out['currency']:out['reason']='Waehrung der Schaetzung fehlt'
 elif not end0 or not last or end0<=last:out['reason']='Geschaeftsjahresende fehlt oder widerspruechlich'
 elif p0['revenue_avg'] is None or p1['revenue_avg'] is None:out['reason']='Umsatzkonsens fuer laufendes oder naechstes Geschaeftsjahr fehlt'
 elif any(p[k] is not None and p[k]<=0 for p in (p0,p1) for k in ('revenue_avg','revenue_low','revenue_high')):out['reason']='Umsatzkonsens nicht positiv'
 elif any(p['revenue_low'] is not None and p['revenue_high'] is not None and not p['revenue_low']<=p['revenue_avg']<=p['revenue_high'] for p in (p0,p1)):out['reason']='Umsatzkonsens: Mittel ausserhalb von tief bis hoch'
 else:out['usable']=True
 return out

QUARTAL_KONSENS_METHOD='consensus_quarter_0q_1q_v1'
QUARTAL_IST_METHOD='yahoo_quarterly_actuals_v1'
# Felder je Quartal. Seit 21.12.2026 (P28, Entscheidung „Ist fest, Rest schaetzen“) auch EBIT und verwaesserte
# Aktienzahl aus derselben Quartals-GuV, ohne zusaetzliche Anfrage; die eigene Schaetzung braucht sie fuer die Restquartale.
QUARTAL_IST_FELDER=('revenue','eps_diluted','net_income_common','ebit','weighted_shares')
QUARTAL_TAGE=91            # nominelle Quartalslaenge fuer das abgeleitete Quartalsende
QUARTAL_IST_MAX=12         # so viele Ist-Quartale bleiben gespeichert (fuer die Nachpruefung, auch wenn Yahoo sie nicht mehr liefert)

def quartal_konsens(eps,revenue,info,ys,now=None):
 """Analystenkonsens je Quartal (seit 30.11.2026, Modul Eigene Schaetzung, Entscheidung des Nutzers): laufendes (0q) und
 naechstes Quartal (+1q), Gewinn je Aktie und Umsatz, aus denselben Yahoo-Tabellen wie consensus_estimates (keine weitere
 Anfrage). Yahoo nennt kein Quartalsende: abgeleitet als letztes berichtetes Quartal (mostRecentQuarter) plus 91 bzw. 182
 Tage und so gekennzeichnet (quarter_end_derived); die App ordnet Ist-Quartale mit Toleranz zu. usable=False mit Grund."""
 now=now or dt.datetime.now(UTC)
 out={'method':QUARTAL_KONSENS_METHOD,'source':'Yahoo Finance earnings / revenue estimate','source_url':f'https://finance.yahoo.com/quote/{ys}/analysis/',
      'as_of':now.isoformat(),'currency':info.get('financialCurrency'),'last_quarter_end':None,'quarter_end_derived':True,
      'quarter_end_method':'letztes_quartal_plus_91_tage','periods':{},'usable':False,'reason':None}
 try:last=dt.datetime.fromtimestamp(info['mostRecentQuarter'],UTC).date() if info.get('mostRecentQuarter') else None
 except (TypeError,ValueError,OSError):last=None
 out['last_quarter_end']=last.isoformat() if last else None
 e=eps if isinstance(eps,dict) else {};r=revenue if isinstance(revenue,dict) else {}
 for n,key in enumerate(('0q','+1q'),start=1):
  a=e.get(key) or {};b=r.get(key) or {}
  # Yahoo liefert ohne Analysten Nullen statt leerer Felder (z. B. Halbjahresberichter): dann gilt der Konsens als fehlend.
  if number(a.get('numberOfAnalysts')) in (None,0):a={}
  if number(b.get('numberOfAnalysts')) in (None,0):b={}
  out['periods'][key]={'quarter_end':(last+dt.timedelta(days=QUARTAL_TAGE*n)).isoformat() if last else None,
                       'eps_avg':number(a.get('avg')),'eps_low':number(a.get('low')),'eps_high':number(a.get('high')),'eps_analysts':number(a.get('numberOfAnalysts')),
                       'year_ago_eps':number(a.get('yearAgoEps')),'revenue_avg':number(b.get('avg')),'revenue_low':number(b.get('low')),
                       'revenue_high':number(b.get('high')),'revenue_analysts':number(b.get('numberOfAnalysts')),'year_ago_revenue':number(b.get('yearAgoRevenue'))}
 p=out['periods']['0q']
 if not out['currency']:out['reason']='Waehrung der Schaetzung fehlt'
 elif not last:out['reason']='Letztes berichtetes Quartal unbekannt'
 elif (now.date()-last).days>QUARTAL_TAGE+60:out['reason']='Letztes berichtetes Quartal aelter als 151 Tage (Halbjahresberichter oder veraltet)'
 elif p['eps_avg'] is None and p['revenue_avg'] is None:out['reason']='Kein Konsens fuer das laufende Quartal'
 elif p['revenue_avg'] is not None and p['revenue_avg']<=0:out['reason']='Umsatzkonsens nicht positiv'
 elif any(p[f'{k}_low'] is not None and p[f'{k}_high'] is not None and p[f'{k}_avg'] is not None and not p[f'{k}_low']<=p[f'{k}_avg']<=p[f'{k}_high'] for k in ('eps','revenue')):out['reason']='Konsens: Mittel ausserhalb von tief bis hoch'
 else:out['usable']=True
 return out

def quartal_ist(frame,info,ys,now=None):
 """Ist-Werte je Quartal aus der Quartals-GuV (Yahoo quarterly_income_stmt): Umsatz und verwaesserter Gewinn je Aktie,
 neueste zuerst. Nur Quartale mit Umsatz > 0; fehlender Wert bleibt None. usable=False mit Grund."""
 now=now or dt.datetime.now(UTC)
 out={'method':QUARTAL_IST_METHOD,'source':'Yahoo Finance quarterly income statement','source_url':f'https://finance.yahoo.com/quote/{ys}/financials/',
      'as_of':now.isoformat(),'currency':info.get('financialCurrency'),'quartale':[],'usable':False,'reason':None}
 cols=frame if isinstance(frame,dict) else {}
 for key,col in cols.items():
  try:end=dt.datetime.fromisoformat(str(key).replace('Z','+00:00')).date()
  except ValueError:continue
  c=col or {};rev=number(c.get('Total Revenue'));eps=number(c.get('Diluted EPS'))
  # Seit 15.12.2026 (quartal_eps_aus_gewinn_v1): auch der Gewinn der Stammaktionaere. Yahoo laesst das verwaesserte
  # Quartals-EPS bei 33 Titeln leer (v. a. JP, US, DE) und liefert nur den Gewinn; die App leitet das EPS daraus ab.
  ni=number(c.get('Net Income Common Stockholders'))
  ebit=number(c.get('Operating Income'));sh=number(c.get('Diluted Average Shares'))
  if sh is not None and sh<=0:sh=None
  # Yahoo laesst einzelne Werte leer (Amazon Q2 2026 ohne Umsatz). Das Quartal bleibt, der fehlende Wert ist None
  # (seit 30.11.2026; vorher fiel das Quartal weg und erzeugte eine scheinbare Halbjahresluecke bei 41 US-Titeln).
  if rev is not None and rev<=0:rev=None
  if rev is None and eps is None and ni is None:continue
  out['quartale'].append({'quarter_end':end.isoformat(),'revenue':rev,'eps_diluted':eps,'net_income_common':ni,'ebit':ebit,'weighted_shares':sh})
 out['quartale'].sort(key=lambda q:q['quarter_end'],reverse=True)
 if not out['currency']:out['reason']='Waehrung fehlt'
 elif not out['quartale']:out['reason']='Keine Quartalszahlen'
 else:out['usable']=True
 return out

def quartale_zusammenfuehren(neu,alt):
 """Neue Ist-Quartale gehen vor; aeltere aus dem gespeicherten Stand bleiben (gekennzeichnet), damit die Nachpruefung
 eine Schaetzung auch dann findet, wenn Yahoo das Quartal nicht mehr liefert. Nur gleiche Methode und Waehrung."""
 if not neu:return alt if alt and alt.get('method')==QUARTAL_IST_METHOD else None
 if not alt or alt.get('method')!=QUARTAL_IST_METHOD or alt.get('currency')!=neu.get('currency'):return neu
 je={q.get('quarter_end'):q for q in alt.get('quartale') or []}
 da={q['quarter_end'] for q in neu.get('quartale') or []}
 neue=[]
 for q in neu.get('quartale') or []:
  a=je.get(q['quarter_end']) or {}
  # Leerer Wert im neuen Abruf, Wert im alten Stand desselben Quartals: uebernehmen und kennzeichnen.
  felder=[k for k in QUARTAL_IST_FELDER if q.get(k) is None and a.get(k) is not None]
  neue.append({**q,**{k:a[k] for k in felder},'ergaenzt_aus_vorstand':felder} if felder else q)
 alte=[{**q,'aus_vorstand':True} for q in alt.get('quartale') or [] if q.get('quarter_end') not in da]
 m={**neu,'quartale':sorted(neue+alte,key=lambda q:q['quarter_end'],reverse=True)[:QUARTAL_IST_MAX]}
 if m['quartale']:m['usable'],m['reason']=True,None
 return m

QUARTAL_BEWEIS_TAGE=100   # ein Abstand bis hierhin zwischen zwei berichteten Perioden beweist Quartalsberichte

def halbjahr_pruefen(konsens,ist,ueberraschungen=None):
 """Halbjahresberichter: keine zwei der letzten berichteten Perioden (Ist-Quartale und Gewinnueberraschungen zusammen)
 liegen hoechstens 100 Tage auseinander. Seit 30.11.2026: Ein einziger Quartalsabstand beweist Quartalsberichte. Vorher
 zaehlte nur die letzte Luecke, und eine fehlende Yahoo-Spalte sperrte 41 US-Quartalsberichter (Amazon, Boeing, Abbott).
 Dann usable=False mit Grund."""
 if not konsens or not konsens.get('usable'):return konsens
 enden=set()
 for q in ((ist or {}).get('quartale') or [])+((ueberraschungen or {}).get('quarters') or []):
  try:enden.add(dt.date.fromisoformat(str(q.get('quarter_end'))[:10]))
  except ValueError:pass
 e=sorted(enden,reverse=True)[:6]
 if len(e)>=2:
  gaps=[(x-y).days for x,y in zip(e,e[1:])]
  if min(gaps)>QUARTAL_BEWEIS_TAGE:return {**konsens,'usable':False,'reason':f'Halbjahresberichter: berichtete Perioden mindestens {min(gaps)} Tage auseinander'}
 return konsens

def quartale_abrufen(alt,termine,heute=None):
 """Quartals-GuV nur neu abfragen, wenn kein gueltiger Stand da ist, er aelter als 30 Tage ist oder die Bekanntgabetage
 ohnehin neu abgefragt werden (Termin vorbei): spart an den uebrigen Tagen je Titel eine Yahoo-Anfrage."""
 heute=heute or dt.datetime.now(UTC).date()
 if termine or not alt or alt.get('method')!=QUARTAL_IST_METHOD or not alt.get('usable'):return True
 # Seit 15.12.2026: Stand vor quartal_eps_aus_gewinn_v1 (kein Quartal traegt das Feld net_income_common) einmalig neu
 # abfragen. Sonst kaemen die Quartalsgewinne erst nach bis zu 30 Tagen (nach dem ersten Lauf: 147 von 1.319 Dateien).
 if not any('net_income_common' in q for q in alt.get('quartale') or []):return True
 # Seit 21.12.2026 (P28): Stand ohne EBIT-Feld einmalig neu abfragen, sonst fehlen EBIT und Aktienzahl bis zu 30 Tage.
 if not any('ebit' in q for q in alt.get('quartale') or []):return True
 try:return (heute-dt.date.fromisoformat(str(alt.get('as_of'))[:10])).days>TERMINE_NEU_TAGE
 except ValueError:return True

def quartal_tabelle(t):
 """quarterly_income_stmt als {Quartalsende: Felder}; Ausfall ergibt {} (Block bleibt offen)."""
 try:
  frame=t.quarterly_income_stmt
  return {} if frame is None or getattr(frame,'empty',False) else json.loads(frame.to_json(date_format='iso'))
 except Exception:return {}

ABSCHLUSS_FRIST_METHOD='annual_overdue_120d_v3'   # v2 seit 19.12.2026: ohne gueltigen Block zaehlt der Stichtag der Quelle (Diagnose);
                                                   # v3 seit 19.12.2026: abweichender Stichtag-Monat = vermutlich GJ umgestellt, offen
ABSCHLUSS_FRIST_TAGE=120            # uebliche Frist bis zum Jahresabschluss (SEC 60-90 Tage, EU und Japan meist 90-120)
ABSCHLUSS_GJ_TOLERANZ_TAGE=20       # 52/53-Wochen-Jahre
ABSCHLUSS_KONSENS_MAX_ALTER_TAGE=30 # sonst ist das Geschaeftsjahresende unsicher
ABSCHLUSS_DIAGNOSE_STATE='statement_outdated_or_incomplete'

def abschluss_stichtag(data,heute):
 """Stichtag des letzten Jahresabschlusses -> (datum, quelle). Quelle 'block' = gueltiger Jahresblock. Fehlt er, weil der
 Block verworfen wurde (zu alt oder unvollstaendig), zaehlt der Stichtag der juengsten Tabelle der Quelle aus der Diagnose,
 gekennzeichnet als 'diagnose' (seit 19.12.2026, v2). Vorher meldete die Pruefung dann nur 'Jahresabschluss fehlt' und konnte
 einen ueberfaelligen Abschluss nie erkennen."""
 try:return dt.date.fromisoformat(str((data.get('annual') or {}).get('end') or '')[:10]),'block'
 except ValueError:pass
 d=data.get('annual_diagnostics') or {}
 if d.get('state')!=ABSCHLUSS_DIAGNOSE_STATE or d.get('selected_annual_end'):return None,None
 try:t=dt.date.fromisoformat(str(d.get('latest_income_table_end') or '')[:10])
 except ValueError:return None,None
 return (t,'diagnose') if t<=heute else (None,None)

def tagesabstand_im_jahr(a,b):
 """Abstand der Stichtage a und b in Tagen, unabhaengig vom Jahr (31.07. zu 31.12. = 153, 30.12. zu 02.01. = 3)."""
 def im_jahr(d,y):
  try:return d.replace(year=y)
  except ValueError:return d.replace(year=y,day=28)
 return min(abs((b-im_jahr(a,y)).days) for y in (b.year-1,b.year,b.year+1))

def abschluss_frist(data,heute=None):
 """Ueberfaellige Jahresabschluesse (seit 30.11.2026, Wunsch des Nutzers; gleiche Regeln wie die App,
 src/lib/abschluss-frist.ts). Zuletzt beendetes Geschaeftsjahr = Ende des laufenden (Konsens 0y) minus ein Jahr. Liegt kein
 Abschluss dafuer vor und ist es laenger als 120 Tage beendet: ueberfaellig.
 -> {status, letztes_gj_ende, abschluss_ende, abschluss_quelle, tage, grund}"""
 heute=heute or dt.datetime.now(UTC).date()
 a,quelle=abschluss_stichtag(data,heute);e=data.get('estimates') or {}
 out={'method':ABSCHLUSS_FRIST_METHOD,'status':'offen','letztes_gj_ende':None,'abschluss_ende':a.isoformat() if a else None,
  'abschluss_quelle':quelle,'tage':None,'grund':None}
 if a is None:return {**out,'grund':'Jahresabschluss fehlt'}
 if e.get('method')!=ESTIMATE_METHOD:return {**out,'grund':'Geschaeftsjahresende unbekannt (Konsens fehlt)'}
 try:
  asof=dt.date.fromisoformat(str(e.get('as_of'))[:10]);fe=dt.date.fromisoformat(str(((e.get('periods') or {}).get('0y') or {}).get('fiscal_end'))[:10])
 except ValueError:return {**out,'grund':'Geschaeftsjahresende unbekannt'}
 if (heute-asof).days>ABSCHLUSS_KONSENS_MAX_ALTER_TAGE:return {**out,'grund':'Geschaeftsjahresende unsicher (Konsens zu alt)'}
 try:letztes=fe.replace(year=fe.year-1)
 except ValueError:letztes=fe.replace(year=fe.year-1,day=28)
 tage=(heute-letztes).days;out.update(letztes_gj_ende=letztes.isoformat(),tage=tage)
 if (letztes-a).days<=ABSCHLUSS_GJ_TOLERANZ_TAGE:
  # Die Quelle hat das Jahr, der Block wurde aber verworfen: nicht 'aktuell' (die Bewertung hat keinen Abschluss).
  return {**out,'grund':'Jahresabschluss der Quelle unvollstaendig'} if quelle=='diagnose' else {**out,'status':'aktuell'}
 if tage<0:return {**out,'status':'offen','grund':'Geschaeftsjahresende widerspruechlich'}
 # v3: Liegt der Stichtag des letzten Abschlusses zu einem anderen Zeitpunkt im Jahr als das Geschaeftsjahresende des Konsenses,
 # wurde das Geschaeftsjahr vermutlich umgestellt (FERG 31.07. -> 31.12.). Ein volles Jahr zum neuen Stichtag gibt es dann oft
 # noch nicht, nur einen Uebergangszeitraum; 'ueberfaellig' waere irrefuehrend. Offen mit Grund, nie aktuell.
 if tagesabstand_im_jahr(a,letztes)>ABSCHLUSS_GJ_TOLERANZ_TAGE:
  return {**out,'grund':f'Geschaeftsjahr vermutlich umgestellt (bisher {a.strftime("%d.%m.")}, Konsens {letztes.strftime("%d.%m.")})'}
 return {**out,'status':'frist_laeuft' if tage<=ABSCHLUSS_FRIST_TAGE else 'ueberfaellig'}

def periodic_table(t,attr):
 """yfinance-Tabelle (revenue_estimate, eps_trend) als {Periode: Felder}; Ausfall ergibt {} (Block bleibt offen)."""
 try:
  frame=getattr(t,attr)
  return {} if frame is None or getattr(frame,'empty',False) else json.loads(frame.to_json(orient='index'))
 except Exception:return {}

REAKTION_METHOD='earnings_reaction_2d_local_index_v1'
REAKTION_QUARTALE=8
REAKTION_MAX_LUECKE_TAGE=7
REAKTION_MAX_BETRAG=0.8
TERMINE_NEU_TAGE=30
TERMIN_NAH_TAGE,TERMIN_NAH_NEU_TAGE,TERMIN_FEHLT_NEU_TAGE=21,3,7
LEITINDIZES_PATH=pathlib.Path(__file__).with_name('leitindizes.json')

def termine_abrufen(alt,heute=None):
 """Bekanntgabetage nur neu abfragen, wenn kein Stand da ist, er aelter als TERMINE_NEU_TAGE ist, der naechste Termin vorbei
 ist oder eine Reaktion noch offen ist (spart je Titel eine Yahoo-Anfrage an den uebrigen Tagen)."""
 heute=heute or dt.datetime.now(UTC).date()
 if not alt or alt.get('method')!=REAKTION_METHOD or not alt.get('as_of') or not alt.get('usable'):return True
 try:stand=dt.date.fromisoformat(str(alt['as_of'])[:10])
 except ValueError:return True
 if (heute-stand).days>TERMINE_NEU_TAGE:return True
 n=alt.get('naechster_termin')
 if n and str(n)[:10]<=heute.isoformat():return True
 return any(q.get('grund')=='Kurs nach der Bekanntgabe fehlt noch' for q in alt.get('quartale') or [])

def termin_nah(alt,heute=None):
 """Terminkalender (P77, 26.12.2026): In den TERMIN_NAH_TAGE vor dem Bericht den Termin alle TERMIN_NAH_NEU_TAGE erneuern,
 ohne bekannten Termin alle TERMIN_FEHLT_NEU_TAGE. Yahoo-Termine, die Wochen alt waren, lagen bis zu 13 Tage daneben."""
 heute=heute or dt.datetime.now(UTC).date();alt=alt or {}
 try:
  alter=(heute-dt.date.fromisoformat(str(alt.get('as_of'))[:10])).days
  n=alt.get('naechster_termin')
  if not n:return alter>=TERMIN_FEHLT_NEU_TAGE
  return 0<=(dt.date.fromisoformat(str(n)[:10])-heute).days<=TERMIN_NAH_TAGE and alter>=TERMIN_NAH_NEU_TAGE
 except ValueError:return False

def fehlende_pakete():
 """Pakete, ohne die get_earnings_dates nie gelingt (yfinance liest die Termine per pandas.read_html). Fehlt eines, bricht der
 Lauf vorher ab, statt 1.644 Titel still als „nicht abrufbar“ zu speichern (Fehler vom 29.11.2026)."""
 import importlib.util
 return [m for m in ('lxml',) if importlib.util.find_spec(m) is None]

def termin_tabelle(t,limit=12):
 """get_earnings_dates als Liste {zeit (ISO mit Zone), eps_erwartet, eps_ist, ueberraschung_pct}; Ausfall ergibt None.
 Ein Importfehler ist ein Fehler des Laufs, kein Quellenausfall, und wird nicht verschluckt."""
 try:df=t.get_earnings_dates(limit=limit)
 except ImportError:raise
 except Exception:return None
 if df is None or getattr(df,'empty',True):return None
 out=[]
 for ix,r in df.iterrows():
  out.append({'zeit':ix.isoformat(),'eps_erwartet':number(r.get('EPS Estimate')),'eps_ist':number(r.get('Reported EPS')),'ueberraschung_pct':number(r.get('Surprise(%)'))})
 return out

def reaktionen_aktie(termine,kurse,tz,ys,heute=None):
 """Zwei-Tage-Fenster je berichtetem Quartal: Schluss am letzten Handelstag vor dem Bekanntgabetag bis Schluss am ersten
 Handelstag danach (Ortszeit der Boerse), Dividenden im Fenster zugerechnet. Entscheidung des Nutzers 29.11.2026."""
 from zoneinfo import ZoneInfo   # Standardbibliothek: der Testschritt des Workflows hat kein pandas (Fehler 29.11.2026)
 heute=heute or dt.datetime.now(UTC).date()
 out={'method':REAKTION_METHOD,'source':'Yahoo Finance earnings dates / Tageskurse','source_url':f'https://finance.yahoo.com/quote/{ys}/analysis/',
      'as_of':dt.datetime.now(UTC).isoformat(),'zeitzone':tz,'quartale':[],'naechster_termin':None,'usable':False,'reason':None}
 if termine is None:out['reason']='Bekanntgabetage nicht abrufbar';return out
 daten=[k[0] for k in kurse if k[1] is not None and k[1]>0];schluss={k[0]:k[1] for k in kurse};div={k[0]:(k[2] or 0) for k in kurse}
 kuenftig=[]
 for x in termine:
  try:ts=dt.datetime.fromisoformat(str(x['zeit']))
  except (TypeError,ValueError):continue
  unbekannt=ts.hour==0 and ts.minute==0
  try:tag=(ts.date() if unbekannt or not tz or ts.tzinfo is None else ts.astimezone(ZoneInfo(tz)).date())
  except Exception:tag=ts.date()
  if x['eps_ist'] is None:
   if tag>=heute:kuenftig.append(tag)
   continue
  q={'datum':tag.isoformat(),'zeit_et':x['zeit'],'uhrzeit_unbekannt':unbekannt,'eps_erwartet':x['eps_erwartet'],'eps_ist':x['eps_ist'],'ueberraschung_pct':x['ueberraschung_pct'],
     'vor':None,'nach':None,'dividende':None,'reaktion':None,'index':None,'gegen_markt':None,'grund':None}
  d=tag.isoformat();vor=[k for k in daten if k<d];nach=[k for k in daten if k>d]
  if not vor:q['grund']='Kurs vor der Bekanntgabe fehlt'
  elif not nach:q['grund']='Kurs nach der Bekanntgabe fehlt noch'
  else:
   v,n=vor[-1],nach[0]
   if (dt.date.fromisoformat(n)-dt.date.fromisoformat(v)).days>REAKTION_MAX_LUECKE_TAGE:q['grund']=f'Kursluecke ueber {REAKTION_MAX_LUECKE_TAGE} Tage'
   else:
    dv=sum(div[k] for k in daten if v<k<=n)
    r=(schluss[n]+dv)/schluss[v]-1
    q.update(vor={'datum':v,'schluss':schluss[v]},nach={'datum':n,'schluss':schluss[n]},dividende=round(dv,6))
    if abs(r)>REAKTION_MAX_BETRAG:q['grund']='Kursreaktion ueber 80 %: Datenfehler oder Kapitalmassnahme vermutet'
    else:q['reaktion']=round(r,6)
  out['quartale'].append(q)
 out['quartale']=sorted(out['quartale'],key=lambda q:q['datum'],reverse=True)[:REAKTION_QUARTALE]
 out['naechster_termin']=min(kuenftig).isoformat() if kuenftig else None
 if any(q['reaktion'] is not None for q in out['quartale']):out['usable']=True
 else:out['reason']='Keine berichteten Quartale mit Kursen'
 return out

def leitindex(row,heute=None,liste=None):
 """Gepflegter Leitindex der Heimatboerse (leitindizes.json): Land, Boerse und Waehrung muessen passen, Pruefung gueltig."""
 heute=heute or dt.datetime.now(UTC).date()
 try:d=liste or json.loads(LEITINDIZES_PATH.read_text(encoding='utf-8'))
 except (OSError,ValueError):return None,'Leitindex-Liste fehlt'
 if d.get('method')!='local_benchmark_index_v1':return None,'Leitindex-Liste in unbekanntem Format'
 if not d.get('gueltig_bis') or d['gueltig_bis']<heute.isoformat():return None,'Pruefung der Leitindex-Liste abgelaufen'
 land=row.get('country');boerse=str(row.get('listing_symbol') or '').split(':')[0]
 for o in d.get('offen') or []:
  if o.get('land')==land:return None,o.get('grund')
 for e in d.get('indizes') or []:
  if e['land']==land and boerse in e['boersen']:
   base=lambda c:'GBP' if c in ('GBp','GBX') else c
   if base(row.get('currency'))!=e['waehrung']:return None,f"Waehrung der Notierung ({row.get('currency')}) passt nicht zum Leitindex ({e['waehrung']})"
   return e,None
 return None,'Kein Leitindex fuer diese Boerse hinterlegt'

def reaktion_zusammenfuehren(neu,alt):
 """Yahoo liefert die Termintabelle nicht immer vollstaendig (Probelauf 29.11.2026: ADI-Quartal 19.08. einmal gefehlt).
 Quartale des vorherigen Stands, die im neuen Abruf fehlen, bleiben erhalten (gekennzeichnet: aus_vorstand); neue Werte gehen vor."""
 if not neu or not alt or alt.get('method')!=REAKTION_METHOD:return neu
 da={q['datum'] for q in neu.get('quartale') or []}
 extra=[{**q,'aus_vorstand':True} for q in alt.get('quartale') or [] if q.get('datum') not in da and q.get('reaktion') is not None]
 neu['quartale']=sorted((neu.get('quartale') or [])+extra,key=lambda q:q['datum'],reverse=True)[:REAKTION_QUARTALE]
 if any(q.get('reaktion') is not None for q in neu['quartale']):neu['usable']=True;neu['reason']=None
 return neu

_INDEX_CACHE={}
def index_schluesse(eintrag):
 """Tageskurse des Leitindex, je Lauf einmal abgerufen (Datum Ortszeit -> Schluss); Ausfall ergibt None."""
 sym=eintrag['symbol']
 if sym not in _INDEX_CACHE:
  try:
   import yfinance as yf
   h=yf.Ticker(sym).history(period='5y',interval='1d',auto_adjust=False)
   _INDEX_CACHE[sym]={ix.strftime('%Y-%m-%d'):float(r['Close']) for ix,r in h.iterrows() if number(float(r['Close'])) and float(r['Close'])>0} or None
  except Exception:_INDEX_CACHE[sym]=None
 return _INDEX_CACHE[sym]

def index_einrechnen(block,eintrag,grund,index_schluss):
 """Indexreaktion im selben Fenster (gleiche Handelstage) und Reaktion gegen den Markt; ohne Index offen mit Grund."""
 if not block or not block.get('quartale'):return block
 block['leitindex']={'symbol':eintrag['symbol'],'name':eintrag['name'],'quelle':eintrag['quelle']} if eintrag else None
 block['leitindex_grund']=grund
 for q in block['quartale']:
  q['index']=None;q['gegen_markt']=None
  if q.get('reaktion') is None or not eintrag:continue
  v,n=index_schluss.get(q['vor']['datum']),index_schluss.get(q['nach']['datum'])
  if not v or not n:q['index_grund']='Indexkurs an einem der beiden Tage fehlt';continue
  ri=n/v-1;q['index']=round(ri,6);q['gegen_markt']=round(q['reaktion']-ri,6);q.pop('index_grund',None)
 return block

def recent_splits(t,years=5):
 """Aktiensplits der letzten Jahre (Datum, neue Aktien je alte), fuer die Bereinigung der Jahresaktienzahl. yfinance
 fuehrt auch Abspaltungsfaktoren als Split (DuPont 2,39); die App nutzt nur Standardverhaeltnisse. Ausfall: []."""
 try:
  cut=dt.datetime.now(UTC)-dt.timedelta(days=365*years)
  return [{'date':k.date().isoformat(),'ratio':round(float(v),6)} for k,v in t.splits.items() if k.to_pydatetime().astimezone(UTC)>=cut and number(float(v)) and float(v)>0]
 except Exception:return []

def estimate_table(t):
 """earnings_estimate als {Periode: Felder}; Ausfall ergibt {} (Block bleibt offen, nie geschaetzt)."""
 try:
  frame=t.earnings_estimate
  return {} if frame is None else json.loads(frame.to_json(orient='index'))
 except Exception:return {}

ANALYST_METHOD='yahoo_recommendations_0m_v1'
def analyst_recommendations(frame,ys,now=None):
 """Analystenempfehlungen des laufenden Monats (Yahoo recommendation trend, Zeile period=0m) als Kauf/Halten/Verkauf
 mit Stand und Quelle. Einzige Quelle fuer App und Screener (seit 17.11.2026); die App prueft Alter und Notierung
 erneut. usable=False mit Grund, wenn die Zeile fehlt oder Zahlen ungueltig sind; nie geschaetzt."""
 now=now or dt.datetime.now(UTC)
 out={'method':ANALYST_METHOD,'source':'Yahoo Finance recommendation trend','source_url':f'https://finance.yahoo.com/quote/{ys}/analysis/',
      'as_of':now.isoformat(),'period':'0m','strong_buy':None,'buy':None,'hold':None,'sell':None,'strong_sell':None,'usable':False,'reason':None}
 rows=frame if isinstance(frame,list) else []
 row=next((r for r in rows if isinstance(r,dict) and r.get('period')=='0m'),None)
 if row is None:out['reason']='Keine Empfehlungen fuer den laufenden Monat';return out
 keys={'strong_buy':'strongBuy','buy':'buy','hold':'hold','sell':'sell','strong_sell':'strongSell'}
 for k,v in keys.items():
  x=number(row.get(v))
  out[k]=int(x) if x is not None and x>=0 and float(x).is_integer() else None
 if any(out[k] is None for k in keys):out['reason']='Empfehlungszahlen fehlen oder ungueltig'
 elif sum(out[k] for k in keys)==0:out['reason']='Keine Analystenempfehlungen'
 else:out['usable']=True
 return out

SURPRISE_METHOD='yahoo_earnings_history_v1'
def earnings_surprises(table,ys,now=None):
 """Gewinnueberraschungen der letzten Quartale (Yahoo earnings_history): Quartalsende, Ist-EPS, Schaetzung und daraus
 selbst gerechnet surprise_pct = (Ist - Schaetzung) / |Schaetzung| * 100 (Prozent wie bisher bei Finnhub; Yahoos
 surprisePercent ist ein Anteil und wird nicht uebernommen). Neueste zuerst. Quartale ohne Ist, ohne Schaetzung oder
 mit Schaetzung 0 entfallen. usable=False mit Grund unter 2 Quartalen; die App prueft Alter und Notierung erneut."""
 now=now or dt.datetime.now(UTC)
 out={'method':SURPRISE_METHOD,'source':'Yahoo Finance earnings history','source_url':f'https://finance.yahoo.com/quote/{ys}/analysis/',
      'as_of':now.isoformat(),'quarters':[],'usable':False,'reason':None}
 rows=table if isinstance(table,dict) else {}
 for key,r in rows.items():
  try:end=dt.datetime.fromisoformat(str(key).replace('Z','+00:00')).date()
  except ValueError:continue
  a,e=number((r or {}).get('epsActual')),number((r or {}).get('epsEstimate'))
  if a is None or e is None or e==0:continue
  out['quarters'].append({'quarter_end':end.isoformat(),'eps_actual':a,'eps_estimate':e,'surprise_pct':round((a-e)/abs(e)*100,4)})
 out['quarters'].sort(key=lambda q:q['quarter_end'],reverse=True)
 if len(out['quarters'])<2:out['reason']='Weniger als 2 Quartale mit Ist und Schaetzung'
 else:out['usable']=True
 return out

def earnings_history_table(t):
 """earnings_history als {Quartalsende: Felder}; Ausfall ergibt {} (Block bleibt offen)."""
 try:
  frame=t.earnings_history
  return {} if frame is None else json.loads(frame.to_json(orient='index',date_format='iso'))
 except Exception:return {}

def recommendation_rows(t):
 """recommendations als Liste von Zeilen; Ausfall ergibt [] (Block bleibt offen)."""
 try:
  frame=t.recommendations
  return [] if frame is None else json.loads(frame.to_json(orient='records'))
 except Exception:return []

def collect(row):
 import yfinance as yf
 ys=yahoo_symbol(row); t=yf.Ticker(ys); info=t.get_info()
 if info.get('symbol','').upper()!=ys.upper(): raise ValueError('Yahoo identity mismatch')
 # Abruf wie bisher; dazu Messung je Tabelle und yfinance-Lognachrichten (yahoo_abschluss_diagnose_v1, seit 17.12.2026, P36).
 frames,yahoo_tabellen,yahoo_meldungen=YAHOO_DIAGNOSE.tabellen_abrufen(t,lambda frame:json.loads(frame.to_json(date_format='iso')))
 yahoo_abschluss=YAHOO_DIAGNOSE.diagnose(frames,yahoo_tabellen,yahoo_meldungen,info)
 # Vergleichswerte der neuesten Spalte für die Bestätigung des gehaltenen Blocks (yahoo_abschluss_bestaetigt_v1, 17.12.2026).
 yahoo_abschluss['vergleich']=YAHOO_BESTAETIGUNG.vergleichswerte(frames,info)
 annual=yahoo_annual(frames,info); errors=[]
 # Keep the provider-native annual block for balance-risk ratios. SEC may
 # subsequently replace the valuation block; never merge these risk sources.
 risk_annual=native_risk_annual(annual,row.get('listing_symbol') or row['ticker'])
 cik=str(row.get('cik') or '').strip(); ua=os.getenv('SEC_USER_AGENT','')
 sec_daten=sec_roh=None
 if cik.isdigit() and ua and ys.find('.')<0:
  try:
   cik,sec_roh,sec_daten,sec=sec_abschluss(cik,CIK_VORGAENGER.vorgaenger(row),lambda c:companyfacts(c,ua))
   if sec and int(cik)!=int(row['cik']):
    sec['cik_vorgaenger']=int(cik);errors.append(f'SEC-Abschluss unter der früheren Meldenummer der Firma, CIK {int(cik)} (cik_vorgaenger_v1)')
   if sec and (not annual or not stichtag_aelter(sec['end'],annual['end'])): annual=enrich_matching_annual(sec,annual)
  except Exception: errors.append('SEC unavailable; no replacement fabricated')
 # Reviewed issuer releases bridge the interval before structured 10-K facts
 # appear. Data records, not issuer-specific valuation code; automatically
 # superseded by newer structured statements.
 reviewed=pathlib.Path(__file__).parent/'reviewed'/(re.sub('[^A-Za-z0-9._-]','_',row.get('listing_symbol') or row['ticker'])+'.json')
 if reviewed.exists():
  r=json.loads(reviewed.read_text(encoding='utf-8'))
  if r.get('symbol')==(row.get('listing_symbol') or row['ticker']) and r.get('annual',{}).get('reviewed_at') and r['annual'].get('published_at','9999')<=dt.datetime.now(UTC).date().isoformat():
   if not annual or r['annual']['end']>annual['end']: annual=r['annual']
   else: annual=enrich_matching_annual(annual,r['annual'])
 latest=info.get('lastFiscalYearEnd')
 if annual and latest and dt.datetime.fromtimestamp(latest,UTC).date()>dt.date.fromisoformat(annual['end'])+dt.timedelta(days=35):
  errors.append('Latest completed fiscal year missing from statement sources'); annual=None
 if not annual: errors.append('No current dated annual statements available')
 elif annual['fields'].get('eps_trailing') is None: errors.append('Current annual statements available; diluted EPS missing, earnings multiple excluded')
 diagnostics=annual_diagnostics(annual,frames,info)
 # Kurshistorie unbereinigt (Schlusskurs und Dividende je Tag) für die Kennzahlen je Aktie (seit 26.11.2026).
 per_share=None
 try:
  # 20 Jahre (seit 27.11.2026, vorher 6) für die SEC-Jahre. Yahoo-Kurse sind split-bereinigt, nicht dividendenbereinigt.
  h=t.history(period='20y',interval='1d',auto_adjust=False,actions=True)
  kurse=[(ix.strftime('%Y-%m-%d'),number(float(r['Close'])),number(float(r.get('Dividends',0) or 0))) for ix,r in h.iterrows()]
  per_share=kennzahlen_jahre(frames,info,kurse)
  # Früher geliefertes EPS vor dem SEC-Abgleich einsetzen (seit 12.12.2026), sonst fehlt jedes Abgleichsjahr.
  ps_eps_halten(per_share['jahre'],row.get('_ps_eps') or {},recent_splits(t))
  reaktion=reaktionen_aktie(termin_tabelle(t),kurse,str(h.index.tz) if getattr(h.index,'tz',None) else None,ys) if row.get('_termine_abrufen') else None
  if sec_daten is not None:
   import hashlib
   alle_splits=recent_splits(t,years=SEC_PS_MAX_JAHRE+2)
   try:
    sj,sb,grund=sec_jahre_je_aktie(sec_daten,cik,kurse,alle_splits,per_share['jahre'],info,hashlib.sha256(sec_roh).hexdigest(),stamp())
    if sb:per_share['jahre']=sorted(per_share['jahre']+sj,key=lambda x:x['end']);per_share['sec']=sb
    else:per_share['sec_status']=grund
   except Exception:per_share['sec_status']='SEC-Jahre je Aktie: Auswertung fehlgeschlagen'
  # Japan: EDINET-Fünfjahresübersichten aus dem Tageslauf daily-risk (seit 27.11.2026).
  if str(row.get('isin','')).startswith('JP'):
   try:
    pfad=pathlib.Path(os.getenv('FUNDAMENTAL_EDINET_PATH',str(pathlib.Path(__file__).resolve().parents[1]/'daten'/'cf_edinet_je_aktie.json')))
    st=json.loads(pfad.read_text(encoding='utf-8')) if pfad.exists() else {}
    eintrag=(st.get('stocks') or {}).get(row.get('listing_symbol')) if st.get('method')=='edinet_summary_per_share_v1' else None
    ej,eb,grund=edinet_jahre_je_aktie(eintrag,row,kurse,recent_splits(t,years=12),per_share['jahre'],info)
    if eb:per_share['jahre']=sorted(per_share['jahre']+ej,key=lambda x:x['end']);per_share['edinet']=eb
    else:per_share['edinet_status']=grund
   except Exception:per_share['edinet_status']='EDINET-Jahre je Aktie: Auswertung fehlgeschlagen'
 except Exception: errors.append('Kurshistorie für Kennzahlen je Aktie nicht verfügbar')
 # Operating-Leasing zum Stichtag des endgültigen Jahresabschlusses aus derselben SEC-Antwort (seit 23.11.2026, operating_lease.py).
 lease=None
 if sec_daten is not None:
  import hashlib
  try: lease=operating_lease(sec_daten,annual,cik,hashlib.sha256(sec_roh).hexdigest(),stamp())
  except (ValueError,TypeError,KeyError): lease=None
 currency=info.get('currency'); observed=info.get('regularMarketTime')
 market={k:number(info.get(v)) for k,v in {'price':'regularMarketPrice','shares_out':'sharesOutstanding','52w_high':'fiftyTwoWeekHigh','52w_low':'fiftyTwoWeekLow','target_mean':'targetMeanPrice','analyst_count':'numberOfAnalystOpinions','beta':'beta','implied_shares_out':'impliedSharesOutstanding'}.items()}
 references={}
 reference_path=os.getenv('FUNDAMENTAL_REFERENCES_PATH')
 if reference_path:
  try: references=json.loads(pathlib.Path(reference_path).read_text(encoding='utf-8'))
  except (OSError,ValueError):pass
 basis_path=pathlib.Path(__file__).parent/'share_basis.json'
 bases=json.loads(basis_path.read_text(encoding='utf-8')) if basis_path.exists() else {}
 return {'stammkapital_roh':STAMMKAPITAL.roh(frames,row.get('playbook'),info.get('financialCurrency'),stamp(),f'https://finance.yahoo.com/quote/{ys}/balance-sheet/'),
  'risk_annual':risk_annual,'annual_diagnostics':diagnostics,'fx':references.get('fx'),'share_basis':bases.get(row.get('listing_symbol') or row['ticker']) or ordinary_basis(row,annual,currency,f'https://finance.yahoo.com/quote/{ys}/'),'schema':1,'symbol':row.get('listing_symbol') or row['ticker'],'yahoo_symbol':ys,'retrieved_at':stamp(),'latest_fiscal_end':dt.datetime.fromtimestamp(latest,UTC).date().isoformat() if latest else None,'geschaeftsjahr_fehlt':GESCHAEFTSJAHR_ERSATZ.beide_daten_fehlen(info),'annual':annual,'market':{'currency':currency,'quote_at':dt.datetime.fromtimestamp(observed,UTC).isoformat() if observed else None,'source':'Yahoo Finance','source_url':f'https://finance.yahoo.com/quote/{ys}/','fields':market},'cash_history':yahoo_cash_history(frames,info),'estimates':consensus_estimates(estimate_table(t),info,ys),'revenue_estimates':revenue_estimates(periodic_table(t,'revenue_estimate'),periodic_table(t,'eps_trend'),info,ys),'analysts':analyst_recommendations(recommendation_rows(t),ys),'surprises':earnings_surprises(earnings_history_table(t),ys),'quartal_konsens':quartal_konsens(estimate_table(t),periodic_table(t,'revenue_estimate'),info,ys),'quartal_ist':quartal_ist(quartal_tabelle(t),info,ys) if row.get('_quartale_abrufen') else None,'splits':recent_splits(t),'operating_lease':lease,'per_share':per_share,'marktreaktion':reaktion,'yahoo_abschluss':yahoo_abschluss,'issues':errors}
def select_registered_rows(universe,index,symbols):
 registry=index.setdefault('registered',{})
 # Remember explicit requests even if their first provider request fails.
 all_rows={k:dict(v) for k,v in registry.items()}
 for row in universe:
  key=row.get('listing_symbol') or row.get('ticker')
  if key:
   ticker=row.get('ticker')
   if ticker and row.get('listing_symbol') and not listing_matches(ticker,key):
    index.setdefault('identity_rejected',{})[str(ticker)]={'rejected_listing':key,'at':stamp()}
    # Never transfer contaminated name/ISIN/CIK or financials to a repaired key.
    if '.' in ticker:
     base,suffix=ticker.upper().rsplit('.',1); exchanges=SUFFIXES.get(suffix)
     if exchanges:
      correct=exchanges[0]+':'+base
      all_rows[correct]={'ticker':ticker,'listing_symbol':correct}
    continue
   all_rows[key]=row
 # Migrate old successful on-demand observations into recurring coverage.
 for key in index.get('listings',{}):
  if key not in {v['rejected_listing'] for v in index.get('identity_rejected',{}).values()} and key not in all_rows and re.fullmatch(r'[A-Z0-9._-]+:[A-Z0-9._-]+',key):
   all_rows[key]={'listing_symbol':key,'ticker':key}
 wanted={x.strip().upper() for x in symbols.split(',') if x.strip()}
 if wanted:
  selected={k:v for k,v in all_rows.items() if k.upper() in wanted or str(v.get('ticker','')).upper() in wanted}
  found={str(v.get(k,'')).upper() for v in selected.values() for k in ('listing_symbol','ticker')}
  for key in wanted-found:
   if not re.fullmatch(r'[A-Z0-9._-]+:[A-Z0-9._-]+',key): raise ValueError('Unknown ticker requires EXCHANGE:SYMBOL')
   selected[key]={'listing_symbol':key,'ticker':key}
  for key,row in selected.items():
   registry[key]={k:row[k] for k in ('listing_symbol','ticker','cik') if k in row}
  return list(selected.values())
 return list(all_rows.values())

def schulden_einsetzen(data,row):
 """Fehlende Gesamtschulden (seit 06.12.2026, schulden.py): SEC-Finanzschulden desselben 10-K, sonst geprüfte Schuldenfreiheit.
 Seit 31.12.2026 (schulden_bericht_v1, P118) zusätzlich: belegte Schulden statt eines geprüft unvollständigen Anbieterwerts."""
 return SCHULDEN.bericht_einsetzen(SCHULDEN.frei_einsetzen(SCHULDEN.sec_einsetzen(data),row),row)
def eps_pruefen(data):
 """EPS-Plausibilität (seit 06.12.2026, eps_pruefung.py): Ausreißer gegen Gewinn ÷ Aktien nur mit Zweitquelle."""
 # Seit 22.12.2026 (P46): vorher belegte Einheitenfehler der Aktienzahl berichtigen (aktien_einheit_v1), sonst ist der Maßstab falsch.
 return EPS_PRUEFUNG.pruefen(AKTIEN_EINHEIT.berichtigen(data),_edinet_doc(),EPS_ZWEIT.freigabe_laden())
def schulden_nachtragen(rows,out,index):
 """Ohne Abruf auf alle gespeicherten Dateien anwenden, damit die Regel nicht erst beim nächsten Abruf des Titels greift."""
 n=0;sec_titel=UMBAU_MELDUNG.sec_laden(out.parent/'cf_sec_8k.json')
 for row in rows:
  fn=index['listings'].get(row.get('listing_symbol') or row['ticker'])
  if not fn or not (out/fn).exists():continue
  try:data=json.loads((out/fn).read_text(encoding='utf-8'))
  except ValueError:continue
  vorher=json.dumps(data,sort_keys=True)
  data=BUCHWERT_BERICHT.einsetzen(EPS_BERICHT.einsetzen(SPLIT_BASIS.reihe(ps_eps_nachtragen(eps_pruefen(SPLIT_BASIS.jahresabschluss(schulden_einsetzen(gewinn_edinet_einsetzen(data,_edinet_doc(),row.get('isin')),row))))),row.get('isin')),row.get('isin'))
  data=EPS_EDINET_JAHR.einsetzen(data,_edinet_doc(),row.get('isin'))
  data=JAHR_BERICHT.einsetzen(SUBSTANZWERT_BERICHT.einsetzen(data,row.get('isin')),row.get('isin'))
  data=UMBAU_MELDUNG.einsetzen(data,row,sec_titel)
  data=CASH_EDINET.einsetzen(data,CASH_EDINET.cash_laden(),_edinet_doc(),row.get('isin'))
  data=UMSATZ_ROIC.einsetzen(data,UMSATZ_ROIC.archiv_laden(out.parent/'roic_archiv',data.get('symbol')),row.get('isin'),stamp()[:10])
  data=EIGENKAPITAL_BERICHT.einsetzen(data,row.get('isin'),stamp()[:10])
  if json.dumps(data,sort_keys=True)!=vorher:save(out/fn,data);n+=1
 print(f'Gesamtschulden, EDINET-Gewinn, EDINET-Cashflow-Jahr, Split-Basis, EPS-Prüfung, EPS je Aktie, EPS aus Geschäftsberichten und ROIC-Umsatz nachgetragen: {n}')
 return n
def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--universe',default='daten/cf_universum.json');ap.add_argument('--out',default='daten/fundamentals');ap.add_argument('--symbols',default='');ap.add_argument('--budget-min',type=float,default=120);ap.add_argument('--child');ap.add_argument('--result');args=ap.parse_args()
 if args.child:
  save(pathlib.Path(args.result),collect(json.loads(args.child)));return
 if fehlende_pakete():sys.exit('Fehlende Pakete fuer die Bekanntgabetage: '+', '.join(fehlende_pakete()))
 out=pathlib.Path(args.out); rows=json.loads(pathlib.Path(args.universe).read_text(encoding='utf-8'))['kandidaten']
 index_path=out/'index.json'; index=json.loads(index_path.read_text(encoding='utf-8')) if index_path.exists() else {'schema':1,'listings':{},'attempts':{}}
 index.setdefault('failures',{})
 index.setdefault('annualSupply',{})
 rows=select_registered_rows(rows,index,args.symbols)
 save(index_path,index) # Persist enrollment before network requests or budget expiry.
 rows=order_rows(rows,index,out.parent/'cf_risk_queue.json',time.time())
 references={'retrieved_at':stamp(),'issues':[]}
 try:references['fx']=fetch_ecb()
 except Exception:references['issues'].append('ECB reference rates unavailable; no rate substituted')
 ua=os.getenv('SEC_USER_AGENT','')
 if ua and any(not r.get('cik') for r in rows):
  try:
   ciks=fetch_sec_listings(ua)
   for row in rows:
    key=row.get('listing_symbol') or row['ticker']
    if not row.get('cik') and key in ciks: row['cik']=ciks[key]
  except Exception:references['issues'].append('SEC listing map unavailable; existing identifiers retained')
 reference_path=out/'references.json';save(reference_path,references)
 os.environ['FUNDAMENTAL_REFERENCES_PATH']=str(reference_path.resolve())
 deadline=time.monotonic()+args.budget_min*60; success=failed=skipped_cooldown=0
 for row in rows:
  if time.monotonic()+50>deadline: break
  symbol=row.get('listing_symbol') or row['ticker']; filename=re.sub('[^A-Za-z0-9._-]','_',symbol)+'.json'; dest=out/filename; temp=out/(filename+'.pending')
  if not args.symbols and not corrected_london_retry(row,index['failures'].get(symbol)) and not due(index['failures'].get(symbol),time.time()):
   skipped_cooldown+=1;continue
  out.mkdir(parents=True,exist_ok=True)
  try:
   yahoo_symbol(row) # Validate mappings before starting a network subprocess.
   old=json.loads(dest.read_text(encoding='utf-8')) if dest.exists() else None
   # ROIC-Umsatz des Vorstands zurücknehmen (umsatz_roic_jahr_v1, P97): Der Abgleich unten darf ihn nicht für eine zweite Quelle halten.
   old=UMSATZ_ROIC.ohne_ersatz(old)
   # Ebenso Eigenkapital und EPS aus der Jahresreihe (P103); beide werden unten neu belegt.
   old=EIGENKAPITAL_BERICHT.ohne_ersatz(JAHRESREIHE_ERSATZ.ohne_ersatz(old))
   ta=termine_abrufen((old or {}).get('marktreaktion'))
   # Der Kalender erneuert nur die Termine; die Quartals-GuV folgt weiter allein termine_abrufen.
   kind={**row,'_termine_abrufen':ta or termin_nah((old or {}).get('marktreaktion')),'_quartale_abrufen':quartale_abrufen((old or {}).get('quartal_ist'),ta),
    '_ps_eps':ps_eps_kandidaten(symbol,yahoo_symbol(row),old)}
   result=subprocess.run([sys.executable,__file__,'--child',json.dumps(kind),'--result',str(temp)],timeout=45,capture_output=True)
   if result.returncode or not temp.exists(): raise ValueError('collector failed')
   data=json.loads(temp.read_text(encoding='utf-8'))
   # Marktreaktion (seit 29.11.2026): ohne Neuabruf den gespeicherten Stand behalten; Leitindex je Lauf einmal abrufen.
   # Quartale (seit 30.11.2026): Ist-Zahlen nur beim Terminabruf neu, sonst gespeicherter Stand; Halbjahresberichter offen.
   data['quartal_ist']=quartale_zusammenfuehren(data.get('quartal_ist'),(old or {}).get('quartal_ist'))
   data['quartal_konsens']=halbjahr_pruefen(data.get('quartal_konsens'),data.get('quartal_ist'),data.get('surprises'))
   if data.get('marktreaktion') is None and (old or {}).get('marktreaktion'):data['marktreaktion']=old['marktreaktion']
   else:data['marktreaktion']=reaktion_zusammenfuehren(data.get('marktreaktion'),(old or {}).get('marktreaktion'))
   if data.get('marktreaktion'):
    eintrag,lgrund=leitindex(row)
    schl=index_schluesse(eintrag) if eintrag else None
    if eintrag and schl is None:eintrag,lgrund=None,'Kurse des Leitindex nicht abrufbar'
    data['marktreaktion']=index_einrechnen(data['marktreaktion'],eintrag,lgrund,schl or {})
   # Never overwrite a newer retained annual block with an older/missing one.
   data=preserve_annual(data,old)
   # Kurs, Aktienzahl und Analystenziel rund um einen Split (split_markt_v1, seit 30.12.2026, P102); die App sperrt bei gemischtem Stand.
   data=SPLIT_MARKT.pruefen(data,old,stamp()[:10])
   # Eigenkapital der Stammaktionäre (stammkapital_v1, seit 28.12.2026, P82): auch für den behaltenen Abschluss.
   data=STAMMKAPITAL.einsetzen(data,old,row.get('playbook'))
   data=basis_nachtragen(data,row)   # Aktienbasis auch fuer den behaltenen Abschluss (P57, 23.12.2026)
   data=eps_halten(data,old)
   data=edinet_einsetzen(data,_edinet_doc())
   data=gewinn_edinet_einsetzen(data,_edinet_doc(),row.get('isin'))
   data=roic_einsetzen(data,roic_zeilen)
   # Vertauschte Geschäftsjahre in Japan (jahrestausch_edinet_v1, seit 22.12.2026, P47): Umsatz und EBIT des belegten Jahres.
   data=JAHRESTAUSCH.abschluss(data,old,_edinet_doc(),roic_zeilen,row.get('isin'),data.get('retrieved_at'))
   data=schulden_einsetzen(data,row)
   data=SPLIT_BASIS.jahresabschluss(data)   # split_basis_v1 (13.12.2026): Aktienbasis des Kurses, nur mit Beleg
   data=eps_pruefen(data)
   data=ps_eps_nachtragen(data,old)
   data=SPLIT_BASIS.reihe(data)
   data=per_share_archivieren(data,old)
   # Gehaltenen Yahoo-Block bestätigen, wenn nur die Umsatzzeile fehlt (yahoo_abschluss_bestaetigt_v1, seit 17.12.2026, P36).
   data=YAHOO_BESTAETIGUNG.bestaetigen(data)
   # EPS aus dem Geschäftsbericht (eps_geschaeftsbericht_v1, seit 21.12.2026): nur ohne Anbieter-EPS, gleiche ISIN und Währung,
   # Jahresgewinn auf 2 % gleich; auch die Jahre je Aktie. Nach Split-Basis und Archiv, damit nichts den Wert überschreibt.
   data=EPS_BERICHT.einsetzen(data,row.get('isin'))
   # Fehlendes EPS einzelner japanischer Jahre aus der EDINET-Fünfjahresübersicht (eps_edinet_jahr_v1, seit 01.01.2027, P109).
   data=EPS_EDINET_JAHR.einsetzen(data,_edinet_doc(),row.get('isin'))
   # Geschäftsjahresende der Schätzung aus dem Abschluss, wenn Yahoo keines nennt (geschaeftsjahr_abschluss_v1, seit 31.12.2026, P115).
   data=GESCHAEFTSJAHR_ERSATZ.einsetzen(data,old)
   # Buchwert je Aktie aus dem Bericht (buchwert_geschaeftsbericht_v1, seit 26.12.2026, P79): bisher nur Investec.
   data=BUCHWERT_BERICHT.einsetzen(data,row.get('isin'))
   # Substanzwert einer Beteiligungsholding (substanzwert_bericht_v1, seit 27.12.2026, P84): bisher nur Porsche SE.
   data=SUBSTANZWERT_BERICHT.einsetzen(data,row.get('isin'))
   # Fehlendes ältestes Geschäftsjahr aus dem Originalbericht (jahr_bericht_v1, seit 30.12.2026, P106): bisher nur SanDisk.
   data=JAHR_BERICHT.einsetzen(data,row.get('isin'))
   # Käufe und Verkäufe laut SEC (umbau_nach_abschluss_v1, seit 27.12.2026, P81): hier nur der bisherige Block, neu gesetzt am Laufende.
   data=UMBAU_MELDUNG.einsetzen(data,row,{},(old or {}).get('umbau_meldung'))
   # Fehlendes Geschäftsjahr der Cashflow-Reihe aus EDINET (cash_edinet_v1, seit 28.12.2026, P91).
   data=CASH_EDINET.einsetzen(data,CASH_EDINET.cash_laden(),_edinet_doc(),row.get('isin'))
   # ROIC-Quartals-EPS als Rohblock für genau eine Quartalslücke (roic_quartal_v1, seit 20.12.2026, P41); die App entscheidet.
   data=ROIC_QUARTALE.einsetzen({**data,'quartal_roic':(old or {}).get('quartal_roic')},row.get('isin'),ROIC_QUARTALE.roic_aufloesen,ROIC_QUARTALE.roic_abrufen)
   # ROIC-Quartals-GuV (Umsatz, EBIT, Gewinn, Aktienzahl) für die eigene Schätzung (roic_quartal_guv_v1, seit 22.12.2026, P28).
   data=ROIC_QUARTAL_GUV.einsetzen(data,(old or {}).get('quartal_guv'),row.get('isin'),ROIC_QUARTALE.roic_aufloesen,ROIC_QUARTALE.roic_abrufen)
   data=JAHRESTAUSCH.reihen(data)
   # Jahresumsatz aus ROIC, wenn der SEC-Umsatz nur ein Teil ist (umsatz_roic_jahr_v1, seit 29.12.2026, P97).
   data=UMSATZ_ROIC.einsetzen(data,UMSATZ_ROIC.archiv_laden(out.parent/'roic_archiv',symbol),row.get('isin'),stamp()[:10])
   # Fehlendes Eigenkapital (US-Titel) und EPS (geprüfte Liste) aus der Jahresreihe (eigenkapital_jahresreihe_v1, seit 30.12.2026, P103).
   data=JAHRESREIHE_ERSATZ.einsetzen(data,row.get('isin'),stamp()[:10])
   # Eigenkapital aus dem Geschäftsbericht, geprüfte Liste (eigenkapital_geschaeftsbericht_v1, seit 01.01.2027, P109).
   data=EIGENKAPITAL_BERICHT.einsetzen(data,row.get('isin'),stamp()[:10])
   # ROIC-Abschluss für ein Geschäftsjahr, das Yahoo nennt, aber nicht liefert (roic_abschluss_v1, seit 22.12.2026, P36). Eigener
   # Block neben dem gespeicherten Abschluss; die App prüft ihn beim Lesen neu.
   data=ROIC_ABSCHLUSS.einsetzen(data,(old or {}).get('annual_roic'),row.get('isin'),ROIC_QUARTALE.roic_aufloesen,ROIC_ABSCHLUSS.roic_abrufen,_edinet_doc())
   index['annualSupply'][symbol]={**annual_supply_status(ROIC_ABSCHLUSS.wirksam(data),time.time()),'checkedAt':stamp()}
   save(dest,data);index['listings'][symbol]=filename;index['failures'].pop(symbol,None);success+=1
  except Exception as exc:
   failed+=1
   reason='timeout' if isinstance(exc,subprocess.TimeoutExpired) else 'mapping' if isinstance(exc,ValueError) and str(exc)!='collector failed' else 'provider_or_identity'
   index['failures'][symbol]=queue_failed(index['failures'].get(symbol),reason,stamp(),time.time())
   try:index['failures'][symbol]['mapped_symbol']=yahoo_symbol(row)
   except ValueError:pass
  finally:
   temp.unlink(missing_ok=True);index['attempts'][symbol]=stamp();index['generated_at']=stamp();index['last_run']={'success':success,'failed':failed};save(index_path,index)
 schulden_nachtragen(rows,out,index)
 # EZB-Kurs je Geschäftsjahr bei zwei Währungen (ezb_jahreskurs_v1, seit 01.01.2027, P127): nach allen Regeln der Jahresreihe.
 EZB_JAHRESKURS.nachtragen(out,index['listings'].values(),save,stamp())
 report={'generated_at':stamp(),'requested_unique':len(rows),'covered':0,'missing':[],'without_annual':[],'annual_currency_mismatch':[],'missing_analyst':[],'missing_debt':[],'missing_eps':[],'minor_unit_difference':[],'annual_gap_reasons':{},'annual_overdue':[],'annual_due':0,'annual_overdue_rule':f'{ABSCHLUSS_FRIST_METHOD}: Geschaeftsjahr seit mehr als {ABSCHLUSS_FRIST_TAGE} Tagen beendet, kein Abschluss dafuer'}
 diagnosen=[]
 for row in rows:
  symbol=row.get('listing_symbol') or row['ticker']; filename=index['listings'].get(symbol)
  if not filename or not (out/filename).exists(): report['missing'].append(symbol);continue
  data=json.loads((out/filename).read_text(encoding='utf-8')); report['covered']+=1
  # ROIC-Abschluss (roic_abschluss_v1): Titel mit Lücke, übernommen oder mit Grund offen; Fristen gelten für den wirksamen Abschluss.
  rb=data.get('annual_roic')
  if rb:report.setdefault('roic_abschluss',{})[symbol]={'usable':rb.get('usable'),'end':rb.get('end'),'grund':rb.get('grund'),'eps_beleg':(rb.get('eps_beleg') or {}).get('art')}
  data=ROIC_ABSCHLUSS.wirksam(data)
  diagnosen.append({'yahoo_abschluss':data.get('yahoo_abschluss')})
  annual=data.get('annual'); market=data.get('market',{})
  if not annual:
   report['without_annual'].append(symbol)
   report['annual_gap_reasons'][symbol]=data.get('annual_diagnostics',{'state':'not_classified'})
  elif annual.get('currency')!=market.get('currency'):
   report['annual_currency_mismatch'].append(symbol)
   if annual.get('currency')=='GBP' and market.get('currency') in ('GBp','GBX'): report['minor_unit_difference'].append(symbol)
  if annual and annual.get('fields',{}).get('eps_trailing') is None: report['missing_eps'].append(symbol)
  if not market.get('fields',{}).get('target_mean'): report['missing_analyst'].append(symbol)
  if annual and annual.get('fields',{}).get('total_debt') is None: report['missing_debt'].append(symbol)
  # Ueberfaellige Jahresabschluesse (seit 30.11.2026): gezaehlt und mit Stichtagen gelistet.
  af=abschluss_frist(data)
  if af['status']=='ueberfaellig':report['annual_overdue'].append({'symbol':symbol,'letztes_gj_ende':af['letztes_gj_ende'],'abschluss_ende':af['abschluss_ende'],'abschluss_quelle':af['abschluss_quelle'],'tage':af['tage']})
  elif af['status']=='frist_laeuft':report['annual_due']+=1
 # Yahoo-Jahresabschluss (yahoo_abschluss_diagnose_v1, seit 17.12.2026): gehaltene Blöcke zählen oben als abgedeckt; hier
 # Gründe je Lauf und Anteil der abgelaufenen gehaltenen Blöcke. Vorher blieb der Ausfall ab 07.12.2026 so unbemerkt.
 report['yahoo_abschluss'],yahoo_warnung=YAHOO_DIAGNOSE.bericht(diagnosen,index.get('annualSupply'))
 save(out/'coverage.json',report)
 print(json.dumps({'coverage':{k:len(v) if isinstance(v,list) else v for k,v in report.items()}}))
 if yahoo_warnung:print('::warning::'+yahoo_warnung)
 if report['annual_overdue']:
  # Sichtbar im Lauf-Log (GitHub-Annotation), ohne den Lauf scheitern zu lassen.
  print(f"::warning::Jahresabschluss ueberfaellig bei {len(report['annual_overdue'])} Titeln: "+', '.join(f"{x['symbol']} (GJ {x['letztes_gj_ende']}, {x['tage']} Tage)" for x in report['annual_overdue'][:20]))
 print(json.dumps({'success':success,'failed':failed,'queued':len(rows)-success-failed-skipped_cooldown,'skipped_cooldown':skipped_cooldown}))
 if not success and not skipped_cooldown: raise SystemExit(1)
if __name__=='__main__': main()
