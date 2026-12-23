import datetime as dt, pathlib, re, sys, unittest, urllib.error
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import workflow_hinweis as W

JETZT = dt.datetime(2026, 12, 23, 12, tzinfo=dt.timezone.utc)
WF = pathlib.Path(__file__).resolve().parents[2] / '.github' / 'workflows'


def lauf(h, c='success', event='schedule', branch='main', status='completed'):
    t = (JETZT - dt.timedelta(hours=h)).isoformat()
    return {'run_started_at': t, 'updated_at': t, 'conclusion': c, 'event': event, 'head_branch': branch, 'status': status, 'html_url': f'https://x.test/{h}'}


class Attrappe(W.GitHub):
    def __init__(self, laeufe, issues=()):
        self.l, self.i, self.rufe, self.state = laeufe, list(issues), [], 'active'

    def laeufe(self, datei):
        if isinstance(self.l, Exception):
            raise self.l
        return self.l

    def ruf(self, m, pfad, daten=None):
        if m == 'GET':
            return self.i if pfad.startswith('issues') else {'state': self.state}
        self.rufe.append((m, pfad, daten))


def issue(body, **k):
    return {'number': 7, 'body': body, **k}


class Bewertung(unittest.TestCase):
    def test_fehler_in_folge_und_erfolg(self):
        z = W.bewerten([lauf(5), lauf(1, 'failure'), lauf(2, 'timed_out')], 36, JETZT)
        self.assertEqual((z['zustand'], z['anzahl'], z['mindestens']), ('fehler', 2, False))
        self.assertTrue(W.bewerten([lauf(1, 'failure')], 36, JETZT)['mindestens'])
        self.assertEqual(W.bewerten([lauf(1), lauf(2, 'failure')], 36, JETZT)['zustand'], 'ok')

    def test_ueberfaellig(self):
        self.assertEqual(W.bewerten([lauf(37)], 36, JETZT)['zustand'], 'ueberfaellig')
        self.assertEqual(W.bewerten([lauf(35)], 36, JETZT)['zustand'], 'ok')
        self.assertEqual(W.bewerten([lauf(1, 'cancelled'), lauf(2, 'skipped'), lauf(40)], 36, JETZT)['zustand'], 'ueberfaellig')

    def test_zaehlt_nicht(self):
        for r in (lauf(1, 'failure', 'pull_request'), lauf(1, 'failure', branch='x'), lauf(1, 'cancelled'), lauf(1, 'skipped'), lauf(1, None, status='in_progress')):
            self.assertEqual(W.bewerten([r, lauf(2)], 36, JETZT)['zustand'], 'ok')
            self.assertIsNone(W.bewerten([r], 36, JETZT))


class Issues(unittest.TestCase):
    D = 'news-trends.yml'

    def test_anlegen_einmal_dann_nur_text(self):
        g = Attrappe([lauf(1, 'failure')])
        self.assertEqual(W.abgleichen(g, [self.D], JETZT, 'wer')[1], 0)
        (m, p, d), = g.rufe
        self.assertEqual((m, p, d['labels'], d['assignees']), ('POST', 'issues', [W.LABEL], ['wer']))
        g2 = Attrappe([lauf(1, 'failure')], [issue(d['body'])]); W.abgleichen(g2, [self.D], JETZT)
        self.assertEqual(g2.rufe, [], 'gleicher Stand: nichts schreiben')
        g3 = Attrappe([lauf(0, 'failure'), lauf(1, 'failure')], [issue(d['body'])]); W.abgleichen(g3, [self.D], JETZT)
        self.assertEqual([r[0] for r in g3.rufe], ['PATCH'], 'kein zweites Issue, kein Kommentar')

    def test_schliessen_nach_erfolg(self):
        g = Attrappe([lauf(1)], [issue(f'<!-- {W.METHODE}:{self.D} -->')]); W.abgleichen(g, [self.D], JETZT)
        self.assertEqual(g.rufe[-1], ('PATCH', 'issues/7', {'state': 'closed'}))

    def test_fremde_issues_bleiben(self):
        for i in (issue('von Hand'), issue(None), issue(f'<!-- {W.METHODE}:story.yml -->'), issue(f'<!-- {W.METHODE}:{self.D} -->', pull_request={})):
            g = Attrappe([lauf(1)], [i]); W.abgleichen(g, [self.D], JETZT)
            self.assertEqual(g.rufe, [])

    def test_von_hand_abgeschaltet(self):
        g = Attrappe([lauf(1, 'failure')]); g.state = 'disabled_manually'; W.abgleichen(g, [self.D], JETZT); self.assertEqual(g.rufe, [])
        g.state = 'disabled_inactivity'; W.abgleichen(g, [self.D], JETZT); self.assertEqual(len(g.rufe), 1, 'Abschaltung durch GitHub ist ein Ausfall')

    def test_unklar_und_abruffehler_fassen_nichts_an(self):
        i = [issue(f'<!-- {W.METHODE}:{self.D} -->')]
        g = Attrappe([], i); self.assertEqual(W.abgleichen(g, [self.D], JETZT)[1], 0); self.assertEqual(g.rufe, [])
        g = Attrappe(urllib.error.URLError('x'), i); self.assertEqual(W.abgleichen(g, [self.D], JETZT)[1], 1); self.assertEqual(g.rufe, [])


class Vollstaendigkeit(unittest.TestCase):
    def test_jeder_geplante_workflow_ist_ueberwacht(self):
        texte = {p.name: p.read_text(encoding='utf-8') for p in WF.glob('*.yml')}
        geplant = {n for n, t in texte.items() if re.search(r'^\s+- cron:', t, re.M) or re.search(r'^\s+workflow_run:', t, re.M)} - {'workflow-hinweis.yml'}
        self.assertEqual(geplant, set(W.PLAN))
        namen = {re.search(r'^name: *(\S+)', texte[d], re.M).group(1) for d in W.PLAN}
        block = re.search(r'workflows:\n((?:\s+- \S+\n)+)', texte['workflow-hinweis.yml']).group(1)
        self.assertEqual(set(re.findall(r'- (\S+)', block)), namen)


if __name__ == '__main__':
    unittest.main()
