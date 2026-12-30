"""Aktualisierung aus Nachrichten (chancen_risiken_ki_v1): Auswahl, Belege, Ablauf, Budget. API simuliert, kein Netz."""
import copy
import datetime as dt
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chancen_risiken as c
import ki_aktualisierung as K
import ki_probelauf as PL
import test_chancen_risiken as B

JETZT, P = B.JETZT, 'NASDAQ:PANW'
ROH = copy.deepcopy(B.ROH)
ROH['titel']['NYSE:ACME'] = {'isin': 'US0000000001', 'currency': 'USD', 'ideen': [['cyber', 'teilweise']]}
UNI = {'kandidaten': [*B.UNI['kandidaten'], {'listing_symbol': 'NYSE:ACME', 'isin': 'US0000000001', 'currency': 'USD', 'name': 'Acme Corp'},
                      {'listing_symbol': 'NYSE:FREMD', 'isin': 'US0000000002', 'currency': 'USD', 'name': 'Fremd Corp'}]}
NAMEN = {P: 'Palo Alto Networks, Inc.', 'NYSE:ACME': 'Acme Corp'}


def zeile(i, titel, symbol=P, tage=1):
    return {**B.zeile(titel, symbol, tage), 'id': str(i), 'quelle': 'x', 'erfasst': JETZT.isoformat(), 'url': f'https://example.com/{i}'}


ZEILEN = [zeile(1, 'Palo Alto Networks wins 500 million cyber contract'), zeile(2, 'Palo Alto Networks receives takeover bid from Acme'), zeile(3, 'Palo Alto Networks board backs Acme bid'),
          zeile(4, 'Acme offers to buy Palo Alto Networks', 'NYSE:ACME'), zeile(5, 'Acme opens new plant', 'NYSE:ACME')]
SATZ = 'Die Firma erhält einen großen Auftrag über 500 Millionen.'


class Client:
    def __init__(self, antwort, tokens=5000, stop='end_turn', denkt=(True,)):
        self.aufrufe = []
        self.messages = SimpleNamespace(count_tokens=lambda **k: SimpleNamespace(input_tokens=tokens), create=self.erstellen)
        self.antwort, self.stop, self.denkt = antwort, stop, denkt

    def erstellen(self, **k):
        self.aufrufe.append(k)
        return SimpleNamespace(stop_reason=self.stop, usage=SimpleNamespace(input_tokens=5000, output_tokens=500), 
                               content=[*([SimpleNamespace(type='thinking', thinking='')] if self.denkt[min(len(self.aufrufe), len(self.denkt)) - 1] else []), SimpleNamespace(type='text', text=json.dumps(self.antwort))])


def geprueft(neuigkeiten=(), ideen=(), neue=(), trends=()):
    markt = [{'title': 'Cyber attacks rise', 'url': 'https://m/1', 'publisher': 'FT', 'publishedAt': JETZT.isoformat(), 'thema': 'Cyber'}]
    _, ids, nach = K.nachricht(ROH, list(neue), ZEILEN, markt, NAMEN)
    # Prüft die offene Auswahl: Die Testzeilen enthalten Ereigniswörter, die sonst nur der eigene Block entscheiden darf.
    with mock.patch.object(K, 'EREIGNIS', re.compile(r'(?!)')):
        return K.pruefen({'neuigkeiten': list(neuigkeiten), 'trends': list(trends), 'neue_ideen': list(ideen)}, ROH, list(neue), ids, nach, JETZT, NAMEN)


def neu(**o):
    return {'aktie': P, 'idee': 'i1', 'art': 'chance', 'satz': SATZ, 'belege': ['h1'], **o}


TREND = {'idee': 'i1', 'satz': 'Angriffe nehmen laut Bericht zu.', 'belege': ['m1']}


def idee(**o):
    return {'titel': 'Übernahme durch Acme', 'these': 'Acme will die Firma kaufen.', 'chance': 'Der Preis kann noch steigen.', 'risiko': 'Der Kauf kann scheitern.', 'signale': ['Zustimmung der Behörden'],
            'aktien': [P, 'NYSE:ACME'], 'belege': ['h2', 'h4'], **o}


