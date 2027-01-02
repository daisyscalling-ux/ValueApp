"""Zinsexport: Parser je amtlicher Quelle, Frische, Fehler ohne Antworttext, Waehrungen ohne Tagesquelle offen."""
import copy,datetime as dt,json,unittest,urllib.error
import export_rates as R

NOW=dt.datetime(2026,11,17,6,0,tzinfo=dt.timezone.utc)
def hkd(felder,tag='2026-10-30',ok=True):
 return json.dumps({'header':{'success':ok},'result':{'records':[{'end_of_day':tag,**felder}]}}).encode()
FIX={
 'USD':b'Date,"1 Mo","10 Yr","30 Yr"\n11/16/2026,4.10,5.12,5.46\n11/13/2026,4.10,5.15,5.47\n',
 'EUR':b'KEY,FREQ,TIME_PERIOD,OBS_VALUE\nYC.B,B,2026-11-13,3.4115908883\nYC.B,B,2026-11-16,3.4224059614\n',
 'JPY':b'Interest Rate (November 2026),,(Unit : %)\nDate,1Y,10Y,40Y\n2026/11/2,1.671,2.817,3.96\n2026/11/16,1.70,2.927,4.0\n',
 'GBP':b'DATE,IUDMNZC\n12 Nov 2026,5.2617\n13 Nov 2026,5.3224\n',
 'SEK':b'{"date":"2026-11-16","value":3.11}',
 'NOK':b'FREQ;TENOR;TIME_PERIOD;OBS_VALUE\nB;10Y;2026-11-13;4.358\nB;10Y;2026-11-16;4.385\n',
 'DKK':b'KEY,TIME_PERIOD,OBS_VALUE\nIRS.M.DK,2026-09,3.287\nIRS.M.DK,2026-10,3.228\n',
 'PLN':b'KEY,TIME_PERIOD,OBS_VALUE\nIRS.M.PL,2026-09,6.23\nIRS.M.PL,2026-10,6.32\n',
 'HKD':hkd({'closing_ref_rate_15gb3603':3.83,'closing_ref_rate_15gb3801':3.906,'closing_ref_rate_10gb2901':3.511,'closing_ref_rate_20gb4205':4.279,'ind_pricing_15gb3603':9.9}),
}
def fetcher_for(fix):
    urls={c:u for c,(n,u,p) in R.sources(NOW.date()).items()}
    urls.update({c:u for c,(n,u,p) in R.monthly_sources().items()})
    def f(url):
        cur=next(c for c,u in urls.items() if u==url);v=fix[cur]
        if isinstance(v,Exception):raise v
        return v
    return f

