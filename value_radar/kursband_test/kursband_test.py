"""Trefferquote des Kursbands 1–6 Monate (OPL P39, kursband_treffer_v1, seit 19.12.2026, Entscheidung des Nutzers
„Archiv plus vorwärts“).

Das Kursband der App (valueapp-cf src/lib/kursband.ts, kursband_unsicherheit_v1) liegt um den heutigen Kurs:
Kurs × exp(± z × σ × √t) mit z = 1 (68 %) und z = 1,645 (90 %). Hier wird gemessen, wie oft der Kurs nach 1, 3 und
6 Monaten tatsächlich darin lag.

Eingaben, beide datiert im Repo abgelegt; es werden keine neuen Rohdaten gespeichert:
- Start- und Endkurs: Stände des Vorwärtstests (daten/forward_test/staende, Schema 2), nur geprüfte Schlusskurse.
  Split-bereinigt, gleiche ISIN und Währung (forward_test.rendite).
- Schwankung σ: Merkmalsarchiv des Risikolaufs (daten/risk_observations/features), price.vol aus der bereinigten
  Kurshistorie (letzte 252 Handelstage). Genommen wird das letzte Archiv, das zur Zeit des Stands schon beobachtet war
  (observedAt ≤ Stand) und dessen Historie nicht nach dem Schlusskurstag endet (kein Vorgriff).

Keine Schätzung: Fehlt etwas oder passt die Identität nicht, entfällt der Fall mit Grund. Kontext ohne Score-Beitrag.
"""
import argparse, datetime as dt, gzip, hashlib, json, math, statistics, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'forward_test'))
import forward_test as ft  # noqa: E402

METHODE = 'kursband_treffer_v1'
BAND_METHODE = 'kursband_unsicherheit_v1'
Z68, Z90 = 1.0, 1.645                     # wie KB_Z68, KB_Z90 in der App
VOLA = (0.05, 2.5)                        # gültiger Bereich wie KB_VOLA_MIN/MAX
HORIZONTE = {'1M': 30, '3M': 91, '6M': 182}   # Kalendertage wie der Vorwärtstest
TOLERANZ_TAGE = ft.TOLERANZ_TAGE
VOLA_MAX_ALTER_TAGE = 7                   # Historie endet höchstens so viele Tage vor dem Schlusskurstag
START = '2026-12-19'                      # Starttage davor: kohorte „archiv“ (nachträglich aus dem Archiv gebildet)
BASIS = Path(__file__).resolve().parents[1]
STAENDE = BASIS / 'daten' / 'forward_test' / 'staende'
MERKMALE = BASIS / 'daten' / 'risk_observations' / 'features'
ZIEL = BASIS / 'daten' / 'kursband_test' / 'ergebnis.json'
ERWARTET = {'68': 0.683, '90': 0.90}


def sha(b):
    return hashlib.sha256(b).hexdigest()


def _zeit(s):
    try:
        t = dt.datetime.fromisoformat(str(s))
    except ValueError:
        return None
    return t if t.tzinfo else None


def merkmale_laden(ordner=MERKMALE):
    """Liste (observedAt, datei, sha256, {symbol: price}) je Archivtag, aufsteigend nach observedAt."""
    out = []
    for p in sorted(ordner.glob('*.json.gz')):
        roh = p.read_bytes()
        try:
            d = json.loads(gzip.decompress(roh))
        except (OSError, ValueError):
            continue
        t = _zeit(d.get('observedAt'))
        if t is None or d.get('method') != 'risk-feature-snapshot-v1':
            continue
        preise = {r['symbol']: r['price'] for r in d.get('records') or [] if isinstance(r, dict) and r.get('symbol')
                  and isinstance(r.get('price'), dict)}
        out.append((t, p.name, sha(roh), preise))
    return sorted(out, key=lambda x: x[0])


def staende_laden(ordner=STAENDE):
    out = []
    for p in sorted(ordner.glob('*.json')):
        roh = p.read_bytes()
        d = json.loads(roh)
        d['_sha256'] = sha(roh)
        out.append(d)
    return out


def waehrung(c):
    """Pence sind eine Einheit des Pfunds (wie WAEHRUNGSEINHEIT im Risikolauf)."""
    c = str(c or '')
    return 'GBP' if c in ('GBX', 'GBp') else c.upper()