class Auswahl(unittest.TestCase):
    def test_filter(self):
        z = [*ZEILEN, zeile(6, 'Palo Alto Networks cyber alt', tage=4), zeile(7, 'Should you buy Palo Alto Networks?'), zeile(8, 'Cyber news'), zeile(10, 'Palo Alto Networks Interactive Stock Chart'), zeile(11, 'Form 4 Palo Alto Networks CEO'), zeile(13, 'Palo Alto Networks Sued for Securities Law Violations - Contact the DJS Law Group'), zeile(12, 'Class Action Deadline: Palo Alto Networks Investors With Losses'), zeile(9, 'Fremd Corp cyber deal', 'NYSE:FREMD')]
        self.assertEqual({x['id'] for x in K.auswahl(z, NAMEN, {}, JETZT)}, {'1', '2', '3', '4', '5'})
        self.assertEqual({x['id'] for x in K.auswahl(z, NAMEN, {K.merker(ZEILEN[0]): ''}, JETZT)}, {'2', '3', '4', '5'})

    def test_reihum_je_titel(self):
        z = [zeile(i, f'Palo Alto Networks cyber {i}') for i in range(20)] + [zeile(99, 'Acme opens plant', 'NYSE:ACME')]
        a = K.auswahl(z, NAMEN, {}, JETZT)
        self.assertEqual((len(a), {x['symbol'] for x in a[:2]}), (K.MAX_JE_TITEL + 1, {P, 'NYSE:ACME'}))

    def test_ereignis_vor_neuerem_artikel(self):
        a = K.auswahl([zeile(1, 'Palo Alto Networks in the spotlight', tage=0), zeile(2, 'Palo Alto Networks receives takeover bid', tage=2), zeile(3, 'Acme at a glance', 'NYSE:ACME')], NAMEN, {}, JETZT)
        self.assertEqual(a[0]['id'], '2')

    def test_trends_nur_frisch_und_gueltig(self):
        t = {'method': 'news_trends_ki_v1', 'generatedAt': JETZT.isoformat(), 'themen': [{'titel': 'KI', 'belege': [B.zeile('Cyber spending rises')]}]}
        self.assertEqual(len(K.trend_zeilen(t, JETZT)), 1)
        for o in ({'method': 'x'}, {'generatedAt': (JETZT - dt.timedelta(hours=37)).isoformat()}):
            self.assertEqual(K.trend_zeilen({**t, **o}, JETZT), [])
        self.assertEqual(K.trend_zeilen(None, JETZT), [])


