"""Vergleicht pruefung.js mit einstiegspunkte.py: gleiche Eingaben müssen gleiche Ergebnisse liefern.

Aufruf: python3 -B vergleich.py [protokollordner]. Ohne Ordner nur die festen Fälle; mit Ordner auch Sprecher, Zahlen und
abgeleitete Kandidaten aus jedem Protokoll. Braucht node.
"""
import datetime as dt
import json
import random
import subprocess
import sys
import tempfile
from pathlib import Path

HIER = Path(__file__).resolve().parent
sys.path.insert(0, str(HIER.parent))
import einstiegspunkte as EP  # noqa: E402

JS = """
import fs from 'node:fs'; import vm from 'node:vm';
vm.runInThisContext(fs.readFileSync(process.argv[2], 'utf8'));
const out = JSON.parse(fs.readFileSync(process.argv[3], 'utf8')).map(f => {
  if (f.art === 'zahlen') return EP.zahlen(f.text, f.deutsch);
  if (f.art === 'stand') return EP.stand(f.call, f.heute);
  if (f.art === 'auswahl') return EP.auswaehlen(f.kand, f.urteile);
  if (f.art === 'frage') return [EP.fragePruefung('Ä & Co', f.kand, f.zeilen, 'x'), EP.nachricht('Ä & Co', 't', f.zeilen, 'x')];
  return [[...EP.analysten(EP.bloecke(f.text))].sort(), EP.pruefen(f.antwort, f.text, f.zeilen)];
});
fs.writeFileSync(process.argv[4], JSON.stringify(out));
"""
TEXT = ("Operator: Welcome.\n\nAnna Chef: Revenue grew 12% to $1.03 billion, and we expect Q4 revenue of $1.1 billion to $1.2 billion. Orders reached JPY 3,900,000,000,000 in fiscal 2026.\n\n"
        "Operator: We will now take questions. First question from Bob Bank.\n\nBob Bank: I think margins were down 80 basis points and revenue grew 12% this quarter.\n\n"
        "Anna Chef: The margin was 41.5 percent, in the first quarter of 2027 we anticipate the approval.")
ZEILEN = ['nächstes Quartal (Ende 2026-12-31): Umsatz 1,15 Mrd. USD, Vorjahr 1,00 Mrd. USD, Gewinn je Aktie 0,52 USD']


def punkt(**k):
    return {'art': 'geschaeft', 'titel': 'Umsatz wächst', 'bedingung': 'der Umsatz mindestens 12 % wächst', 'warum': 'Zuletzt waren es 1,03 Mrd. $.',
            'zitat': 'Revenue grew 12% to $1.03 billion, and we expect Q4 revenue', 'zitat_warum': '', **k}


FEST = [punkt(), punkt(bedingung='wenn der Umsatz 13 % wächst.'), punkt(bedingung='Einsteigen, wenn der Umsatz 12 % wächst'), punkt(zitat='Revenue grew 12% to $1.04 billion, and we expect'),
        punkt(zitat='I think margins were down 80 basis points and revenue grew 12%'), punkt(art='x'), punkt(titel=''), punkt(warum='w' * 241), punkt(zitat='Revenue grew 12%'),
        punkt(bedingung='der Umsatz etwa 12 % wächst'), punkt(bedingung='die Marge stabil bleibt'), punkt(warum='Sie ist überbewertet.'), punkt(warum='Das Kursziel zählt.'),
        punkt(bedingung='die Zulassung weiterhin spätestens im ersten Quartal erwartet wird'), punkt(bedingung='die Zulassung weiterhin erwartet wird'),
        punkt(bedingung='der Umsatz laut Analysten mindestens 1,15 Mrd. $ erreicht'), punkt(bedingung='der Auftragseingang 3,9 Billionen Yen erreicht', zitat='Orders reached JPY 3,900,000,000,000 in fiscal 2026', warum='Er zählt.'),
        punkt(warum='Die Marge lag bei 41,5 %.', zitat_warum='The margin was 41.5 percent, in the first quarter'), punkt(warum='Die Marge lag bei 41,5 %.'),
        punkt(warum='Minus 80 Basispunkte.', zitat_warum='I think margins were down 80 basis points and revenue')]


