import datetime as dt
import json
import math
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import treiber_messung as T  # noqa: E402

JETZT = dt.datetime(2026, 12, 18, 9, 0, tzinfo=dt.timezone.utc)


def monate(bis='2026-11', n=59):
    return [T._monat_plus(bis, -i) for i in range(n - 1, -1, -1)]


def welt(n_titel=130, n_monate=59, seed=7, beta_oel=1.5):
    """Synthetische Welt: Öl und Markt zufällig, Titel 'OEL' hängt stark am Öl, 'NULL' gar nicht."""
    rnd = random.Random(seed)
    ms = monate(n=n_monate + 15)
    oel = [80.0]
    for _ in ms[1:]:
        oel.append(oel[-1] * math.exp(rnd.gauss(0, 0.08)))
    dollar = [1.1]
    for _ in ms[1:]:
        dollar.append(dollar[-1] * math.exp(rnd.gauss(0, 0.02)))
    markt = [rnd.gauss(0.005, 0.04) for _ in ms]
    kurse = {}
    titel = []
    for i in range(n_titel):
        tk = {0: 'OEL', 1: 'NULL', 2: 'USOEL', 3: 'KURZ'}.get(i, f'T{i}')
        b = beta_oel if tk in ('OEL', 'USOEL') else 0.0
        k = [100.0]
        for j in range(1, len(ms)):
            r = markt[j] + b * math.log(oel[j] / oel[j - 1]) + rnd.gauss(0, 0.03)
            k.append(k[-1] * math.exp(r))
        laenge = 20 if tk == 'KURZ' else n_monate
        punkte = [[m, m + '-28', kk] for m, kk in zip(ms[-laenge:], k[-laenge:])]
        kurse[tk] = {'schema': 1, 'methode': T.MONATSKURSE_METHODE, 'inputSymbol': tk, 'symbol': tk,
                     'currency': 'USD' if tk == 'USOEL' else 'EUR', 'adjustment': 'total_return',
                     'provider': 'ROIC', 'retrievedAt': '2026-12-18T07:30:00Z', 'punkte': punkte}
        titel.append({'ticker': tk, 'industry': 'Oil refining/marketing' if tk in ('OEL', 'NULL', 'USOEL', 'KURZ')
                      else 'Andere', 'country': 'US' if tk == 'USOEL' else 'DE',
                      'currency': 'USD' if tk == 'USOEL' else 'EUR', 'isin': None})
    reihen = {
        'oel': {'id': 'oel', 'treiber': 'oel', 'takt': 'monatlich', 'status': 'ok',
                'punkte': [[m, v] for m, v in zip(ms, oel)]},
        'usd_eur': {'id': 'usd_eur', 'treiber': 'usd_eur', 'takt': 'monatlich', 'status': 'ok',
                    'punkte': [[m, v] for m, v in zip(ms, dollar)]},
        'ip_eu': {'id': 'ip_eu', 'treiber': 'ip_eu', 'takt': 'monatlich', 'status': 'ok',
                  'punkte': [[m, 100 + 0.1 * j] for j, m in enumerate(ms)]},
        'ki_capex': {'id': 'ki_capex', 'treiber': 'ki_capex', 'takt': 'jaehrlich', 'status': 'ok',
                     'punkte': [[str(j), v] for j, v in zip(range(2019, 2026), [71, 95, 127, 155, 149, 224, 379])]},
    }
    branchen = {'method': T.BRANCHEN_METHODE, 'status': 'geprueft', 'reviewed_on': '2026-12-17',
                'review_expires': '2027-12-17', 'branchen': {
                    'Oil refining/marketing': {'treiber': [
                        {'treiber': 'oel', 'richtung': '+', 'begruendung': 'x'},
                        {'treiber': 'ip_eu', 'richtung': '+', 'begruendung': 'y'}]},
                    'Andere': {'treiber': [{'treiber': 'ki_capex', 'richtung': '+', 'begruendung': 'z'}]},
                    'Pharma': {'treiber': [], 'offen': 'Kein Treiber'}}}
    return titel, kurse, reihen, branchen


