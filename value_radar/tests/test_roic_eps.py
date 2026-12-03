"""Seit 03.12.2026: ROIC-EPS verwässert zuerst, wie die App (src/lib/roic.ts)."""
import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import roic

INC=[{'period_end_date':'2025-12-31','currency':'EUR','eps':5.0,'diluted_eps':4.9,'is_net_income':100.0,'is_sales_revenue_turnover':1000.0},
     {'period_end_date':'2024-12-31','currency':'EUR','eps':4.0,'diluted_eps':3.92,'is_net_income':80.0,'is_sales_revenue_turnover':900.0}]

class VerwaessertZuerst(unittest.TestCase):
    def setUp(self):
        self.orig={k:getattr(roic,k) for k in ('covers','profile','enterprise_value','ratios_profitability','multiples_ok','quote','income_annual')}
        roic.covers=lambda t:True;roic.profile=lambda t:{'company_name':'X','currency':'EUR'};roic.enterprise_value=lambda t:{};roic.ratios_profitability=lambda t:{}
        roic.multiples_ok=lambda t:False;roic.quote=lambda t:None;roic.income_annual=lambda t,limit=2:INC
    def tearDown(self):
        for k,v in self.orig.items():setattr(roic,k,v)
    def test_bundle_light(self):
        out=roic.bundle_light('XETR:X')
        self.assertEqual(out['eps_trailing'],4.9,'verwässert statt unverwässert (5,0)')
        self.assertAlmostEqual(out['earnings_growth'],4.9/3.92-1)
    def test_unverwaessert_nur_als_rueckfall(self):
        roic.income_annual=lambda t,limit=2:[{**INC[0],'diluted_eps':None},{**INC[1],'diluted_eps':None}]
        self.assertEqual(roic.bundle_light('XETR:X')['eps_trailing'],5.0)

if __name__=='__main__':unittest.main()
