"""Basisraten des Umsatzwachstums je Sektor (sector_revenue_growth_base_rate_v1, seit 29.11.2026, Entscheidung des Nutzers).

Für den Realitätscheck im Modul „Eigene Schätzung“ (valueapp-cf/EIGENE-SCHAETZUNG.md): Wie oft haben Firmen desselben
Sektors in einem Geschäftsjahr mindestens ein bestimmtes Umsatzwachstum erreicht? Quelle ist das ROIC-Archiv
(daten/roic_archiv, Jahreszeilen ttm_net_sales) der Titel im heutigen Universum; der Sektor kommt aus cf_universum.json.

Regeln je Firmenjahr (Paar aufeinanderfolgender Geschäftsjahre):
- Stichtage 330 bis 400 Tage auseinander, gleiche Währung, Umsatz in beiden Jahren > 0;
- Wachstum außerhalb von −90 % bis +300 % wird nicht gezählt (Datenfehler, Zukäufe, Abspaltungen) und gezählt ausgewiesen;
- Archividentität: Notierung wie im Universum, ISIN gleich, wenn beide vorhanden.
Gruppen: je Sektor, dazu „alle“. Die App nimmt den Sektor nur ab MIN_N Firmenjahren, sonst „alle“ (gekennzeichnet).
Grenze: Nur heutige Indexmitglieder (Survivorship); Verlierer fehlen, die Raten sind eher zu hoch. Nur Anzeige.
"""
import datetime as dt
import hashlib
import json
import pathlib
import sys

METHOD = 'sector_revenue_growth_base_rate_v1'
MIN_N = 100
ABSTAND_TAGE = (330, 400)
WACHSTUM_BEREICH = (-0.9, 3.0)


def bauen(archiv, universum, now=None):
    now = now or dt.datetime.now(dt.timezone.utc)
    zeilen = {r.get('listing_symbol'): r for r in universum.get('kandidaten') or [] if r.get('listing_symbol')}
    gruppen, z, h = {}, {'paare': 0, 'ausserhalb': 0, 'abstand': 0, 'waehrung': 0, 'identitaet': 0, 'ohne_sektor': 0}, hashlib.sha256()
    for f in sorted(pathlib.Path(archiv).glob('*.json')):
        roh = f.read_bytes(); h.update(f.name.encode() + roh)
        d = json.loads(roh)
        ident = d.get('inputIdentity') or {}
        r = zeilen.get(ident.get('listing_symbol'))
        if r is None:
            continue
        if ident.get('isin') and r.get('isin') and ident['isin'] != r['isin']:
            z['identitaet'] += 1
            continue
        sektor = r.get('sector')
        jahre = sorted((d.get('jahre') or {}).items())
        for (e0, a), (e1, b) in zip(jahre, jahre[1:]):
            u0, u1 = (a.get('werte') or {}).get('ttm_net_sales'), (b.get('werte') or {}).get('ttm_net_sales')
            if not (isinstance(u0, (int, float)) and isinstance(u1, (int, float)) and u0 > 0 and u1 > 0):
                continue
            if a.get('waehrung') != b.get('waehrung'):
                z['waehrung'] += 1
                continue
            if not ABSTAND_TAGE[0] <= (dt.date.fromisoformat(e1[:10]) - dt.date.fromisoformat(e0[:10])).days <= ABSTAND_TAGE[1]:
                z['abstand'] += 1
                continue
            g = u1 / u0 - 1
            if not WACHSTUM_BEREICH[0] <= g <= WACHSTUM_BEREICH[1]:
                z['ausserhalb'] += 1
                continue
            z['paare'] += 1
            gruppen.setdefault('alle', []).append(round(g, 4))
            if sektor:
                gruppen.setdefault(sektor, []).append(round(g, 4))
            else:
                z['ohne_sektor'] += 1
    return {'schema': 1, 'method': METHOD, 'generatedAt': now.isoformat(), 'scoreContribution': 0,
            'quelle': 'daten/roic_archiv (ROIC enterprise-value, Jahreszeilen ttm_net_sales); Sektor aus cf_universum.json',
            'eingaben_sha256': h.hexdigest(), 'universum_stand': universum.get('stand'), 'min_n': MIN_N,
            'regeln': {'abstand_tage': list(ABSTAND_TAGE), 'wachstum_bereich': list(WACHSTUM_BEREICH)},
            'zaehler': z, 'grenzen': ['Nur heutige Indexmitglieder (Survivorship): Verlierer fehlen, die Raten sind eher zu hoch.'],
            'gruppen': {k: {'n': len(v), 'werte': sorted(v)} for k, v in sorted(gruppen.items())}}


def schreiben(daten_ordner, now=None):
    daten = pathlib.Path(daten_ordner)
    doc = bauen(daten / 'roic_archiv', json.loads((daten / 'cf_universum.json').read_text(encoding='utf-8')), now)
    ziel = daten / 'cf_basisraten.json'
    # Nur bei geändertem Inhalt schreiben (ohne generatedAt), sonst entstünde bei jedem Lauf ein leerer Commit.
    try:
        alt = json.loads(ziel.read_text(encoding='utf-8'))
        if {k: v for k, v in alt.items() if k != 'generatedAt'} == {k: v for k, v in doc.items() if k != 'generatedAt'}:
            return alt
    except (OSError, ValueError):
        pass
    ziel.write_text(json.dumps(doc, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    return doc


if __name__ == '__main__':
    d = schreiben(sys.argv[1] if len(sys.argv) > 1 else pathlib.Path(__file__).with_name('daten'))
    print(d['zaehler'], {k: v['n'] for k, v in d['gruppen'].items()})