class Pruefung(unittest.TestCase):
    def test_gueltig(self):
        n, i, v = geprueft([neu()], [idee()], trends=[TREND])
        self.assertEqual(([x['aktie'] for x in n], len(i), v), ([P, None], 1, {}))
        self.assertEqual((i[0]['aktien'], n[0]['belege'][0]['url'], n[0]['seit']), ([P, 'NYSE:ACME'], 'https://example.com/1', ZEILEN[0]['publishedAt']))

    def test_neuigkeit_verworfen(self):
        for o, grund in (({'aktie': 'NYSE:FREMD'}, 'beleg'), ({'art': 'gut'}, 'art'), ({'belege': ['h99']}, 'beleg'), ({'belege': ['h4']}, 'beleg'), ({'belege': ['m1']}, 'beleg'),
                         ({'aktie': '', 'belege': ['h1']}, 'beleg'), ({'satz': 'Der Auftrag bringt 900 Millionen.'}, 'text'), ({'satz': 'Jetzt kaufen, der Auftrag ist da.'}, 'text'), ({'satz': 'x' * 221}, 'text'), ({'satz': ''}, 'text')):
            n, _, v = geprueft([neu(**o)])
            self.assertEqual((n, v), ([], {grund: 1}), o)

    def test_ohne_passende_idee_bei_der_firma(self):
        # Idee unbekannt, leer oder das Thema steht nicht in der Schlagzeile: Meldung bleibt, aber ohne Idee.
        for o in ({'idee': 'i9'}, {'idee': ''}, {'belege': ['h3'], 'satz': 'Der Vorstand unterstützt das Angebot.'}):
            n, _, v = geprueft([neu(**o)])
            self.assertEqual(([x['idee'] for x in n], v), ([None], {}), o)
        self.assertEqual(geprueft([neu()])[0][0]['idee'], 'cyber')

    def test_trend_ohne_richtung(self):
        self.assertNotIn('art', K.SCHEMA['properties']['trends']['items']['properties'])
        self.assertEqual([x['art'] for x in geprueft([neu()], trends=[{**TREND, 'art': 'chance'}])[0]], ['chance', 'trend'])
        alt = {'aktie': None, 'idee': 'cyber', 'art': 'chance', 'satz': 'alt', 'seit': JETZT.isoformat()}
        n, _ = K.zusammenfuehren({'neuigkeiten': [alt, {**alt, 'art': 'risiko'}, {**alt, 'aktie': P}]}, [], [], JETZT)
        self.assertEqual([(x['aktie'], x['art']) for x in n], [(None, 'trend'), (P, 'chance')])

    def test_trend_verworfen(self):
        for o, grund in (({'idee': ''}, 'idee'), ({'idee': 'i9'}, 'idee'), ({'belege': ['h1']}, 'beleg'), ({'satz': ''}, 'text')):
            self.assertEqual(geprueft(trends=[{**TREND, **o}])[::2], ([], {grund: 1}), o)

    def test_neue_idee_verworfen(self):
        for o, grund in (({'risiko': ''}, 'text'), ({'chance': 'Kursziel steigt deutlich.'}, 'text'), ({'signale': []}, 'text'), ({'belege': ['h2']}, 'beleg'), ({'belege': ['h2', 'h2']}, 'beleg'),
                         ({'aktien': ['NYSE:FREMD']}, 'beleg'), ({'these': 'Acme bietet 77 Dollar.'}, 'text')):
            _, i, v = geprueft([], [idee(**o)])
            self.assertEqual((i, v), ([], {grund: 1}), o)


def urteil(i, u='risiko', **o):
    return {'id': i, 'urteil': u, 'idee': '', 'satz': 'Der Vorstand unterstützt das Angebot.', **o}


class Einzelentscheidung(unittest.TestCase):
    MARKT = [{'title': 'Bid wave', 'url': 'https://m/1', 'publisher': 'FT', 'publishedAt': JETZT.isoformat(), 'thema': 'x'}]

    def lauf(self, ereignisse, neuigkeiten=()):
        text, ids, nach = K.nachricht(ROH, [], ZEILEN, self.MARKT, NAMEN)
        a = {'ereignisse': ereignisse, 'neuigkeiten': list(neuigkeiten)}
        return text, K.einzeln(a, ids, NAMEN), K.pruefen(a, ROH, [], ids, nach, JETZT, NAMEN)

    def test_eigener_block(self):
        text, _, _ = self.lauf([])
        block = text.split('<ereignisse>')[1].split('</ereignisse>')[0]
        self.assertEqual([z.split(' | ')[0] for z in block.strip().splitlines()], ['h1', 'h2', 'h3', 'h4', 'h5'])

    def test_ausgelassene_werden_gezaehlt(self):
        _, (neu_, zahl, offen), _ = self.lauf([urteil('h3'), urteil('h1', 'meinung'), urteil('h99'), urteil('m1'), urteil('h2', 'super')])
        self.assertEqual((len(neu_), zahl, offen), (1, {'risiko': 1, 'meinung': 1}, ['h2', 'h4', 'h5']))

    def test_aktie_aus_der_schlagzeile(self):
        n = self.lauf([urteil('h4', 'chance', aktie=P)])[2][0]
        self.assertEqual([(x['aktie'], x['art'], x['idee']) for x in n], [('NYSE:ACME', 'chance', None)])

    def test_erste_entscheidung_gilt_und_keine_doppelte_meldung(self):
        n = self.lauf([urteil('h3'), urteil('h3', 'chance')], [neu(belege=['h3'], satz='Doppelt gemeldet.')])[2][0]
        self.assertEqual([(x['art'], x['satz']) for x in n], [('risiko', 'Der Vorstand unterstützt das Angebot.')])

    def test_aussortiertes_kommt_nicht_zurueck(self):
        for e in ([urteil('h3', 'meinung')], []):
            self.assertEqual(self.lauf(e, [neu(belege=['h3'], satz='Der Vorstand unterstützt das Angebot.')])[2][0], [])

    def test_denken_bleibt_an(self):
        cl = Client({})
        K.fragen(cl, 'x')
        self.assertEqual((cl.aufrufe[0]['thinking'], cl.aufrufe[0]['output_config']['effort']), ({'type': 'adaptive'}, 'low'))

    def test_ohne_denken_genau_einmal_neu_fragen(self):
        for denkt, stop, darf, anfragen, gedacht in (((True,), 'end_turn', True, 1, True), ((False, True), 'end_turn', True, 2, True), ((False, False), 'end_turn', True, 2, False),
                                                     ((False, True), 'end_turn', False, 1, False), ((False, True), 'max_tokens', True, 1, False)):
            cl = Client({}, stop=stop, denkt=denkt)
            a, alle = K.fragen_mit_denken(cl, 'x', lambda _: darf)
            self.assertEqual((len(cl.aufrufe), len(alle), K.hat_gedacht(a)), (anfragen, anfragen, gedacht))

    def test_pruefungen_gelten_auch_hier(self):
        n, _, v = self.lauf([urteil('h3', satz='Das Angebot liegt bei 77 Dollar.'), urteil('h2', satz='')])[2]
        self.assertEqual((n, v), ([], {'text': 2}))


