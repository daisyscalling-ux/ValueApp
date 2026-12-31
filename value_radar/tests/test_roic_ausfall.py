"""Ausfall der ROIC-Tickersuche: weitere Versuche und letzter Stand statt Rest-Fair-Value (P115, 31.12.2026)."""
import datetime as dt,io,json,sys,tempfile,unittest,urllib.error
from pathlib import Path
from unittest.mock import Mock,patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import roic
from export_continuity import identitaet_verloren,combine

class Antwort(io.BytesIO):
    def __enter__(self):return self
    def __exit__(self,*a):return False
def http(code):return urllib.error.HTTPError('https://x',code,'x',{},None)

class Abruf(unittest.TestCase):
    def lauf(self,folge,rest=40):
        warten=[]
        with patch.object(roic,'_key',return_value='k'),patch.object(roic,'_throttle'),patch.object(roic,'_CACHE',{}),patch.object(roic,'FEHLER',{}) as fehler,\
             patch.object(roic,'_ZUSATZ',{'rest':rest}) as zusatz,patch.object(roic.time,'sleep',side_effect=warten.append),\
             patch.object(roic.urllib.request,'urlopen',side_effect=folge) as auf:
            return roic._get('tickers/search',{'query':'4506'}),auf.call_count,warten,dict(fehler),zusatz['rest']
    def test_dritter_und_vierter_versuch_bei_voruebergehendem_fehler(self):
        ok=Antwort(json.dumps([1]).encode())
        self.assertEqual(self.lauf([http(503),TimeoutError(),ok]),([1],3,[0.4,3.0],{},39))
        self.assertEqual(self.lauf([http(429),http(429),http(429),Antwort(b'[2]')]),([2],4,[1.5,3.0,8.0],{},38))
    def test_gibt_auf_und_zaehlt_den_grund(self):
        self.assertEqual(self.lauf([http(503)]*9),(None,4,[0.4,3.0,8.0],{'503':1},38))
        self.assertEqual(self.lauf([TimeoutError()]*9)[3],{'TimeoutError':1})
    def test_endgueltige_antwort_wie_bisher_zwei_versuche(self):
        self.assertEqual(self.lauf([http(404)]*9),(None,2,[0.4],{'404':1},40))
    def test_kontingent_begrenzt_die_zusatzversuche(self):
        self.assertEqual(self.lauf([http(503)]*9,rest=0),(None,2,[0.4],{'503':1},0))

ALT={'ticker':'4506.T','listing_symbol':'TSE:4506','isin':'JP3495000006','currency':'JPY','price':1870.0,'fair_value':3214.08}
class Identitaet(unittest.TestCase):
    def test_verloren_nur_mit_belegtem_vorstand(self):
        leer={'ticker':'4506.T','isin':None,'listing_symbol':None}
        self.assertTrue(identitaet_verloren(leer,ALT));self.assertTrue(identitaet_verloren({**ALT,'isin':None},ALT))
        self.assertFalse(identitaet_verloren(ALT,ALT));self.assertFalse(identitaet_verloren({**ALT,'isin':'JP0000000000'},ALT),'andere ISIN ist kein Ausfall')
        self.assertFalse(identitaet_verloren(leer,None));self.assertFalse(identitaet_verloren(leer,{**ALT,'isin':None}))
    def export(self,vorher):
        import export_cf
        r=Mock();r.export_universum.return_value=['4506.T'];r.enabled.return_value=True;r.FEHLER={'503':1}
        p=Mock()
        for n in ('filter_boersen','collapse_listings','ersetze_pence_durch_adr'):getattr(p,n).side_effect=lambda x:x
        p.score_ticker.return_value={'ticker':'4506.T','isin':None,'listing_symbol':None,'currency':'JPY','price':1870.0,'fair_value':1476.01}
        with tempfile.TemporaryDirectory() as tmp:
            ziel=Path(tmp)/'out.json'
            with patch.dict('sys.modules',{'roic':r,'precompute':p}),patch.object(export_cf,'AUSGABE',ziel),patch.object(export_cf,'snapshots',return_value=vorher):
                self.assertEqual(export_cf.main(),0)
            return json.loads(ziel.read_text())
    def test_export_behaelt_den_datierten_stand(self):
        stand=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(hours=10)).strftime('%Y-%m-%d %H:%M UTC')
        d=self.export([{'stand':stand,'kandidaten':[ALT]}]);z=d['kandidaten'][0]
        self.assertEqual((z['fair_value'],z['isin'],z['export_status'],z['export_observed_at']),(3214.08,'JP3495000006','retained',stand))
        self.assertEqual((d['identity_lost'],d['identity_rejected'],d['scan']['retained'],d['scan']['refreshed']),(['4506.T'],[],1,0))
    def test_vorstand_aelter_als_14_tage_zaehlt_nicht(self):
        stand=(dt.datetime.now(dt.timezone.utc)-dt.timedelta(days=15)).strftime('%Y-%m-%d %H:%M UTC')
        d=self.export([{'stand':stand,'kandidaten':[ALT]}])
        self.assertEqual((d['identity_lost'],d['kandidaten'][0]['export_status']),([],'refreshed'))

if __name__=='__main__':unittest.main()