def aus_protokoll(text, z):
    """Kandidaten aus echten Sätzen: unverändert, mit falscher Zahl, mit verändertem Wort, als deutsche Zahl."""
    saetze = [s.strip() for _, t in EP.bloecke(text) for s in t.replace('\n', ' ').split('. ') if 40 < len(s) < 300 and any(c.isdigit() for c in s)]
    out = []
    for s in z.sample(saetze, min(4, len(saetze))):
        n = EP.zahlen(s, False)
        if not n:
            continue
        v, e = n[0]
        einheit = {'T': ' Billionen $', 'G': ' Mrd. $', 'M': ' Mio. $', '%': ' %', 'bp': ' Basispunkte', '': ''}[e]
        for w in (v, v + 1):
            zahl = f'{w:,.10f}'.rstrip('0').rstrip('.').translate(str.maketrans(',.', '.,'))
            out.append(punkt(art=z.choice(EP.ARTEN), bedingung=f'der Wert mindestens {zahl}{einheit} erreicht', zitat=s, warum='Das zählt.'))
        out.append(punkt(art='risiko', bedingung='das Verfahren beendet ist', zitat=s.replace(' the ', ' a ', 1), warum='Das zählt.'))
    return out


def main(ordner):
    z, faelle, soll = random.Random(1), [], []

    def dazu(f, x):
        faelle.append(f)
        soll.append(json.loads(json.dumps(x)))

    def pruef(text, antwort, zeilen):
        dazu({'art': 'pruefen', 'text': text, 'antwort': antwort, 'zeilen': zeilen}, [sorted(EP.analysten(EP.bloecke(text))), EP.pruefen(antwort, text, zeilen)])
    for p in FEST:
        pruef(TEXT, {'punkte': [p]}, ZEILEN)
    pruef(TEXT, {'punkte': FEST}, [])
    pruef(TEXT, {'punkte': [punkt()] * 4}, ZEILEN)
    pruef(TEXT, {}, ZEILEN)
    kand = EP.pruefen({'punkte': [punkt(), punkt(titel='Zwei'), punkt(art='risiko')]}, TEXT, ZEILEN)[0]
    ja = {f: True for f in EP.FRAGEN}
    for urteile in ({}, {'urteile': [{'nr': i, **ja, 'grund': ''} for i in (1, 2, 3)]}, {'urteile': [{'nr': 1, **ja, 'offen': False, 'grund': 'Schon entschieden.'}, {'nr': 2, **ja}, {'nr': 3, **ja, 'belegt': 1}]}):
        dazu({'art': 'auswahl', 'kand': kand, 'urteile': urteile}, EP.auswaehlen(kand, urteile))
    dazu({'art': 'frage', 'kand': kand, 'zeilen': ZEILEN}, [EP.frage_pruefung('Ä & Co', kand, ZEILEN, 'x'), EP.nachricht('Ä & Co', 't', ZEILEN, 'x')])
    for q in (1, 3, 4):
        c = {'datum': '2026-11-03', 'jahr': 2026, 'quartal': q}
        dazu({'art': 'stand', 'call': c, 'heute': '2026-12-31'}, EP.stand(c, dt.date(2026, 12, 31)))
    for f in sorted(Path(ordner).glob('*.json')) if ordner else []:
        text = json.loads(f.read_text(encoding='utf8'))['text'] or ''
        dazu({'art': 'zahlen', 'text': text, 'deutsch': False}, EP.zahlen(text, False))
        pruef(text, {'punkte': aus_protokoll(text, z)}, ZEILEN)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        (d / 'v.mjs').write_text(JS, encoding='utf8')
        (d / 'f.json').write_text(json.dumps(faelle), encoding='utf8')
        subprocess.run(['node', d / 'v.mjs', HIER / 'pruefung.js', d / 'f.json', d / 'o.json'], check=True)
        ist = json.loads((d / 'o.json').read_text(encoding='utf8'))
    schlecht = [i for i, (a, b) in enumerate(zip(ist, soll)) if a != b]
    for i in schlecht[:5]:
        a, b = json.dumps(ist[i], ensure_ascii=False), json.dumps(soll[i], ensure_ascii=False)
        n = next((j for j, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        print(i, faelle[i]['art'], '\n  js', a[max(0, n - 120):n + 200], '\n  py', b[max(0, n - 120):n + 200])
    bestanden = sum(len(s[1][0]) for f, s in zip(faelle, soll) if f['art'] == 'pruefen')
    print(f'{len(faelle)} Fälle, {len(schlecht)} Abweichungen; geprüfte Kandidaten bestanden: {bestanden}')
    return 1 if schlecht else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else None))
