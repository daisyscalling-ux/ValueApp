"""Vorwärtstest des Risikoscores: täglicher Stand (risiko_vorwaerts_v1, seit 21.12.2026, P22).

Entscheidungen des Nutzers (21.12.2026): Vorwärtstest des Gesamtmodells, Zielgröße Rückgang von mindestens 20 % ab Einstieg
in 63 Handelstagen (21 und 126 mitgeschrieben), Gewichte nur prüfen, kein Rückblick aus Artefakten.

Der Bewertungslauf (ts_bewertung.anwenden) rechnet mit RISIKO_VORWAERTS=1 im zweiten Durchgang zusätzlich riskConstruct
(risk-forward.ts) und gibt das Ergebnis je Titel unter `risiko_vorwaerts` zurück. Dieses Modul prüft die Zeilen, bindet sie an
die Notierung (inputIdentity) und schreibt je UTC-Tag eine Datei daten/risiko_vorwaerts/<JJJJ-MM-TT>.json.gz. Der erste Stand
eines Tages bleibt (wie risk_observations); ein späterer Lauf desselben Tages überschreibt ihn nicht.

Kein Score wird hier geändert oder geschätzt. Offene Werte bleiben offen und tragen ihren Grund. Auswertung gegen den
Kursverlauf folgt, sobald Fenster reif sind (63 Handelstage nach dem ersten Stand).
"""
import collections
import gzip
import hashlib
import json
import re
from pathlib import Path

METHOD = 'risiko_vorwaerts_v1'
IDENT = ('listing_symbol', 'isin', 'currency', 'security_type', 'share_class')
BLOECKE = ('Kursrisiko', 'Finanzielle Verwundbarkeit', 'Umfeldstress', 'Bewertungsrisiko', 'Wettbewerbsanfälligkeit')
ZIEL = {'ereignis': 'rueckgang_ab_einstieg', 'schwelle': 0.20, 'horizont_handelstage': 63, 'mitgeschrieben': [21, 126],
        'einstieg': 'Schlusskurs der nächsten Sitzung nach dem Stand'}
# Beginn der auswertbaren Messreihe (seit 23.12.2026, P54): Die Stände vom 21. bis 23.12.2026 (Konstrukt 0.16 und 0.17) rechneten
# ohne Umsatz- und Bruttomargenreihe, der Wettbewerbsblock hatte höchstens 5 von 15 Punkten. Sie bleiben gespeichert, zählen aber nicht.
AB_KONSTRUKT = (0, 18)
# Einzeln ausgeschlossene Tagesstände (seit 24.12.2026, P22, Entscheidung des Nutzers). Nur für einen Ausfall der Eingaben, der alle
# Titel trifft, und nur bevor Kursverläufe nach dem Stand ausgewertet sind. Die Datei bleibt gespeichert; `sha256` belegt, welche
# Datei gemeint ist (Test). Schlüssel ist der UTC-Tag des Stands.
AUSGESCHLOSSEN = {
    '2026-12-24': {'grund': 'Marktvergleich fehlte bei allen 1.340 Titeln, Umfeldstress höchstens 5 von 15 Punkten befüllt',
                   'entschieden_am': '2026-12-24', 'sha256': 'ae89c4a35a6d153ed65a29aff25364df9f454956f95424f884bddc7129bb513d'},
}
_NOTIERUNG = re.compile(r'^[A-Z0-9_-]+:[A-Z0-9._-]+$')


def _zahl(v, lo=None, hi=None):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (float('inf'), float('-inf')):
        return False
    return (lo is None or v >= lo) and (hi is None or v <= hi)


def zeile_pruefen(row, rv):
    """Geprüfte Standzeile oder (None, Grund). Identität aus der Universumszeile, Werte im Bereich 0–100."""
    listing = str(row.get('listing_symbol') or '').upper()
    if not _NOTIERUNG.match(listing):
        return None, 'Notierung ungültig'
    if not isinstance(rv, dict):
        return None, 'Kein Ergebnis des Risikoscores'
    if rv.get('error'):
        return None, 'Fehler: ' + str(rv['error'])[:120]
    if rv.get('method') != METHOD:
        return None, 'Methode unbekannt'
    if rv.get('listing') != listing:
        return None, 'Notierung des Ergebnisses weicht ab'
    score, deckung = rv.get('score'), rv.get('coverage')
    if score is not None and not _zahl(score, 0, 100):
        return None, 'Score außerhalb 0–100'
    if not _zahl(deckung, 0, 100):
        return None, 'Befüllung außerhalb 0–100'
    bloecke = rv.get('blocks') if isinstance(rv.get('blocks'), dict) else {}
    if set(bloecke) != set(BLOECKE):
        return None, 'Blöcke unvollständig'
    for b in bloecke.values():
        if not isinstance(b, dict) or (b.get('score') is not None and not _zahl(b.get('score'), 0, 100)) or not _zahl(b.get('filled'), 0, 100):
            return None, 'Blockwert außerhalb des Bereichs'
    kurs = row.get('price')
    return {
        'inputIdentity': {k: row.get(k) for k in IDENT},
        'ticker': row.get('ticker'), 'kurs': kurs if _zahl(kurs, 0) and kurs > 0 else None,
        'version': rv.get('version'), 'profil': rv.get('profile'),
        'score': score, 'basis': rv.get('baseScore'), 'zuschlag': rv.get('surcharge'), 'befuellung': deckung,
        'bloecke': {b: {'score': bloecke[b].get('score'), 'befuellt': bloecke[b].get('filled')} for b in BLOECKE},
        'ereignispunkte': rv.get('eventPoints'), 'fuehrung_recht_punkte': rv.get('governancePoints'),
        'volatilitaet_pct': rv.get('vol'), 'beobachtungen': rv.get('observations'),
        'kurshistorie_abruf': rv.get('historyRetrievedAt'), 'markt': rv.get('marketProxy'),
        'peer_historien': rv.get('peerHistories'), 'peers': rv.get('peerRows'),
        'branchenpruefung_stand': rv.get('coverageGeneratedAt'), 'offen': [str(x) for x in rv.get('offen') or []][:8],
    }, None


