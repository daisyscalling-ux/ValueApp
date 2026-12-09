import datetime as dt
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ereignis_archiv as A

UTC = dt.timezone.utc
JETZT = dt.datetime(2026, 12, 9, 15, tzinfo=UTC)
UNI = {'kandidaten': [{'listing_symbol': 'NYSE:ACN', 'isin': 'IE00B4BNMY34', 'currency': 'USD'}]}


def t(id='a1', **o):
    x = {'id': id, 'symbol': 'NYSE:ACN', 'title': 'Accenture fires Americas CEO', 'url': 'https://example.org/n', 'publisher': 'X',
         'publishedAt': '2026-12-07T10:00:00+00:00', 'einstufung': 'negatives_ereignis', 'kategorie': 'Management/Governance',
         'begruendung': 'Entlassung des CEO.'}
    x.update(o)
    return x


def quelle(*tr, **o):
    q = {'schema': 1, 'method': 'risk_event_ki_v1', 'scoreContribution': 0, 'kennzeichnung': 'KI-Vorprüfung (Claude Haiku 5.5), nicht geprüft',
         'treffer': list(tr)}
    q.update(o)
    return q


class Archiv(unittest.TestCase):
    def test_aufnahme_und_kein_doppel(self):
        a, z = A.aktualisiere(None, quelle(t()), UNI, JETZT)
        self.assertEqual(z['neu'], 1)
        e = a['titel']['NYSE:ACN']
        self.assertEqual(e['identity']['isin'], 'IE00B4BNMY34')
        self.assertEqual(e['ereignisse'][0]['erfasst'], '2026-12-09')
        self.assertEqual(a['scoreContribution'], 0)
        self.assertIn('nicht geprüft', a['kennzeichnung'])
        b, z = A.aktualisiere(a, quelle(t()), UNI, JETZT + dt.timedelta(days=1))
        self.assertEqual(z['neu'], 0)
        self.assertEqual(b['titel']['NYSE:ACN']['ereignisse'][0]['erfasst'], '2026-12-09', 'nie überschrieben')
        self.assertEqual(b['archivSeit'], '2026-12-09')

    def test_bleibt_nach_fenster(self):
        a, _ = A.aktualisiere(None, quelle(t()), UNI, JETZT)
        b, _ = A.aktualisiere(a, quelle(), UNI, JETZT + dt.timedelta(days=30))
        self.assertEqual(len(b['titel']['NYSE:ACN']['ereignisse']), 1)

    def test_nur_negative_ereignisse(self):
        a, z = A.aktualisiere(None, quelle(t('k', einstufung='anwaltsaufruf'), t('o', einstufung='andere_firma')), UNI, JETZT)
        self.assertEqual(a['titel'], {})
        self.assertEqual(z['ungueltig'], 0)

    def test_ungueltige_treffer(self):
        _, z = A.aktualisiere(None, quelle(t('1', kategorie='Erfunden'), t('2', url='javascript:x'), t('3', publishedAt='2027-01-01T00:00:00Z'),
                                           t('4', publishedAt='kaputt')), UNI, JETZT)
        self.assertEqual(z['ungueltig'], 4)
        _, z = A.aktualisiere(None, quelle(t(symbol='NYSE:XXX')), UNI, JETZT)
        self.assertEqual(z['nicht_im_universum'], 1)

    def test_ungueltige_quelle(self):
        for o in ({'method': 'x'}, {'scoreContribution': 1}, {'kennzeichnung': 'geprüft'}):
            a, z = A.aktualisiere(None, quelle(t(), **o), UNI, JETZT)
            self.assertEqual(a['titel'], {})
            self.assertEqual(z['neu'], 0)

    def test_identitaet_verworfen(self):
        a, _ = A.aktualisiere(None, quelle(t()), UNI, JETZT)
        uni = {'kandidaten': [{'listing_symbol': 'NYSE:ACN', 'isin': 'US0000000000', 'currency': 'USD'}]}
        b, z = A.aktualisiere(a, quelle(), uni, JETZT)
        self.assertEqual(z['identitaet_verworfen'], 1)
        self.assertNotIn('NYSE:ACN', b['titel'])

    def test_alter_und_obergrenze(self):
        a, _ = A.aktualisiere(None, quelle(t()), UNI, JETZT)
        b, z = A.aktualisiere(a, quelle(), UNI, JETZT + dt.timedelta(days=A.MAX_ALTER_TAGE + 5))
        self.assertEqual(z['zu_alt'], 1)
        self.assertEqual(b['titel'], {})
        viele = [t(f'x{i}', publishedAt=f'2026-12-0{1 + i % 8}T{i % 24:02d}:00:00+00:00') for i in range(A.MAX_JE_TITEL + 20)]
        c, _ = A.aktualisiere(None, quelle(*viele), UNI, JETZT)
        self.assertEqual(len(c['titel']['NYSE:ACN']['ereignisse']), A.MAX_JE_TITEL)


if __name__ == '__main__':
    unittest.main()
