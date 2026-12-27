import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sec_8k as S

JETZT = dt.datetime(2026, 12, 9, tzinfo=dt.timezone.utc)


def sub(rows, tickers=('ACN',)):
    cols = ('form', 'filingDate', 'accessionNumber', 'items', 'primaryDocument')
    return {'tickers': list(tickers), 'filings': {'recent': {c: [r[i] for r in rows] for i, c in enumerate(cols)}}}


ROWS = [
    ('8-K', '2026-12-08', '0001467373-26-000050', '5.02,9.01', 'acn8k.htm'),
    ('8-K', '2026-09-20', '0001467373-26-000040', '2.02,9.01', 'q.htm'),
    ('8-K/A', '2026-03-01', '0001467373-26-000010', '2.01', 'deal.htm'),
    ('4', '2026-11-01', '0001467373-26-000045', '', 'f4.xml'),
    ('8-K', '2024-11-01', '0001467373-24-000099', '4.02', 'alt.htm'),
]


class Auswertung(unittest.TestCase):
    def test_items_und_link(self):
        e = S.auswerten(sub(ROWS), '1467373', 'ACN', JETZT)
        self.assertEqual([(m['datum'], m['items']) for m in e['meldungen']], [('2026-12-08', ['5.02']), ('2026-03-01', ['2.01'])])
        self.assertEqual(e['meldungen'][0]['url'], 'https://www.sec.gov/Archives/edgar/data/1467373/000146737326000050/acn8k.htm')
        self.assertEqual(e['erfasstAb'], '2024-12-09', 'Liste reicht weiter zurück als 730 Tage')

    def test_frist_meldungen(self):
        rows = ROWS + [('NT 10-Q', '2026-11-10', '0001467373-26-000047', '', 'nt10q.htm'),
                       ('NT 10-K', '2024-01-02', '0001467373-24-000001', '', 'alt.htm'),
                       ('10-Q', '2026-11-20', '0001467373-26-000048', '', 'q.htm')]
        e = S.auswerten(sub(rows), '1467373', 'ACN', JETZT)
        self.assertEqual([(m['form'], m['datum']) for m in e['fristMeldungen']], [('NT 10-Q', '2026-11-10')], 'nur NT-Formulare im Fenster')
        self.assertEqual(e['fristMeldungen'][0]['url'], 'https://www.sec.gov/Archives/edgar/data/1467373/000146737326000047/nt10q.htm')
        self.assertEqual(S.auswerten(sub(ROWS), '1467373', 'ACN', JETZT)['fristMeldungen'], [])

    def test_erfasst_ab_bei_kurzer_liste(self):
        e = S.auswerten(sub(ROWS[:3]), '1', 'ACN', JETZT)
        self.assertEqual(e['erfasstAb'], '2026-03-01')

    def test_identitaet(self):
        e = S.auswerten(sub(ROWS, tickers=('XYZ',)), '1', 'ACN', JETZT)
        self.assertTrue(e['verworfen'])
        self.assertIn('Identität', e['offen'])

    def test_ausland(self):
        e = S.auswerten(sub([('6-K', '2026-11-01', '0000000001-26-000001', '', 'x.htm'), ('20-F', '2026-03-01', '0000000001-26-000002', '', 'y.htm')]),
                        '1', 'ACN', JETZT)
        self.assertIn('Ausländischer', e['offen'])

    def test_unvollstaendig(self):
        s = sub(ROWS)
        s['filings']['recent']['items'] = s['filings']['recent']['items'][:-1]
        self.assertIn('unvollständig', S.auswerten(s, '1', 'ACN', JETZT)['offen'])

    def test_vorgaengernummer(self):
        """cik_vorgaenger_v1 (P81): nur Item 2.01 des Vorgängers, getrennt abgelegt."""
        uni = [{'listing_symbol': 'NYSE:SYY', 'ticker': 'SYY', 'cik': '0002134688', 'isin': 'US87184T1016', 'currency': 'USD'}]
        alt = {**sub([('8-K', '2026-12-08', '0001104659-26-000001', '2.01,9.01', 'a.htm'), ('8-K', '2026-12-07', '0001104659-26-000002', '5.02', 'b.htm')],
                     tickers=()), 'cik': '0000096021'}
        out = S.berechne(uni, lambda c: alt if c == 96021 else sub([], tickers=()), JETZT.replace(month=12, day=27))['titel']['NYSE:SYY']
        self.assertIn('Identität', out['offen'])
        self.assertEqual([(m['datum'], m['url'].split('/')[-3]) for m in out['vorgaenger']['meldungen']], [('2026-12-08', '96021')])
        falsch = S.vorgaenger_meldungen(96021, lambda c: {**alt, 'cik': '1'}, JETZT)
        self.assertNotIn('meldungen', falsch)
        self.assertNotIn('vorgaenger', S.berechne([{**uni[0], 'isin': 'US8718291078'}], lambda c: alt, JETZT)['titel']['NYSE:SYY'])

    def test_lauf_und_messung(self):
        uni = [{'listing_symbol': 'NYSE:ACN', 'ticker': 'ACN', 'cik': '1467373', 'isin': 'IE00B4BNMY34', 'currency': 'USD'},
               {'listing_symbol': 'NYSE:FAIL', 'ticker': 'FAIL', 'cik': '2'}, {'listing_symbol': 'NYSE:NONE', 'ticker': 'NONE', 'cik': '3'},
               {'listing_symbol': 'XETRA:SAP', 'ticker': 'SAP'}]

        def abruf(cik):
            if cik == 2:
                raise OSError('x')
            return None if cik == 3 else sub(ROWS)
        out = S.berechne(uni, abruf, JETZT)
        self.assertEqual(out['scoreContribution'], 0)
        self.assertEqual(out['lauf'], {'abgerufen': 2, 'fehler': 1, 'verworfen': 0, 'ausland': 0, 'ohne_meldungsliste': 1})
        self.assertEqual(out['messung']['meldungen_je_item']['5.02'], 1)
        self.assertEqual(out['messung']['titel_je_item']['2.01'], 1)
        self.assertEqual(out['titel']['NYSE:FAIL']['offen'], 'SEC-Abruf fehlgeschlagen')
        self.assertNotIn('XETRA:SAP', out['titel'])
        self.assertEqual(out['titel']['NYSE:ACN']['identity']['cik'], 1467373)

    def test_ceo_wechsel_text(self):
        doc = ('<html><p>Item 1.01 Something. The Chief Executive Officer signed it.</p><p>Item 5.02 Departure of Directors or Certain '
               'Officers.</p><p>On December 5, 2026, Mr. John Doe notified the Board of his decision to retire as Chief Executive Officer '
               'effective March 1, 2027.</p><p>Item 9.01 Financial Statements and Exhibits.</p></html>')
        ceo, beleg = S.ceo_wechsel(doc)
        self.assertTrue(ceo)
        self.assertIn('retire as Chief Executive Officer', beleg)
        verguetung = ('<p>Item 5.02 Compensatory Arrangements.</p><p>The Compensation Committee approved a base salary increase for the '
                      'Chief Executive Officer.</p><p>Mr. Smith was elected to the Board as an independent director.</p>')
        self.assertEqual(S.ceo_wechsel(verguetung), (False, None), 'Vergütung und Aufsichtsrat ohne CEO-Wechsel')
        self.assertEqual(S.ceo_wechsel('<p>Item 9.01 Exhibits</p>'), (None, None), 'Abschnitt fehlt: offen')
        self.assertEqual(S.ceo_wechsel('<p>Item 5.02 x.</p><p>In a separate agreement the CEO received shares.</p>'), (False, None))
        self.assertTrue(S.ceo_wechsel('<p>ITEM 5.02.</p><p>The Board appointed Jane Roe as interim CEO.</p>')[0])

    def test_texte_cache(self):
        out = S.berechne([{'listing_symbol': 'NYSE:ACN', 'ticker': 'ACN', 'cik': '1467373'}], lambda c: sub(ROWS), JETZT)
        geladen = []

        def laden(url):
            geladen.append(url)
            return '<p>Item 5.02</p><p>Julie Sweet will step down as CEO.</p><p>Item 9.01</p>'
        cache = {}
        o1 = S.texte_ergaenzen(out, cache, laden, JETZT)
        m = o1['titel']['NYSE:ACN']['meldungen'][0]
        self.assertEqual((m['ceo'], m['beleg']), (True, 'Julie Sweet will step down as CEO.'))
        self.assertNotIn('ceo', o1['titel']['NYSE:ACN']['meldungen'][1], 'nur 5.02-Meldungen')
        self.assertEqual(o1['messung']['titel_mit_ceo_wechsel'], 1)
        self.assertEqual(o1['textMethode'], 'ceo_wechsel_text_v3')
        out2 = S.berechne([{'listing_symbol': 'NYSE:ACN', 'ticker': 'ACN', 'cik': '1467373'}], lambda c: sub(ROWS), JETZT)
        S.texte_ergaenzen(out2, cache, laden, JETZT)
        self.assertEqual(len(geladen), 1, 'jede Meldung nur einmal laden')

    def test_text_fehler_offen(self):
        out = S.berechne([{'listing_symbol': 'NYSE:ACN', 'ticker': 'ACN', 'cik': '1467373'}], lambda c: sub(ROWS), JETZT)
        def laden(url):
            raise OSError('x')
        cache = {}
        o = S.texte_ergaenzen(out, cache, laden, JETZT)
        self.assertIsNone(o['titel']['NYSE:ACN']['meldungen'][0]['ceo'])
        self.assertEqual(cache, {}, 'Fehler nicht gespeichert, nächster Lauf versucht erneut')
        with self.assertRaises(ValueError):
            S.holen_text('https://evil.example/x', 'ua')

    # Echte Sätze aus 8-K-Meldungen (Stichprobe der v1-Belege vom 09.12.2026), von Hand eingeordnet
    POSITIV = [
        ('Stice stepped down as Chief Executive Officer of the Company and became Executive Chairman of the Board.', 'Diamondback Energy, Inc.', 'FANG'),
        ('Lico retired as President and Chief Executive Officer of Fortive and as a member of the Board.', 'FORTIVE CORP', 'FTV'),
        ('Guldner will retire from his positions as Chairman of the Board, President, Chief Executive Officer and member of the Board of Directors of Pinnacle West.', 'PINNACLE WEST CAPITAL CORP', 'PNW'),
        ('Salingan Sahin will report to Henrique Braun, who was elected Chief Executive Officer of the Company effective March 31, 2026.', 'COCA COLA CO', 'KO'),
        ('Reilly stepped down from the chief executive officer (“CEO”) role and was appointed Executive Chair of the Board of Directors.', 'RAYMOND JAMES FINANCIAL INC', 'RJF'),
        ('Margolis, the Company’s Chief Executive Officer, will retire effective as of December 31, 2026.', 'Extra Space Storage Inc.', 'EXR'),
        ('Meghan Frank and Andre Maestrini ceased serving as interim co-Chief Executive Officers as of such date.', 'lululemon athletica inc.', 'LULU'),
        ('Tobin will assume the role of Chief Financial Officer in March 2027, effective with Lynne Fitzpatrick’s transition to the role of Chief Executive Officer.', 'CME GROUP INC.', 'CME'),
        ('Chief Executive Officer Succession On February 25, 2026, the Board of Directors of The Cigna Group appointed Mr. Cordani.', 'Cigna Group', 'CI'),
        ('Menezes will succeed Seifollah Ghasemi as the Company’s Chief Executive Officer effective February 7, 2025.', 'AIR PRODUCTS & CHEMICALS, INC.', 'APD'),
        ('Edwin Roks has retired as Teledyne’s Chief Executive Officer and will continue as a special advisor to the Executive Chairman through August 31, 2025.', 'TELEDYNE TECHNOLOGIES INC', 'TDY'),
        ('The Board appointed Patrick Dumont, President and Chief Operating Officer of the Company, as Chairman, Chief Executive Officer and President, effective March 1, 2026.', 'LAS VEGAS SANDS CORP', 'LVS'),
    ]
    NEGATIV = [
        ('Montoya has been appointed as F5’s Chief Technology Operations Officer, effective October 13, 2025, reporting directly to the Chief Executive Officer (CEO).', 'F5, INC.', 'FFIV'),
        ('On September 21, 2026, Rob Gehring, currently the Chief Executive Officer, Americas of Monster Energy Company, provided notice that he will resign as Chief Executive Officer, Americas.', 'Monster Beverage Corp', 'MNST'),
        ('Etheredge retired as Chief Executive Officer - North America of Accenture plc, a position he had held since 2019.', 'SOUTHERN CO', 'SO'),
        ('Sedgwick, who has been appointed as the Chief Executive Officer and President of Southern California Gas Company, a subsidiary of Sempra.', 'SEMPRA', 'SRE'),
        ('Bauduin was appointed as interim chief financial officer and designated as interim principal executive officer.', 'STARBUCKS CORP', 'SBUX'),
        ('Wren is also expected to focus on succession planning, working with the Board to identify his successor as Chief Executive Officer.', 'OMNICOM GROUP INC.', 'OMC'),
        ('Annual incentive awards were granted on March 3, 2026, to the Chief Executive Officer and each of the other named executive officers.', 'Waste Management, Inc.', 'WM'),
        ('Prior to his appointment as CEO in 2023, Mr. Barry served as Chief Operating Officer.', 'BEST BUY CO INC', 'BBY'),
        ('He served as President and Chief Executive Officer of the Company from March 2011 to March 2022.', 'HUNTINGTON INGALLS INDUSTRIES', 'HII'),
        ('Henry will transition to the role of Executive Advisor to the CEO, focused on cybersecurity advocacy.', 'CrowdStrike Holdings, Inc.', 'CRWD'),
        ('The Company appointed X as Special Advisor to the Chief Executive Officer.', 'Example Corp', 'EX'),
        ('Udit Batra, President and Chief Executive Officer of Waters Corporation, has been appointed to serve as an Independent Director.', 'Honeywell International Inc.', 'HON'),
        ("Greco's resignation was due to his recent appointment as chief executive officer of FleetPride, Inc., a privately-held company.", 'CENTENE CORP', 'CNC'),
        ('Jeffery was named CEO of the Year at the Mobile Industry Awards.', 'Charter Communications, Inc.', 'CHTR'),
        ('Hamid Akhavan’s appointment as Chief Executive Officer, EchoStar Capital, Mr. Akhavan will lead the unit.', 'EchoStar CORP', 'ECHO'),
        ('The Board has appointed Haviv Ilan, the Company’s president and chief executive officer, as the Company’s new chairman.', 'TEXAS INSTRUMENTS INC', 'TXN'),
        ('Miller will serve as CEO of the Company with a term scheduled to end on January 1, 2029.', 'UNIVERSAL HEALTH SERVICES INC', 'UHS'),
        ('Henry Smith, Chief Executive Officer of Entergy Louisiana, LLC, will retire.', 'ENTERGY CORP /DE/', 'ETR'),
        ('He joined Dollar Tree as Chief Operating Officer in 2022 and was appointed Chief Executive Officer in 2024.', "DOMINO'S PIZZA, INC.", 'DPZ'),
    ]

    def test_ceo_v2_echte_saetze(self):
        for satz, name, t in self.POSITIV:
            self.assertTrue(S.ceo_satz(satz, S.firma_woerter(name, t)), t)
        for satz, name, t in self.NEGATIV:
            self.assertIsNone(S.ceo_satz(satz, S.firma_woerter(name, t)), t)

    def test_ceo_v3_echte_saetze(self):
        """ceo_wechsel_text_v3: Fälle, die v2 übersah, und neue Ausschlüsse (Sätze aus den Meldungen, 12.12.2026)."""
        ja = [
            ('NVIDIA CORP', 'NVDA', 'On November 22, 2026, the Board of Directors of NVIDIA Corporation reinstated Jen-Hsun Huang as NVIDIA’s President, Chief Executive Officer and member of the Board of Directors, effective immediately.'),
            ('WEST PHARMACEUTICAL SERVICES INC', 'WST', 'The Company announced that Mr. Eric M. Green, President, Chief Executive Officer and Chair of the Board of Directors (the “Board) of the Company, informed the Board on March 6, 2026 of his intent to retire from those positions once his successor has been hired.'),
            ('OTIS WORLDWIDE CORP', 'OTIS', 'Ms. Marks will retire from the Company effective on the earlier of (i) the date her successor commences service as the Company’s Chief Executive Officer and President.'),
            ('CHURCH & DWIGHT CO INC', 'CHD', 'Mr. McCarthy will commence his role as the Company’s Chief Executive Officer on April 2, 2025, succeeding Matthew T. Farrell.'),
        ]
        nein = [
            # Tochter mit mehrteiligem Namen (v2 prüfte nur zwei Wörter)
            ('NEXTERA ENERGY INC', 'NEE', 'Rebecca Kujawa, President and Chief Executive Officer of NextEra Energy Resources, LLC, plans to retire from those positions effective May 22, 2025.'),
            # fremde Besitzform
            ('OMNICOM GROUP INC', 'OMC', 'Mr. Krakowsky was named IPG’s CEO in January 2021.'),
            ('FOO CORP', 'FOO', 'Jane Doe will commence her role as Bar’s Chief Executive Officer.'),
        ]
        for name, t, satz in ja:
            self.assertTrue(S.ceo_satz(satz, S.firma_woerter(name, t)), t)
        for name, t, satz in nein:
            self.assertIsNone(S.ceo_satz(satz, S.firma_woerter(name, t)), t)
        self.assertTrue(S.besitz_fremd('was named IPG’s ', ['omnicom', 'omc']))
        self.assertFalse(S.besitz_fremd('as NVIDIA’s ', ['nvda', 'nvidia']))
        self.assertFalse(S.besitz_fremd('as the Company’s ', []))

    def test_saetze_abkuerzungen(self):
        self.assertEqual(S.saetze('Mr. John D. Smith resigned as CEO of Acme Inc. today. Next one; and more.'),
                         ['Mr. John D. Smith resigned as CEO of Acme Inc. today.', 'Next one;', 'and more.'])

    def test_beleg_ausschnitt(self):
        satz = 'x ' * 300 + 'Mr. Doe will retire as Chief Executive Officer effective May 1.'
        ok, beleg = S.ceo_wechsel('<p>Item 5.02</p><p>' + satz + '</p>', S.firma_woerter('Acme Corp', 'ACM'))
        self.assertTrue(ok)
        self.assertLessEqual(len(beleg), S.BELEG_LAENGE)
        self.assertIn('retire as Chief Executive Officer', beleg)
        self.assertTrue(S.ceo_satz(beleg, S.firma_woerter('Acme Corp', 'ACM')), 'Beleg allein muss die Regel erfüllen')

    def test_firma_woerter_und_identitaet(self):
        self.assertEqual(S.firma_woerter('FORTIVE CORP', 'FTV'), ['fortive', 'ftv'])
        out = S.berechne([{'listing_symbol': 'NYSE:ACN', 'ticker': 'ACN', 'cik': '1467373'}], lambda c: {**sub(ROWS), 'name': 'Accenture plc'}, JETZT)
        self.assertEqual(out['titel']['NYSE:ACN']['identity']['sec_name'], 'Accenture plc')
        self.assertTrue(S.ceo_satz('Julie Sweet will step down as CEO of Accenture.', S.firma_woerter('Accenture plc', 'ACN')))
        self.assertIsNone(S.ceo_satz('Julie Sweet will step down as CEO of Avanade.', S.firma_woerter('Accenture plc', 'ACN')))

    def test_ohne_user_agent(self):
        import os
        alt = os.environ.pop('SEC_USER_AGENT', None)
        try:
            with self.assertRaises(SystemExit):
                S.main('egal')
        finally:
            if alt is not None:
                os.environ['SEC_USER_AGENT'] = alt


if __name__ == '__main__':
    unittest.main()