class Probelauf(unittest.TestCase):
    def test_bewerten(self):
        e = {'h1': 'melden', 'h2': 'nicht', 'h3': 'offen'}
        self.assertTrue(PL.bewerten(e, {'h1': 'risiko', 'h2': 'meinung', 'h3': 'chance'})['ziel'])
        b = PL.bewerten(e, {'h2': 'chance'})
        self.assertEqual((b['fehlt'], b['falsch'], b['ohneEntscheidung'], b['ziel']), (['h1'], ['h2'], ['h1', 'h3'], False))

    def test_fixture_und_ablauf(self):
        roh = json.loads(c.IDEEN.read_text(encoding='utf8'))
        for name, pflicht in zip(PL.FAELLE, (15, 6)):
            d = json.loads(Path(PL.__file__).with_name(name).read_text(encoding='utf8'))
            cl = Client({'ereignisse': [], 'neuigkeiten': [], 'trends': [], 'neue_ideen': []})
            _, erwartet, l = PL.probe(cl, d, roh, d['namen'])
            self.assertEqual((len(cl.aufrufe), len(erwartet), l[0]['getroffen'], l[0]['ziel']), (2, len(d['erwartet']), 0, False))
            self.assertGreaterEqual(l[0]['pflicht'], pflicht)

    def test_richtung_und_bekannt(self):
        e = {'h1': 'melden', 'h2': 'melden'}
        b = PL.bewerten(e, {'h1': 'chance', 'h2': 'bekannt'}, {'h1': 'A', 'h2': 'A'}, {'h1': 'neutral'})
        self.assertEqual((b['getroffen'], b['richtungFalsch'], b['ziel']), (2, ['h1'], False))
        self.assertEqual(PL.bewerten(e, {'h1': 'chance', 'h2': 'bekannt'}, {'h1': 'A', 'h2': 'B'})['fehlt'], ['h2'])


