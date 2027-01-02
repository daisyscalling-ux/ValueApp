"""Abschluesse nach einem Boersenwechsel (boersenwechsel_v1, P109, 02.01.2027)."""
import copy,sys,unittest
from pathlib import Path
from unittest.mock import patch
sys.path[:0]=[str(Path(__file__).resolve().parents[1]),str(Path(__file__).resolve().parents[1]/'fundamental_export')]
import roic
import roic_quartale as Q

PROFIL={'isin':'US37045V1008','cik':'0001467858'}
def welt(**neu):
    w={'company/profile/NASDAQ:GM':{'data':[dict(PROFIL)]},'company/profile/NYSE:GM':{'data':[dict(PROFIL)]},
       'stock-prices/latest/NASDAQ:GM':{'data':[{'date':'2026-12-31','currency':'USD','close':90.31}]},
       'stock-prices/latest/NYSE:GM':{'data':[{'date':'2026-11-16','currency':'USD','close':83.67}]},
       'fundamental/enterprise-value/NASDAQ:GM':{'data':[]},
       'fundamental/enterprise-value/NYSE:GM':{'data':[{'symbol':'NYSE:GM','period_end_date':'2025-12-31','ttm_ebitda':17497}]},
       'fundamental/income-statement/NASDAQ:GM':{'data':[]},
       'fundamental/income-statement/NYSE:GM':{'data':[{'symbol':'NYSE:GM','is_net_income':2697},{'symbol':'NYSE:F','is_net_income':1}]}}
    w.update(neu);return copy.deepcopy(w)

class Wechsel(unittest.TestCase):
    def lauf(self,w,pfad='fundamental/income-statement/NASDAQ:GM'):
        self.rufe=[]
        def ab(p,params=None):self.rufe.append(p);return w.get(p)
        with patch.object(roic,'_abruf',side_effect=ab),patch.object(roic,'_WECHSEL',{}):
            return roic._get(pfad,{'period_type':'annual'}),roic.frueher_notiert('NASDAQ:GM')
    def test_zeilen_der_frueheren_notierung_mit_herkunft(self):
        d,w=self.lauf(welt())
        self.assertEqual(d['data'],[{'symbol':'NASDAQ:GM','symbol_quelle':'NYSE:GM','is_net_income':2697}],'fremdes Symbol faellt weg')
        self.assertEqual(w,{'methode':'boersenwechsel_v1','symbol':'NASDAQ:GM','frueher':'NYSE:GM',**PROFIL,'letzter_kurs':'2026-11-16'})
    def test_eigene_zeilen_gehen_immer_vor(self):
        eigen={'data':[{'symbol':'NASDAQ:GM','is_net_income':5}]}
        d,_=self.lauf(welt(**{'fundamental/income-statement/NASDAQ:GM':eigen}));self.assertEqual(d,eigen)
        d,w=self.lauf(welt(**{'fundamental/enterprise-value/NASDAQ:GM':{'data':[{'symbol':'NASDAQ:GM'}]}}))
        self.assertEqual((d,w),({'data':[]},None),'ein eigener Unternehmenswert beendet den Ersatz')
    def test_ausfall_ist_kein_beleg(self):
        for p in('fundamental/enterprise-value/NASDAQ:GM','company/profile/NASDAQ:GM','stock-prices/latest/NASDAQ:GM','company/profile/NYSE:GM','fundamental/enterprise-value/NYSE:GM'):
            self.assertEqual(self.lauf(welt(**{p:None})),({'data':[]},None),p)
        self.assertEqual(self.lauf(welt(**{'fundamental/income-statement/NASDAQ:GM':None}))[0],None)
    def test_andere_isin_cik_waehrung_oder_noch_gehandelt(self):
        k=lambda d,c='USD':{'stock-prices/latest/NYSE:GM':{'data':[{'date':d,'currency':c}]}}
        for f in({'company/profile/NYSE:GM':{'data':[{**PROFIL,'isin':'US37045V2097'}]}},{'company/profile/NYSE:GM':{'data':[{**PROFIL,'cik':'0000040730'}]}},
                 {'company/profile/NASDAQ:GM':{'data':[{'isin':PROFIL['isin'],'cik':None}]},'company/profile/NYSE:GM':{'data':[{'isin':PROFIL['isin'],'cik':None}]}},
                 k('2026-12-31'),k('2026-12-29'),k('2025-11-01'),k('2026-11-16','EUR'),k(None)):
            self.assertEqual(self.lauf(welt(**f)),({'data':[]},None),str(f))
        self.assertIsNotNone(self.lauf(welt(**k('2026-12-28')))[1])
    def test_nur_us_boersen_und_nur_abschluesse(self):
        self.assertIsNone(roic.frueher_notiert('TSE:7203'));self.assertIsNone(roic.frueher_notiert('GM'))
        d,_=self.lauf(welt(**{'company/news/NASDAQ:GM':{'data':[]}}),'company/news/NASDAQ:GM');self.assertEqual(d,{'data':[]})
    def test_rohbloecke_nennen_die_fruehere_notierung(self):
        with patch.object(roic,'_abruf',side_effect=lambda p,params=None:welt().get(p)),patch.object(roic,'_WECHSEL',{}),patch.object(roic,'_key',return_value='k'),patch.object(roic,'_sym',return_value='NASDAQ:GM'):
            r=roic.rohbloecke('GM')
        self.assertEqual((r['symbol'],r['fundament_notierung']['frueher'],r['enterprise_value']['data'][0]['symbol_quelle']),('NASDAQ:GM','NYSE:GM','NYSE:GM'))
    def test_quartalsblock_nennt_quelle(self):
        z={'symbol':'NASDAQ:GM','period_type':'quarterly','period_end_date':'2026-09-30','currency':'USD','diluted_eps':1.0,'is_net_income':1}
        a={'symbol':'NASDAQ:GM','isin':PROFIL['isin'],'type':'stock'}
        b,_=Q.block_bauen('NASDAQ:GM',PROFIL['isin'],a,[{**z,'symbol_quelle':'NYSE:GM'}],'USD')
        self.assertIn('/NYSE:GM?',b['source_url']);self.assertEqual(b['inputIdentity']['fruehere_notierung'],'NYSE:GM')
        b,_=Q.block_bauen('NASDAQ:GM',PROFIL['isin'],a,[z],'USD')
        self.assertIn('/NASDAQ:GM?',b['source_url']);self.assertNotIn('fruehere_notierung',b['inputIdentity'])
if __name__=='__main__':unittest.main()
