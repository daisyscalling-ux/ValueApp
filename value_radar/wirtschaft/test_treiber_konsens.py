"""Tests für treiber_konsens.py (P38, Stufe 2)."""
import copy
import datetime as dt
import gzip
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import treiber_konsens as tk  # noqa: E402

UTC = dt.timezone.utc
T0 = dt.datetime(2026, 12, 23, 12, tzinfo=UTC)
S = 'NYSE:A'


def tr(signal, name='oel', quelle='branche'):
    return {'treiber': name, 'reihe': name, 'richtungssignal': signal, 'richtung_quelle': quelle}


def zeile_u(s=S, **k):
    return {'listing_symbol': s, 'isin': 'US' + s[-1] * 10, 'currency': 'USD', 'security_type': 'stock', 'share_class': None, 'country': 'United States', 'sector': 'X', **k}


def treiber(s=S, zs=None, **k):
    return {'methode': tk.TREIBER_METHODE, 'scoreContribution': 0, 'generatedAt': (T0 - dt.timedelta(hours=3)).isoformat(), 'eingaben': {},
            'titel': {s: {'inputIdentity': {'listing_symbol': s, 'isin': 'US' + s[-1] * 10, 'currency': 'USD'}, 'branche': 'B', 'treiber': zs or [tr('mehr')]}}, **k}


def fund(s=S, zeit=T0, rev=100.0, eps=2.0, ende='2027-12-31', e90=2.0, **k):
    p = {'revenue_avg': rev, 'analysts': 10.0, 'eps_now': eps, 'eps_90d': e90, 'fiscal_end': ende}
    return {'symbol': s, 'revenue_estimates': {'method': tk.KONSENS_METHODE, 'usable': True, 'currency': 'USD', 'as_of': zeit.isoformat(),
                                               'periods': {'0y': {**p, 'fiscal_end': '2026-12-31'}, '+1y': p}, **k}}


def bau(t=None, r=None, f=None):
    return tk.stand_bauen(t or treiber(), {'kandidaten': [r or zeile_u()]}, lambda s: f or fund(), T0)


class Stand(unittest.TestCase):
    def test_gesamtsignal(self):
        for erwartet, s in (('mehr', ['mehr', 'gleich']), ('weniger', ['gleich', 'weniger', None]), ('widerspruch', ['mehr', 'weniger', 'gleich']),
                            ('gleich', ['gleich', None]), (None, [None]), (None, [])):
            self.assertEqual(tk.gesamtsignal([tr(x) for x in s]), erwartet)

    def test_gueltig_mit_identitaet_und_ohne_prozentwert(self):
        d = bau()
        z = d['zeilen'][0]
        self.assertEqual(z['inputIdentity'], {'listing_symbol': S, 'isin': 'USAAAAAAAAAA', 'currency': 'USD', 'security_type': 'stock', 'share_class': None})
        self.assertEqual((z['signal'], z['region'], d['scoreContribution'], d['prozentwert']), ('mehr', 'USA', 0, None))
        self.assertIn('ungenauer', d['prozentwert_grund'])

    def test_identitaet_weicht_ab(self):
        for r in (zeile_u(isin='US0000000000'), zeile_u(isin=None), zeile_u(currency='EUR'), zeile_u(listing_symbol='A'), zeile_u(listing_symbol=None)):
            self.assertEqual(bau(r=r)['zeilen'], [])
        t = treiber()
        t['titel']['zweiter'] = copy.deepcopy(t['titel'][S])
        self.assertEqual(bau(t=t)['zeilen'], [], 'doppelte Notierung')
        self.assertEqual(bau(f=fund('NYSE:B'))['offen'], {'kein Konsens zu dieser Notierung': 1})

    def test_konsens_offen_mit_grund(self):
        for f, g in ((fund(usable=False, reason='Währung fehlt'), 'Währung fehlt'), (fund(zeit=T0 - dt.timedelta(days=8)), 'älter'), (fund(zeit=T0 + dt.timedelta(days=2)), 'älter'),
                     (fund(rev=0.0), 'nicht positiv'), (fund(ende=None), 'Geschäftsjahresende'), (fund(method='x'), 'nicht nutzbar'), (fund(currency=None), 'nicht nutzbar')):
            d = bau(f=f)
            self.assertEqual(d['zeilen'], [])
            self.assertIn(g, next(iter(d['offen'])))

    def test_treiberdatei_alt_oder_fremd(self):
        for k in ({'generatedAt': (T0 - dt.timedelta(hours=73)).isoformat()}, {'generatedAt': None}, {'methode': 'x'}, {'scoreContribution': 1}):
            with self.assertRaises(ValueError):
                bau(t=treiber(**k))

    def test_erster_stand_bleibt_und_leer_wird_nicht_geschrieben(self):
        with tempfile.TemporaryDirectory() as o:
            o = Path(o)
            d = bau()
            self.assertIsNotNone(tk.stand_schreiben(d, o))
            self.assertIsNone(tk.stand_schreiben({**d, 'zeilen': d['zeilen'] * 2}, o))
            self.assertEqual(len(json.loads(gzip.decompress((o / '2026-12-23.json.gz').read_bytes()))['zeilen']), 1)
            self.assertIsNone(tk.stand_schreiben({**d, 'stand': '2026-12-24T00:00:00+00:00', 'zeilen': []}, o))
            self.assertEqual(len(tk.staende_laden(o)), 1)


