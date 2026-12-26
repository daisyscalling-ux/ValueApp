import datetime as dt, json, tempfile, unittest
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
import plausibilitaet as P

T0 = dt.datetime(2026, 12, 1, 4, tzinfo=P.UTC)


def titel(i, **o):
    return {'listing_symbol': f'NYSE:T{i:03d}', 'name': f'Titel {i}', 'currency': 'EUR', 'price': 100, 'fair_value': 110, 'target_12m': 105, 'target_mean': 120,
            'eps_trailing': 5, 'pe': 20, 'eps_forward': 6, 'annual_supplement_applied': True, 'export_status': 'refreshed', 'kauf_urteil': 'beobachten',
            'risk_free': {'source': 'gov_10y', 'currency': 'EUR'}, **o}


def uni(n=200, aendern=None):
    return {'stand': 'x', 'kandidaten': [{**titel(i), **(aendern(i) if aendern else {})} for i in range(n)]}


class Kette:
    def __init__(self):
        self.stand, self.tag = None, 0

    def __call__(self, u, plus=1, fp='a', dateien=None, risiko=None):
        self.tag += plus
        self.stand, doc = P.pruefen(u, dateien or {}, risiko or {}, self.stand, fp, T0 + dt.timedelta(days=self.tag))
        self.stand = json.loads(json.dumps(self.stand))
        return {m['schluessel']: m for m in doc['ausfaelle']}, doc


class Ausfall(unittest.TestCase):
    def test_zins_faellt_aus_und_kommt_zurueck(self):
        k = Kette(); weg = uni(aendern=lambda i: {'risk_free': {'source': 'fallback_us_constant', 'currency': 'EUR'}})
        self.assertEqual(k(uni())[0], {}, 'erster Lauf legt nur den Vergleich an')
        m = k(weg)[0]['zins_EUR']
        self.assertEqual((m['betroffen'], m['vorher'], m['jetzt'], m['seit'], m['klasse']), (200, 200, 0, '2026-12-03', 'quelle'))
        self.assertEqual(k(weg, 10)[0]['zins_EUR']['seit'], '2026-12-03', 'bleibt offen, auch nach 7 Tagen')
        m, doc = k(uni()); self.assertEqual(m, {}); self.assertEqual([b['schluessel'] for b in doc['beendet']], ['zins_EUR']); self.assertEqual(k(uni())[1]['beendet'], [])

    def test_schwellen(self):
        for n, fehlt, erwartet in ((300, 30, True), (300, 29, False), (301, 30, False), (100, 29, False)):
            k = Kette(); k(uni(n)); self.assertEqual('buchwert' in k(uni(n))[0], False)
            self.assertEqual('analystenziel' in k(uni(n, lambda i: {'target_mean': None} if i < fehlt else {}))[0], erwartet, (n, fehlt))

    def test_schleichender_ausfall(self):
        k = Kette(); k(uni()); f = lambda m: uni(aendern=lambda i: {'target_mean': None} if i < m else {})
        self.assertEqual([('analystenziel' in k(f(m))[0]) for m in (12, 24, 36)], [False, False, True])

    def test_nur_getauschte_titel_sind_kein_ausfall(self):
        k = Kette(); k(uni(aendern=lambda i: {'target_mean': None} if i < 60 else {}))
        self.assertEqual(k(uni(aendern=lambda i: {'target_mean': None} if i >= 140 else {}))[0], {}, 'Gesamtzahl unverändert')

    def test_dauerhafter_zustand_laeuft_ab(self):
        k = Kette(); k(uni()); weg = uni(aendern=lambda i: {'target_mean': None})
        k(weg); self.assertIn('analystenziel', k(weg, 30)[0]); self.assertNotIn('analystenziel', k(weg)[0]); self.assertNotIn('analystenziel', k(weg)[0])

    def test_regelaenderung(self):
        k = Kette(); k(uni()); weg = uni(aendern=lambda i: {'fair_value': None})
        m = k(weg, fp='b')[0]['fair_value']; self.assertTrue(m['regelaenderung']); self.assertEqual(m['klasse'], 'ergebnis')
        self.assertIn('fair_value', k(weg, 7, 'b')[0]); self.assertNotIn('fair_value', k(weg, 1, 'b')[0], 'nach 7 Tagen vorbei')

    def test_dateien_und_risiko(self):
        d = {f'NYSE:T{i:03d}': {'share_basis': {}, 'estimates': {'usable': True}} for i in range(200)}
        r = {f'X{i}': {'inputIdentity': {'listing_symbol': f'NYSE:T{i:03d}'}, 'bloecke': {'Umfeldstress': {'befuellt': 15}}} for i in range(200)}
        r5 = {s: {**z, 'bloecke': {'Umfeldstress': {'befuellt': 5}}} for s, z in r.items()}
        k = Kette(); k(uni(), dateien=d, risiko=r)
        self.assertEqual(set(k(uni(), dateien={}, risiko=r5)[0]), {'aktienbasis', 'konsens', 'marktvergleich'})

    def test_titel_aus_dem_universum_genommen(self):
        k = Kette(); k(uni(200)); self.assertNotIn('kurslauf', k(uni(200))[0])
        m = k(uni(20))[0]; self.assertEqual(m, {}, 'entfernte Titel sind kein Ausfall')


