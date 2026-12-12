"""Tests für Textklassen zu 8-K-Meldungen (item_text_v1)."""
import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sec_8k_klassen as k  # noqa: E402

JETZT = dt.datetime(2026, 12, 12, 12, tzinfo=dt.timezone.utc)
FIRMA = ['nvda', 'nvidia']


def doc(item, text, folge='Item 9.01 Financial Statements and Exhibits. (d) Exhibits.'):
    return f'<html><body><p>Item {item} Something.</p><p>{text}</p><p>{folge}</p></body></html>'


class Test301(unittest.TestCase):
    def k(self, text):
        return k.auswerten(doc('3.01', text), ['3.01'], FIRMA)['3.01']

    def test_regelverstoss(self):
        r = self.k('On May 20, 2026, the Company received a notice from Nasdaq indicating that the Company was not in compliance '
                   'with Listing Rule 5250(c)(1) because it did not timely file its Form 10-Q.')
        self.assertEqual(r['klasse'], 'regelverstoss')
        self.assertIn('not in compliance', r['beleg'])

    def test_boersenwechsel(self):
        r = self.k('On October 27, 2026, the Company notified the New York Stock Exchange of its intention to transfer the listing '
                   'of its common stock to the Nasdaq Global Select Market. The Company expects trading to begin on Nasdaq on November 6.')
        self.assertEqual(r['klasse'], 'boersenwechsel')

    def test_uebernahme_nur_mit_delisting(self):
        r = self.k('In connection with the consummation of the Merger, the Company notified Nasdaq and requested that Nasdaq file '
                   'a Form 25 to delist the shares.')
        self.assertEqual(r['klasse'], 'uebernahme')
        r = self.k('The Company announced a merger agreement with Example Corp.')
        self.assertIsNone(r['klasse'])

    def test_compliance_zurueck(self):
        r = self.k('On June 3, 2026, the Company received a letter from Nasdaq stating that the Company has regained compliance '
                   'with Listing Rule 5250(c)(1), which had previously been not in compliance.')
        self.assertEqual(r['klasse'], 'compliance_zurueck')

    def test_widerspruch_bleibt_offen(self):
        r = self.k('The Company intends to transfer the listing of its common stock to the NYSE. Separately, the Company received '
                   'a deficiency notice regarding the minimum bid price.')
        self.assertIsNone(r['klasse'])
        self.assertEqual(r['treffer'], ['boersenwechsel', 'regelverstoss'])

    def test_abschnitt_fehlt(self):
        r = k.auswerten('<p>Item 8.01 Other Events.</p>', ['3.01'], FIRMA)['3.01']
        self.assertIsNone(r['klasse'])
        self.assertEqual(r['grund'], 'Abschnitt nicht gefunden')

    def test_anderer_abschnitt_zaehlt_nicht(self):
        t = ('<p>Item 3.01 Notice.</p><p>The Company intends to transfer the listing of its common stock to Nasdaq.</p>'
             '<p>Item 8.01 Other Events.</p><p>The Company was not in compliance with a covenant.</p>')
        self.assertEqual(k.auswerten(t, ['3.01'], FIRMA)['3.01']['klasse'], 'boersenwechsel')