def z(s, signal, tag=0, rev=100.0, eps=2.0, ende='2027-12-31', region='USA', sektor='X', e90=2.0, analysten=10, name='oel', **id_):
    j = {'revenue_avg': rev, 'analysts': analysten, 'eps_now': eps, 'eps_90d': e90, 'fiscal_end': ende}
    return {'inputIdentity': {'listing_symbol': s, 'isin': s, 'currency': 'USD', **id_}, 'region': region, 'sektor': sektor, 'signal': signal,
            'treiber': [{'treiber': name, 'signal': signal, 'quelle': 'branche'}],
            'konsens': {'as_of': (T0 + dt.timedelta(days=tag)).isoformat(), 'currency': 'USD', 'jahre': {'0y': {**j, 'fiscal_end': '2026-12-31'}, '+1y': j}}}


def staende(n=250, tag=30, mehr=1.10, weniger=0.95, gleich=1.02):
    a, b = {}, {}
    for i in range(n):
        for sig, f in (('mehr', mehr), ('weniger', weniger), ('gleich', gleich)):
            s = f'{sig}{i}'
            a[s], b[s] = z(s, sig), z(s, sig, tag, rev=100 * f, eps=2 * f)
    return [(T0.date(), a), (T0.date() + dt.timedelta(days=tag), b)]


