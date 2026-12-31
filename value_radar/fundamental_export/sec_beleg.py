"""Beleg einer SEC-Zahl im Originaldokument suchen (sec_beleg_v1, seit 30.12.2026).

Anlass: Das Geschäftsjahr 2022 von SanDisk steht nur im Registrierungsdokument S-1, nicht in den Unternehmensdaten (companyfacts).
Aus der geprüften Liste jahr_bericht.json: Dokument abrufen (nur www.sec.gov, nur mit SEC_USER_AGENT), Prüfsumme bilden und je Zahl
die Tabellenzeile suchen. Bestanden nur, wenn die Zeile mit der genannten Bezeichnung beginnt und genau die erwarteten Werte in der
erwarteten Reihenfolge der Spalten enthält. Das Werkzeug schreibt keine Daten; die Zahlen trägt ein Mensch oder ein PR ein.
"""
import hashlib
import html
import json
import os
import pathlib
import re
import sys
import urllib.request

LISTE = pathlib.Path(__file__).with_name('jahr_bericht.json')
EPS_LISTE = pathlib.Path(__file__).with_name('eps_bericht.json')   # nur Einträge mit SEC-Dokument und Belegzeilen (P115)
URL = re.compile(r'https://www\.sec\.gov/Archives/edgar/data/\d+/\d{18}/[\w.-]+\.html?')
MAX_BYTES = 40_000_000
ZAHL = re.compile(r'\(?\d{1,3}(?:,\d{3})+\)?|\(?\d+(?:\.\d+)?\)?|[—–]')


def abrufen(url, agent, oeffnen=urllib.request.urlopen):
    if not URL.fullmatch(url):
        raise ValueError('nur Dokumente aus dem SEC-Archiv')
    if not agent:
        raise ValueError('SEC_USER_AGENT fehlt')
    with oeffnen(urllib.request.Request(url, headers={'User-Agent': agent}), timeout=90) as r:
        roh = r.read(MAX_BYTES + 1)
    if len(roh) > MAX_BYTES:
        raise ValueError('Dokument zu groß')
    return roh


def zeilen(roh):
    """Tabellenzeilen als Text, in der Reihenfolge des Dokuments."""
    text = roh.decode('utf-8', 'replace')
    out = []   # „( 468 )“ wird zu „(468)“, sonst ginge das Minus verloren
    for z in re.findall(r'<tr\b.*?</tr>', text, re.S | re.I):
        t = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', z))).strip()
        t = re.sub(r'\(\s*([\d.,]+)\s*\)', r'(\1)', t)
        if t:
            out.append(t)
    return out


def werte(zeile, label):
    """Zahlen hinter der Bezeichnung; Klammern sind negativ, ein Strich ist 0."""
    out = []
    for t in ZAHL.findall(zeile[len(label):]):
        if t in '—–':
            out.append(0.0)
        else:
            v = float(t.strip('()').replace(',', ''))
            out.append(-v if t.startswith('(') else v)
    return out


def suchen(alle, label, erwartet):
    """Fundstellen (Zeilennummern) mit genau diesen Werten; dazu alle Zeilen der Bezeichnung zur Ansicht."""
    treffer, gesehen = [], []
    for i, z in enumerate(alle):
        if z.casefold().startswith(label.casefold()):
            w = werte(z, label)
            gesehen.append((i, z[:200]))
            if w[:len(erwartet)] == [float(x) for x in erwartet]:
                treffer.append(i)
    return treffer, gesehen


def eintraege(pfade=None):
    """Alle Einträge aus jahr_bericht.json; aus eps_bericht.json nur solche mit Dokument aus dem SEC-Archiv."""
    jahr, eps = pfade or (LISTE, EPS_LISTE)
    out = list(json.loads(jahr.read_text(encoding='utf8'))['eintraege'])
    return out + [e for e in json.loads(eps.read_text(encoding='utf8'))['eintraege'] if URL.fullmatch(e.get('source_url') or '')]


def main(agent):
    ok = True
    for e in eintraege():
        roh = abrufen(e['source_url'], agent)
        sha = hashlib.sha256(roh).hexdigest()
        alle = zeilen(roh)
        for m in re.finditer(rb'<(script|noscript|iframe|img)\b[^>]*>', roh, re.I):   # Probe
            if m.group(1).lower() != b'img' or b'akam' in m.group(0):
                print('  PROBE', m.start(), roh[m.start():m.start() + 260])
        print('  PROBE Ende', roh[-500:])
        print('  PROBE Zeilenenden', roh.count(b'\r\n'), roh.count(b'\n'))
        ohne = re.sub(rb'<script\b[^>]*>.*?</script>', b'', roh, flags=re.S | re.I)
        print('  PROBE ohne Skripte', len(ohne), hashlib.sha256(ohne).hexdigest())
        print(f"{e['listing_symbol']} {e['geschaeftsjahr_ende']}: {len(roh)} Bytes, {len(alle)} Tabellenzeilen, sha256 {sha}")
        if e.get('sha256') != sha:
            ok = False
            print('  Prüfsumme weicht ab, hinterlegt:', e.get('sha256'))
        for b in e['belegzeilen']:
            t, g = suchen(alle, b['label'], b['werte'])
            ok &= bool(t)
            print(f"  {'gefunden' if t else 'FEHLT'}: {b['label']} {b['werte']} (Zeilen {t[:5]})")
            for i, z in ([] if t else g[:8]):
                print('     ', i, z)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main(os.getenv('SEC_USER_AGENT', '').strip()))
