"""Auswertung der Schulden-Kandidaten im Leasing-Block (seit 01.12.2026, nur Messung, ändert nichts).

Liest value_radar/daten/fundamentals/*.json und zählt je offenem Leasing-Block, welcher Schulden-Tag allein oder
zusammen mit dem Leasing die Gesamtschulden auf höchstens das halbe Leasing erklärt (dieselbe Schwelle wie
operating_lease.ERKLAER_ANTEIL). Ausgabe auf stdout.
"""
import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'fundamental_export'))
from operating_lease import ERKLAER_ANTEIL  # noqa: E402

ROOT = Path(__file__).resolve().parents[1] / 'daten' / 'fundamentals'


def main():
 zaehler = collections.Counter(); mehrdeutig = collections.Counter(); ohne = 0; beispiele = collections.defaultdict(list)
 for p in sorted(ROOT.glob('*.json')):
  b = (json.loads(p.read_text()) or {}).get('operating_lease')
  if not b or b.get('einordnung') != 'offen' or 'schulden_kandidaten' not in b:
   continue
  ohne += 1
  td = b.get('total_debt'); lw = (b.get('operating_lease_liability') or {}).get('wert')
  for tag, k in b['schulden_kandidaten'].items():
   if k['werte_10k'] > 1:
    mehrdeutig[tag] += 1
   if td and lw and min(abs(td - k['wert']), abs(td - k['wert'] - lw)) <= ERKLAER_ANTEIL * lw:
    zaehler[tag] += 1
    if len(beispiele[tag]) < 5:
     beispiele[tag].append(b.get('end') and p.stem)
 print(f'offene Blöcke mit Diagnose: {ohne}')
 for tag, n in zaehler.most_common():
  print(f'{tag}: erklärt {n}, mehrdeutig {mehrdeutig[tag]}, z. B. {beispiele[tag]}')
 print('mehrdeutig je Tag:', dict(mehrdeutig.most_common()))


if __name__ == '__main__':
 main()