class Titel(unittest.TestCase):
    def regeln(self, **o):
        return {k for k, _ in P.widersprueche(titel(1, **o))}

    def test_widersprueche(self):
        self.assertEqual(self.regeln(), set())
        for r, o in (('fv_analyst', {'fair_value': 39}), ('fv_kurs', {'fair_value': 301}), ('ziel_kurs', {'target_mean': 201}), ('prognose_eps', {'eps_forward': 16}),
                     ('kgv_kurs', {'pe': 30}), ('kbv_kurs', {'pb': 2, 'book_value_ps': 10}), ('kurs_band', {'52w_high': 90, '52w_low': 50}), ('ebitda_marge', {'ebitda_margin': 151}),
                     ('ev_ebitda', {'ev_ebitda': -3}), ('roe', {'roe': 1412})):
            self.assertIn(r, self.regeln(**o), r)
        self.assertEqual(self.regeln(fair_value=None, target_mean=None, eps_trailing=-1, pe=None), set(), 'fehlend oder negativ ist kein Widerspruch')
        self.assertEqual(self.regeln(fair_value=float('nan')), set()); self.assertNotIn('ziel_kurs', self.regeln(target_mean=200), 'Grenze gehört dazu')

    def test_genaues_eps_statt_gerundetem(self):
        t = lambda **k: {'kgv_inputs': {'eps_source': 'reported', **k}, 'dcf_inputs': {}}
        r = dict(price=9.23, pe=1154, eps_trailing=0.01, fair_value=9, target_mean=10, market_cap=None)
        self.assertIn('kgv_kurs', self.regeln(**r))
        self.assertNotIn('kgv_kurs', self.regeln(**r, score_diagnostics=t(eps=0.008)))
        self.assertIn('kgv_kurs', self.regeln(**r, score_diagnostics=t(eps=0.03)), 'anderer Wert zählt nicht')
        self.assertIn('kgv_kurs', self.regeln(**r, score_diagnostics=t(eps=0.008, eps_source='normalized')))

    def test_eps_nur_bei_gleicher_waehrung_und_berichtetem_eps(self):
        d = lambda q='reported', **o: self.regeln(score_diagnostics={'kgv_inputs': {'net_income': 1000, 'eps_source': q}, 'dcf_inputs': {'aktien': 100}}, market_cap=10000, **o)
        self.assertEqual(d(), {'eps_gewinn'}); self.assertEqual(d('consensus'), set()); self.assertEqual(d(report_fx={'rate': 1}), set())
        self.assertEqual(self.regeln(score_diagnostics={'dcf_inputs': {'aktien': 50}}, market_cap=10000), {'marktwert'})
        self.assertEqual(self.regeln(score_diagnostics={'dcf_inputs': {'aktien': 50}}, market_cap=10000, currency='GBp'), set())

    def test_abschluss_grund(self):
        j = dt.datetime(2026, 12, 24, tzinfo=P.UTC); r = titel(1, annual_supplement_applied=False)
        a = lambda c='EUR', **o: {'annual': {'end': '2025-12-31', 'currency': c}, 'annual_retrieved_at': '2026-12-20T00:00:00+00:00', **o}
        g = lambda f, z=r: P.abschluss_grund(z, f, j)
        self.assertIsNone(g(a(), titel(1))); self.assertIsNone(g({})); self.assertIn('Aktienbasis fehlt', g(a('USD'))); self.assertIn('liegt vor', g(a('USD', share_basis={})))
        self.assertIn('neueres Geschäftsjahr', g(a(latest_fiscal_end='2026-11-30'))); self.assertIn('07.12.2026', g(a(annual_retrieved_at='2026-12-07T08:00:00+00:00')))
        self.assertEqual(g(a()), 'Grund nicht erkannt'); self.assertEqual(g(a('GBP'), {**r, 'currency': 'GBp'}), 'Grund nicht erkannt', 'Pence und Pfund sind dieselbe Währung')

    def test_seit_und_aussetzen(self):
        k = Kette(); f = uni(1, lambda i: {'fair_value': 301}); s = lambda d: [x['seit'] for e in d['titel'] for x in e['faelle']]
        self.assertEqual(s(k(f)[1]), [None], 'erster Lauf: Beginn unbekannt'); k(uni(1)); self.assertEqual(s(k(f)[1]), [None], 'kurz ausgesetzt')
        k(uni(1)); self.assertEqual(s(k(f, 8)[1]), ['2026-12-13'], 'nach 7 Tagen neu')

    def test_ausfall_fuellt_die_titelliste_nicht(self):
        d = {f'NYSE:T{i:03d}': {'annual': {'end': '2025-12-31', 'currency': 'EUR'}} for i in range(200)}
        weg = uni(aendern=lambda i: {'annual_supplement_applied': i >= 100})
        k = Kette(); k(uni(), dateien=d); m, doc = k(weg, dateien=d); self.assertIn('abschluss', m); self.assertEqual(doc['titel'], [])
        self.assertEqual(len(Kette()(weg, dateien=d)[1]['titel']), 100, 'ohne Ausfallmeldung stehen sie in der Liste')


