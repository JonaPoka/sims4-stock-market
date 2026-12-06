"""Offline checks for trading, orders, dividends and splits.  python37 -I tests/test_portfolio.py"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
from jp_stockmarket.market.engine import Market  # noqa: E402
from jp_stockmarket.market.portfolio import Account, TradeError, new_account  # noqa: E402


class Wallet:
    def __init__(self, cash):
        self.cash = cash

    def balance(self):
        return self.cash

    def withdraw(self, n):
        if n > self.cash:
            return False
        self.cash -= n
        return True

    def deposit(self, n):
        self.cash += n


def main():
    m = Market(seed=3)
    m.advance_to(24 * 8 + 10)            # Monday 10:00, market open
    m.advance_to(24 * 8 + 11)
    assert m.is_open(), "market should be open on Monday 11:00"
    w = Wallet(20000)
    acct = Account(new_account(1), m)
    t = acct.buy("PXF", 10, w, day=8, sim_id=42)
    bid, ask = m.quote("PXF")
    print("bought 10 PXF at", t["price"], "ask", ask, "cash", w.cash)
    assert t["price"] >= ask and w.cash < 20000
    try:
        acct.buy("PXF", 10 ** 6, w, day=8)
        raise AssertionError("should not afford")
    except TradeError as e:
        print("rejected as expected:", e)
    t = acct.sell("PXF", 4, w, day=8, sim_id=42)
    print("sold 4 PXF, pnl %.2f (%.2f%%)" % (t["pnl"], t["pnl_pct"] * 100))
    assert acct.shares("PXF") == 6
    # orders: a limit buy far below and a stop far above must not fire; near-market ones must
    acct.place_order("limit", "buy", "GGF", 5, 0.01, sim_id=42)
    acct.place_order("limit", "buy", "GGF", 5, m.quote("GGF")[1] * 1.5, sim_id=42)
    acct.place_order("stop", "sell", "PXF", 6, m.quote("PXF")[0] * 1.5, sim_id=42)
    fired = acct.check_orders(w, 8)
    print("orders fired:", [(o["kind"], o["side"], o["tk"], r if isinstance(r, str) else r["price"]) for o, r in fired])
    assert len(fired) == 2 and acct.shares("GGF") == 5 and acct.shares("PXF") == 0 and len(acct.s["orders"]) == 1
    # dividends and splits through the engine listeners
    paid = []
    m.listeners.append(lambda ev, **kw: paid.append(acct.on_dividend(kw["ticker"], kw["per_share"], w)) if ev == "dividend" else None)
    m.listeners.append(lambda ev, **kw: acct.on_split(kw["ticker"], kw["ratio"]) if ev == "split" else None)
    m.advance_to(24 * 40)
    print("dividends received:", sum(paid), "account dividends", acct.s["dividends"])
    assert acct.s["dividends"] > 0
    acct.s["positions"]["QTX"] = {"shares": 3, "cost": 100.0, "opened": 8}
    m.stocks["QTX"]["price"] = 2000.0
    before = acct.position_value("QTX")
    m._splits()
    after = acct.position_value("QTX")
    print("split: shares", acct.shares("QTX"), "value %.0f -> %.0f" % (before, after))
    assert acct.shares("QTX") == 9 and abs(after - before) / before < 0.02
    acct.record_value(40)
    print("holdings %.2f, unrealized %.2f, realized %.2f, fees %.2f" % (
        acct.holdings_value(), acct.unrealized(), acct.s["realized"], acct.s["fees"]))
    print("ALL PORTFOLIO TESTS PASSED")


if __name__ == "__main__":
    main()