def schreiben(tmp, titel, kurse, reihen, branchen, erzeugt='2026-12-18T07:40:00+00:00'):
    d, w = Path(tmp) / 'daten', Path(tmp) / 'wirtschaft'
    d.mkdir()
    w.mkdir()
    (d / 'cf_universum.json').write_text(json.dumps({'stand': 'x', 'kandidaten': titel}))
    (d / 'cf_monatskurse.json').write_text(json.dumps({'methode': T.MONATSKURSE_METHODE, 'scoreContribution': 0,
                                                       'generatedAt': 'x', 'reihen': kurse}))
    (d / 'cf_wirtschaft_reihen.json').write_text(json.dumps({'schema': 1, 'methode': T.REIHEN_METHODE,
                                                             'generatedAt': erzeugt, 'reihen': reihen}))
    (w / 'branchen_treiber.json').write_text(json.dumps(branchen))
    return d, w


class Rechnen(unittest.TestCase):
    def test_kq_findet_bekannte_koeffizienten(self):
        rnd = random.Random(1)
        x = [[rnd.gauss(0, 1), rnd.gauss(0, 1)] for _ in range(200)]
        y = [0.5 + 2 * a - 1 * b + rnd.gauss(0, 0.1) for a, b in x]
        erg = T.kq(y, x)
        self.assertAlmostEqual(erg['b'][1], 2, delta=0.05)
        self.assertAlmostEqual(erg['b'][2], -1, delta=0.05)
        self.assertGreater(abs(erg['t'][1]), 50)

    def test_kq_singulaer(self):
        self.assertIsNone(T.kq([1.0, 2.0, 3.0, 4.0], [[1.0, 2.0], [2.0, 4.0], [3.0, 6.0], [4.0, 8.0]]))

    def test_renditen_nur_aufeinanderfolgend(self):
        r = T.renditen([['2026-01', 'd', 100.0], ['2026-02', 'd', 110.0], ['2026-04', 'd', 121.0]])
        self.assertEqual(list(r), ['2026-02'])
        self.assertAlmostEqual(r['2026-02'], math.log(1.1))

    def test_zinsen_als_differenz(self):
        a = T.aenderungen({'id': 'zins_10j', 'takt': 'monatlich', 'punkte': [['2026-01', 2.0], ['2026-02', 2.5]]})
        self.assertAlmostEqual(a['2026-02'], 0.5)
        b = T.aenderungen({'id': 'oel', 'takt': 'monatlich', 'punkte': [['2026-01', 50.0], ['2026-02', 100.0]]})
        self.assertAlmostEqual(b['2026-02'], math.log(2))


class Dynamik(unittest.TestCase):
    def reihe(self, werte, rid='oel'):
        return {'id': rid, 'takt': 'monatlich', 'punkte': [[m, v] for m, v in zip(monate(n=len(werte)), werte)]}

    def test_stark_steigend(self):
        rnd = random.Random(3)
        werte = [100 * math.exp(rnd.gauss(0, 0.01)) for _ in range(70)] + [130, 140, 150]
        self.assertEqual(T.dynamik(self.reihe(werte))['richtung'], 'steigt')

    def test_ruhig_ist_gleich(self):
        rnd = random.Random(4)
        werte = [100 * math.exp(rnd.gauss(0, 0.05)) for _ in range(73)]
        werte[-3:] = [sum(werte[-15:-3]) / 12] * 3
        self.assertEqual(T.dynamik(self.reihe(werte))['richtung'], 'gleich')

    def test_zu_kurze_historie(self):
        self.assertEqual(T.dynamik(self.reihe([100.0 + i for i in range(30)]))['status'], 'offen')

    def test_jahresreihe(self):
        d = T.dynamik({'id': 'ki_capex', 'takt': 'jaehrlich',
                       'punkte': [[str(j), v] for j, v in zip(range(2019, 2026), [71, 95, 127, 155, 149, 224, 379])]})
        self.assertEqual(d['status'], 'ok')
        self.assertEqual(d['historie'], 5)
        self.assertEqual(d['richtung'], 'steigt')

    def test_signal(self):
        self.assertEqual(T.signal({'status': 'ok', 'richtung': 'steigt'}, '+'), 'mehr')
        self.assertEqual(T.signal({'status': 'ok', 'richtung': 'steigt'}, '−'), 'weniger')
        self.assertEqual(T.signal({'status': 'ok', 'richtung': 'faellt'}, '−'), 'mehr')
        self.assertEqual(T.signal({'status': 'ok', 'richtung': 'gleich'}, '+'), 'gleich')
        self.assertIsNone(T.signal({'status': 'offen'}, '+'))
        self.assertIsNone(T.signal({'status': 'ok', 'richtung': 'steigt'}, None))


