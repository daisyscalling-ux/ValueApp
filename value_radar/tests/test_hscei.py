"""Aufnahme der 50 HSCEI-Titel (P132, seit 02.01.2027): Liste, Identität, ISIN-Korrekturen, Gleichstand mit der App."""
import datetime as dt
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

WURZEL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WURZEL))
import hscei_liste as H
import index_membership as IM
from kurszeit import einordnen
from listing_reference import apply_reference

TAG = dt.date(2027, 1, 2)


class Liste(unittest.TestCase):
    def test_gueltig_und_abgelaufen(self):
        t, q = H.mitglieder(heute=TAG)
        self.assertEqual((len(t), q['count'], 'problem' in q), (50, 50, False))
        t, q = H.mitglieder(heute=dt.date(2027, 3, 31))
        self.assertEqual((t, q['count']), ({}, 0))
        self.assertIn('abgelaufen', q['problem'])
        self.assertIn('FileNotFoundError', H.mitglieder(Path(tempfile.mkdtemp(), 'x.json'))[1]['problem'])

    def test_identitaet_wird_verworfen_nicht_angepasst(self):
        e = H.mitglieder(heute=TAG)[0]['0700.HK']
        r = {k: e[k] for k in ('ticker', 'listing_symbol', 'isin', 'currency')}
        self.assertIsNone(H.pruefe_zeile(r, e))
        for k, v in (('listing_symbol', 'HKEX:80700'), ('isin', 'US88032Q1094'), ('currency', 'CNY')):
            self.assertEqual(H.pruefe_zeile({**r, k: v}, e), f'hscei_mismatch:{k}')

    def test_abgelaufene_liste_schwaecht_den_schutz_der_anderen_indizes_nicht(self):
        voll = {k: [f'{k}{i}' for i in range(n)] for k, n in IM.MIN_MEMBERS.items()}
        for hk in (['0700.HK'], []):
            s = IM.scope({**voll, 'HSCEI': hk}, {})
            self.assertTrue(IM.scope_complete({'index_scope': s}))
        self.assertEqual(IM.collapse_same_market(['9988.HK', 'BABA', '1211.HK'], {}), ['9988.HK', 'BABA', '1211.HK'])

    def test_app_kennt_dieselben_50_notierungen(self):
        ts = (WURZEL / 'risk_precompute/src/lib/laenderaufschlag.ts').read_text(encoding='utf-8')
        block = re.search(r'HSCEI_TITEL[^=]*= \{(.*?)\};', ts, re.S).group(1)
        self.assertEqual(dict(re.findall(r"'(HKEX:\d+)':'([A-Z0-9]{12})'", block)), {x['listing_symbol']: x['isin'] for x in H.liste_laden(heute=TAG)})


class Korrekturen(unittest.TestCase):
    def test_20_eintraege(self):
        t = {x['listing_symbol']: x for x in H.liste_laden(heute=TAG)}
        e = [x for x in json.loads((WURZEL / 'reviewed_listing_reference.json').read_text(encoding='utf-8')) if x['listing_symbol'] in t]
        self.assertEqual(len(e), 20)
        for x in e:
            with self.subTest(x['listing_symbol']):
                alt = next(i for i in x['accepted_input_isins'] if i != x['isin'])
                self.assertEqual(x['isin'], t[x['listing_symbol']]['isin'])
                r = {'listing_symbol': x['listing_symbol'], 'ticker': x['ticker'], 'currency': 'HKD', 'isin': alt, 'name_full': x['accepted_input_names'][0]}
                z = apply_reference(r, TAG)
                self.assertEqual(z['listing_reference_status'], 'applied')
                self.assertIsNone(H.pruefe_zeile(z, t[x['listing_symbol']]))
                self.assertEqual(H.pruefe_zeile(r, t[x['listing_symbol']]), 'hscei_mismatch:isin', 'ohne Korrektur verworfen')
                self.assertNotIn('Class A', z['name'])
                self.assertEqual(apply_reference({**r, 'isin': 'US0378331005'}, TAG)['listing_reference_status'], 'input_mismatch')


class Export(unittest.TestCase):
    def test_korrigiert_verworfen_und_bewertet_mit_gepruefter_isin(self):
        import export_cf
        import listing_reference
        import ts_bewertung
        liste = H.mitglieder(heute=TAG)[0]
        titel = {t: liste[t] for t in ('0939.HK', '0700.HK', '3690.HK')}
        isin = {'0939.HK': 'CNE100000742', '0700.HK': titel['0700.HK']['isin'], '3690.HK': 'US0378331005'}
        name = {'0939.HK': 'China Construction Bank Corporation Class A'}
        roic = Mock(); roic.export_universum.return_value = list(titel); roic.enabled.return_value = True
        roic._EXPORT_CACHE = {'hscei': titel}
        roic.export_scope.return_value = {'method': IM.METHOD, 'complete': True, 'counts': {}, 'members': {t: ['HSCEI'] for t in titel}}
        pre = Mock(); pre.PENCE_ZU_ADR = {}; pre.ersetze_pence_durch_adr.side_effect = pre.filter_boersen.side_effect = lambda x: x
        pre.score_ticker.side_effect = lambda t, deep=True, mit_eingabe=False: {'ticker': t, 'price': 1, 'listing_symbol': titel[t]['listing_symbol'], 'isin': isin[t], 'currency': 'HKD',
                                                                               'name_full': name.get(t, t), '_ts_input': {'isin': isin[t]}}
        gesehen = {}
        def merken(rows, *a, **k):
            gesehen.update({r['ticker']: r.pop('_ts_input')['isin'] for r in rows}); return {}
        with tempfile.TemporaryDirectory() as tmp:
            ziel = Path(tmp) / 'out.json'
            with patch.dict('sys.modules', {'roic': roic, 'precompute': pre}), patch.object(export_cf, 'AUSGABE', ziel), patch.object(export_cf, 'snapshots', return_value=[]), \
                    patch.object(export_cf, 'apply_reference', side_effect=lambda r: listing_reference.apply_reference(r, TAG)), patch.object(ts_bewertung, 'anwenden', side_effect=merken), \
                    patch('roic_archiv.einarbeiten', return_value={}), patch('roic_bestand.anwenden', return_value={}):
                self.assertEqual(export_cf.main(), 0)
            d = json.loads(ziel.read_text(encoding='utf-8'))
        z = {r['ticker']: r for r in d['kandidaten']}
        self.assertEqual(set(z), {'0939.HK', '0700.HK'})
        self.assertEqual((z['0939.HK']['isin'], z['0939.HK']['name'], z['0939.HK']['index_membership']), ('CNE1000002H1', 'China Construction Bank Corporation', ['HSCEI']))
        self.assertEqual(gesehen, {'0939.HK': 'CNE1000002H1', '0700.HK': titel['0700.HK']['isin']}, 'Bewertung mit der geprüften ISIN')
        self.assertEqual([(r['ticker'], r['reason']) for r in d['identity_rejected']], [('3690.HK', 'hscei_mismatch:isin')])


class Kurszeit(unittest.TestCase):
    def test_schluss_hongkong(self):
        self.assertEqual(einordnen('HKEX', '2027-01-04T08:08:00+00:00', None, '2027-01-04T08:30:00+00:00')['kind'], 'schluss')
        self.assertEqual(einordnen('HKEX', '2027-01-04T07:00:00+00:00', None, '2027-01-04T07:10:00+00:00')['kind'], 'handel')


if __name__ == '__main__':
    unittest.main()
