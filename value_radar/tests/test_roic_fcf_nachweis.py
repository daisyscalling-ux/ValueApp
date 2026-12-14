"""fcf_capex_nachweis_v1 in roic.cashflow_reihe (seit 14.12.2026, wie valueapp-cf src/lib/roic.ts)."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import roic  # noqa: E402


class FcfNachweis(unittest.TestCase):
    def test_kion_fcf_gleich_ocf_ohne_investitionen_offen(self):
        self.assertIsNone(roic.fcf_mit_nachweis({"cf_free_cash_flow": 1131.8, "cf_cash_from_oper": 1131.8}))

    def test_innerhalb_0_1_prozent_gilt_als_gleich(self):
        self.assertIsNone(roic.fcf_mit_nachweis({"cf_free_cash_flow": 1000.5, "cf_cash_from_oper": 1000}))

    def test_abweichung_ueber_0_1_prozent_ist_nachweis(self):
        self.assertEqual(roic.fcf_mit_nachweis({"cf_free_cash_flow": 990, "cf_cash_from_oper": 1000}), 990)

    def test_investitionsfeld_auch_null_ist_nachweis(self):
        for k in roic.FCF_CAPEX_FELDER:
            self.assertEqual(roic.fcf_mit_nachweis({"cf_free_cash_flow": 1000, "cf_cash_from_oper": 1000, k: 0}), 1000, k)

    def test_ohne_gemeldeten_fcf_ocf_minus_investitionen(self):
        self.assertEqual(roic.fcf_mit_nachweis({"cf_cash_from_oper": 500, "cf_cap_expenditures": -120}), 380)

    def test_ohne_ocf_und_ohne_investitionen_offen(self):
        self.assertIsNone(roic.fcf_mit_nachweis({"cf_free_cash_flow": 700}))
        self.assertIsNone(roic.fcf_mit_nachweis({}))

    def test_reihe_laesst_jahr_ohne_nachweis_aus(self):
        cf = [{"fiscal_year": 2023, "cf_free_cash_flow": 80, "cf_cash_from_oper": 100, "cf_cap_expenditures": -20},
              {"fiscal_year": 2024, "cf_free_cash_flow": 110, "cf_cash_from_oper": 110},
              {"fiscal_year": 2025, "cf_cash_from_oper": 130, "cf_cap_expenditures": -30}]
        inc = [{"fiscal_year": y, "is_net_income": 50} for y in (2023, 2024, 2025)]
        alt = (roic.cashflow_annual, roic.income_annual)
        roic.cashflow_annual = lambda t, limit=6: cf
        roic.income_annual = lambda t, limit=6: inc
        try:
            r = roic.cashflow_reihe("X")
        finally:
            roic.cashflow_annual, roic.income_annual = alt
        self.assertEqual(r["jahre"], ["2023", "2025"])
        self.assertEqual(r["fcf"], [80, 100])


if __name__ == "__main__":
    unittest.main()
