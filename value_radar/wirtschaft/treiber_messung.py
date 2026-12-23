"""Abhängigkeit je Firma von ihren Branchentreibern messen und das Richtungssignal bilden (P38, Stufe 1).

Schreibt ``daten/cf_wirtschaft_treiber.json``. Reiner Kontext: ``scoreContribution: 0``.
Eingaben: ``cf_monatskurse.json`` (Monatsschlüsse), ``cf_wirtschaft_reihen.json`` (Treiberreihen),
``wirtschaft/branchen_treiber.json`` (geprüfte Zuordnung je Branche), ``cf_universum.json`` (Branche, Land, Währung).
Doku: value_radar/WIRTSCHAFT_TREIBER.md, Abschnitt „Messung je Firma und Richtungssignal“.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import re
import sys
from pathlib import Path

SCHEMA = 1
METHODE = 'wirtschaft_treiber_v1'

# Messung je Firma (Entscheidungen des Nutzers vom 17.12.2026)
TEST_MONATE = 12          # Test außerhalb der Stichprobe: die letzten 12 Monate
SCHAETZ_MIN = 44          # 5 Jahre Kurse ergeben 46 Schätzmonate; bis zu 2 Lücken sind erlaubt
SCHAETZ_MAX = 60          # bei 6 Jahren Kurshistorie automatisch 60 + 12
T_MIN = 2.0
MARKT_MIN_TITEL = 100     # Monate mit weniger Titeln im Marktdurchschnitt zählen nicht
MAX_REGRESSOREN = 5       # Markt + Dollar + höchstens 3 Branchentreiber

# Richtungssignal: letzte 3 Monate gegen die 12 Monate davor, „gleich“ innerhalb ±1 Standardabweichung
SIGNAL_KURZ = 3
SIGNAL_LANG = 12
SIGNAL_Z = 1.0
SIGNAL_MIN_HISTORIE = {'monatlich': 36, 'jaehrlich': 4}

# Archiv der Monatsrenditen (Entscheidung des Nutzers vom 18.12.2026): ROIC liefert nur 5 Jahre Kurse. Damit das Fenster
# 60 + 12 erreicht wird, werden abgeschlossene Monatsrenditen ab jetzt fortgeschrieben. Renditen statt Kursen, weil sich
# bereinigte Kurse bei jeder Dividende rückwirkend verschieben; die Rendite eines abgeschlossenen Monats bleibt gleich.
ARCHIV_METHODE = 'monatsrenditen_archiv_v1'
ARCHIV_MAX = SCHAETZ_MAX + TEST_MONATE
ARCHIV_TOLERANZ = 0.001       # Abweichung einer Monatsrendite zwischen Archiv und neuem Abruf (Log-Rendite)
ARCHIV_MIN_UEBERLAPPUNG = 12  # so viele gemeinsame Monate müssen übereinstimmen, sonst beginnt das Archiv neu

MONATSKURSE_METHODE = 'monatsschluss_total_return_v1'
MONATSKURSE_MAX_ALTER_TAGE = 45
REIHEN_METHODE = 'wirtschaftsreihen_v1'
REIHEN_MAX_ALTER_STUNDEN = 72
BRANCHEN_METHODE = 'branchen_treiber_v1'

# Reihen, deren Änderung als Differenz gemessen wird (Zinsen, Salden, Raten). Alle anderen als Log-Änderung.
DIFFERENZ = {'zins_10j', 'zins_2j', 'zinskurve', 'vertrauen_eu', 'inflation_eu', 'kredit_unternehmen',
             'zins_10j_us', 'zins_2j_us', 'zinskurve_us', 'vertrauen_us', 'inflation_us', 'kredit_us',
             'zins_10j_jp', 'zins_2j_jp', 'zinskurve_jp', 'vertrauen_jp'}
# Reihen, die nur die europäische Wirtschaft beschreiben. Sie gelten nur für Titel aus Europa (Grundsatz: kein Ersatz).
REGIONAL_EU = {'ip_eu', 'ip_eu_elektronik', 'ip_eu_kfz', 'ip_eu_chemie', 'ip_eu_maschinen', 'ip_eu_luftfahrt',
               'bau_eu', 'einzelhandel_eu', 'vertrauen_eu', 'inflation_eu', 'zins_10j', 'zinskurve',
               'kredit_unternehmen', 'erdgas_eu'}
# US-Zwilling je europäischer Reihe (seit 18.12.2026, Entscheidung des Nutzers): Für Titel mit Land US gilt die amtliche
# US-Entsprechung (Federal Reserve G.17, US-Finanzministerium). Gekennzeichnet über „reihe“ und „reihe_region“ je Treiber.
# Seit der zweiten Stufe (18.12.2026) fehlen nur noch Inflation und Einzelhandel (US_ZWILLING_SPAETER).
US_ZWILLING = {'ip_eu': 'ip_us', 'ip_eu_elektronik': 'ip_us_elektronik', 'ip_eu_kfz': 'ip_us_kfz',
               'ip_eu_chemie': 'ip_us_chemie', 'ip_eu_maschinen': 'ip_us_maschinen',
               'ip_eu_luftfahrt': 'ip_us_luftfahrt', 'zins_10j': 'zins_10j_us', 'zinskurve': 'zinskurve_us',
               # Zweite Stufe (18.12.2026): Bau über Baumaterial (Fed G.17), Verbraucherstimmung, Kredite, Erdgas.
               'bau_eu': 'bau_us', 'vertrauen_eu': 'vertrauen_us', 'kredit_unternehmen': 'kredit_us',
               'erdgas_eu': 'erdgas_us'}
# Abgerufen, aber noch nicht zugeordnet (Entscheidung des Nutzers 18.12.2026): Der CPI für Oktober 2025 fehlt; die Lücke
# kürzt die gemeinsame Firmenmessung unter 56 Monate (12 Titel wären offen) und hält das Richtungssignal offen.
US_ZWILLING_SPAETER = {'inflation_eu': 'inflation_us', 'einzelhandel_eu': 'einzelhandel_us'}
US_LAENDER = {'US'}
# Japan-Zwilling je europäischer Reihe (erste Stufe 18.12.2026, Entscheidung des Nutzers „Ohne Schlüssel“): OECD,
# Finanzministerium Japan, Cabinet Office, Weltbank. Bau („Offen lassen“), Branchenproduktion (e-Stat braucht einen
# Schlüssel, METI lehnt ab), Unternehmenskredite und Inflation bleiben für Japan offen.
JP_ZWILLING = {'ip_eu': 'ip_jp', 'zins_10j': 'zins_10j_jp', 'zinskurve': 'zinskurve_jp',
               'vertrauen_eu': 'vertrauen_jp', 'erdgas_eu': 'erdgas_jp', 'einzelhandel_eu': 'einzelhandel_jp'}
# Zwilling je Land (ISO-Code wie in cf_universum.json) und die Kennzeichnung „reihe_region“ in der Ausgabe.
ZWILLING = {'US': US_ZWILLING, 'JP': JP_ZWILLING}
ZWILLING_REGION = {'US': 'us', 'JP': 'jp'}
ZWILLING_TEXT = {'US': 'US-Reihe offen: ', 'JP': 'Japan-Reihe offen: '}
DOLLAR = 'usd_eur'
# Firmen, deren eigene Ausgaben die Reihe ki_capex bilden (P55, Entscheidung des Nutzers 23.12.2026): Für sie sind die
# Investitionen zuerst Kosten, deshalb keine Richtung und kein Signal. Die fünf Firmen aus reihen.KI_CAPEX_FIRMEN und die
# zweite Aktienklasse von Alphabet. Notierung oder ISIN genügt: Im Zweifel fehlt die Richtung, statt falsch zu stehen.
KI_CAPEX_ZAHLER = {
    'NASDAQ:MSFT': 'US5949181045', 'NASDAQ:GOOGL': 'US02079K3059', 'NASDAQ:GOOG': 'US02079K1079',
    'NASDAQ:AMZN': 'US0231351067', 'NASDAQ:META': 'US30303M1027', 'NYSE:ORCL': 'US68389X1054',
}
# Länder als ISO-3166-Code wie in cf_universum.json: EU27 plus Vereinigtes Königreich, Schweiz, Norwegen, Island,
# Liechtenstein. Diese Volkswirtschaften sind eng mit dem EU-Binnenmarkt verflochten.
EUROPA = {
    'AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR', 'HU', 'IE', 'IT', 'LV', 'LT', 'LU', 'MT',
    'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE', 'GB', 'CH', 'NO', 'IS', 'LI',
}


def reihe_fuer(tid: str, region: str, land: str | None) -> str | None:
    """Welche Reihe für einen Treiber gilt: die eigene, der Zwilling des Landes oder keine (None, bleibt offen)."""
    if tid not in REGIONAL_EU or region == 'europa':
        return tid
    return (ZWILLING.get(land or '') or {}).get(tid)


def eigene_investition(tid: str, listing: str, isin: str | None) -> bool:
    """Zahlt die Firma die Investitionen der Reihe ki_capex selbst?"""
    return tid == 'ki_capex' and (listing in KI_CAPEX_ZAHLER or isin in KI_CAPEX_ZAHLER.values())


def notierung(t: dict) -> str:
    """Schlüssel der Monatskurse: wie im Risikolauf (export-risk.ts) listing_symbol, sonst Ticker, in Großbuchstaben."""
    return str(t.get('listing_symbol') or t.get('ticker') or '').strip().upper()


def _monat_plus(m: str, n: int) -> str:
    j, mo = (int(x) for x in m.split('-'))
    k = j * 12 + mo - 1 + n
    return f'{k // 12:04d}-{k % 12 + 1:02d}'


# ---------------------------------------------------------------- Eingaben prüfen

# Pence sind eine Einheit des Pfunds, keine andere Notierung (wie qa-checks.ts waehrungsCode). Für Renditen ist der
# Faktor 100 ohne Wirkung; deshalb gelten GBX/GBp-Kurse für GBP-Titel als gleiche Währung.
WAEHRUNGSEINHEIT = {'GBX': 'GBP', 'GBp': 'GBP'}


def basiswaehrung(c) -> str | None:
    return WAEHRUNGSEINHEIT.get(c, c) if c else None


def monatsreihe_pruefen(r: dict, ticker: str, waehrung: str | None, now: dt.datetime) -> str | None:
    if r.get('schema') != 1 or r.get('methode') != MONATSKURSE_METHODE:
        return 'Monatskurse mit unbekanntem Schema oder Methode'
    if r.get('inputSymbol') != ticker:
        return 'Monatskurse gehören zu einer anderen Notierung'
    if r.get('adjustment') != 'total_return':
        return 'Monatskurse nicht dividendenbereinigt'
    if not waehrung or basiswaehrung(r.get('currency')) != basiswaehrung(waehrung):
        return f'Währungskonflikt: Kurse in {r.get("currency")}, Titel in {waehrung}'
    try:
        abruf = dt.datetime.fromisoformat(str(r.get('retrievedAt')).replace('Z', '+00:00'))
    except ValueError:
        return 'Abrufzeit der Monatskurse fehlt'
    if (now - abruf).days > MONATSKURSE_MAX_ALTER_TAGE:
        return f'Monatskurse älter als {MONATSKURSE_MAX_ALTER_TAGE} Tage'
    laufend = now.strftime('%Y-%m')
    monate = [p[0] for p in r.get('punkte') or []]
    if monate != sorted(set(monate)) or any(not re.fullmatch(r'\d{4}-\d{2}', m) or m >= laufend for m in monate):
        return 'Monate nicht aufsteigend oder nicht abgeschlossen'
    if any(not isinstance(p[2], (int, float)) or not math.isfinite(p[2]) or p[2] <= 0 for p in r['punkte']):
        return 'Schlusskurs fehlt oder ist nicht positiv'
    return None


def renditen(punkte: list) -> dict[str, float]:
    """Log-Rendite je Monat; nur zwischen direkt aufeinanderfolgenden Monaten."""
    aus = {}
    for (m0, _, k0), (m1, _, k1) in zip(punkte, punkte[1:]):
        if _monat_plus(m0, 1) == m1:
            aus[m1] = math.log(k1 / k0)
    return aus


def aenderungen(reihe: dict) -> dict[str, float]:
    """Änderung je Periode: Differenz bei Zinsen, Salden und Raten, sonst Log-Änderung."""
    punkte = reihe['punkte']
    differenz = reihe['id'] in DIFFERENZ
    aus = {}
    schritt = (lambda p: _monat_plus(p, 1)) if reihe['takt'] == 'monatlich' else (lambda p: str(int(p) + 1))
    for (p0, v0), (p1, v1) in zip(punkte, punkte[1:]):
        if schritt(p0) != p1:
            continue
        if differenz:
            aus[p1] = v1 - v0
        elif v0 > 0 and v1 > 0:
            aus[p1] = math.log(v1 / v0)
    return aus


def archiv_laden(d: dict | None) -> dict:
    """Archiv beim Lesen prüfen; ein ungültiges Archiv wird verworfen, nicht repariert."""
    if not d or d.get('schema') != 1 or d.get('methode') != ARCHIV_METHODE:
        return {}
    aus = {}
    for tk, e in (d.get('reihen') or {}).items():
        r = e.get('renditen') or []
        monate = [x[0] for x in r]
        if (e.get('inputSymbol') != tk or not e.get('currency') or monate != sorted(set(monate))
                or any(not re.fullmatch(r'\d{4}-\d{2}', str(m)) for m in monate)
                or any(not isinstance(v, (int, float)) or not math.isfinite(v) or abs(v) > 3 for _, v in r)):
            continue
        aus[tk] = e
    return aus


def archiv_fortschreiben(alt: dict | None, neu: dict[str, float], tk: str, waehrung: str,
                         jetzt: str) -> tuple[dict, str]:
    """Verbindet archivierte Monatsrenditen mit dem neuen Abruf. Rückgabe: Eintrag und Status.

    Neu gewinnt immer. Ältere Monate aus dem Archiv kommen nur dazu, wenn Notierung und Währung gleich sind und
    mindestens 12 gemeinsame Monate übereinstimmen; sonst beginnt das Archiv mit dem neuen Abruf neu.
    """
    frisch = {'inputSymbol': tk, 'currency': waehrung, 'archiviert_seit': jetzt, 'aktualisiert': jetzt,
              'renditen': [[m, round(neu[m], 10)] for m in sorted(neu)][-ARCHIV_MAX:]}
    if not alt:
        return frisch, 'neu'
    if alt.get('inputSymbol') != tk or alt.get('currency') != waehrung:
        return frisch, 'identitaet_neu'
    altw = dict(map(tuple, alt['renditen']))
    gemeinsam = [m for m in neu if m in altw]
    if len(gemeinsam) < ARCHIV_MIN_UEBERLAPPUNG:
        return frisch, 'ueberlappung_zu_kurz'
    if any(abs(altw[m] - neu[m]) > ARCHIV_TOLERANZ for m in gemeinsam):
        return frisch, 'widerspruch'
    zusammen = {**{m: v for m, v in altw.items() if m < min(neu)}, **neu}
    monate = sorted(zusammen)[-ARCHIV_MAX:]
    return {'inputSymbol': tk, 'currency': waehrung, 'archiviert_seit': alt.get('archiviert_seit') or jetzt,
            'aktualisiert': jetzt, 'renditen': [[m, round(zusammen[m], 10)] for m in monate]}, 'fortgeschrieben'


def reihen_pruefen(d: dict, now: dt.datetime) -> str | None:
    if d.get('schema') != 1 or d.get('methode') != REIHEN_METHODE:
        return 'Wirtschaftsreihen mit unbekanntem Schema oder Methode'
    try:
        erzeugt = dt.datetime.fromisoformat(d['generatedAt'])
    except (KeyError, ValueError):
        return 'Erzeugungszeit der Wirtschaftsreihen fehlt'
    if (now - erzeugt).total_seconds() > REIHEN_MAX_ALTER_STUNDEN * 3600:
        return f'Wirtschaftsreihen älter als {REIHEN_MAX_ALTER_STUNDEN} Stunden'
    return None


def branchen_pruefen(b: dict, heute: dt.date) -> str | None:
    if b.get('method') != BRANCHEN_METHODE or b.get('status') != 'geprueft':
        return 'Branchenzuordnung nicht geprüft'
    try:
        bis = dt.date.fromisoformat(b['review_expires'])
        am = dt.date.fromisoformat(b['reviewed_on'])
    except (KeyError, ValueError):
        return 'Prüfdatum der Branchenzuordnung fehlt'
    if am > heute:
        return 'Prüfdatum der Branchenzuordnung liegt in der Zukunft'
    if bis < heute:
        return f'Prüfung der Branchenzuordnung abgelaufen am {bis.isoformat()}'
    return None


# ---------------------------------------------------------------- Rechnen

def _loesen(a: list[list[float]], b: list[float]) -> list[float] | None:
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for k in range(n):
        p = max(range(k, n), key=lambda i: abs(m[i][k]))
        if abs(m[p][k]) < 1e-12:
            return None
        m[k], m[p] = m[p], m[k]
        for i in range(n):
            if i != k:
                f = m[i][k] / m[k][k]
                m[i] = [x - f * y for x, y in zip(m[i], m[k])]
    return [m[i][n] / m[i][i] for i in range(n)]


def kq(y: list[float], x: list[list[float]]) -> dict | None:
    """Kleinste Quadrate mit Konstante. Gibt Koeffizienten und klassische t-Werte zurück, oder None bei Singularität."""
    n, k = len(y), len(x[0]) + 1
    z = [[1.0] + row for row in x]
    xtx = [[sum(z[t][i] * z[t][j] for t in range(n)) for j in range(k)] for i in range(k)]
    xty = [sum(z[t][i] * y[t] for t in range(n)) for i in range(k)]
    b = _loesen(xtx, xty)
    if b is None or n <= k:
        return None
    res = [y[t] - sum(b[i] * z[t][i] for i in range(k)) for t in range(n)]
    s2 = sum(r * r for r in res) / (n - k)
    t_werte = []
    for i in range(k):
        e = [1.0 if j == i else 0.0 for j in range(k)]
        spalte = _loesen(xtx, e)
        if spalte is None or spalte[i] <= 0 or s2 <= 0:
            return None
        t_werte.append(b[i] / math.sqrt(s2 * spalte[i]))
    return {'b': b, 't': t_werte, 'n': n, 'df': n - k}


def marktrenditen(alle: dict[str, dict[str, float]]) -> tuple[dict[str, float], dict[str, int]]:
    summe: dict[str, float] = {}
    anzahl: dict[str, int] = {}
    for r in alle.values():
        for m, v in r.items():
            summe[m] = summe.get(m, 0.0) + v
            anzahl[m] = anzahl.get(m, 0) + 1
    return summe, anzahl


def messen(y: dict[str, float], markt: dict[str, float], treiber: dict[str, dict[str, float]]) -> dict:
    """Regression der Monatsrendite auf Markt und Treiber; Test der Richtung in den letzten 12 Monaten.

    Ergebnis je Treiber: beta, t, Vorzeichen im Test und Status. Der Markt dient nur als Kontrolle.
    """
    namen = list(treiber)
    monate = sorted(m for m in y if m in markt and all(m in treiber[n] for n in namen))
    if len(monate) < SCHAETZ_MIN + TEST_MONATE:
        return {'status': 'offen', 'grund': f'Nur {len(monate)} gemeinsame Monate, mindestens '
                                            f'{SCHAETZ_MIN + TEST_MONATE} nötig ({SCHAETZ_MIN} Schätzung + '
                                            f'{TEST_MONATE} Test)'}
    test = monate[-TEST_MONATE:]
    schaetz = monate[:-TEST_MONATE][-SCHAETZ_MAX:]
    zeile = lambda m: [markt[m]] + [treiber[n][m] for n in namen]  # noqa: E731
    erg = kq([y[m] for m in schaetz], [zeile(m) for m in schaetz])
    if erg is None:
        return {'status': 'offen', 'grund': 'Regression nicht lösbar (Reihen linear abhängig oder ohne Streuung)'}
    b = erg['b']
    je = {}
    for i, n in enumerate(namen, start=2):
        # Partielle Prüfung im Test: Rendite ohne die übrigen geschätzten Anteile gegen die Änderung dieses Treibers.
        rest = [y[m] - b[0] - sum(b[j] * zeile(m)[j - 1] for j in range(1, len(b)) if j != i) for m in test]
        xs = [treiber[n][m] for m in test]
        mx, mr = sum(xs) / len(xs), sum(rest) / len(rest)
        kov = sum((a - mx) * (c - mr) for a, c in zip(xs, rest))
        gleich = kov != 0 and (kov > 0) == (b[i] > 0)
        belastbar = abs(erg['t'][i]) >= T_MIN and gleich
        if belastbar:
            grund = None
        elif abs(erg['t'][i]) < T_MIN:
            grund = f't-Wert {erg["t"][i]:.2f} unter {T_MIN:g}'
        else:
            grund = 'Richtung hält im Test der letzten 12 Monate nicht'
        je[n] = {'beta': round(b[i], 6), 't': round(erg['t'][i], 3), 'test_gleiche_richtung': gleich,
                 'status': 'belastbar' if belastbar else 'nicht_belastbar', **({'grund': grund} if grund else {}),
                 'richtung_gemessen': ('+' if b[i] > 0 else '−') if belastbar else None}
    return {'status': 'ok', 'schaetz_monate': len(schaetz), 'test_monate': len(test),
            'schaetz_von': schaetz[0], 'schaetz_bis': schaetz[-1], 'test_bis': test[-1],
            'beta_markt': round(b[1], 4), 't_markt': round(erg['t'][1], 3), 'df': erg['df'], 'treiber': je}


def dynamik(reihe: dict) -> dict:
    """Richtung eines Treibers: letzte 3 gegen die 12 Monate davor (Jahresreihe: letztes Jahr gegen Vorjahr),
    als z-Wert gegen die bisherigen Werte derselben Kennzahl."""
    punkte = reihe['punkte']
    werte = [v for _, v in punkte]
    differenz = reihe['id'] in DIFFERENZ
    if reihe['takt'] == 'jaehrlich':
        kennz = []
        for i in range(1, len(werte)):
            a, b = werte[i - 1], werte[i]
            kennz.append(b - a if differenz else (math.log(b / a) if a > 0 and b > 0 else None))
    else:
        perioden = [p for p, _ in punkte]
        kennz = []
        for i in range(SIGNAL_KURZ + SIGNAL_LANG - 1, len(werte)):
            # Nur zusammenhängende Monate
            if _monat_plus(perioden[i - SIGNAL_KURZ - SIGNAL_LANG + 1], SIGNAL_KURZ + SIGNAL_LANG - 1) != perioden[i]:
                kennz.append(None)
                continue
            kurz = werte[i - SIGNAL_KURZ + 1:i + 1]
            lang = werte[i - SIGNAL_KURZ - SIGNAL_LANG + 1:i - SIGNAL_KURZ + 1]
            mk, ml = sum(kurz) / len(kurz), sum(lang) / len(lang)
            kennz.append(mk - ml if differenz else (math.log(mk / ml) if mk > 0 and ml > 0 else None))
    if not kennz or kennz[-1] is None:
        return {'status': 'offen', 'grund': 'Zu wenige zusammenhängende Werte für das Richtungssignal'}
    jetzt, hist = kennz[-1], [k for k in kennz[:-1] if k is not None]
    if len(hist) < SIGNAL_MIN_HISTORIE[reihe['takt']]:
        return {'status': 'offen', 'grund': f'Nur {len(hist)} frühere Werte, mindestens '
                                            f'{SIGNAL_MIN_HISTORIE[reihe["takt"]]} nötig'}
    mittel = sum(hist) / len(hist)
    sd = math.sqrt(sum((h - mittel) ** 2 for h in hist) / (len(hist) - 1))
    if sd <= 0:
        return {'status': 'offen', 'grund': 'Keine Streuung in der Historie'}
    z = (jetzt - mittel) / sd
    richtung = 'steigt' if z > SIGNAL_Z else ('faellt' if z < -SIGNAL_Z else 'gleich')
    return {'status': 'ok', 'periode': punkte[-1][0], 'kennzahl': round(jetzt, 6), 'mittel': round(mittel, 6),
            'sd': round(sd, 6), 'z': round(z, 3), 'richtung': richtung, 'historie': len(hist)}


def signal(dyn: dict, richtung_abh: str | None) -> str | None:
    if dyn.get('status') != 'ok' or richtung_abh not in ('+', '−'):
        return None
    if dyn['richtung'] == 'gleich':
        return 'gleich'
    rueckenwind = (dyn['richtung'] == 'steigt') == (richtung_abh == '+')
    return 'mehr' if rueckenwind else 'weniger'


# ---------------------------------------------------------------- Zusammenbauen

def bauen(daten: Path, wirtschaft: Path, now: dt.datetime | None = None, archiv: dict | None = None,
          archiv_aus: dict | None = None) -> dict:
    """archiv: geladenes Archiv (archiv_laden); archiv_aus: wird mit dem fortgeschriebenen Archiv gefüllt."""
    now = now or dt.datetime.now(dt.timezone.utc)
    lade = lambda p: json.loads(p.read_text(encoding='utf-8'))  # noqa: E731
    universum = lade(daten / 'cf_universum.json')
    kurse = lade(daten / 'cf_monatskurse.json')
    reihen_datei = lade(daten / 'cf_wirtschaft_reihen.json')
    branchen = lade(wirtschaft / 'branchen_treiber.json')

    global_grund = reihen_pruefen(reihen_datei, now)
    branchen_grund = branchen_pruefen(branchen, now.date())
    if kurse.get('methode') != MONATSKURSE_METHODE or kurse.get('scoreContribution') != 0:
        global_grund = global_grund or 'Monatskurse mit unbekannter Methode'
    reihen = {k: v for k, v in (reihen_datei.get('reihen') or {}).items() if v.get('status') == 'ok'}

    zwillinge = {rid for z in ZWILLING.values() for rid in z.values()}
    dyn = {k: dynamik(v) for k, v in reihen.items() if v.get('treiber') or k in zwillinge}
    aend = {k: aenderungen(v) for k, v in reihen.items() if v['takt'] == 'monatlich'}

    # Renditen aller geprüften Titel; Grundlage für Markt und Messung
    titel = universum.get('kandidaten') or []
    rend: dict[str, dict[str, float]] = {}
    aus_archiv: dict[str, int] = {}
    archiv = archiv or {}
    archiv_neu: dict[str, dict] = {}
    archiv_status: dict[str, int] = {}
    jetzt = now.isoformat(timespec='seconds')
    pruef: dict[str, str | None] = {}
    for t in titel:
        tk = notierung(t)
        r = (kurse.get('reihen') or {}).get(tk)
        if r is None:
            pruef[tk] = 'Monatskurse fehlen (Kurshistorie noch nicht neu abgerufen)'
            if tk in archiv:
                archiv_neu[tk] = archiv[tk]  # unverändert behalten, aber ohne aktuelle Reihe nicht messen
            continue
        grund = monatsreihe_pruefen(r, tk, t.get('currency'), now)
        pruef[tk] = grund
        if grund is None:
            neu = renditen(r['punkte'])
            eintrag_a, st = archiv_fortschreiben(archiv.get(tk), neu, tk, t.get('currency'), jetzt)
            archiv_neu[tk] = eintrag_a
            archiv_status[st] = archiv_status.get(st, 0) + 1
            rend[tk] = dict(map(tuple, eintrag_a['renditen']))
            aus_archiv[tk] = sum(1 for m in rend[tk] if m not in neu)
        elif tk in archiv:
            archiv_neu[tk] = archiv[tk]
    summe, anzahl = marktrenditen(rend)

    aus: dict[str, dict] = {}
    zaehl = {'titel': len(titel), 'mit_treiber': 0, 'gemessen': 0, 'belastbar': 0, 'signale': 0,
             'archiv': archiv_status}
    if archiv_aus is not None:
        archiv_aus.update({'schema': 1, 'methode': ARCHIV_METHODE, 'generatedAt': jetzt, 'scoreContribution': 0,
                           'hinweis': 'Abgeschlossene Monatsrenditen (Log, dividendenbereinigt) je Notierung, '
                                      'fortgeschrieben über die 5 Jahre des ROIC-Abrufs hinaus (P38).',
                           'regeln': {'max_monate': ARCHIV_MAX, 'toleranz': ARCHIV_TOLERANZ,
                                      'min_ueberlappung': ARCHIV_MIN_UEBERLAPPUNG},
                           'reihen': archiv_neu})
    for t in titel:
        tk = notierung(t)
        branche = t.get('industry')
        region = 'europa' if t.get('country') in EUROPA else ('offen' if not t.get('country') else 'ausserhalb')
        eintrag = {'ticker': t.get('ticker'),
                   'inputIdentity': {'listing_symbol': tk, 'currency': t.get('currency'), 'isin': t.get('isin')},
                   'branche': branche, 'land': t.get('country'), 'region': region, 'treiber': []}
        aus[t.get('ticker')] = eintrag
        if branchen_grund or global_grund:
            eintrag.update(status='offen', grund=branchen_grund or global_grund)
            continue
        zuordnung = (branchen.get('branchen') or {}).get(branche)
        if not zuordnung or not zuordnung.get('treiber'):
            eintrag.update(status='offen', grund=(zuordnung or {}).get('offen') or 'Branche ohne Treiberzuordnung')
            continue
        zaehl['mit_treiber'] += 1

        nutzbar, offen = {}, {}
        reihe_von = {z['treiber']: reihe_fuer(z['treiber'], region, t.get('country')) for z in zuordnung['treiber']}
        for z in zuordnung['treiber']:
            tid = z['treiber']
            rid = reihe_von[tid]
            if rid is None:
                offen[tid] = 'Treiber beschreibt Europa, Titel außerhalb Europas; keine Ersatzreihe'
            elif rid not in reihen:
                offen[tid] = ((ZWILLING_TEXT[t.get('country')] if rid != tid else 'Treiberreihe offen: ')
                              + str(((reihen_datei.get('reihen') or {}).get(rid) or {}).get('grund') or 'fehlt'))
            elif reihen[rid]['takt'] != 'monatlich':
                offen[tid] = 'Jahresreihe, in der Monatsmessung nicht nutzbar'
            else:
                nutzbar[rid] = aend[rid]
        kontrolle = {}
        if DOLLAR in aend and DOLLAR not in nutzbar:
            kontrolle[DOLLAR] = aend[DOLLAR]
        messung = None
        if tk not in rend:
            messung = {'status': 'offen', 'grund': pruef.get(tk) or 'Monatskurse fehlen'}
        elif not nutzbar:
            messung = {'status': 'offen', 'grund': 'Kein Treiber mit Monatsreihe für diesen Titel'}
        else:
            y = rend[tk]
            markt = {m: (summe[m] - y.get(m, 0.0)) / (anzahl[m] - (1 if m in y else 0))
                     for m in summe if anzahl[m] - (1 if m in y else 0) >= MARKT_MIN_TITEL}
            regr = {**nutzbar, **kontrolle}
            if len(regr) + 1 > MAX_REGRESSOREN:
                messung = {'status': 'offen', 'grund': f'Mehr als {MAX_REGRESSOREN} Reihen; Zuordnung prüfen'}
            else:
                messung = messen(y, markt, regr)
        eintrag['messung'] = {k: v for k, v in messung.items() if k != 'treiber'}
        if messung.get('status') == 'ok' and aus_archiv.get(tk):
            eintrag['messung']['archiv_monate'] = aus_archiv[tk]
        if messung.get('status') == 'ok':
            zaehl['gemessen'] += 1
            if DOLLAR in kontrolle:
                eintrag['messung']['dollar'] = messung['treiber'][DOLLAR]

        for z in zuordnung['treiber']:
            tid = z['treiber']
            rid = reihe_von[tid]
            m = (messung.get('treiber') or {}).get(rid) if messung.get('status') == 'ok' and rid else None
            gemessen = (m or {}).get('richtung_gemessen')
            eigen = eigene_investition(tid, tk, t.get('isin'))
            richtung = None if eigen else gemessen or z.get('richtung')
            d = (dyn.get(rid) if rid else None) or {'status': 'offen', 'grund': offen.get(tid) or 'Treiberreihe offen'}
            if rid is None:
                d = {'status': 'offen', 'grund': offen[tid]}
            sig = signal(d, richtung)
            if m and m['status'] == 'belastbar':
                zaehl['belastbar'] += 1
            if sig:
                zaehl['signale'] += 1
            eintrag['treiber'].append({
                'treiber': tid, 'reihe': rid,
                **({'reihe_region': ZWILLING_REGION[t.get('country')]} if rid and rid != tid else {}),
                'richtung_branche': None if eigen else z.get('richtung'),
                **({'eigene_investition': True} if eigen else {}),
                'messung': m or {'status': 'offen', 'grund': offen.get(tid) or messung.get('grund')},
                'widerspruch_zur_branche': bool(gemessen and gemessen != z.get('richtung')),
                'richtung_quelle': 'messung' if gemessen else 'branche',
                'dynamik': {k: d.get(k) for k in ('status', 'richtung', 'z', 'periode', 'grund') if d.get(k) is not None},
                'richtungssignal': sig,
            })
        # Dollar als eigene Zeile (P55): je Firma gemessen, ohne Branchenannahme. Richtung nur bei belastbarer Messung.
        dm = eintrag['messung'].get('dollar')
        if dm:
            d = dyn.get(DOLLAR) or {'status': 'offen', 'grund': 'Dollarreihe ohne Treiberrichtung'}
            eintrag['dollar'] = {
                'treiber': DOLLAR, 'reihe': DOLLAR, 'richtung_branche': None, 'messung': dm,
                'widerspruch_zur_branche': False,
                'richtung_quelle': 'messung' if dm['richtung_gemessen'] else 'branche',
                'dynamik': {k: d.get(k) for k in ('status', 'richtung', 'z', 'periode', 'grund') if d.get(k) is not None},
                'richtungssignal': signal(d, dm['richtung_gemessen'])}
        eintrag['status'] = 'ok' if any(x['richtungssignal'] for x in eintrag['treiber']) else 'offen'
        if eintrag['status'] == 'offen':
            eintrag['grund'] = 'Kein Treiber mit nutzbarer Richtung'

    quelle_sha = hashlib.sha256(json.dumps(reihen_datei, sort_keys=True).encode()).hexdigest()
    return {
        'schema': SCHEMA, 'methode': METHODE, 'generatedAt': now.isoformat(timespec='seconds'),
        'scoreContribution': 0,
        'hinweis': 'Kontext (P38). Gemessene Abhängigkeit und Richtung der Branchentreiber; kein Kauf- oder '
                   'Verkaufssignal, fließt nicht in Fair Value, 12-Monats-Ziel oder Score ein.',
        'regeln': {'test_monate': TEST_MONATE, 'schaetz_min': SCHAETZ_MIN, 'schaetz_max': SCHAETZ_MAX,
                   't_min': T_MIN, 'markt_min_titel': MARKT_MIN_TITEL, 'signal_kurz': SIGNAL_KURZ,
                   'signal_lang': SIGNAL_LANG, 'signal_z': SIGNAL_Z},
        'eingaben': {'monatskurse': kurse.get('generatedAt'), 'reihen': reihen_datei.get('generatedAt'),
                     'reihen_sha256': quelle_sha, 'branchen_reviewed_on': branchen.get('reviewed_on'),
                     'branchen_review_expires': branchen.get('review_expires'),
                     'universum': universum.get('stand')},
        'anzahl': zaehl,
        'treiber_dynamik': dyn,
        'titel': aus,
    }


def main(argv: list[str]) -> int:
    daten = Path(argv[0] if argv else 'value_radar/daten')
    wirtschaft = Path(__file__).resolve().parent
    pfad = daten / 'cf_monatsrenditen_archiv.json'
    try:
        archiv = archiv_laden(json.loads(pfad.read_text(encoding='utf-8')))
    except (OSError, ValueError):
        archiv = {}
    archiv_aus: dict = {}
    erg = bauen(daten, wirtschaft, archiv=archiv, archiv_aus=archiv_aus)
    pfad.write_text(json.dumps(archiv_aus, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    (daten / 'cf_wirtschaft_treiber.json').write_text(
        json.dumps(erg, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    a = erg['anzahl']
    print(f'Treiber je Firma: {a["titel"]} Titel, {a["mit_treiber"]} mit Treiber, {a["gemessen"]} gemessen, '
          f'{a["belastbar"]} belastbare Abhängigkeiten, {a["signale"]} Richtungssignale; Archiv {a["archiv"]}')
    for k, d in erg['treiber_dynamik'].items():
        print(f'  {k}: {d.get("richtung") or "offen"} {d.get("z", "")} {d.get("grund", "")}')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