class TestEchteBelegeV2(unittest.TestCase):
    """Fälle aus dem ersten Lauf mit echten Texten (12.12.2026), an denen v1 falsch lag."""

    def test_301_titel_zaehlt_nicht(self):
        t = ('<p>Item 3.01 Notice of Delisting or Failure to Satisfy a Continued Listing Rule or Standard; Transfer of Listing.</p>'
             '<p>On May 19, 2025, the Company notified the New York Stock Exchange of its intention to voluntarily withdraw the '
             'principal listing of its common stock and transfer it to Nasdaq.</p><p>Item 9.01 Exhibits.</p>')
        r = k.auswerten(t, ['3.01'], FIRMA)['3.01']
        self.assertEqual(r['klasse'], 'boersenwechsel')
        self.assertEqual(r['treffer'], ['boersenwechsel'])

    def test_301_now_complies(self):
        t = ('<p>Item 3.01 Notice of Delisting or Failure to Satisfy a Continued Listing Rule or Standard; Transfer of Listing</p>'
             '<p>On February 25, 2025, the Company received a notification letter from Nasdaq indicating that the Company now complies '
             'with Nasdaq listing rule 5250(c)(1).</p><p>Item 9.01 Exhibits.</p>')
        self.assertEqual(k.auswerten(t, ['3.01'], FIRMA)['3.01']['klasse'], 'compliance_zurueck')

    def test_301_plan_ist_kein_zurueck(self):
        t = doc('3.01', 'The Company received a notice that it is not in compliance with Listing Rule 5250(c)(1). The Company has 60 '
                        'calendar days to submit a plan of compliance addressing how it intends to regain compliance.')
        self.assertEqual(k.auswerten(t, ['3.01'], FIRMA)['3.01']['klasse'], 'regelverstoss')

    def test_401_aufzaehlung_mit_semikolon(self):
        t = doc('4.01', 'During the two most recent fiscal years there were no: (i) disagreements with PwC on any matter of accounting '
                        'principles; or (ii) any matter that was the subject of a disagreement within the meaning of Item 304(a)(1)(iv) '
                        'of Regulation S-K and the related instructions; or (iii) reportable events.')
        r = k.auswerten(t, ['4.01'], FIRMA)['4.01']
        self.assertEqual(r['klasse'], 'ohne_befund')

    def test_401_netzwerkwechsel(self):
        t = doc('4.01', 'The Audit Committee accepted notice of the resignation of PricewaterhouseCoopers AG, Switzerland as the '
                        'Company’s independent registered public accounting firm and appointed PricewaterhouseCoopers LLP, United '
                        'States as the Company’s independent registered public accounting firm. There were no disagreements.')
        self.assertEqual(k.auswerten(t, ['4.01'], FIRMA)['4.01']['klasse'], 'ohne_befund')
        # v3: echte Schreibweise von Amcor mit beiden Namen (PwC und PricewaterhouseCoopers)
        t = doc('4.01', 'The Audit Committee accepted notice of the resignation of PricewaterhouseCoopers AG, Switzerland (“PwC Switzerland”) '
                        'as the Company’s independent registered public accounting firm and appointed PricewaterhouseCoopers LLP, '
                        'United States (“PwC US”) as its independent registered public accounting firm. There were no disagreements.')
        self.assertEqual(k.auswerten(t, ['4.01'], FIRMA)['4.01']['klasse'], 'ohne_befund')
        t = doc('4.01', 'KPMG LLP resigned as the Company’s auditor and the Company appointed Ernst & Young LLP (“EY”).')
        self.assertEqual(k.auswerten(t, ['4.01'], FIRMA)['4.01']['befund'], ['ruecktritt_pruefer'])

    def test_401_kontrollschwaeche_aus_10k(self):
        t = doc('4.01', 'There were no disagreements with the auditor. In its Annual Report on Form 10-K for fiscal 2024, the Company '
                        'disclosed a material weakness related to ineffective information technology general controls.')
        r = k.auswerten(t, ['4.01'], FIRMA)['4.01']
        self.assertEqual(r['befund'], ['kontrollschwaeche'])

    def test_502_reinstated(self):
        t = doc('5.02', 'On November 22, 2026, the Board of Directors of NVIDIA Corporation reinstated Jen-Hsun Huang as NVIDIA’s '
                        'President, Chief Executive Officer and member of the Board of Directors, effective immediately.')
        self.assertIn('reinstated', k.auswerten(t, ['5.02'], FIRMA, False)['5.02']['ceoRueckkehr'])