class Eingaben(unittest.TestCase):
    def test_monatsreihe(self):
        _, kurse, _, _ = welt(n_titel=5)
        r = kurse['OEL']
        self.assertIsNone(T.monatsreihe_pruefen(r, 'OEL', 'EUR', JETZT))
        self.assertIn('Währungskonflikt', T.monatsreihe_pruefen(r, 'OEL', 'USD', JETZT))
        pence = dict(r, currency='GBX')
        self.assertIsNone(T.monatsreihe_pruefen(pence, 'OEL', 'GBP', JETZT))
        self.assertIsNone(T.monatsreihe_pruefen(dict(r, currency='GBp'), 'OEL', 'GBP', JETZT))
        self.assertIn('Währungskonflikt', T.monatsreihe_pruefen(pence, 'OEL', 'EUR', JETZT))
        self.assertIn('andere', T.monatsreihe_pruefen(r, 'XYZ', 'EUR', JETZT))
        self.assertIn('dividenden', T.monatsreihe_pruefen(dict(r, adjustment='none'), 'OEL', 'EUR', JETZT))
        self.assertIn('älter', T.monatsreihe_pruefen(dict(r, retrievedAt='2026-10-01T00:00:00Z'), 'OEL', 'EUR', JETZT))
        laufend = dict(r, punkte=r['punkte'] + [['2026-12', '2026-12-17', 100.0]])
        self.assertIn('abgeschlossen', T.monatsreihe_pruefen(laufend, 'OEL', 'EUR', JETZT))

    def test_branchen_pruefung(self):
        b = {'method': T.BRANCHEN_METHODE, 'status': 'geprueft', 'reviewed_on': '2026-12-17',
             'review_expires': '2027-12-17'}
        self.assertIsNone(T.branchen_pruefen(b, JETZT.date()))
        self.assertIn('abgelaufen', T.branchen_pruefen(dict(b, review_expires='2026-12-01'), JETZT.date()))
        self.assertIn('nicht geprüft', T.branchen_pruefen(dict(b, status='entwurf'), JETZT.date()))
        self.assertIn('Zukunft', T.branchen_pruefen(dict(b, reviewed_on='2027-01-01'), JETZT.date()))