class Parser(unittest.TestCase):
    def test_each_official_source(self):
        doc=R.collect(NOW,fetcher_for(FIX))
        self.assertEqual({c:(r['value'],r['as_of']) for c,r in doc['rates'].items()},{
            'USD':(0.0512,'2026-11-16'),'EUR':(0.034224,'2026-11-16'),'JPY':(0.02927,'2026-11-16'),
            'GBP':(0.053224,'2026-11-13'),'SEK':(0.0311,'2026-11-16'),'NOK':(0.04385,'2026-11-16'),
            'DKK':(0.03228,'2026-10-31'),'PLN':(0.0632,'2026-10-31'),'HKD':(0.038559,'2026-10-30')})
        self.assertEqual(doc['method'],'gov_10y_v1');self.assertEqual(len(doc['rates']['USD']['sha256']),64)
        self.assertEqual(set(doc['issues']),{'CHF'},'CHF ohne aktuelle Quelle offen, nie geschaetzt')
        self.assertEqual({c:(doc['rates'][c]['value'],doc['rates'][c]['as_of'],doc['rates'][c]['frequency']) for c in ('DKK','PLN')},
                         {'DKK':(0.03228,'2026-10-31','monthly'),'PLN':(0.0632,'2026-10-31','monthly')})
        self.assertNotIn('frequency',doc['rates']['USD'])
    def test_stale_future_broken_and_http_errors_stay_open(self):
        fix=dict(FIX,USD=b'Date,"10 Yr"\n11/01/2026,5.0\n',EUR=b'KEY,TIME_PERIOD,OBS_VALUE\nx,2026-11-20,3.4\n',
                 JPY=b'kein csv',GBP=urllib.error.HTTPError('u',403,'x',{},None),SEK=b'{"date":"2026-11-16","value":null}',NOK=TimeoutError(),
                 DKK=b'KEY,TIME_PERIOD,OBS_VALUE\nx,2026-07,3.1\n',PLN=b'KEY,TIME_PERIOD,OBS_VALUE\n',
                 HKD=hkd({'closing_ref_rate_15gb3603':3.83,'closing_ref_rate_15gb3801':3.906},'2026-08-31'))
        doc=R.collect(NOW,fetcher_for(fix),schlaf=lambda s:None)
        self.assertEqual(doc['rates'],{})
        self.assertIn('ausserhalb von 7 Tagen',doc['issues']['USD']);self.assertIn('ausserhalb',doc['issues']['EUR'],'Zukunftsdatum')
        self.assertIn('ohne gueltigen',doc['issues']['JPY']);self.assertEqual(doc['issues']['GBP'],'Abruf fehlgeschlagen: HTTP 403')
        self.assertIn('ohne gueltigen',doc['issues']['SEK']);self.assertEqual(doc['issues']['NOK'],'Abruf fehlgeschlagen: TimeoutError')
        self.assertIn('ausserhalb von 75 Tagen',doc['issues']['DKK'],'Juli-Wert im November zu alt');self.assertIn('ohne gueltigen Monatswert',doc['issues']['PLN'])
        self.assertIn('ausserhalb von 75 Tagen',doc['issues']['HKD'])
    def test_hkd_nur_zwischen_zwei_anleihen(self):
        u,o={'closing_ref_rate_15gb3603':3.83},{'closing_ref_rate_15gb3801':3.906}
        d,v=R.parse_hkd(hkd({**u,**o}));self.assertEqual(d,dt.date(2026,10,30));self.assertTrue(3.83<v<3.906)
        for name,raw in {'nur kuerzere':hkd(u),'nur laengere':hkd(o),'zu weit auseinander':hkd({'closing_ref_rate_10gb2901':3.5,'closing_ref_rate_20gb4205':4.3}),
                         'nur Indikationen':hkd({'ind_pricing_15gb3603':3.8,'ind_pricing_15gb3801':3.9}),'leer':hkd({'closing_ref_rate_15gb3603':None,**o}),
                         'unplausibel':hkd({'closing_ref_rate_15gb3603':99,**o}),'API meldet Fehler':hkd({**u,**o},ok=False),'ohne Datum':hkd({**u,**o},None)}.items():
            self.assertIsNone(R.parse_hkd(raw),name)
        zwei=json.loads(hkd(u));zwei['result']['records'].append({'end_of_day':'2026-10-29',**u,**o})
        self.assertEqual(R.parse_hkd(json.dumps(zwei).encode())[0],dt.date(2026,10,29),'juengster vollstaendiger Tag')
    def test_wiederholung_nur_bei_netzfehlern(self):
        def lauf(fehler,n,uhr=lambda:0):
            z=[];p=[];gut=fetcher_for(FIX);eur=R.sources(NOW.date())['EUR'][1]
            def f(url):
                if url==eur:
                    z.append(1)
                    if len(z)<=n:raise fehler
                return gut(url)
            return R.collect(NOW,f,schlaf=p.append,uhr=uhr),len(z),p
        doc,n,p=lauf(TimeoutError(),2);self.assertEqual((doc['rates']['EUR']['value'],n,p),(0.034224,3,[5,15]));self.assertNotIn('uebernommen',doc['rates']['EUR'])
        self.assertEqual(lauf(TimeoutError(),9)[1],3);self.assertEqual(lauf(urllib.error.HTTPError('u',503,'x',{},None),1)[1],2)
        doc,n,p=lauf(urllib.error.HTTPError('u',403,'x',{},None),9);self.assertEqual((n,p,doc['issues']['EUR']),(1,[],'Abruf fehlgeschlagen: HTTP 403'),'Ablehnung nie wiederholen')
        t=iter(range(0,100000,200));self.assertEqual(lauf(TimeoutError(),9,lambda:next(t))[1],1,'Zeitbudget')
    def test_letzter_gueltiger_wert(self):
        vor=R.collect(NOW,fetcher_for(FIX));fix=dict(FIX,EUR=TimeoutError(),DKK=TimeoutError())
        def nach(tage,v=vor,f=fix):return R.collect(NOW+dt.timedelta(days=tage),lambda u,g=fetcher_for(f):g(u),v,schlaf=lambda s:None)
        def eur(v):return R.collect(NOW,fetcher_for(fix),v,schlaf=lambda s:None)
        d=eur(vor);r=d['rates']['EUR'];self.assertEqual((r['value'],r['as_of'],r['retrieved_at'],r['sha256']),tuple(vor['rates']['EUR'][k] for k in('value','as_of','retrieved_at','sha256')))
        self.assertEqual((r['uebernommen']['methode'],r['uebernommen']['grund']),('zins_letzter_wert_v1','Abruf fehlgeschlagen: TimeoutError'));self.assertNotIn('EUR',d['issues'])
        self.assertIn('uebernommen',d['rates']['DKK']);self.assertNotIn('uebernommen',d['rates']['USD'])
        self.assertEqual(eur(d)['rates']['EUR']['as_of'],'2026-11-16','erneute Uebernahme behaelt den Stichtag')
        for aendern in (lambda x:x.update(as_of='2026-11-09'),lambda x:x.update(as_of='2026-11-18'),lambda x:x.update(as_of='kaputt'),lambda x:x.update(value=0.3),lambda x:x.update(value=True),
                        lambda x:x.update(source='andere'),lambda x:x.pop('sha256')):
            v=copy.deepcopy(vor);aendern(v['rates']['EUR']);d=eur(v);self.assertNotIn('EUR',d['rates']);self.assertIn('TimeoutError',d['issues']['EUR'])
        for v in (None,{},{**vor,'method':'x'}):self.assertNotIn('EUR',eur(v)['rates'])
        v=copy.deepcopy(vor);v['rates']['EUR']['as_of']='2026-11-10';self.assertIn('EUR',eur(v)['rates'],'7 Tage gelten noch')
    def test_pfund_hoechstalter_dreissig_tage(self):
        for tag,ok in ((b'18 Oct 2026',True),(b'17 Oct 2026',False)):
            d=R.collect(NOW,fetcher_for(dict(FIX,GBP=b'DATE,IUDMNZC\n'+tag+b',5.3\n')));self.assertEqual('GBP' in d['rates'],ok)
        self.assertEqual(R.collect(NOW,fetcher_for(FIX))['rates']['GBP']['max_age_days'],30)
        import re
        von=dt.datetime.strptime(re.search(r'Datefrom=([^&]+)',R.sources(NOW.date())['GBP'][1])[1],'%d/%b/%Y').date();self.assertGreater((NOW.date()-von).days,30,'Abruf reicht weiter zurueck als das Hoechstalter')
        self.assertNotIn('EUR',R.collect(NOW,fetcher_for(dict(FIX,EUR=b'KEY,TIME_PERIOD,OBS_VALUE\nx,2026-11-09,3.4\n')))['rates'],'andere Waehrungen bleiben bei 7')
    def test_yen_hoechstalter_vierzehn_tage(self):
        for tag,ok in ((b'2026/11/3',True),(b'2026/11/2',False)):
            d=R.collect(NOW,fetcher_for(dict(FIX,JPY=b'Interest Rate,,(Unit : %)\nDate,1Y,10Y,40Y\n'+tag+b',1.671,2.817,3.96\n')));self.assertEqual('JPY' in d['rates'],ok)
        self.assertEqual(R.collect(NOW,fetcher_for(FIX))['rates']['JPY']['max_age_days'],14)
    def test_implausible_values_rejected(self):
        self.assertIsNone(R.parse_sek(b'{"date":"2026-11-16","value":312}'));self.assertIsNone(R.num('abc'))

if __name__=='__main__':unittest.main()