class Test401(unittest.TestCase):
    STANDARD = ('During the fiscal years ended December 31, 2025 and 2024, there were no disagreements with KPMG LLP on any matter '
                'of accounting principles or practices, which disagreements, if not resolved to the satisfaction of KPMG, would have '
                'caused it to make reference to the subject matter of the disagreements in its reports. The Company authorized KPMG '
                'to respond fully to the inquiries of the successor accountant concerning the subject matter of any such disagreement. '
                'There were no reportable events.')

    def k(self, text):
        return k.auswerten(doc('4.01', text), ['4.01'], FIRMA)['4.01']

    def test_ohne_befund(self):
        r = self.k('On August 14, 2026, the Audit Committee approved the dismissal of KPMG LLP. ' + self.STANDARD)
        self.assertEqual(r['klasse'], 'ohne_befund')
        self.assertEqual(r['befund'], [])

    def test_kontrollschwaeche(self):
        r = self.k('There were no disagreements with the auditor. There were no reportable events, except for the material weakness '
                   'in internal control over financial reporting related to revenue recognition identified in 2025.')
        self.assertEqual(r['klasse'], 'mit_befund')
        self.assertEqual(r['befund'], ['kontrollschwaeche'])

    def test_keine_kontrollschwaeche(self):
        r = self.k('There were no disagreements with the auditor. The auditor identified no material weakness in internal control.')
        self.assertEqual(r['klasse'], 'ohne_befund')

    def test_ruecktritt(self):
        r = self.k('On June 12, 2026, Ernst & Young LLP informed the Company that it declined to stand for re-election as auditor. '
                   'There were no disagreements.')
        self.assertEqual(r['befund'], ['ruecktritt_pruefer'])
        r = self.k('On June 12, 2026, the Company dismissed Ernst & Young LLP. There were no disagreements.')
        self.assertEqual(r['klasse'], 'ohne_befund')

    def test_meinungsverschiedenheit(self):
        r = self.k('During the review, a disagreement arose between the Company and BDO USA regarding the classification of leases.')
        self.assertEqual(r['befund'], ['meinungsverschiedenheit'])

    def test_unklar(self):
        self.assertIsNone(self.k('The Company engaged Deloitte & Touche LLP as its new auditor.')['klasse'])


class Test502(unittest.TestCase):
    def k(self, text, ceo=None):
        return k.auswerten(doc('5.02', text), ['5.02'], FIRMA, ceo)['5.02']

    def test_cfo_wechsel(self):
        r = self.k('On November 3, 2026, Jane Doe notified the Company of her decision to resign as Chief Financial Officer, effective December 31.')
        self.assertTrue(r['cfo'])
        self.assertIn('Chief Financial Officer', r['cfoBeleg'])

    def test_cfo_fremde_besitzform_v4(self):
        r = k.auswerten(doc('5.02', 'Andrew Plenge will succeed Mr. Levin as ComEd’s Senior Vice President, Chief Financial Officer and Treasurer.'),
                        ['5.02'], ['exelon', 'exc'])['5.02']
        self.assertFalse(r['cfo'])

    def test_cfo_fortfuehrung_v5(self):
        # NVIDIA 23.11.2026: das Wechselwort betrifft eine andere Person, die CFO bleibt
        r = k.auswerten(doc('5.02', 'Following the reinstatement of Mr. Huang, Ms. Kress will continue to serve as NVIDIA’s Executive Vice President and Chief Financial Officer.'),
                        ['5.02'], ['nvidia', 'nvda'])['5.02']
        self.assertFalse(r['cfo'])
        # SanDisk: Rückblick „who previously served as … CFO“ nach einer anderen Ernennung
        self.assertFalse(self.k('Upon Mr. Pokorny’s appointment as the Company’s Chief Accounting Officer, Mr. Visoso, who previously served as the Company’s Chief Financial Officer, will continue in that role.')['cfo'])
        self.assertFalse(self.k('Following the appointment of John Roe as President, Jane Doe will remain in her current role as Chief Financial Officer.')['cfo'])

    def test_cfo_nachfolge_und_ernennung_bleiben_v5(self):
        # Skyworks: Nachfolge eines Interims-CFO ist ein Wechsel, auch mit „who has served as“
        self.assertTrue(self.k('Mr. Carter will succeed Robert A. Schriesheim, a member of the Board who has served as the Company’s Interim Chief Financial Officer since May 2025.')['cfo'])
        self.assertTrue(self.k('The Board appointed Jane Doe to serve as Chief Financial Officer, effective January 1, 2027.')['cfo'])
        self.assertTrue(self.k('The Board appointed Jane Doe as the Company’s Executive Vice President and Chief Financial Officer.')['cfo'])
        self.assertTrue(self.k('John Roe will resign as Chief Financial Officer and will continue to serve as an advisor until March 31, 2027.')['cfo'])

    def test_cfo_vergutung_und_tochter_zaehlen_nicht(self):
        self.assertFalse(self.k('The Board approved a bonus for the Chief Financial Officer.')['cfo'])
        self.assertFalse(self.k('John Roe was appointed as Chief Financial Officer of Mellanox Technologies, a subsidiary.')['cfo'])

    def test_ceo_rueckkehr(self):
        r = self.k('On December 9, 2026, the Board announced that Jensen Huang will resume his role as President and Chief Executive Officer.', ceo=False)
        self.assertIn('resume', r['ceoRueckkehr'])
        self.assertEqual(len(r['ceoKandidaten']), 1)

    def test_kandidaten_nur_bei_ceo_false(self):
        t = 'The Chief Executive Officer will present at the meeting. The CEO thanked the board. The CEO spoke. The CEO left.'
        self.assertEqual(len(self.k(t, ceo=False)['ceoKandidaten']), 3)
        self.assertNotIn('ceoKandidaten', self.k(t, ceo=True))
        self.assertNotIn('ceoKandidaten', self.k(t, ceo=None))