class Filter(unittest.TestCase):
    def test_werbung_und_pflichtmeldungen(self):
        for t in ('Kaplan Fox Encourages Investors of Acme Who Suffered Losses to Contact the Firm', 'ACME Investors Have Opportunity to Join Acme Corp Fraud Investigation with SBS Law',
                  'Acme Discloses 3.45% Interest in Acme', 'UBS AG Discloses Acme Dealings Under Irish Takeover Panel Rules', 'Acme Transaction in Own Shares - December 23', 'Too Late to Buy Acme After 2% Rally?'):
            self.assertTrue(K.SEITE2.search(t), t)
        for t in ('Acme sued by shareholders over merger', 'Acme launches share buyback programme of 100 million', 'FTC opens investigation into Acme', 'Acme sell-off over FDA inquiry', 'Law firm Acme to be acquired'):
            self.assertFalse(K.SEITE2.search(t), t)

    def test_ereignis(self):
        for t in ('Acme Signs $570 Million Aquisition For Engine-Parts Maker', 'Acme Is Exiting Footwear', 'Acme recalls 5,000 cars'):
            self.assertTrue(K.ist_ereignis(zeile(1, t, 'NYSE:ACME'), NAMEN), t)
        self.assertFalse(K.ist_ereignis(zeile(1, 'Acme at a glance', 'NYSE:ACME'), NAMEN))

    def test_obergrenze(self):
        namen = {f'NYSE:A{i}': 'Acme Corp' for i in range(K.MAX_EREIGNISSE + 5)}
        a = K.auswahl([zeile(i, 'Acme recalls cars', k) for i, k in enumerate(namen)], namen, {}, JETZT)
        self.assertEqual(len(a), K.MAX_EREIGNISSE)


class Ablauf(unittest.TestCase):
    def test_neueste_gilt_und_alte_laufen_ab(self):
        a = {'aktie': P, 'idee': 'cyber', 'art': 'chance', 'satz': 'alt', 'seit': (JETZT - dt.timedelta(days=5)).isoformat()}
        b = {**a, 'satz': 'neu', 'seit': JETZT.isoformat()}
        ab = {**a, 'art': 'risiko', 'seit': (JETZT - dt.timedelta(days=31)).isoformat()}
        n, _ = K.zusammenfuehren({'neuigkeiten': [a, ab]}, [b], [], JETZT)
        self.assertEqual([x['satz'] for x in n], ['neu'])

    def test_neuigkeit_verlaengert_ki_idee(self):
        x = {'id': 'ki-1', 'aktien': [P], 'seit': (JETZT - dt.timedelta(days=29)).isoformat()}
        n = {'aktie': P, 'idee': 'ki-1', 'art': 'risiko', 'satz': 's', 'seit': JETZT.isoformat()}
        self.assertEqual(K.zusammenfuehren({'neueIdeen': [x]}, [n], [], JETZT)[1][0]['seit'], JETZT.isoformat())
        self.assertEqual(K.zusammenfuehren({'neueIdeen': [x]}, [], [], JETZT + dt.timedelta(days=2))[1], [])