def sigma(p, tag, waehrung_kurs):
    """σ aus dem Merkmalsarchiv für einen Schlusskurstag -> (wert, verkuerzt, grund)."""
    if p.get('adjustment') != 'total_return':
        return None, False, 'Kurshistorie nicht dividendenbereinigt'
    if waehrung(p.get('currency')) != waehrung(waehrung_kurs):
        return None, False, 'Währung der Kurshistorie weicht ab'
    v = ft.zahl(p.get('vol'))
    if v is None:
        return None, False, 'Gemessene Schwankung fehlt'
    if not VOLA[0] <= v <= VOLA[1]:
        return None, False, 'Schwankung außerhalb des gültigen Bereichs'
    try:
        last = dt.date.fromisoformat(str(p.get('last')))
    except ValueError:
        return None, False, 'Ende der Kurshistorie fehlt'
    if last > tag:
        return None, False, 'Kurshistorie endet nach dem Starttag (Vorgriff)'
    if (tag - last).days > VOLA_MAX_ALTER_TAGE:
        return None, False, f'Kurshistorie älter als {VOLA_MAX_ALTER_TAGE} Tage'
    return v, p.get('shortHistory') is True, None


def wertung(log_r, s, t_jahre):
    """Lage des Endkurses relativ zum Band: (in68, in90, seite) mit seite 'ueber', 'unter' oder None (innerhalb 90 %)."""
    b = s * math.sqrt(t_jahre)
    in68, in90 = abs(log_r) <= Z68 * b, abs(log_r) <= Z90 * b
    return in68, in90, None if in90 else ('ueber' if log_r > 0 else 'unter')


