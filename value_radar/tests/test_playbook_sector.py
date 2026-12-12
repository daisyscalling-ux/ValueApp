"""Playbook-Zuordnung mit vereinheitlichtem Sektor, Spiegel von classifyPlaybook (valueapp-cf, valuation.ts)."""
import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import valuation


class PlaybookSector(unittest.TestCase):
    def case(self,**f):return valuation.classify_playbook({'revenue_growth':0.05,**f})

    def test_provider_sector_names_are_normalized(self):
        # ROIC/FactSet-Namen wie im Universum (cf_universum.json): 274 Titel "Finance".
        self.assertEqual(self.case(sector='Finance',industry='Major Banks'),'financial')
        self.assertEqual(self.case(sector='Financial Services',industry='Banks - Diversified'),'financial')
        self.assertEqual(self.case(sector='Process industries',industry='Chemicals: Specialty'),'cyclical')
        self.assertEqual(self.case(sector='Non-energy minerals',industry='Other metals/Minerals'),'cyclical')
        self.assertEqual(self.case(sector='Energy minerals',industry='Integrated Oil'),'cyclical')

    def test_unchanged_cases(self):
        self.assertEqual(self.case(sector='Electronic technology',industry='Semiconductors'),'quality')
        self.assertEqual(self.case(sector='Technology services',industry='Packaged Software',revenue_growth=0.30),'inflection')
        # Defensive Sektoren werden nie zyklisch, auch mit Stichwort ("gas")
        self.assertEqual(self.case(sector='Utilities',industry='Gas Distributors'),'quality')
        self.assertEqual(self.case(sector='Consumer non-durables',industry='Food: Specialty/Candy'),'quality')
        self.assertEqual(self.case(sector='Finance',industry='Major Banks',_ist_zyklisch=True),'cyclical')

    def test_payment_networks_are_not_balance_sheet_financials(self):
        self.assertEqual(self.case(ticker='V',sector='Finance',industry='Finance/Rental/Leasing',revenue_growth=0.10),'quality')
        self.assertEqual(self.case(ticker='NYSE:MA',sector='Finance',industry='Miscellaneous Commercial Services',revenue_growth=0.12),'quality')
        # Gleiche Branche, anderer Titel: bleibt Finanzwert
        self.assertEqual(self.case(ticker='AXP',sector='Finance',industry='Finance/Rental/Leasing'),'financial')


class ZyklikRegelV2(unittest.TestCase):
    """zyklik_regel_v2 (12.12.2026, Entscheidung des Nutzers); dieselben Faelle in valueapp-cf tests/data-cyclicality.test.mjs."""
    def case(self,**f):return valuation.classify_playbook({'revenue_growth':0.05,**f})

    def test_branchen_exakt(self):
        for s,i in [('Consumer durables','Motor vehicles'),('Producer manufacturing','Trucks/Construction/Farm machinery'),
                    ('Producer manufacturing','Auto parts: OEM'),('Consumer durables','Automotive aftermarket'),
                    ('Producer manufacturing','Building products'),('Consumer services','Hotels/Resorts/Cruise lines'),
                    ('Transportation','Marine shipping'),('Transportation','Airlines'),('Consumer durables','Homebuilding'),
                    ('Producer manufacturing','Metal fabrication')]:
            self.assertEqual(self.case(sector=s,industry=i),'cyclical',i)
        self.assertEqual(self.case(sector='Consumer services',industry='Publishing: newspapers'),'quality','"paper" traf Zeitungen')
        self.assertEqual(self.case(sector='Utilities',industry='Motor vehicles'),'quality','defensiver Sektor geht vor')
        self.assertEqual(self.case(sector='Consumer durables',industry=' Motor vehicles '),'cyclical')
        self.assertTrue(all(x==x.lower().strip() for x in valuation._CYCLICAL_INDUSTRIES))

    def test_margenregel(self):
        z=lambda m:valuation.zyklisch_aus_margen(m)['zyklisch']
        self.assertTrue(z([0.28,-0.15,0.05,0.30,0.10]))
        self.assertFalse(z([0.012,0.002,0.003,0.001,0.008]),'Mindestausschlag 3 Prozentpunkte')
        self.assertTrue(z([0.10,0.02,0.09,0.01,0.08]))
        self.assertFalse(z([0.36,0.16,0.09,-0.20,-0.34]),'Aufbau aus dem Verlust (Palantir)')
        self.assertEqual(valuation.zyklisch_aus_margen([0.36,0.16,0.09,-0.20,-0.34])['grund'],'Marge steigt stetig aus dem Verlust (Aufbau, kein Zyklus)')
        self.assertTrue(z([-0.01,-0.35,0.03,0.13,0.25]),'Rueckgang in den Verlust bleibt zyklisch (Intel)')
        self.assertTrue(z([0.64,0.28,0.03,-0.38,0.23]),'Micron')
        self.assertFalse(z([0.034,0.037,0.047,0.026,-0.13]),'ein Ausreisserjahr reicht nicht (Lufthansa, robust)')
        self.assertEqual(valuation.margen_trend([0.36,0.16,0.09,-0.20,-0.34]),1.0)
        self.assertFalse(valuation.margen_aufbau([0.20,-0.10,0.15,-0.05,-0.20]))
        self.assertTrue(valuation.margen_aufbau([0.30,0.10,0.15,-0.05,-0.20]))
        self.assertIsNone(valuation.robuster_vk([0.1,0.2,0.3]))
        self.assertFalse(valuation.zyklisch_aus_margen([0.36,0.16,0.09,-0.20,-0.34],0.36)['gipfelverdacht'])



if __name__=='__main__':unittest.main()
