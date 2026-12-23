"""Hinweis bei fehlgeschlagenen oder ausbleibenden Workflows (workflow_hinweis_v1, seit 23.12.2026, P54 Paket 4).

Anlass: news-trends und news-trends-ki schlugen vom 10. bis 14.12.2026 zusammen 26-mal fehl, ohne dass es jemand merkte.
Je Workflow gibt es hoechstens ein offenes GitHub-Issue. Es entsteht beim ersten Fehler, wird bei weiteren nur aktualisiert
(keine neue Nachricht) und schliesst sich nach dem naechsten Erfolg. Regeln und Grenzen: WORKFLOW_HINWEIS.md.
"""
import datetime as dt, json, os, re, sys, urllib.error, urllib.parse, urllib.request

METHODE = 'workflow_hinweis_v1'
LABEL = 'workflow-fehler'
# Datei -> hoechstes Alter des letzten Erfolgs in Stunden: Abstand laut Zeitplan plus Puffer (gemessen: WORKFLOW_HINWEIS.md).
PLAN = {
    'daily-risk.yml': 36, 'earnings-daily.yml': 36, 'forward-test.yml': 36, 'fundamentals-daily.yml': 36, 'fv-verlauf.yml': 36,
    'ki-ereignisse.yml': 36, 'news-trends-ki.yml': 36, 'precompute-3tage.yml': 36, 'regulatory-daily.yml': 36, 'sec-8k.yml': 36,
    'aenderungen.yml': 36, 'geschaeft-trend.yml': 36,          # haengen an precompute-3tage bzw. daily-risk
    'market-news.yml': 12, 'quantum-peers.yml': 36, 'news-briefing.yml': 36, 'news-trends.yml': 36,
    'rates-daily.yml': 60,                                      # Mo bis Sa
    'ki-portfolio.yml': 84,                                     # Di bis Sa
    'qa-einzelanalyse.yml': 192, 'story.yml': 192,              # woechentlich
}
FEHLER = ('failure', 'timed_out', 'startup_failure', 'action_required')
API = 'https://api.github.com'


def zeit(s):
    return dt.datetime.fromisoformat(str(s).replace('Z', '+00:00'))


def bewerten(laeufe, max_h, jetzt):
    """Zustand aus den abgeschlossenen Laeufen auf main (neueste zuerst). None = unklar, dann wird kein Issue angefasst.
    Uebersprungene und abgebrochene Laeufe sind weder Fehler noch Erfolg; Laeufe aus Pull Requests zaehlen nicht."""
    echt = [r for r in laeufe if r.get('event') != 'pull_request' and r.get('head_branch') == 'main' and r.get('status') == 'completed']
    echt.sort(key=lambda r: zeit(r['run_started_at']), reverse=True)
    wertbar = [r for r in echt if r.get('conclusion') == 'success' or r.get('conclusion') in FEHLER]
    erfolg = next((r for r in wertbar if r['conclusion'] == 'success'), None)
    if wertbar and wertbar[0]['conclusion'] in FEHLER:
        n = 0
        for r in wertbar:
            if r['conclusion'] == 'success':
                break
            n += 1
        return {'zustand': 'fehler', 'anzahl': n, 'mindestens': erfolg is None, 'lauf': wertbar[0], 'erfolg': erfolg}
    if not erfolg:
        return None
    alter = (jetzt - zeit(erfolg['updated_at'])).total_seconds() / 3600
    return {'zustand': 'ueberfaellig' if alter > max_h else 'ok', 'alter_h': round(alter), 'lauf': erfolg, 'erfolg': erfolg}


def titel(datei):
    return f'Workflow {datei.rsplit(".", 1)[0]}: Fehler oder Ausfall'


def text(datei, z, max_h):
    stand = lambda r: zeit(r['updated_at']).strftime('%d.%m.%Y, %H:%M UTC')
    if z['zustand'] == 'fehler':
        kopf = f"{'Mindestens ' if z['mindestens'] else ''}{z['anzahl']} {'Lauf' if z['anzahl'] == 1 else 'Läufe'} in Folge fehlgeschlagen, zuletzt {stand(z['lauf'])}.\n\nLetzter Lauf: {z['lauf']['html_url']}"
    else:
        kopf = f"Kein erfolgreicher Lauf seit {z['alter_h']} Stunden (erlaubt: {max_h}). Der Workflow wurde nicht gestartet oder abgebrochen."
    letzter = f"{stand(z['erfolg'])}: {z['erfolg']['html_url']}" if z['erfolg'] else 'keiner unter den letzten 30 Läufen'
    return f"{kopf}\n\nLetzter Erfolg: {letzter}\n\nDieses Issue schließt sich nach dem nächsten erfolgreichen Lauf von selbst.\n\n<!-- {METHODE}:{datei} -->"


