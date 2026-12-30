"""Only the approved TradingView universe filters and their checkpoint transition."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from universe import FILTER_VERSION, SCREEN_COLUMNS, discover, exclusion, screen_exclusion
from run_daily import TYPES, select_universe


def row(**changes):
    return dict({"description": "Example Corp", "industry": "Software",
                 "type": "stock", "typespecs": ["common"], "country": "United States",
                 "is_primary": True, "close": 2.0, "average_volume_30d_calc": 125000,
                 "market_cap_basic": 10000000, "total_shares_outstanding_fundamental": 5000000}, **changes)


class State:
    def __init__(self, **values):
        self.values = values

    def read(self, name, default):
        return deepcopy(self.values.get(name, default))

    def write(self, name, data):
        self.values[name] = deepcopy(data)


class FilterTest(unittest.TestCase):
    def test_exchange_and_existing_exclusions(self):
        for exchange in ("NASDAQ", "NYSE", "AMEX"):
            self.assertIsNone(exclusion(exchange+":A", row()))
            self.assertIsNone(screen_exclusion(exchange+":A", row()))
        for exchange in ("OTC", "BATS", "CBOE", "NYSEARCA"):
            self.assertIsNotNone(exclusion(exchange+":A", row()))
            self.assertIsNotNone(screen_exclusion(exchange+":A", row()))
        for data in (row(country="Canada"), row(is_primary=False),
                     row(typespecs=["common","adr"]), row(industry="Major Banks")):
            self.assertIsNotNone(exclusion("NASDAQ:A", data))

    def test_inclusive_thresholds(self):
        self.assertIsNone(screen_exclusion("NASDAQ:A", row(close=.5, average_volume_30d_calc=500000)))
        self.assertIn("Price", screen_exclusion("NASDAQ:A",row(close=.499,average_volume_30d_calc=1000000)))
        self.assertIn("dollar volume",screen_exclusion("NASDAQ:A",row(average_volume_30d_calc=124999)))
        self.assertIn("Market cap",screen_exclusion("NASDAQ:A",row(market_cap_basic=9999999)))

    def test_missing_and_invalid_are_not_passes(self):
        for key in ("close","average_volume_30d_calc"):
            for value in (None,"",float("nan"),float("inf"),-1):
                self.assertIsNotNone(screen_exclusion("NYSE:A",row(**{key:value})))
        self.assertIsNotNone(screen_exclusion("NYSE:A",row(market_cap_basic=None,total_shares_outstanding_fundamental=None)))
        self.assertIsNone(screen_exclusion("NYSE:A",row(market_cap_basic=None)))

    def test_discovery_preserves_existing_filters_and_pages(self):
        first={"NASDAQ:GOOD":row(),"OTC:BAD":row(),"NYSE:LOW":row(close=.25)}
        second={"AMEX:GOOD":row(),"NASDAQ:ADR":row(typespecs=["common","adr"]),"NASDAQ:THIN":row(average_volume_30d_calc=1)}
        with patch("universe.request_scan",side_effect=[(6,first),(6,second)]) as scan:
            tickers,reviewed,excluded=discover(lambda *_:None)
        self.assertEqual(tickers,["NASDAQ:GOOD","AMEX:GOOD"])
        self.assertEqual(reviewed,6)
        self.assertEqual(sum(excluded.values()),4)
        self.assertEqual(scan.call_args_list[0].args[0], SCREEN_COLUMNS)
        self.assertEqual(scan.call_args_list[1].kwargs["offset"],3)

    def test_full_legacy_checkpoint_migrates_without_recollection(self):
        stocks={"NASDAQ:KEEP":row(), "OTC:REMOVE":row(), "NYSE:REMOVE":row(average_volume_30d_calc=1)}
        state=State(universe={"tickers":list(stocks),"reviewed":5,"excluded":{"prior":2}},stocks=stocks)
        with patch("run_daily.discover",side_effect=AssertionError("unnecessary discovery")):
            universe, retained=select_universe(state,{"ticker_count":3,"discovery":5})
            self.assertEqual(universe["tickers"],["NASDAQ:KEEP"])
            self.assertEqual(set(retained),{"NASDAQ:KEEP"})
            self.assertEqual(universe["filter_version"],FILTER_VERSION)
            self.assertEqual(sum(universe["excluded"].values()),4)
            self.assertEqual(select_universe(state,None),(universe,retained))

    def test_partial_legacy_checkpoint_rediscovery_preserves_good_stock(self):
        stocks={"NASDAQ:KEEP":row(), "OTC:REMOVE":row(), "NYSE:RESHOT":row(close=.1)}
        state=State(universe={"tickers":[*stocks,"AMEX:MISSING"],"reviewed":4,"excluded":{}},stocks=stocks)
        with patch("run_daily.discover",return_value=(["NASDAQ:KEEP","NYSE:RESHOT","AMEX:MISSING"],4,{"excluded":1})):
            universe,retained=select_universe(state,None)
        self.assertEqual(set(retained),{"NASDAQ:KEEP"})
        self.assertEqual(len(universe["tickers"]),3)

    def test_safety_guard_retained_for_same_filters_and_discovery_loss(self):
        for old in ({"ticker_count":100,"filter_version":FILTER_VERSION},{"ticker_count":100,"discovery":200}):
            with patch("run_daily.discover",return_value=(["NASDAQ:A"],100,{})):
                with self.assertRaisesRegex(RuntimeError,"more than 25 percent"):
                    select_universe(State(),old)

    def test_schema_preserved(self):
        self.assertEqual(len(TYPES),179)


if __name__=="__main__":
    unittest.main()