class Auswertung(unittest.TestCase):
    def test_aenderung_nur_gleiches_geschaeftsjahr_und_identitaet(self):
        a = z('A', 'mehr')
        self.assertAlmostEqual(tk.aenderung(a, z('A', 'mehr', 30, rev=110), '+1y', 'revenue_avg'), 0.1)
        # Das nächste Geschäftsjahr ist inzwischen das laufende
        b = z('A', 'mehr', 30, rev=500, ende='2028-12-30')
        b['konsens']['jahre']['0y'] = {**b['konsens']['jahre']['0y'], 'revenue_avg': 120, 'fiscal_end': '2028-01-02'}
        self.assertAlmostEqual(tk.aenderung(a, b, '+1y', 'revenue_avg'), 0.2)
        b['konsens']['jahre']['0y']['fiscal_end'] = '2027-06-30'
        self.assertIsNone(tk.aenderung(a, b, '+1y', 'revenue_avg'))
        self.assertIsNone(tk.aenderung(a, z('A', 'mehr', 30, isin='X'), '+1y', 'revenue_avg'))
        self.assertIsNone(tk.aenderung(a, z('A', 'mehr', 0), '+1y', 'revenue_avg'), 'derselbe Abruf ist keine Änderung')
        w = z('A', 'mehr', 30)
        w['konsens']['currency'] = 'EUR'
        self.assertIsNone(tk.aenderung(a, w, '+1y', 'revenue_avg'))
        self.assertIsNone(tk.aenderung(z('A', 'mehr', eps=-1.0), z('A', 'mehr', 30), '+1y', 'eps_now'), 'Verlust als Ausgangswert')

    def test_abweichung_vom_vergleich_in_signalrichtung(self):
        h = tk.auswerten(staende(), T0)['horizonte']['30T']
        for f in tk.FELDER:
            r = h[f]['region']
            self.assertEqual(r['alle']['n'], 500)
            self.assertAlmostEqual(r['gruppen']['signal:mehr']['median'], 0.08)
            self.assertAlmostEqual(r['gruppen']['signal:weniger']['median'], 0.07)
            self.assertEqual(r['alle']['in_signalrichtung'], 1.0)
        self.assertTrue(h['vorlaeufig'])

    def test_gegenrichtung_und_keine_bewegung(self):
        h = tk.auswerten(staende(mehr=0.9, weniger=1.02), T0)['horizonte']['30T']['umsatz']['region']
        self.assertEqual(h['gruppen']['signal:mehr']['in_signalrichtung'], 0)
        self.assertEqual((h['gruppen']['signal:weniger']['in_signalrichtung'], h['gruppen']['signal:weniger']['unveraendert']), (None, 250))

    def test_ohne_vergleichstitel_oder_horizont_offen(self):
        h = tk.auswerten(staende(n=19), T0)['horizonte']['30T']['umsatz']
        self.assertEqual(h['region']['alle']['n'], 0)
        self.assertEqual(h['region_sektor']['alle']['n'], 38)
        self.assertIn('zu wenige', h['region_sektor']['alle']['grund'])
        self.assertEqual(tk.auswerten(staende(tag=20), T0)['horizonte']['30T']['starttage'], 0)
        self.assertEqual(tk.auswerten([], T0)['staende'], 0)

    def test_widerspruch_zaehlt_nicht_und_vorrevision_getrennt(self):
        st = staende()
        for i in range(250):
            st[0][1][f'mehr{i}'] = z(f'mehr{i}', 'mehr', e90=1.0 if i < 100 else 3.0, analysten=3)
            st[0][1][f'weniger{i}']['signal'] = 'widerspruch'
        g = tk.auswerten(st, T0)['horizonte']['30T']['umsatz']['region']
        self.assertEqual(g['alle']['n'], 250)
        self.assertEqual((g['gruppen']['konsens_zuvor:schon_in_richtung']['n'], g['gruppen']['konsens_zuvor:noch_nicht']['n']), (100, 150))
        self.assertEqual(g['gruppen']['analysten:unter_5']['n'], 250)
        self.assertEqual(g['gruppen']['treiber:oel:mehr']['n'], 250)


class Nachtrag(unittest.TestCase):
    def test_letzter_commit_des_tages(self):
        with tempfile.TemporaryDirectory() as o:
            o = Path(o)
            d = o / 'value_radar/daten'
            (d / 'fundamentals').mkdir(parents=True)

            def git(*a, zeit='2026-12-18T00:00:00+00:00'):
                subprocess.run(['git', '-C', str(o), '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', '-c', 'commit.gpgsign=false', *a], check=True, capture_output=True,
                               env={'PATH': '/usr/bin:/bin:/usr/local/bin', 'GIT_COMMITTER_DATE': zeit, 'GIT_AUTHOR_DATE': zeit})
            git('init', '-q')
            for std, rev in ((8, 100.0), (20, 200.0)):
                t = dt.datetime(2026, 12, 18, std, tzinfo=UTC)
                (d / 'cf_wirtschaft_treiber.json').write_text(json.dumps(treiber(generatedAt=t.isoformat())))
                (d / 'cf_universum.json').write_text(json.dumps({'kandidaten': [zeile_u(), zeile_u('NYSE:B')]}))
                (d / 'fundamentals/NYSE_A.json').write_text(json.dumps(fund(zeit=t, rev=rev)))
                git('add', '.')
                git('commit', '-qm', 'x', zeit=t.isoformat())
            # 19.12. ohne Commit bleibt offen, kein Auffüllen mit dem Vortag
            self.assertEqual(tk.nachtrag(o, o / 'aus', dt.date(2026, 12, 19)), ['2026-12-18'])
            s = json.loads(gzip.decompress((o / 'aus/2026-12-18.json.gz').read_bytes()))
            self.assertEqual([x['konsens']['jahre']['+1y']['revenue_avg'] for x in s['zeilen']], [200.0])
            self.assertEqual(len(s['nachtrag']['commit']), 40)


if __name__ == '__main__':
    unittest.main()