def stand_bauen(rows, ergebnis, jetzt, commit=None):
    """Stand aus den Universumszeilen und den Ergebnissen des zweiten Durchgangs."""
    zeilen, abgelehnt = {}, collections.Counter()
    for r in rows:
        neu = (ergebnis or {}).get(r.get('ticker'))
        if not isinstance(neu, dict) or 'risiko_vorwaerts' not in neu:
            continue
        z, grund = zeile_pruefen(r, neu['risiko_vorwaerts'])
        if z is None:
            abgelehnt[grund] += 1
            continue
        listing = z['inputIdentity']['listing_symbol'].upper()
        if listing in zeilen:
            abgelehnt['Notierung doppelt'] += 1
            zeilen.pop(listing)
            continue
        zeilen[listing] = z
    mit = [z for z in zeilen.values() if z['score'] is not None]
    offen = collections.Counter(g for z in zeilen.values() for g in z['offen'])
    versionen = sorted({z['version'] for z in zeilen.values() if z['version']})
    return {
        'schema': 1, 'method': METHOD, 'erstellt': jetzt.isoformat(), 'commit': commit, 'konstrukt_versionen': versionen,
        'ziel': ZIEL, 'kalibriert': False, 'scoreContribution': 0,
        'kennzeichnung': 'Vorwärtstest: datierter Stand des unveränderten Risikoscores, keine Verlustwahrscheinlichkeit.',
        'zusammenfassung': {'titel': len(zeilen), 'mit_score': len(mit), 'abgelehnt': dict(abgelehnt),
                            'befuellung_median': sorted(z['befuellung'] for z in zeilen.values())[len(zeilen) // 2] if zeilen else None,
                            'offen_gruende': dict(offen.most_common(10))},
        'zeilen': dict(sorted(zeilen.items())),
    }


def auswertbar(stand):
    """Gehört der Stand zur Messreihe? Rückgabe (True, None) oder (False, Grund). Jede Zeile braucht Konstrukt AB_KONSTRUKT oder neuer,
    und der Tag darf nicht in AUSGESCHLOSSEN stehen. Ohne gültiges Datum ist der Ausschluss nicht prüfbar, der Stand zählt dann nicht."""
    if not isinstance(stand, dict) or not isinstance(stand.get('zeilen'), dict) or not stand['zeilen']:
        return False, 'Stand ohne Zeilen'
    tag = str(stand.get('erstellt') or '')[:10]
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', tag):
        return False, 'Datum des Stands fehlt'
    if tag in AUSGESCHLOSSEN:
        return False, f"Stand vom {tag} ausgeschlossen: {AUSGESCHLOSSEN[tag]['grund']}"
    for z in stand['zeilen'].values():
        m = re.fullmatch(r'(\d+)\.(\d+)', str((z or {}).get('version') or ''))
        if not m:
            return False, 'Konstruktversion fehlt oder unbekannt'
        if (int(m[1]), int(m[2])) < AB_KONSTRUKT:
            return False, f'Konstrukt {m[0]}: Umsatz- und Bruttomargenreihe fehlten, Messreihe beginnt mit {AB_KONSTRUKT[0]}.{AB_KONSTRUKT[1]}'
    return True, None


def schreiben(ordner, stand):
    """Schreibt den Tagesstand, wenn für den UTC-Tag noch keiner existiert. Rückgabe: Zustand mit Datei und SHA-256."""
    ordner = Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    datei = ordner / (stand['erstellt'][:10] + '.json.gz')
    if datei.exists():
        return {'zustand': 'erster_tagesstand_behalten', 'datei': datei.name}
    roh = json.dumps(stand, ensure_ascii=False, allow_nan=False, sort_keys=True).encode('utf-8')
    gz = gzip.compress(roh, mtime=0)
    datei.write_bytes(gz)
    return {'zustand': 'geschrieben', 'datei': datei.name, 'sha256': hashlib.sha256(gz).hexdigest(),
            'titel': stand['zusammenfassung']['titel'], 'mit_score': stand['zusammenfassung']['mit_score']}


def lesen(datei):
    """Liest und prüft einen Stand (Schema, Methode). Rückgabe dict oder None."""
    try:
        d = json.loads(gzip.decompress(Path(datei).read_bytes()))
    except (OSError, ValueError, EOFError):
        return None
    return d if d.get('schema') == 1 and d.get('method') == METHOD and isinstance(d.get('zeilen'), dict) else None