class Bauen(unittest.TestCase):
    def lauf(self, **abw):
        titel, kurse, reihen, branchen = welt()
        if 'branchen' in abw:
            branchen = abw['branchen'](branchen)
        if 'titel' in abw:
            titel = abw['titel'](titel)
        if 'reihen' in abw:
            reihen = abw['reihen'](reihen)
        erzeugt = abw.get('erzeugt', '2026-12-18T07:40:00+00:00')
        with tempfile.TemporaryDirectory() as tmp:
            d, w = schreiben(tmp, titel, kurse, reihen, branchen, erzeugt)
            return T.bauen(d, w, now=JETZT)

    def test_belastbare_abhaengigkeit_und_signal(self):
        erg = self.lauf()
        self.assertEqual(erg['scoreContribution'], 0)
        oel = erg['titel']['OEL']
        self.assertEqual(oel['region'], 'europa')
        m = oel['messung']
        self.assertEqual((m['schaetz_monate'], m['test_monate']), (46, 12))
        t_oel = next(x for x in oel['treiber'] if x['treiber'] == 'oel')
        self.assertEqual(t_oel['messung']['status'], 'belastbar')
        self.assertEqual(t_oel['messung']['richtung_gemessen'], '+')
        self.assertEqual(t_oel['richtung_quelle'], 'messung')
        self.assertIn('dollar', m)

    def test_ohne_abhaengigkeit_bleibt_richtung_der_branche(self):
        null = self.lauf()['titel']['NULL']
        t_oel = next(x for x in null['treiber'] if x['treiber'] == 'oel')
        self.assertEqual(t_oel['messung']['status'], 'nicht_belastbar')
        self.assertEqual(t_oel['richtung_quelle'], 'branche')

    def test_us_titel_ohne_us_reihe_bleibt_offen(self):
        us = self.lauf()['titel']['USOEL']
        ip = next(x for x in us['treiber'] if x['treiber'] == 'ip_eu')
        self.assertEqual(ip['reihe'], 'ip_us')
        self.assertIn('US-Reihe offen', ip['messung']['grund'])
        self.assertIsNone(ip['richtungssignal'])
        self.assertEqual(next(x for x in us['treiber'] if x['treiber'] == 'oel')['messung']['status'], 'belastbar')

    def test_us_zwilling_wird_gemessen_und_gekennzeichnet(self):
        def mit_us(reihen):
            ip = reihen['ip_eu']
            reihen['ip_us'] = dict(ip, id='ip_us', treiber=None, us_zwilling_fuer='ip_eu',
                                   punkte=[[m, v * 1.01 + (j % 5)] for j, (m, v) in enumerate(ip['punkte'])])
            return reihen
        erg = self.lauf(reihen=mit_us)
        us = erg['titel']['USOEL']
        ip = next(x for x in us['treiber'] if x['treiber'] == 'ip_eu')
        self.assertEqual((ip['reihe'], ip['reihe_region']), ('ip_us', 'us'))
        self.assertIn(ip['messung']['status'], ('belastbar', 'nicht_belastbar'))
        self.assertEqual(ip['dynamik']['status'], 'ok')
        self.assertIsNotNone(ip['richtungssignal'])
        self.assertIn('ip_us', erg['treiber_dynamik'])
        # Europäischer Titel nutzt weiter die EU-Reihe, ohne Kennzeichnung.
        eu = next(x for x in erg['titel']['OEL']['treiber'] if x['treiber'] == 'ip_eu')
        self.assertEqual(eu['reihe'], 'ip_eu')
        self.assertNotIn('reihe_region', eu)

    @staticmethod
    def japan(titel):
        for t in titel:
            if t['ticker'] == 'USOEL':
                t['country'] = 'JP'
        return titel

    def test_japan_bekommt_keinen_us_zwilling(self):
        def mit_us(reihen):
            reihen['ip_us'] = dict(reihen['ip_eu'], id='ip_us', treiber=None)
            return reihen
        jp = self.lauf(titel=self.japan, reihen=mit_us)['titel']['USOEL']
        ip = next(x for x in jp['treiber'] if x['treiber'] == 'ip_eu')
        self.assertEqual((ip['reihe'], ip['reihe_region']), ('ip_jp', 'jp'), 'Japan-Zwilling, nie der US-Zwilling')
        self.assertIn('Japan-Reihe offen', ip['messung']['grund'])
        self.assertIsNone(ip['richtungssignal'])

    def test_japan_zwilling_wird_gemessen_und_gekennzeichnet(self):
        def mit_jp(reihen):
            ip = reihen['ip_eu']
            reihen['ip_jp'] = dict(ip, id='ip_jp', treiber=None, jp_zwilling_fuer='ip_eu',
                                   punkte=[[m, v * 0.99 + (j % 3)] for j, (m, v) in enumerate(ip['punkte'])])
            return reihen
        erg = self.lauf(titel=self.japan, reihen=mit_jp)
        ip = next(x for x in erg['titel']['USOEL']['treiber'] if x['treiber'] == 'ip_eu')
        self.assertEqual((ip['reihe'], ip['reihe_region']), ('ip_jp', 'jp'))
        self.assertIn(ip['messung']['status'], ('belastbar', 'nicht_belastbar'))
        self.assertEqual(ip['dynamik']['status'], 'ok')
        self.assertIsNotNone(ip['richtungssignal'])
        self.assertIn('ip_jp', erg['treiber_dynamik'])

    def test_reihe_fuer(self):
        self.assertEqual(T.reihe_fuer('ip_eu_kfz', 'ausserhalb', 'US'), 'ip_us_kfz')
        self.assertEqual(T.reihe_fuer('zinskurve', 'ausserhalb', 'US'), 'zinskurve_us')
        # Zweite Stufe: jede regionale EU-Reihe hat einen US-Zwilling.
        for eu, us in [('bau_eu', 'bau_us'), ('vertrauen_eu', 'vertrauen_us'), ('kredit_unternehmen', 'kredit_us'),
                       ('erdgas_eu', 'erdgas_us')]:
            self.assertEqual(T.reihe_fuer(eu, 'ausserhalb', 'US'), us)
        # Inflation und Einzelhandel: Reihen vorhanden, aber noch kein Zwilling (Lücke CPI Oktober 2025).
        for eu in ('inflation_eu', 'einzelhandel_eu'):
            self.assertIsNone(T.reihe_fuer(eu, 'ausserhalb', 'US'), eu)
        self.assertEqual(set(T.US_ZWILLING) | set(T.US_ZWILLING_SPAETER), T.REGIONAL_EU)
        self.assertFalse(set(T.US_ZWILLING) & set(T.US_ZWILLING_SPAETER))
        # Japan, erste Stufe ohne Schlüssel: sechs Zwillinge; Bau, Branchenproduktion, Kredite, Inflation offen.
        for eu, jp in [('ip_eu', 'ip_jp'), ('zins_10j', 'zins_10j_jp'), ('zinskurve', 'zinskurve_jp'),
                       ('vertrauen_eu', 'vertrauen_jp'), ('erdgas_eu', 'erdgas_jp'), ('einzelhandel_eu', 'einzelhandel_jp')]:
            self.assertEqual(T.reihe_fuer(eu, 'ausserhalb', 'JP'), jp)
        for eu in ('bau_eu', 'ip_eu_kfz', 'ip_eu_elektronik', 'ip_eu_maschinen', 'ip_eu_chemie', 'ip_eu_luftfahrt',
                   'kredit_unternehmen', 'inflation_eu'):
            self.assertIsNone(T.reihe_fuer(eu, 'ausserhalb', 'JP'), eu)
        self.assertLessEqual(set(T.JP_ZWILLING), T.REGIONAL_EU)
        self.assertEqual(set(T.ZWILLING), set(T.ZWILLING_REGION))
        self.assertEqual(set(T.ZWILLING), set(T.ZWILLING_TEXT))
        # Salden und Raten werden wie ihr EU-Gegenstück als Differenz gemessen, Niveaus als Log-Änderung.
        for land in T.ZWILLING.values():
            for eu, zw in land.items():
                self.assertEqual(eu in T.DIFFERENZ, zw in T.DIFFERENZ, (eu, zw))
        self.assertIsNone(T.reihe_fuer('ip_eu', 'ausserhalb', 'United States'), 'nur ISO-Code US')
        self.assertIsNone(T.reihe_fuer('ip_eu', 'ausserhalb', 'Japan'), 'nur ISO-Code JP')
        self.assertIsNone(T.reihe_fuer('ip_eu', 'ausserhalb', 'KR'), 'kein Zwilling für Korea')
        self.assertIsNone(T.reihe_fuer('ip_eu', 'ausserhalb', None))
        self.assertEqual(T.reihe_fuer('ip_eu', 'europa', 'DE'), 'ip_eu')
        self.assertEqual(T.reihe_fuer('oel', 'ausserhalb', 'JP'), 'oel')

    def test_kurze_historie_offen(self):
        kurz = self.lauf()['titel']['KURZ']
        self.assertEqual(kurz['messung']['status'], 'offen')
        self.assertIn('mindestens 56', kurz['messung']['grund'])
        # Das Richtungssignal kommt dann aus der Branche.
        t_oel = next(x for x in kurz['treiber'] if x['treiber'] == 'oel')
        self.assertEqual(t_oel['richtung_quelle'], 'branche')

    def test_jahresreihe_nur_signal(self):
        t = self.lauf()['titel']['T10']
        k = t['treiber'][0]
        self.assertEqual(k['messung']['grund'], 'Jahresreihe, in der Monatsmessung nicht nutzbar')
        self.assertEqual(t['messung']['grund'], 'Kein Treiber mit Monatsreihe für diesen Titel')
        self.assertEqual(k['richtungssignal'], 'mehr')

    def test_cloud_anbieter_ohne_richtung(self):
        self.assertTrue(T.eigene_investition('ki_capex', 'NASDAQ:META', None))
        self.assertTrue(T.eigene_investition('ki_capex', 'XETR:FB2A', 'US30303M1027'), 'gleiche ISIN genügt')
        self.assertTrue(T.eigene_investition('ki_capex', 'NASDAQ:GOOG', 'US02079K1079'))
        self.assertFalse(T.eigene_investition('ki_capex', 'NASDAQ:NVDA', 'US67066G1040'))
        self.assertFalse(T.eigene_investition('zins_10j', 'NASDAQ:META', 'US30303M1027'))
        with tempfile.TemporaryDirectory() as tmp:
            titel, kurse, reihen, branchen = welt()
            x = next(t for t in titel if t['industry'] == 'Andere')
            x['isin'] = 'US30303M1027'
            y = next(t for t in titel if t['industry'] == 'Andere' and t is not x)
            erg = T.bauen(*schreiben(tmp, titel, kurse, reihen, branchen), now=JETZT)['titel']
            e, n = erg[x['ticker']]['treiber'][0], erg[y['ticker']]['treiber'][0]
            self.assertIs(e['eigene_investition'], True)
            self.assertIsNone(e['richtung_branche'])
            self.assertIsNone(e['richtungssignal'])
            self.assertNotIn('eigene_investition', n)
            self.assertEqual(n['richtung_branche'], '+')

    def test_dollar_als_eigene_zeile(self):
        with tempfile.TemporaryDirectory() as tmp:
            erg = T.bauen(*schreiben(tmp, *welt()), now=JETZT)['titel']
            z = erg['OEL']['dollar']
            self.assertEqual(z['messung'], erg['OEL']['messung']['dollar'])
            self.assertIsNone(z['richtung_branche'])
            if z['messung']['status'] != 'belastbar':
                self.assertIsNone(z['richtungssignal'], 'ohne belastbare Messung kein Signal')
            self.assertNotIn('dollar', erg['KURZ'], 'nicht gemessen, keine Zeile')

    def test_zuordnung_im_repo(self):
        b = json.loads((Path(T.__file__).parent / 'branchen_treiber.json').read_text(encoding='utf-8'))
        for name, v in b['branchen'].items():
            ids = [x['treiber'] for x in v['treiber']]
            self.assertLessEqual(len(ids), T.MAX_REGRESSOREN - 2, name)
            self.assertEqual(len(ids), len(set(ids)), name)
            self.assertTrue(all(i in b['treiber'] and x['richtung'] in '+−' for i, x in zip(ids, v['treiber'])), name)
            self.assertNotEqual(bool(ids), bool(v.get('offen')), name)
        self.assertEqual(b['branchen']['Oil refining/Marketing']['treiber'][0]['richtung'], '+')

    def test_falsche_waehrung_offen(self):
        def tausch(titel):
            for t in titel:
                if t['ticker'] == 'OEL':
                    t['currency'] = 'USD'
            return titel
        oel = self.lauf(titel=tausch)['titel']['OEL']
        self.assertIn('Währungskonflikt', oel['messung']['grund'])

    def test_abgelaufene_pruefung_haelt_alles_offen(self):
        erg = self.lauf(branchen=lambda b: dict(b, review_expires='2026-12-01'))
        self.assertTrue(all(t['status'] == 'offen' and 'abgelaufen' in t['grund'] for t in erg['titel'].values()))

    def test_alte_wirtschaftsreihen_halten_alles_offen(self):
        erg = self.lauf(erzeugt='2026-12-10T07:40:00+00:00')
        self.assertTrue(all('älter' in t['grund'] for t in erg['titel'].values()))

    def test_monatskurse_unter_der_notierung(self):
        # Wie im Risikolauf: Schlüssel ist listing_symbol (in Großbuchstaben), nicht der Ticker.
        titel, kurse, reihen, branchen = welt()
        for t in titel:
            if t['ticker'] == 'OEL':
                t['listing_symbol'] = 'xetra:oel'
        r = kurse.pop('OEL')
        kurse['XETRA:OEL'] = dict(r, inputSymbol='XETRA:OEL')
        with tempfile.TemporaryDirectory() as tmp:
            d, w = schreiben(tmp, titel, kurse, reihen, branchen)
            erg = T.bauen(d, w, now=JETZT)
        oel = erg['titel']['OEL']
        self.assertEqual(oel['inputIdentity']['listing_symbol'], 'XETRA:OEL')
        self.assertEqual(oel['messung']['status'], 'ok')

    def test_branche_ohne_treiber(self):
        def pharma(titel):
            titel[5]['industry'] = 'Pharma'
            return titel
        t = self.lauf(titel=pharma)['titel']['T5']
        self.assertEqual((t['status'], t['grund']), ('offen', 'Kein Treiber'))