def auswerten(staende, merkmale, jetzt=None, splits_von=ft.splits_laden):
    jetzt = jetzt or dt.datetime.now(dt.timezone.utc)
    # Nur Schema 2 (geprüfte Schlusskurse). Die Fair-Value-Regeln des Vorwärtstests spielen für das Kursband keine Rolle.
    staende = sorted([s for s in staende if s.get('schema') == 2 and s.get('kohorte') == 'aktuell'
                      and ft.stand_zeit(s.get('stand')) and isinstance(s.get('kurse'), dict)],
                     key=lambda s: ft.stand_zeit(s['stand']))
    for s in staende:
        s['kurse'] = {k: dict(zip(ft.KURS_FELDER, v)) if isinstance(v, list) else v for k, v in s['kurse'].items()}
    zeiten = [ft.stand_zeit(s['stand']) for s in staende]
    cache, erg, offen = {}, {}, {}
    quellen = []
    for i, s in enumerate(staende):
        t0 = zeiten[i]
        m = next((x for x in reversed(merkmale) if x[0] <= t0), None)
        quellen.append({'stand': s['stand'], 'stand_sha256': s.get('_sha256'), 'merkmale': m[1] if m else None, 'merkmale_sha256': m[2] if m else None})
        koh = 'archiv' if t0.date().isoformat() < START else 'laufend'
        for h, tage in HORIZONTE.items():
            ziel = t0 + dt.timedelta(days=tage)
            if ziel > jetzt:
                continue
            j = next((k for k in range(i + 1, len(staende)) if zeiten[k] >= ziel), None)
            if j is None and ziel + dt.timedelta(days=TOLERANZ_TAGE) > jetzt:
                continue                  # Toleranzfenster läuft noch: Stand kommt vielleicht noch
            key = (koh, h)
            z = erg.setdefault(key, {'n': 0, 'in68': 0, 'in90': 0, 'ueber': 0, 'unter': 0, 'verkuerzt': 0, 'titel': set(),
                                     'je_start': {}, 'je_region': {}})
            o = offen.setdefault(key, {})
            if j is None or (zeiten[j] - ziel).days > TOLERANZ_TAGE:
                o['Kein späterer Stand im Toleranzfenster'] = o.get('Kein späterer Stand im Toleranzfenster', 0) + len(s['kurse'])
                continue
            s1 = staende[j]
            for sym, k0 in s['kurse'].items():
                grund = None
                k1 = s1['kurse'].get(sym)
                if m is None:
                    grund = 'Kein Merkmalsarchiv vor dem Stand'
                elif sym not in m[3]:
                    grund = 'Titel fehlt im Merkmalsarchiv'
                elif not k1:
                    grund = 'Kein späterer Kurs'
                elif k0.get('kind') != 'schluss' or k1.get('kind') != 'schluss':
                    grund = 'Kein Schlusskurs'
                elif not (ft.zahl(k0.get('price')) or 0) > 0 or not (ft.zahl(k1.get('price')) or 0) > 0:
                    grund = 'Kurs fehlt oder ungültig'
                if grund is None:
                    try:
                        d0, d1 = dt.date.fromisoformat(str(k0.get('day'))), dt.date.fromisoformat(str(k1.get('day')))
                    except ValueError:
                        d0 = d1 = None
                        grund = 'Schlusskurstag fehlt'
                if grund is None:
                    r, grund = ft.rendite(k0, k1, t0, zeiten[j], cache.setdefault(sym, splits_von(sym)), sym)
                if grund is None:
                    sg, kurz, grund = sigma(m[3][sym], d0, k0.get('currency'))
                if grund is None and d1 <= d0:
                    grund = 'Endkurs nicht nach dem Startkurs'
                if grund is None and 1 + r <= 0:
                    grund = 'Kursrendite ungültig'
                if grund:
                    o[grund] = o.get(grund, 0) + 1
                    continue
                in68, in90, seite = wertung(math.log(1 + r), sg, (d1 - d0).days / 365.25)
                for zz in (z, z['je_start'].setdefault(s['stand'], {'n': 0, 'in68': 0, 'in90': 0}),
                           z['je_region'].setdefault(k0.get('region') or 'offen', {'n': 0, 'in68': 0, 'in90': 0})):
                    zz['n'] += 1
                    zz['in68'] += in68
                    zz['in90'] += in90
                if seite:
                    z[seite] += 1
                z['verkuerzt'] += kurz
                z['titel'].add(sym)
    anteil = lambda a, n: round(a / n, 3) if n else None
    out = []
    for (koh, h), z in sorted(erg.items(), key=lambda x: (x[0][0], HORIZONTE[x[0][1]])):
        js = [v for v in z['je_start'].values() if v['n']]
        out.append({
            'kohorte': koh, 'zeitraum': h, 'n': z['n'], 'titel': len(z['titel']), 'starttage': len(js),
            'anteil_68': anteil(z['in68'], z['n']), 'anteil_90': anteil(z['in90'], z['n']),
            'ueber_90': z['ueber'], 'unter_90': z['unter'], 'verkuerzte_historie': z['verkuerzt'],
            # Alle Titel eines Starttags erleben denselben Markt; die Spanne über die Starttage zeigt, wie stark das wirkt.
            'anteil_90_je_starttag': {'min': min(anteil(v['in90'], v['n']) for v in js), 'median': statistics.median(anteil(v['in90'], v['n']) for v in js),
                                      'max': max(anteil(v['in90'], v['n']) for v in js)} if js else None,
            'je_region': {k: {'n': v['n'], 'anteil_68': anteil(v['in68'], v['n']), 'anteil_90': anteil(v['in90'], v['n'])}
                          for k, v in sorted(z['je_region'].items())},
            'offen': offen.get((koh, h), {}),
        })
    return {
        'schema': 1, 'method': METHODE, 'band_methode': BAND_METHODE, 'scoreContribution': 0,
        'ausgewertet': jetzt.isoformat(timespec='seconds'),
        'hinweis': 'Kontext (P39): Wie oft lag der Kurs im Kursband der App? Kein Kauf- oder Verkaufssignal, kein Score-Beitrag.',
        'regeln': {'z68': Z68, 'z90': Z90, 'erwartet': ERWARTET, 'horizonte_tage': HORIZONTE, 'toleranz_tage': TOLERANZ_TAGE,
                   'vola_bereich': list(VOLA), 'vola_max_alter_tage': VOLA_MAX_ALTER_TAGE, 'start_laufend': START,
                   'zeit': 'tatsächlicher Abstand der Schlusskurstage in Jahren (Tage / 365,25)',
                   'kurs': 'geprüfter Schlusskurs, split-bereinigt, ohne Dividenden'},
        'staende': len(staende), 'quellen': quellen, 'ergebnisse': out,
    }


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.parse_args(argv)
    erg = auswerten(staende_laden(), merkmale_laden())
    ZIEL.parent.mkdir(parents=True, exist_ok=True)
    ZIEL.write_text(json.dumps(erg, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    for z in erg['ergebnisse']:
        print(f"[kursband] {z['kohorte']} {z['zeitraum']}: n={z['n']} ({z['starttage']} Starttage) im 68-%-Band {z['anteil_68']}, "
              f"im 90-%-Band {z['anteil_90']} (über {z['ueber_90']}, unter {z['unter_90']})")
    print(f"[kursband] {erg['staende']} Stände, ausgewertet {erg['ausgewertet']}")


if __name__ == '__main__':
    main()
