import datetime as dt,unittest
from share_basis_rule import ordinary_basis,basis_nachtragen
D=dt.date(2026,11,10);Y='https://finance.yahoo.com/quote/X/'
class ShareBasisRule(unittest.TestCase):
 def row(self,**k):return {'listing_symbol':'OTC:KYCCF','ticker':'KYCCF','isin':'JP3236200006','security_type':'stock','share_class':None,**k}
 def test_foreign_ordinary_gets_one_to_one_basis(self):
  b=ordinary_basis(self.row(),{'currency':'JPY'},'USD',Y,D)
  self.assertEqual((b['kind'],b['ordinary_shares_per_unit'],b['report_currency'],b['quote_currency'],b['annual_eps_basis'],b['reviewed_at']),('ordinary',1,'JPY','USD','ordinary','2026-11-10'))
  self.assertEqual(ordinary_basis(self.row(listing_symbol='LSE:DGE',isin='GB0002374006'),{'currency':'USD'},'GBp',Y,D)['quote_currency'],'GBp')
 def test_depositary_receipts_and_unclear_cases_excluded(self):
  for row,ann,q in [(self.row(security_type='dr'),'JPY','USD'),(self.row(isin='US8740391003'),'TWD','USD'),(self.row(share_class='B'),'JPY','USD'),(self.row(isin='bad'),'JPY','USD'),
                    (self.row(),'USD','USD'),(self.row(),'GBP','GBp'),(self.row(),None,'USD'),(self.row(security_type=None),'JPY','USD')]:
   self.assertIsNone(ordinary_basis(row,{'currency':ann} if ann else None,q,Y,D),row)
  self.assertIsNone(ordinary_basis(self.row(),{'currency':'JPY'},'USD','http://x',D))
class GepruefteKlasse(unittest.TestCase):
 # P56 (23.12.2026): Die ISIN-Korrektur setzt share_class 'B'; Maersk B und Rockwool B bleiben trotzdem Stammaktien.
 R={'listing_symbol':'CPH:MAERSK_B','ticker':'MAERSK-B.CO','isin':'DK0010244508','security_type':'stock','share_class':'B','listing_reference_status':'applied','listing_reference_sources':['https://x']}
 def basis(self,**k):return ordinary_basis({**self.R,**k},{'currency':'USD'},'DKK',Y,D)
 def test_gepruefte_stammaktienklasse(self):self.assertEqual(self.basis()['ordinary_shares_per_unit'],1)
 def test_ungeprueft_oder_andere_art_offen(self):
  for k in ({'listing_reference_status':None},{'listing_reference_status':'expired'},{'listing_reference_sources':[]},{'share_class':'Vorzug'},{'share_class':'Partizipationsschein'},{'security_type':'dr'}):
   self.assertIsNone(self.basis(**k),k)
class Nachtragen(unittest.TestCase):
 # P57 (23.12.2026): Yahoo ohne Abschluss, der behaltene Block kommt erst danach dazu.
 R={'listing_symbol':'LSE:DGE','ticker':'DGE.L','isin':'GB0002374006','security_type':'stock','share_class':None}
 def data(self,**k):return {'symbol':'LSE:DGE','market':{'currency':'GBp','source_url':Y},'annual':{'currency':'USD'},'share_basis':None,**k}
 def test_behaltener_abschluss_bekommt_basis(self):
  b=basis_nachtragen(self.data(),self.R,D)['share_basis'];self.assertEqual((b['report_currency'],b['quote_currency'],b['method']),('USD','GBp','rule_ordinary_share_isin_v1'))
 def test_vorhandene_basis_bleibt(self):
  alt={'symbol':'LSE:DGE','kind':'ADR'};self.assertIs(basis_nachtragen(self.data(share_basis=alt),self.R,D)['share_basis'],alt)
 def test_sonst_offen(self):
  for d,r in ((self.data(annual=None),self.R),(self.data(market=None),self.R),(self.data(annual={'currency':'GBP'}),self.R),(self.data(symbol='LSE:XXX'),self.R),
              (self.data(),{**self.R,'security_type':'dr'}),(self.data(),{**self.R,'isin':'US25243Q2057'}),(self.data(),{**self.R,'share_class':'Vorzug'})):
   self.assertIsNone(basis_nachtragen(d,r,D)['share_basis'],(d,r))
if __name__=='__main__':unittest.main()