class Archiv(unittest.TestCase):
    def neu(self, bis='2026-11', n=58, wert=0.01):
        return {m: wert for m in monate(bis, n)}

    def test_fortschreiben_haengt_aeltere_monate_an(self):
        alt, st = T.archiv_fortschreiben(None, self.neu('2026-10'), 'A', 'EUR', 't0')
        self.assertEqual(st, 'neu')
        neu = self.neu('2026-11')
        e, st = T.archiv_fortschreiben(alt, neu, 'A', 'EUR', 't1')
        self.assertEqual(st, 'fortgeschrieben')
        self.assertEqual(len(e['renditen']), 59)
        self.assertEqual(e['renditen'][0][0], monate('2026-10', 58)[0])
        self.assertEqual(e['archiviert_seit'], 't0')

    def test_hoechstens_72_monate(self):
        alt = {'inputSymbol': 'A', 'currency': 'EUR', 'renditen': [[m, 0.01] for m in monate('2026-10', 80)]}
        e, _ = T.archiv_fortschreiben(alt, self.neu(), 'A', 'EUR', 't')
        self.assertEqual(len(e['renditen']), T.ARCHIV_MAX)
        self.assertEqual(e['renditen'][-1][0], '2026-11')

    def test_widerspruch_startet_neu(self):
        alt, _ = T.archiv_fortschreiben(None, self.neu('2026-10'), 'A', 'EUR', 't0')
        neu = self.neu('2026-11')
        neu['2026-05'] = 0.05
        e, st = T.archiv_fortschreiben(alt, neu, 'A', 'EUR', 't1')
        self.assertEqual(st, 'widerspruch')
        self.assertEqual(len(e['renditen']), 58)
        self.assertEqual(e['archiviert_seit'], 't1')

    def test_andere_waehrung_oder_notierung_startet_neu(self):
        alt, _ = T.archiv_fortschreiben(None, self.neu('2026-10'), 'A', 'EUR', 't0')
        self.assertEqual(T.archiv_fortschreiben(alt, self.neu(), 'A', 'USD', 't1')[1], 'identitaet_neu')
        self.assertEqual(T.archiv_fortschreiben(alt, self.neu(), 'B', 'EUR', 't1')[1], 'identitaet_neu')

    def test_zu_kurze_ueberlappung_startet_neu(self):
        alt, _ = T.archiv_fortschreiben(None, self.neu('2025-01', 30), 'A', 'EUR', 't0')
        self.assertEqual(T.archiv_fortschreiben(alt, self.neu('2026-11', 20), 'A', 'EUR', 't1')[1],
                         'ueberlappung_zu_kurz')

    def test_laden_verwirft_ungueltiges(self):
        gut = {'inputSymbol': 'A', 'currency': 'EUR', 'renditen': [['2026-01', 0.1], ['2026-02', 0.2]]}
        d = {'schema': 1, 'methode': T.ARCHIV_METHODE, 'reihen': {
            'A': gut, 'B': dict(gut, inputSymbol='X'), 'C': dict(gut, inputSymbol='C', renditen=[['2026-02', 0.1], ['2026-01', 0.1]]),
            'D': dict(gut, inputSymbol='D', renditen=[['2026-01', 9.0]])}}
        self.assertEqual(list(T.archiv_laden(d)), ['A'])
        self.assertEqual(T.archiv_laden({'schema': 1, 'methode': 'x', 'reihen': {'A': gut}}), {})

    def test_messung_nutzt_archivierte_monate(self):
        titel, kurse, reihen, branchen = welt(n_monate=59)
        # Kurse um 14 Monate kürzen: ohne Archiv zu kurz (44 Renditen), mit Archiv wieder 58.
        archiv = {}
        for tk, r in kurse.items():
            voll = T.renditen(r['punkte'])
            archiv[tk] = {'inputSymbol': tk, 'currency': r['currency'], 'renditen': [[m, voll[m]] for m in sorted(voll)]}
            r['punkte'] = r['punkte'][-45:] if tk != 'KURZ' else r['punkte']
        with tempfile.TemporaryDirectory() as tmp:
            d, w = schreiben(tmp, titel, kurse, reihen, branchen)
            ohne = T.bauen(d, w, now=JETZT)
            aus: dict = {}
            mit = T.bauen(d, w, now=JETZT, archiv=archiv, archiv_aus=aus)
        self.assertEqual(ohne['titel']['OEL']['messung']['status'], 'offen')
        m = mit['titel']['OEL']['messung']
        self.assertEqual((m['status'], m['schaetz_monate'], m['archiv_monate']), ('ok', 46, 14))
        self.assertEqual(aus['methode'], T.ARCHIV_METHODE)
        self.assertEqual(aus['scoreContribution'], 0)
        self.assertEqual(mit['anzahl']['archiv'], {'fortgeschrieben': 130})


if __name__ == '__main__':
    unittest.main()