class TestBerechne(unittest.TestCase):
    def sec(self, items=('3.01',), ceo=None):
        return {'schema': 1, 'method': 'sec_8k_items_v1', 'titel': {'NASDAQ:NVDA': {
            'identity': {'listing_symbol': 'NASDAQ:NVDA', 'cik': 1045810, 'sec_name': 'NVIDIA CORP'},
            'meldungen': [{'form': '8-K', 'datum': '2026-10-01', 'accession': '0001045810-26-000101', 'items': list(items),
                           'url': 'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000101/x.htm', 'ceo': ceo},
                          {'form': '8-K', 'datum': '2026-09-01', 'accession': '0001045810-26-000100', 'items': ['2.02'],
                           'url': 'https://www.sec.gov/Archives/edgar/data/1045810/000104581026000100/y.htm'}]}}}

    def test_laedt_einmal_und_cached(self):
        aufrufe = []

        def laden(url):
            aufrufe.append(url)
            return doc('3.01', 'The Company intends to transfer the listing of its common stock to Nasdaq.')
        cache = {}
        r = k.berechne(self.sec(), cache, laden, JETZT)
        self.assertEqual(r['lauf']['geladen'], 1)
        self.assertEqual(len(aufrufe), 1)  # 2.02 wird nicht geladen
        self.assertEqual(cache['0001045810-26-000101']['3.01']['klasse'], 'boersenwechsel')
        self.assertEqual(r['messung']['3.01'], {'boersenwechsel': 1})
        r = k.berechne(self.sec(), cache, laden, JETZT)
        self.assertEqual((r['lauf']['geladen'], r['lauf']['aus_cache']), (0, 1))
        cache['0001045810-26-000101']['methode'] = 'alt'
        self.assertEqual(k.berechne(self.sec(), cache, laden, JETZT)['lauf']['geladen'], 1)

    def test_fehler_und_budget(self):
        def kaputt(url):
            raise OSError('weg')
        cache = {}
        r = k.berechne(self.sec(), cache, kaputt, JETZT)
        self.assertEqual(r['lauf']['fehler'], 1)
        self.assertEqual(cache, {})
        r = k.berechne(self.sec(), cache, kaputt, JETZT, budget_s=-1)
        self.assertEqual(r['lauf']['ausstehend'], 1)

    def test_quelle_falsch(self):
        s = self.sec()
        s['method'] = 'x'
        r = k.berechne(s, {}, lambda u: '', JETZT)
        self.assertIn('andere Methode', r['grund'])

    def test_cfo_titel_aus_ceo_mustern(self):
        self.assertEqual(len(k.CFO_POSITIV), len(k.s8.CEO_POSITIV))
        self.assertTrue(all('chief\\s+executive' not in p for p in k.CFO_POSITIV))


if __name__ == '__main__':
    unittest.main()