class GitHub:
    def __init__(self, repo, token, oeffnen=urllib.request.urlopen):
        self.repo, self.token, self.oeffnen = repo, token, oeffnen

    def ruf(self, methode, pfad, daten=None):
        req = urllib.request.Request(f'{API}/repos/{self.repo}/{pfad}', method=methode, data=None if daten is None else json.dumps(daten).encode(),
                                     headers={'Authorization': f'Bearer {self.token}', 'Accept': 'application/vnd.github+json', 'Content-Type': 'application/json'})
        with self.oeffnen(req, timeout=20) as r:
            return json.loads(r.read() or b'null')

    def laeufe(self, datei):
        return self.ruf('GET', f'actions/workflows/{urllib.parse.quote(datei)}/runs?branch=main&status=completed&per_page=30')['workflow_runs']

    def abgeschaltet(self, datei):
        """Nur von Hand abgeschaltet; eine Abschaltung durch GitHub (disabled_inactivity) ist ein Ausfall."""
        return self.ruf('GET', f'actions/workflows/{urllib.parse.quote(datei)}').get('state') == 'disabled_manually'

    def offene(self):
        """Offene eigene Hinweise je Datei; nur Issues von GitHub Actions mit Kennung im Text (nicht nach Label: faellt es weg, entstuenden doppelte)."""
        out = {}
        for i in self.ruf('GET', 'issues?state=open&creator=github-actions%5Bbot%5D&per_page=100'):
            m = re.search(rf'<!-- {METHODE}:([a-z0-9-]+\.yml) -->', i.get('body') or '')
            if m and 'pull_request' not in i:
                out.setdefault(m.group(1), i)
        return out


def abgleichen(gh, dateien, jetzt, besitzer=None):
    """Prueft die Workflows und haelt die Issues nach. Rueckgabe: Zeilen fuers Protokoll und Zahl der Pruef-Fehler."""
    offen, zeilen, pannen = gh.offene(), [], 0
    for datei in dateien:
        try:
            if gh.abgeschaltet(datei):
                zeilen.append(f'{datei}: von Hand abgeschaltet, nicht geprüft')
                continue
            z = bewerten(gh.laeufe(datei), PLAN[datei], jetzt)
            i = offen.get(datei)
            if z is None:
                zeilen.append(f'{datei}: unklar (kein wertbarer Lauf)')
                continue
            if z['zustand'] == 'ok':
                if i:
                    gh.ruf('POST', f"issues/{i['number']}/comments", {'body': f"Behoben: erfolgreicher Lauf {z['erfolg']['html_url']}"})
                    gh.ruf('PATCH', f"issues/{i['number']}", {'state': 'closed'})
                zeilen.append(f"{datei}: ok, letzter Erfolg vor {z['alter_h']} h" + (', Hinweis geschlossen' if i else ''))
                continue
            body = text(datei, z, PLAN[datei])
            if i:
                if i.get('body') != body:
                    gh.ruf('PATCH', f"issues/{i['number']}", {'body': body})
            else:
                gh.ruf('POST', 'issues', {'title': titel(datei), 'body': body, 'labels': [LABEL], **({'assignees': [besitzer]} if besitzer else {})})
            zeilen.append(f"{datei}: {z['zustand']}, Hinweis {'aktualisiert' if i else 'angelegt'}")
        except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
            pannen += 1
            zeilen.append(f'{datei}: Prüfung nicht möglich ({type(e).__name__}{" " + str(e.code) if isinstance(e, urllib.error.HTTPError) else ""})')
    return zeilen, pannen


def main(argv):
    pfad = os.environ.get('AUSLOESER', '')               # .github/workflows/<datei>, leer beim Tageslauf
    datei = pfad.split('@')[0].rsplit('/', 1)[-1]
    if datei and datei not in PLAN:
        print(f'{datei}: nicht überwacht')
        return 0
    repo = os.environ['GITHUB_REPOSITORY']
    zeilen, pannen = abgleichen(GitHub(repo, os.environ['GITHUB_TOKEN']), [datei] if datei else list(PLAN), dt.datetime.now(dt.timezone.utc), repo.split('/')[0])
    print('\n'.join(zeilen))
    return 1 if pannen else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
