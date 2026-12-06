"""Brokerage accounts (one per household). Pure Python; money moves through a `wallet` object supplied by the
game layer (household funds), so this module stays testable.

    wallet.balance() -> int        wallet.withdraw(amount) -> bool        wallet.deposit(amount)
"""
import math

COMMISSION = 4.95
TRADE_LOG_KEEP = 300
VALUE_HISTORY_KEEP = 400


class TradeError(Exception):
    pass


def new_account(household_id):
    return {"hid": household_id, "positions": {}, "orders": [], "trades": [], "watch": [],
            "realized": 0.0, "dividends": 0.0, "fees": 0.0, "value_hist": [], "investors": [],
            "order_seq": 0, "day_trades": {"day": None, "count": 0}}


class Account:
    def __init__(self, state, market):
        self.s = state
        self.m = market

    # ------------------------------------------------------------------ valuation
    def shares(self, tk):
        p = self.s["positions"].get(tk)
        return p["shares"] if p else 0

    def position_value(self, tk):
        return self.shares(tk) * self.m.quote(tk)[0]

    def holdings_value(self):
        return sum(self.position_value(tk) for tk in self.s["positions"])

    def cost_basis(self, tk=None):
        if tk:
            p = self.s["positions"].get(tk)
            return p["cost"] if p else 0.0
        return sum(p["cost"] for p in self.s["positions"].values())

    def unrealized(self, tk=None):
        if tk:
            return self.position_value(tk) - self.cost_basis(tk)
        return self.holdings_value() - self.cost_basis()

    def avg_price(self, tk):
        p = self.s["positions"].get(tk)
        return p["cost"] / p["shares"] if p and p["shares"] else 0.0

    def day_change(self):
        total = 0.0
        for tk, p in self.s["positions"].items():
            st = self.m.info(tk)
            total += p["shares"] * (st["price"] - st["prev_close"])
        return total

    # ------------------------------------------------------------------ trading
    def estimate(self, side, tk, qty):
        """Price, market impact, commission and total for a market order (what the confirm screen shows)."""
        if qty <= 0:
            raise TradeError("Enter a quantity above zero.")
        bid, ask = self.m.quote(tk)
        adv = self.m.avg_daily_volume(tk)
        impact = 0.1 * math.sqrt(qty / adv) * self.m.spread(tk) * 10  # bigger orders move the price against you
        price = ask * (1 + impact) if side == "buy" else bid * (1 - impact)
        price = round(price, 2)
        gross = round(price * qty, 2)
        fee = COMMISSION
        total = gross + fee if side == "buy" else gross - fee
        return {"side": side, "ticker": tk, "qty": qty, "price": price, "gross": gross, "fee": fee,
                "total": round(total, 2), "impact": impact}

    def max_affordable(self, tk, cash):
        _bid, ask = self.m.quote(tk)
        return max(0, int((cash - COMMISSION) // (ask * 1.002)))

    def _check_market(self):
        if self.m.s.get("halted"):
            raise TradeError("Trading is halted after a market-wide crash. Try again at tomorrow's open.")

    def buy(self, tk, qty, wallet, day=None, sim_id=None, reason="market"):
        self._check_market()
        est = self.estimate("buy", tk, qty)
        cost = int(math.ceil(est["total"]))
        if wallet.balance() < cost:
            raise TradeError("Not enough simoleons: this order needs §%s." % format(cost, ","))
        if not wallet.withdraw(cost):
            raise TradeError("The payment didn't go through.")
        p = self.s["positions"].setdefault(tk, {"shares": 0, "cost": 0.0, "opened": day})
        p["shares"] += qty
        p["cost"] += est["gross"] + est["fee"]
        self.s["fees"] += est["fee"]
        return self._log(est, day, sim_id, pnl=None, reason=reason)

    def sell(self, tk, qty, wallet, day=None, sim_id=None, reason="market"):
        self._check_market()
        p = self.s["positions"].get(tk)
        if not p or p["shares"] < qty:
            raise TradeError("You only own %d shares of %s." % (p["shares"] if p else 0, tk))
        est = self.estimate("sell", tk, qty)
        basis = p["cost"] * qty / p["shares"]
        proceeds = est["total"]
        pnl = proceeds - basis
        p["shares"] -= qty
        p["cost"] -= basis
        if p["shares"] == 0:
            del self.s["positions"][tk]
        self.s["realized"] += pnl
        self.s["fees"] += est["fee"]
        wallet.deposit(int(math.floor(proceeds)))
        trade = self._log(est, day, sim_id, pnl=pnl, reason=reason)
        trade["pnl_pct"] = pnl / basis if basis else 0.0
        return trade

    def _log(self, est, day, sim_id, pnl, reason):
        trade = {"day": day, "hour": self.m.s["hour"] % 24 if self.m.s["hour"] is not None else 0,
                 "side": est["side"], "tk": est["ticker"], "qty": est["qty"], "price": est["price"], "fee": est["fee"],
                 "pnl": None if pnl is None else round(pnl, 2), "reason": reason, "sim": sim_id}
        self.s["trades"].insert(0, trade)
        del self.s["trades"][TRADE_LOG_KEEP:]
        if sim_id and sim_id not in self.s["investors"]:
            self.s["investors"].append(sim_id)
        dt = self.s["day_trades"]
        if dt["day"] != day:
            dt["day"], dt["count"] = day, 0
        dt["count"] += 1
        return trade

    # ------------------------------------------------------------------ orders
    def place_order(self, kind, side, tk, qty, limit_price, sim_id=None, day=None):
        """kind: 'limit' (buy at or below / sell at or above) or 'stop' (sell when the bid falls to the price)."""
        if qty <= 0 or limit_price <= 0:
            raise TradeError("Quantity and price must be above zero.")
        if side == "sell" and self.shares(tk) < qty:
            raise TradeError("You only own %d shares of %s." % (self.shares(tk), tk))
        self.s["order_seq"] += 1
        order = {"id": self.s["order_seq"], "kind": kind, "side": side, "tk": tk, "qty": int(qty),
                 "price": round(float(limit_price), 2), "sim": sim_id, "day": day}
        self.s["orders"].append(order)
        return order

    def cancel_order(self, order_id):
        before = len(self.s["orders"])
        self.s["orders"] = [o for o in self.s["orders"] if o["id"] != order_id]
        return len(self.s["orders"]) < before

    def check_orders(self, wallet, day):
        """Called after every market step. Returns (order, trade or error message) for each order that triggered."""
        results = []
        if not self.m.is_open():
            return results
        for order in list(self.s["orders"]):
            bid, ask = self.m.quote(order["tk"])
            hit = ((order["kind"] == "limit" and order["side"] == "buy" and ask <= order["price"]) or
                   (order["kind"] == "limit" and order["side"] == "sell" and bid >= order["price"]) or
                   (order["kind"] == "stop" and order["side"] == "sell" and bid <= order["price"]) or
                   (order["kind"] == "stop" and order["side"] == "buy" and ask >= order["price"]))
            if not hit:
                continue
            self.s["orders"].remove(order)
            try:
                if order["side"] == "buy":
                    trade = self.buy(order["tk"], order["qty"], wallet, day, order["sim"], reason=order["kind"])
                else:
                    qty = min(order["qty"], self.shares(order["tk"]))
                    if qty <= 0:
                        raise TradeError("No shares left to sell.")
                    trade = self.sell(order["tk"], qty, wallet, day, order["sim"], reason=order["kind"])
                results.append((order, trade))
            except TradeError as e:
                results.append((order, str(e)))
        return results

    # ------------------------------------------------------------------ corporate actions
    def on_dividend(self, tk, per_share, wallet):
        n = self.shares(tk)
        if not n:
            return 0
        amount = int(round(n * per_share))
        if amount > 0:
            wallet.deposit(amount)
            self.s["dividends"] += amount
        return amount

    def on_split(self, tk, ratio):
        p = self.s["positions"].get(tk)
        if p:
            p["shares"] *= ratio
        for o in self.s["orders"]:
            if o["tk"] == tk:
                o["qty"] *= ratio
                o["price"] = round(o["price"] / ratio, 2)

    def record_value(self, day):
        hist = self.s["value_hist"]
        value = round(self.holdings_value(), 2)
        if hist and hist[-1][0] == day:
            hist[-1] = [day, value, round(self.cost_basis(), 2)]
        else:
            hist.append([day, value, round(self.cost_basis(), 2)])
        del hist[:-VALUE_HISTORY_KEEP]
