"""Archiv der KI-eingestuften negativen Ereignisse je Notierung (risk_event_archive_v1, seit 09.12.2026, Wunsch des Nutzers).

Die KI-Vorprüfung (risk_event_ki_v1, cf_risk_event_ki.json) hält nur FENSTER_TAGE = 7 Tage vor. Für den Halte-Check der App
(„Hat sich seit meinem Kauf etwas an Management oder Strategie geändert?“) braucht es die Ereignisse seit dem Kaufdatum.
Dieses Skript hängt nach jedem Lauf der KI-Vorprüfung die neuen Treffer an daten/cf_ereignis_archiv.json an.

Regeln:
- Nur Einstufung negatives_ereignis (Kanzleiaufrufe und „andere Firma“ gehören nicht zur Firma selbst). Alle Kategorien.
- Quelle wird erneut geprüft: Methode risk_event_ki_v1, scoreContribution 0, Kennzeichnung „nicht geprüft“, Kategorie aus
  der festen Liste, Link http(s), Datum gültig. Sonst nichts übernommen.
- Identität: Notierung und ISIN aus dem Universum zum Zeitpunkt der Aufnahme. Weicht die ISIN später ab (ohne geprüfte
  Korrektur), wird das Archiv dieser Notierung verworfen und gezählt, nicht angepasst.
- Nie überschrieben: eine ID wird einmal aufgenommen (erfasst = Datum der Aufnahme). Älter als MAX_ALTER_TAGE fällt heraus.
- Höchstens MAX_JE_TITEL Einträge je Notierung (die jüngsten).
Gekennzeichnet wie die Quelle („KI-Vorprüfung, nicht geprüft“), scoreContribution 0. Kein Verkaufssignal.
"""
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ereignisse import KATEGORIEN, KENNZEICHNUNG, METHOD as QUELL_METHODE, zeit  # noqa: E402
from listing_reference import korrigierte_isin  # noqa: E402

METHOD = 'risk_event_archive_v1'
MAX_ALTER_TAGE = 730
MAX_JE_TITEL = 200
UTC = dt.timezone.utc
FELDER = ('id', 'title', 'url', 'publisher', 'publishedAt', 'kategorie', 'begruendung')


def quelle_gueltig(q):
    return (isinstance(q, dict) and q.get('schema') == 1 and q.get('method') == QUELL_METHODE and q.get('scoreContribution') == 0
            and isinstance(q.get('kennzeichnung'), str) and 'nicht geprüft' in q['kennzeichnung'] and isinstance(q.get('treffer'), list))


def treffer_gueltig(t, jetzt):
    p = zeit(t.get('publishedAt'))
    return (t.get('einstufung') == 'negatives_ereignis' and t.get('kategorie') in KATEGORIEN and isinstance(t.get('id'), str) and t['id']
            and isinstance(t.get('title'), str) and str(t.get('url', '')).startswith(('https://', 'http://'))
            and p is not None and p <= jetzt + dt.timedelta(hours=1))


def aktualisiere(archiv, quelle, universum, jetzt):
    """Gibt das neue Archiv und eine Zählung zurück. archiv darf None sein (erster Lauf)."""
    alt = archiv if isinstance(archiv, dict) and archiv.get('method') == METHOD else {}
    titel = {k: {'identity': v.get('identity') or {}, 'ereignisse': list(v.get('ereignisse') or [])} for k, v in (alt.get('titel') or {}).items()}
    zahl = {'neu': 0, 'ungueltig': 0, 'nicht_im_universum': 0, 'identitaet_verworfen': 0, 'zu_alt': 0}
    zeilen = {r.get('listing_symbol'): r for r in (universum or {}).get('kandidaten') or [] if r.get('listing_symbol')}
    for sym in list(titel):
        r = zeilen.get(sym)
        if r is not None and korrigierte_isin(titel[sym]['identity'].get('isin'), r) is False:
            zahl['identitaet_verworfen'] += 1
            del titel[sym]
    heute = jetzt.date().isoformat()
    if quelle_gueltig(quelle):
        for t in quelle['treffer']:
            if t.get('einstufung') != 'negatives_ereignis':
                continue
            if not treffer_gueltig(t, jetzt):
                zahl['ungueltig'] += 1
                continue
            r = zeilen.get(t.get('symbol'))
            if r is None:
                zahl['nicht_im_universum'] += 1
                continue
            e = titel.setdefault(r['listing_symbol'], {'identity': {'listing_symbol': r['listing_symbol'], 'isin': r.get('isin'),
                                                                     'currency': r.get('currency')}, 'ereignisse': []})
            if any(x.get('id') == t['id'] for x in e['ereignisse']):
                continue
            e['ereignisse'].append({**{k: (str(t.get(k) or '')[:250] if k in ('title', 'begruendung', 'publisher') else t.get(k)) for k in FELDER},
                                    'erfasst': heute})
            zahl['neu'] += 1
    grenze = jetzt - dt.timedelta(days=MAX_ALTER_TAGE)
    for sym in list(titel):
        ev = [x for x in titel[sym]['ereignisse'] if (zeit(x.get('publishedAt')) or grenze) > grenze]
        zahl['zu_alt'] += len(titel[sym]['ereignisse']) - len(ev)
        ev.sort(key=lambda x: (x.get('publishedAt') or '', x.get('id') or ''), reverse=True)
        titel[sym]['ereignisse'] = ev[:MAX_JE_TITEL]
        if not ev:
            del titel[sym]
    seit = alt.get('archivSeit') or heute
    return {'schema': 1, 'method': METHOD, 'generatedAt': jetzt.isoformat(timespec='seconds'), 'scoreContribution': 0,
            'kennzeichnung': KENNZEICHNUNG, 'quelleMethode': QUELL_METHODE, 'archivSeit': seit, 'maxAlterTage': MAX_ALTER_TAGE,
            'titel': dict(sorted(titel.items())), 'lauf': zahl,
            'grenzen': [f'Archiv beginnt am {seit}; frühere Ereignisse fehlen.',
                        'Nur Schlagzeilen, die die KI als negatives Ereignis einstuft; nicht geprüft, Original lesen.',
                        'Gleiche Nachricht kann mehrfach erscheinen (mehrere Medien).']}, zahl


def main(daten=Path('value_radar/daten'), jetzt=None):
    d = Path(daten)
    jetzt = jetzt or dt.datetime.now(UTC)
    lies = lambda p: json.loads(p.read_text(encoding='utf8')) if p.exists() else None
    neu, zahl = aktualisiere(lies(d / 'cf_ereignis_archiv.json'), lies(d / 'cf_risk_event_ki.json'), lies(d / 'cf_universum.json'), jetzt)
    p = d / 'cf_ereignis_archiv.json'
    tmp = p.with_suffix('.tmp'); tmp.write_text(json.dumps(neu, ensure_ascii=False, separators=(',', ':')), encoding='utf8'); tmp.replace(p)
    print(json.dumps({**zahl, 'titel': len(neu['titel']), 'ereignisse': sum(len(v['ereignisse']) for v in neu['titel'].values())}, ensure_ascii=False))


if __name__ == '__main__':
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path('value_radar/daten'))