class Nachschaerfung(unittest.TestCase):
    """ereignis_neutral_v1 (30.12.2026, P70)."""
    def meldung(self, titel, tage=1, **o):
        return {'aktie': P, 'idee': None, 'art': 'risiko', 'satz': titel, 'seit': (JETZT - dt.timedelta(days=tage)).isoformat(), 'belege': [{'title': titel}], **o}

    def saetze(self, *m, namen=NAMEN):
        return [x['satz'] for x in K.zusammenfuehren({'neuigkeiten': list(m)}, [], [], JETZT, namen)[0]]

    def test_stellenabbau_immer_neutral(self):
        z = [zeile(1, 'Palo Alto Networks extends layoff plans'), zeile(2, 'Palo Alto Networks to cut 300 jobs'), zeile(3, 'Palo Alto Networks cuts prices')]
        _, ids, nach = K.nachricht(ROH, [], z, [], NAMEN)
        n = K.pruefen({'ereignisse': [urteil(f'h{i}', 'chance') for i in (1, 2, 3)]}, ROH, [], ids, nach, JETZT, NAMEN)[0]
        self.assertEqual([x['art'] for x in n], ['neutral', 'neutral', 'chance'])

    def test_neutral_gemeldet_bekannt_nicht(self):
        _, ids, nach = K.nachricht(ROH, [], ZEILEN, [], NAMEN)
        n = K.pruefen({'ereignisse': [urteil('h4', 'neutral'), urteil('h2', 'bekannt', satz='')]}, ROH, [], ids, nach, JETZT, NAMEN)[0]
        self.assertEqual([(x['aktie'], x['art']) for x in n], [('NYSE:ACME', 'neutral')])

    def test_gemeldetes_steht_in_der_eingabe(self):
        fremd = self.meldung('fremd', aktie='NYSE:FREMD')
        t = K.nachricht(ROH, [], ZEILEN, [], NAMEN, [self.meldung('Hack bei der Firma'), fremd])[0].split('<gemeldet>')[1].split('</gemeldet>')[0]
        self.assertIn('Hack bei der Firma', t); self.assertNotIn('fremd', t)

    def test_verschiedene_ereignisse_bleiben(self):
        klage, kartell = self.meldung('Palo Alto Networks sued by shareholders over disclosure', 2), self.meldung('FTC seeks ruling in Palo Alto Networks antitrust case', 1)
        self.assertEqual(len(self.saetze(klage, kartell)), 2)
        neu_ = self.meldung('Shareholders sued Palo Alto Networks over disclosure failures', 0)
        self.assertEqual(self.saetze(klage, kartell, neu_), [neu_['satz'], kartell['satz']], 'dasselbe Ereignis: nur die neueste')

    def test_firmenname_macht_nicht_gleich(self):
        self.assertEqual(len(self.saetze(self.meldung('Palo Alto Networks opens plant'), self.meldung('Palo Alto Networks names chairman'))), 2)

    def test_obergrenze_und_ablauf(self):
        t = ['alpha recall', 'bravo merger', 'charlie outage', 'delta contract']
        self.assertEqual(self.saetze(*(self.meldung(x, i) for i, x in enumerate(t))), t[:3])
        self.assertEqual(self.saetze(self.meldung('alpha recall', 31)), [])

    def test_kaeufer_und_ziel(self):
        # Beide Belege hängen an PANW; Acme zählt, weil die Überschrift die Firma nennt. Fremd Corp nicht.
        i = geprueft([], [idee(belege=['h2', 'h3'], aktien=[P, 'NYSE:ACME', 'NYSE:FREMD'])])[1]
        self.assertEqual(i[0]['aktien'], [P, 'NYSE:ACME'])

    def test_verweis_auf_ideenliste_verworfen(self):
        self.assertEqual(geprueft([], [idee(chance='Die Nachfrage bleibt laut Ideenthema beliebt.')])[1], [])

    def test_trend_nur_eine_firma(self):
        namen = {'NASDAQ:COST': 'Costco Wholesale Corporation', 'NASDAQ:NFLX': 'Netflix, Inc.', 'NYSE:F': 'Ford Motor Company', 'NYSE:CVX': 'Chevron Corporation', 'NYSE:COP': 'ConocoPhillips', 'NYSE:GM': 'General Motors Company'}
        for satz, titel, soll in (
                ('Costco senkt laut Schlagzeile Preise nach Zollrückerstattungen.', 'Costco cutting prices on popular items after receiving tariff refunds', True),
                ('Laut Schlagzeile hat Netflix Rechte an der Weltmeisterschaft erhalten.', "Netflix Said It Didn't Need Big Sports Rights. Then It Won the World Cup.", True),
                ('Laut Schlagzeile drohen Zölle erneut die Lkw-Geschäfte von GM und Ford zu treffen.', "Tariffs Threaten GM and Ford's Lucrative Truck Businesses Again", False),
                ('Chevron und ConocoPhillips sollen ein gemeinsames Gebot abgeben.', 'US envoy asks Chevron, Exxon, ConocoPhillips for single bid', False),
                ('Der Ölpreis steigt.', 'Oil Rises Amid Diminished Prospects of U.S.-Iran Talks', False)):
            self.assertEqual(K.nur_eine_firma(satz, [{'title': titel}], namen), soll, satz)

    def test_partners_group(self):
        z = lambda t: {'title': t, 'url': 'https://example.com'}
        self.assertFalse(c.brauchbar(z('Surgery Partners Receives Unsolicited Takeover Bid from UnitedHealth Group'), 'SIX:PGHN', 'Partners Group Holding AG'))
        self.assertTrue(c.brauchbar(z('Partners Group to acquire majority stake in infrastructure platform'), 'SIX:PGHN', 'Partners Group Holding AG'))

    def test_beteiligungskauf_ist_keine_routine(self):
        for t, soll in (('Acme to acquire 21.10% stake in Tanshi', True), ('Acme takes a minority stake in a rival', True), ('Acme agreed to buy remaining 25% stake in Lyceum', True),
                        ('Vanguard trims position in Acme', False), ('Smith LLC acquires new stake in Acme', False), ('Smith LLC has $2.5 million stake in Acme', False)):
            self.assertEqual(c.brauchbar({'title': t, 'url': 'https://example.com'}, 'NYSE:ACME', 'Acme Corp'), soll, t)

    def test_aktienlisten(self):
        for t in ('3 Defense Stocks for 2027 as Investors Assess New Military Spending', '3 Chip Stocks Tied To Non China AI Demand'):
            self.assertTrue(c.TIPP.search(t), t)
        for t in ('Chip stocks fall after export curbs', 'Oil Rises Amid Diminished Prospects of U.S.-Iran Talks', 'Acme to cut 300 jobs', 'Sony Group Repurchases 13,548,100 Shares of Common Stock', 'Strategy to Repurchase $243 Million of Preferred Stock', 'CFO Sold $11.8 Million 2 Days Before Cyber Stocks Took Off'):
            self.assertFalse(c.TIPP.search(t), t)


