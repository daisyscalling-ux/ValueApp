"""Studie KGV-Niveau (29.11.2026): Beobachtungen und Kennzahlen auf einem kleinen Beispiel."""
import json, os, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'studien'))
import kgv_niveau as K


def datei(o, name, jahre):
    (Path(o) / f'{name}.json').write_text(json.dumps({'per_share': {'jahre': [
        {'end': f'{y}-12-31', 'fields': {'eps_diluted': e}, 'kurs': {'schluss': p, 'dividende_je_aktie': dv}} for y, p, e, dv in jahre]}}))


class Studie(unittest.TestCase):
    def test_beobachtungen_und_auswertung(self):
        with tempfile.TemporaryDirectory() as t:
            for i, f in enumerate((1.0, 1.5, 2.0, 2.5)):
                datei(t, f'A{i}', [(2015 + k, 100 * f * (1 + 0.05 * k), 5, 1) for k in range(7)])
            datei(t, 'VERLUST', [(2015 + k, 100, -1, 0) for k in range(7)])
            obs = K.beobachtungen(t)
            self.assertEqual(len(obs), 4 * 2, 'je Titel die Jahre 3 und 4 (drei Vorjahre, zwei Folgejahre); Verlust zählt nicht')
            o = obs[0]; self.assertAlmostEqual(o['r1'], (100 * 1.2 + 1) / (100 * 1.15) - 1)
            a = K.auswerten(obs)
            self.assertEqual(a['n'], 8); self.assertIn('absolut_kgv15', a['rangkorrelation'])
            self.assertEqual(K.spearman([1, 2, 3], [3, 2, 1]), -1.0)


if __name__ == '__main__':
    unittest.main()
