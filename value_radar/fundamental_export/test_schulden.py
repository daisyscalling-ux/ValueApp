"""Gesamtschulden ohne Anbieterwert (schulden.py, seit 06.12.2026)."""
import copy, datetime as dt, json, unittest
import schulden as S

HEUTE = dt.date(2026, 12, 6)


def us(tag='LongTermDebt+ShortTermBorrowings', wert=17.65e9, td=None, lease=1.5e9):
    return {'annual': {'end': '2025-12-31', 'currency': 'USD', 'source': 'SEC companyfacts / US-GAAP', 'missing_fields': ['total_debt'],
                       'fields': {'total_debt': td, 'cash': 4.1e9}, 'field_sources': {}},
            'operating_lease': {'method': 'us_operating_lease_v2', 'end': '2025-12-31', 'currency': 'USD', 'total_debt': None,
                                'operating_lease_liability': {'wert': lease}, 'finanzschulden_sec': {'wert': wert, 'tag': tag, 'ende': '2025-12-31', 'accession': 'a1'},
                                'einordnung': 'offen', 'grund': 'Total Debt fehlt im Jahresabschluss', 'source': 'SEC companyfacts / US-GAAP',
                                'source_url': 'https://data.sec.gov/x.json', 'sha256': 'f' * 64}}


def eintrag(**k):
    e = {'method': S.FREI_METHODE, 'listing_symbol': 'TSE:6861', 'isin': 'JP3236200006', 'geschaeftsjahr_ende': '2026-03-20',
         'source_url': 'https://www.keyence.co.jp/a.pdf', 'sha256': 'a' * 64, 'seite': '10', 'beleg': 'Keine Kredite',
         'reviewed_on': '2026-12-06', 'review_expires': '2027-07-31'}
    e.update(k); return e


def jp(td=None, end='2026-03-31'):
    return {'annual': {'end': end, 'currency': 'JPY', 'missing_fields': ['total_debt'], 'fields': {'total_debt': td, 'cash': 5e11}}}


ROW = {'listing_symbol': 'TSE:6861', 'isin': 'JP3236200006'}


class Sec(unittest.TestCase):
    def test_vollstaendige_posten(self):
        for t in ('LongTermDebt', 'LongTermDebt+ShortTermBorrowings', 'DebtAndCapitalLeaseObligations', 'LongTermDebtNoncurrent+LongTermDebtCurrent+ShortTermBorrowings+CommercialPaper',
                  'LongTermDebtAndCapitalLeaseObligations+LongTermDebtAndCapitalLeaseObligationsCurrent'):
            self.assertTrue(S.vollstaendig(t), t)
        for t in ('LongTermDebtNoncurrent', 'LongTermDebtCurrent+ShortTermBorrowings', 'ShortTermBorrowings', '', None, 'LongTermDebtAndCapitalLeaseObligations'):
            self.assertFalse(S.vollstaendig(t), t)

    def test_ersatz_gekennzeichnet_und_leasing_nicht_enthalten(self):
        d = S.sec_einsetzen(us())
        a = d['annual']
        self.assertEqual(a['fields']['total_debt'], 17.65e9); self.assertNotIn('total_debt', a['missing_fields'])
        q = a['field_sources']['total_debt']
        self.assertEqual((q['derivation'], q['tag'], q['accession']), ('sec_finanzschulden_v1', 'LongTermDebt+ShortTermBorrowings', 'a1'))
        self.assertIn('ohne Operating-Leasing', q['hinweis'])
        self.assertEqual(d['operating_lease']['einordnung'], 'nicht_enthalten')

    def test_kein_ersatz(self):
        d = S.sec_einsetzen(us(tag='LongTermDebtNoncurrent'))
        self.assertIsNone(d['annual']['fields']['total_debt'], 'unvollständig (BDX)'); self.assertIn('unvollständig', d['issues'][0])
        self.assertEqual(len(S.sec_einsetzen(d)['issues']), 1, 'Hinweis nicht doppelt')
        self.assertEqual(S.sec_einsetzen(us(td=9e9))['annual']['fields']['total_debt'], 9e9, 'echte Anbieterschulden bleiben')
        x = us(); x['operating_lease']['end'] = '2024-12-31'
        self.assertIsNone(S.sec_einsetzen(x)['annual']['fields']['total_debt'], 'anderer Stichtag')
        x = us(); x['annual']['currency'] = 'EUR'
        self.assertIsNone(S.sec_einsetzen(x)['annual']['fields']['total_debt'], 'kein USD-Abschluss')
        self.assertIsNone(S.sec_einsetzen(us(wert=-1))['annual']['fields']['total_debt'], 'negativ')
        x = us(); x['operating_lease']['finanzschulden_sec'] = None
        self.assertIsNone(S.sec_einsetzen(x)['annual']['fields']['total_debt'], 'keine SEC-Finanzschulden (ISRG)')


class Frei(unittest.TestCase):
    L = {'method': S.FREI_METHODE, 'eintraege': [eintrag()]}

    def test_gepruefte_schuldenfreiheit(self):
        d = S.frei_einsetzen(jp(), ROW, self.L, HEUTE)
        self.assertEqual(d['annual']['fields']['total_debt'], 0.0)
        q = d['annual']['field_sources']['total_debt']
        self.assertEqual((q['derivation'], q['reviewed_on'], q['review_expires']), ('gepruefte_schuldenfreiheit_v1', '2026-12-06', '2027-07-31'))
        self.assertIn('Leasing', q['hinweis'])

    def test_negativfaelle(self):
        def nix(d, row=ROW, liste=None, heute=HEUTE):
            return S.frei_einsetzen(d, row, liste or self.L, heute)['annual']['fields']['total_debt']
        self.assertIsNone(nix(jp(), {'listing_symbol': 'TSE:6861', 'isin': 'JP0000000000'}), 'falsche ISIN')
        self.assertIsNone(nix(jp(), {'listing_symbol': 'TSE:6954', 'isin': 'JP3236200006'}), 'andere Notierung')
        self.assertIsNone(nix(jp(end='2027-03-31')), 'anderes Geschäftsjahr')
        self.assertIsNone(nix(jp(), heute=dt.date(2027, 8, 1)), 'Prüfung abgelaufen')
        self.assertIsNone(nix(jp(), heute=dt.date(2026, 12, 5)), 'Prüfung liegt in der Zukunft')
        for k in ('beleg', 'source_url', 'sha256'):
            self.assertIsNone(nix(jp(), liste={'method': S.FREI_METHODE, 'eintraege': [eintrag(**{k: ''})]}), f'ohne {k}')
        self.assertIsNone(nix(jp(), liste={'method': S.FREI_METHODE, 'eintraege': [eintrag(method='x')]}), 'falsche Methode')
        self.assertIsNone(nix(jp(), liste={'method': 'x', 'eintraege': [eintrag()]}), 'Liste mit falscher Methode')
        self.assertEqual(nix(jp(td=3e9)), 3e9, 'echte Schulden werden nie überschrieben')

    def test_liste_im_repo_gueltig(self):
        liste = json.loads(S.LISTE.read_text(encoding='utf-8'))
        self.assertEqual(liste['method'], S.FREI_METHODE)
        for e in liste['eintraege']:
            self.assertTrue(S.eintrag_gueltig(e, HEUTE), e['listing_symbol'])
        self.assertEqual(len({e['listing_symbol'] for e in liste['eintraege']}), len(liste['eintraege']), 'je Notierung ein Eintrag')


if __name__ == '__main__':
    unittest.main()
