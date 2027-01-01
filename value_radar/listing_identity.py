"""Exact ticker/venue identity. Search ranking is never identity evidence."""
import re
SUFFIXES={
 'DE':('XETR',),'F':('FRA',),'L':('LSE',),'IL':('LSE',),
 'PA':('EPA','EURONEXT'),'AS':('AMS','EURONEXT'),'BR':('EBR','EURONEXT'),
 'IR':('ISE','DUB','EURONEXT'),'LS':('ELI','EURONEXT'),'MI':('MIL',),'MC':('BME',),
 'WA':('GPW',),'AT':('ATHEX',),'SW':('SIX',),'VX':('SIX',),'ST':('STO',),
 'HE':('HEL',),'OL':('OSL',),'CO':('CPH',),'VI':('VIE',),'T':('TSE','TYO','JPX'),
 'HK':('HKEX','HKG'),'TO':('TSX',),'AX':('ASX',),'BK':('SET',),'KL':('MYX',),
 'MU':('MUN',),'BE':('BER',),'SG':('STU',),'DU':('DUS',),'HM':('HAM',),'HA':('HAN',)}
def listing_matches(ticker,listing):
 q=str(ticker or '').strip().upper();s=str(listing or '').strip().upper()
 if not q or ':' not in s:return False
 if ':' in q:return q==s
 ex,base=s.split(':',1)
 if q in ('BRK.A','BRK.B'):q=q.replace('.','-')
 if '.' in q:
  wanted,suffix=q.rsplit('.',1)
  if ex not in SUFFIXES.get(suffix,()):return False
  # Market-specific notation only: preserve every share-class character.
  if ex in ('STO','CPH','HEL'):
   # Gattungsbuchstabe (VOLV_B) oder zweibuchstabige Laenderlinie (NDA_FI, seit 12.11.2026): nur das Trennzeichen wird vereinheitlicht.
   def class_key(v):return re.sub(r'[._ -]([A-Z]{1,2})$',r'-\1',v)
   return class_key(base)==class_key(wanted)
  if ex=='LSE':return base.rstrip('.')==wanted.rstrip('.')
  if ex in ('HKEX','HKG'):return base.lstrip('0')==wanted.lstrip('0')   # 0700.HK = HKEX:700 (hongkong_kuerzel_v1, P133)
  return base==wanted
 return ex in ('NASDAQ','NYSE','NYSEAMERICAN','AMEX','OTC') and base.replace('.','-')==q
def select_listing(ticker,hits):
 eligible=[r for r in hits if listing_matches(ticker,r.get('symbol'))]
 if not eligible:return None
 eligible.sort(key=lambda r:(r.get('symbol','').startswith('OTC:'),r.get('is_primary') is not True))
 best=eligible[0]
 if any(r.get('symbol')==best.get('symbol') and r.get('isin') and best.get('isin') and r['isin']!=best['isin'] for r in eligible):return None
 return best