class Lauf(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        (self.d / 'cf_universum.json').write_text(json.dumps(UNI))
        self.alt = K.nt.archiv_lesen
        K.nt.archiv_lesen = lambda *a: ZEILEN
        self.addCleanup(lambda: setattr(K.nt, 'archiv_lesen', self.alt))

    def test_lauf_und_kein_doppelter_aufruf(self):
        cl = Client({'neuigkeiten': [], 'neue_ideen': [idee()]})
        # IDs hängen an der Tagesstreuung: Belege aus der gesendeten Eingabe nehmen.
        ids = {z['title']: f'h{n + 1}' for n, z in enumerate(K.auswahl(ZEILEN, NAMEN, {}, JETZT))}
        cl.antwort['ereignisse'] = [urteil(f'h{i}', 'meinung') for i in range(1, 6) if f'h{i}' not in (ids[ZEILEN[0]['title']], ids[ZEILEN[4]['title']])] + [urteil(ids[ZEILEN[0]['title']], 'chance', satz=SATZ)]
        cl.antwort['neue_ideen'][0]['belege'] = [ids[ZEILEN[1]['title']], ids[ZEILEN[3]['title']]]
        e, grund = K.ausfuehren(self.d, cl, JETZT, ROH)
        self.assertEqual((grund, len(e['neuigkeiten']), len(e['neueIdeen']), len(e['ausgewertet']), e['scoreContribution']), ('', 1, 1, 4, 0))
        self.assertEqual((e['lauf']['ohneEntscheidung'], e['lauf']['ereignisse']), (1, {'chance': 1, 'meinung': 3}), 'eine ohne Entscheidung: nicht gemerkt, nächster Lauf fragt erneut')
        self.assertIn('<schlagzeilen>', cl.aufrufe[0]['messages'][0]['content'])
        self.assertGreater(K.KO.funktion_usd(self.d / 'ki_kosten.json', '2026-12', K.FUNKTION), 0)
        (self.d / 'cf_chancen_risiken_ki.json').write_text(json.dumps(e))
        self.assertIn('Zu wenige', K.ausfuehren(self.d, cl, JETZT, ROH)[1])
        self.assertEqual(len(cl.aufrufe), 1)
        (self.d / 'cf_chancen_risiken_ki.json').write_text(json.dumps({**e, 'regeln': 1}))
        cl.antwort['ereignisse'], cl.antwort['neue_ideen'] = [], []
        neu_, _ = K.ausfuehren(self.d, cl, JETZT, ROH)
        self.assertEqual((neu_['neuigkeiten'], neu_['neueIdeen']), ([], []), 'Einträge alter Regeln zählen nicht')

    def test_abbruch_ohne_ergebnis(self):
        leer = {'neuigkeiten': [], 'neue_ideen': []}
        for cl, text in ((Client(leer, tokens=95_000), 'zu groß'), (Client(leer, stop='max_tokens'), 'unvollständig')):
            e, g = K.ausfuehren(self.d, cl, JETZT, ROH)
            self.assertIsNone(e); self.assertIn(text, g)
        (self.d / 'ki_kosten.json').write_text(json.dumps({'schema': 1, 'monate': {'2026-12': {'usd': 0.2, 'laeufe': 1, 'funktionen': {K.FUNKTION: {'usd': K.KO.ANTEILE[K.FUNKTION] - 0.0001, 'laeufe': 1}}}}}))
        cl = Client(leer)
        self.assertIn('Monatsbudget', K.ausfuehren(self.d, cl, JETZT, ROH)[1]); self.assertEqual(cl.aufrufe, [])


class Einbau(unittest.TestCase):
    def ki(self, **o):
        n, i, _ = geprueft([neu(), neu(satz='Acme will die Firma übernehmen.', belege=['h2'])], [idee()], trends=[TREND])
        return {'schema': 1, 'method': K.METHOD, 'regeln': K.REGELN, 'scoreContribution': 0, 'generatedAt': JETZT.isoformat(), 'kennzeichnung': 'KI', 'neuigkeiten': n, 'neueIdeen': i, **o}

    def test_in_der_karte(self):
        d = c.baue(ROH, UNI, [], JETZT, JETZT, self.ki())
        i = d['titel'][P]['ideen']
        self.assertEqual([n['allgemein'] for n in i[0]['neu']], [True, False] if i[0]['neu'][0]['allgemein'] else [False, True])
        self.assertEqual([n['satz'] for n in d['titel'][P]['neu']], ['Acme will die Firma übernehmen.']); self.assertNotIn('neu', d['titel']['NYSE:ACME'])
        self.assertTrue(d['ideen'][i[1]['id']]['ki']); self.assertEqual(d['ideen'][i[1]['id']]['stark'], [P, 'NYSE:ACME'])
        self.assertEqual([(n['allgemein'], n['art']) for n in d['titel']['NYSE:ACME']['ideen'][0]['neu']], [(True, 'trend')])

    def test_ungueltig_oder_abgelaufen(self):
        for o in ({'method': 'x'}, {'scoreContribution': 1}, {'schema': 2}, {'generatedAt': None}):
            d = c.baue(ROH, UNI, [], JETZT, JETZT, self.ki(**o))
            self.assertEqual((len(d['titel'][P]['ideen']), d['titel'][P]['ideen'][0]['neu']), (1, [])); self.assertIn('unbekanntes Format', d['aktualisierung']['offen'])
        for alt in (1, None):
            d = c.baue(ROH, UNI, [], JETZT, JETZT, self.ki(regeln=alt))
            self.assertEqual((len(d['titel'][P]['ideen']), d['zahlen']['mitNeuigkeit']), (1, 0)); self.assertIn('geänderten Regeln', d['aktualisierung']['offen'])
        spaeter = JETZT + dt.timedelta(days=31)
        d = c.baue(ROH, UNI, [], spaeter, spaeter, self.ki())
        self.assertEqual((len(d['titel'][P]['ideen']), d['zahlen']['mitNeuigkeit']), (1, 0)); self.assertIn('72 Stunden', d['aktualisierung']['offen'])

    def test_bezug(self):
        r = copy.deepcopy(ROH); r['titel'][P]['bezug'] = 'Die Firma lebt von wenigen großen Kunden aus der Verwaltung.'
        self.assertEqual(c.baue(r, UNI, [], JETZT, JETZT)['titel'][P]['bezug'], r['titel'][P]['bezug'])
        for t in ('kurz', 'x' * 221, None):
            r['titel'][P]['bezug'] = t
            self.assertTrue(any('bezug' in f for f in c.pruefe_ideen(r)))


if __name__ == '__main__':
    unittest.main()