class Lauf(unittest.TestCase):
    def test_lauf(self):
        with tempfile.TemporaryDirectory() as t:
            d = Path(t) / 'daten'; (d / 'fundamentals').mkdir(parents=True); self.assertEqual(P.lauf(d, T0), 1)
            (d / 'cf_universum.json').write_text(json.dumps(uni(40, lambda i: {'annual_supplement_applied': False})))
            for i, sym in ((1, 'NYSE:T001'), (2, 'NYSE:FALSCH')):
                (d / 'fundamentals' / f'NYSE_T{i:03d}.json').write_text(json.dumps({'symbol': sym, 'annual': {'end': '2025-12-31', 'currency': 'USD'}}))
            self.assertEqual(P.lauf(d, T0), 0); x = json.loads((d / 'cf_plausibilitaet.json').read_text())
            self.assertEqual([e['symbol'] for e in x['titel']], ['NYSE:T001'], 'Datei eines anderen Titels zählt nicht'); self.assertEqual(x['scoreContribution'], 0)
            vorher = (d / 'cf_plausibilitaet.json').read_bytes(); P.lauf(d, T0 + dt.timedelta(days=1)); self.assertEqual((d / 'cf_plausibilitaet.json').read_bytes(), vorher, 'gleiches Universum')


if __name__ == '__main__':
    unittest.main()
