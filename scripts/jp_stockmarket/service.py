"""Glue between the pure market engine and the running game: clock, saving, money, emotions, notifications."""
import random
import time

import services
import sims4.resources
from protocolbuffers import Consts_pb2

from jp_stockmarket import persistence, world
from jp_stockmarket.market import companies as C
from jp_stockmarket.market.engine import Market, is_trading_day
from jp_stockmarket.market.portfolio import Account, TradeError, new_account
from jp_stockmarket.utils.ids import tuning_id
from jp_stockmarket.utils.log import logger

DEFAULT_SETTINGS = {"pace": "fast", "volatility": 1.0, "notify_daily": True, "notify_news": True,
                    "replace_market_fund": True, "commission": 4.95}
TICK_SECONDS = 1.0
TRAITS = {"hotheaded": 16845, "materialistic": 27913, "ambitious": 16824, "gloomy": 9332}


class Wallet:
    def __init__(self, household):
        self.h = household

    def balance(self):
        return self.h.funds.money

    def withdraw(self, amount):
        return self.h.funds.try_remove(amount, Consts_pb2.FUNDS_INTERACTION_COST, None)

    def deposit(self, amount):
        self.h.funds.add(amount, Consts_pb2.FUNDS_INTERACTION_REWARD, None, count_as_earnings=False)


class StockMarketService:
    def __init__(self):
        self.state = None
        self.market = None
        self._last_tick = 0.0
        self._traveling = False
        self.listeners = []  # UI refresh callbacks: fn(event, **data)

    # ------------------------------------------------------------------ lifecycle
    def on_zone_loaded(self):
        guid = persistence.save_guid()
        now_hour = self._now_hour()
        keep = (self.state is not None and self.state.get("guid") == guid and self._traveling
                and (self.market.s["hour"] or 0) <= now_hour + 1)
        self._traveling = False
        if keep:
            logger.info("travel: keeping market state in memory")
        else:
            snap = None
            try:
                snap = persistence.read_snapshot()
            except Exception:
                logger.exception("could not read snapshot; starting fresh")
            if snap and snap.get("v") == 1:
                self.state = snap
            else:
                seed = abs(hash(guid)) % (1 << 30) if guid else random.randrange(1 << 30)
                self.state = {"v": 1, "guid": guid, "market": None, "accounts": {}, "settings": dict(DEFAULT_SETTINGS)}
                self.state["market"] = Market(seed=seed).s
                logger.info("new market for save {}", guid)
            self.state["guid"] = guid
            for k, v in DEFAULT_SETTINGS.items():
                self.state["settings"].setdefault(k, v)
        self._make_market()
        self.tick(force=True)

    def _make_market(self):
        st = self.state["settings"]
        days = None
        try:
            length = world.season_length_days()
            days = length * 4 if length else None
        except Exception:
            pass
        self.market = Market(state=self.state["market"], days_per_year=days or 28, pace=st["pace"], volatility=st["volatility"])
        self.market.configure(days_per_year=days, pace=st["pace"], volatility=st["volatility"])
        self.state["market"] = self.market.s
        self.market.listeners.append(self._on_market_event)

    def on_save(self):
        if self.state is None:
            return
        try:
            persistence.write_snapshot(self.state)
        except Exception:
            logger.exception("snapshot write failed")

    def on_travel(self):
        self._traveling = True
        self.on_save()

    # ------------------------------------------------------------------ clock
    @staticmethod
    def _now_hour():
        return int(services.time_service().sim_now.absolute_hours())

    def tick(self, force=False):
        if self.market is None:
            return
        now = time.monotonic()
        if not force and now - self._last_tick < TICK_SECONDS:
            return
        self._last_tick = now
        before = self.market.s["hour"]
        hour = self._now_hour()
        if before is not None and hour <= before:
            return
        self.market.advance_to(hour, world=lambda day: world.snapshot(self.market.s, day))
        if before is not None:
            self._run_orders()
        self._emit("tick")

    # ------------------------------------------------------------------ accounts
    def account(self, household_id, create=True):
        accounts = self.state["accounts"]
        key = str(household_id)
        if key not in accounts:
            if not create:
                return None
            accounts[key] = new_account(household_id)
        return Account(accounts[key], self.market)

    def active_account(self):
        hh = services.active_household()
        return self.account(hh.id) if hh else None

    def _household(self, hid):
        return services.household_manager().get(int(hid))

    def trade(self, sim_info, side, tk, qty):
        hh = sim_info.household
        acct = self.account(hh.id)
        wallet = Wallet(hh)
        day = self.market.s["day"]
        if side == "buy":
            t = acct.buy(tk, qty, wallet, day, sim_info.sim_id)
        else:
            t = acct.sell(tk, qty, wallet, day, sim_info.sim_id)
            self._emotion_for_sale(sim_info, t)
        if acct.s["day_trades"]["count"] == 5:
            self._buff(sim_info, "DayTradersRush")
        acct.record_value(day)
        self._emit("trade", trade=t)
        return t

    def _run_orders(self):
        for key in list(self.state["accounts"]):
            hh = self._household(key)
            if hh is None:
                continue
            acct = self.account(key)
            for order, result in acct.check_orders(Wallet(hh), self.market.s["day"]):
                if services.active_household() is not hh:
                    continue
                if isinstance(result, str):
                    self.notify("Order cancelled", "Your %s %s order for %d %s could not be filled: %s" % (
                        order["kind"], order["side"], order["qty"], order["tk"], result))
                else:
                    verb = "Bought" if result["side"] == "buy" else "Sold"
                    pnl = "" if result["pnl"] is None else " (%s%s)" % ("+" if result["pnl"] >= 0 else "-", money(abs(result["pnl"])))
                    self.notify("%s order filled" % order["kind"].title(), "%s %d %s at %s%s." % (
                        verb, result["qty"], result["tk"], money(result["price"]), pnl))
                    sim = services.sim_info_manager().get(order["sim"]) if order.get("sim") else None
                    if sim and result["side"] == "sell":
                        self._emotion_for_sale(sim, result)

    # ------------------------------------------------------------------ market events
    def _on_market_event(self, event, **kw):
        try:
            if event == "dividend":
                for key in list(self.state["accounts"]):
                    hh = self._household(key)
                    if hh is None:
                        continue
                    paid = self.account(key).on_dividend(kw["ticker"], kw["per_share"], Wallet(hh))
                    if paid and hh is services.active_household():
                        self.notify("Dividend received", "%s paid you %s in dividends (%s per share)." % (
                            name_of(kw["ticker"]), money(paid), money(kw["per_share"])))
                        for sim in self._investors(key):
                            self._buff(sim, "DividendDay")
            elif event == "split":
                for key in list(self.state["accounts"]):
                    self.account(key).on_split(kw["ticker"], kw["ratio"])
            elif event == "close":
                self._daily_close()
            elif event == "news" and self.state["settings"]["notify_news"]:
                item = kw["item"]
                acct = self.active_account()
                held = acct and any(acct.shares(tk) for tk in item["tickers"])
                if item["kind"] in ("market", "macro") and abs(item["impact"]) >= 0.03 or held and abs(item["impact"]) >= 0.04:
                    self.notify(item["headline"], item["body"])
                if item["kind"] == "market" and item["impact"] <= -0.08:
                    for key in list(self.state["accounts"]):
                        for sim in self._investors(key):
                            self._buff(sim, "CrashPanic")
        except Exception:
            logger.exception("market event {}", event)

    def _daily_close(self):
        day = self.market.s["day"]
        for key in list(self.state["accounts"]):
            acct = self.account(key)
            if not acct.s["positions"]:
                continue
            value = acct.holdings_value()
            change = acct.day_change()
            acct.record_value(day)
            pct = change / (value - change) if value - change > 0 else 0.0
            hh = self._household(key)
            if hh is services.active_household() and self.state["settings"]["notify_daily"]:
                self.notify("Market closed: portfolio %s%s" % ("+" if change >= 0 else "-", money(abs(change))),
                            "Your investments are worth %s (%+.1f%% today). %s %s at %.0f." % (
                                money(value), pct * 100, C.INDEX_NAME, "rose" if self.market.change("MSXI") >= 0 else "fell",
                                self.market.s["index"]["value"]))
            if pct >= 0.04:
                for sim in self._investors(key):
                    self._buff(sim, "PortfolioSoaring")
            elif pct <= -0.04:
                for sim in self._investors(key):
                    self._buff(sim, "MarketJitters")

    def _investors(self, key):
        acct = self.state["accounts"].get(str(key))
        mgr = services.sim_info_manager()
        sims = [mgr.get(sid) for sid in (acct or {}).get("investors", [])]
        return [s for s in sims if s is not None and s.is_instanced()]

    # ------------------------------------------------------------------ emotions
    def _has_trait(self, sim_info, key):
        trait = services.get_instance_manager(sims4.resources.Types.TRAIT).get(TRAITS[key])
        return bool(trait and sim_info.has_trait(trait))

    def _buff(self, sim_info, key):
        buff = services.get_instance_manager(sims4.resources.Types.BUFF).get(tuning_id("JP_Buff_StockMarket_" + key))
        if buff is None or sim_info is None:
            return
        try:
            sim_info.add_buff_from_op(buff)
        except Exception:
            logger.exception("buff {}", key)

    def _emotion_for_sale(self, sim_info, trade):
        pct = trade.get("pnl_pct", 0.0)
        pnl = trade.get("pnl") or 0.0
        if pct >= 0.25 or pnl >= 10000:
            self._buff(sim_info, "JackpotTrade")
        elif pct >= 0.03 or (pnl > 0 and self._has_trait(sim_info, "materialistic")):
            self._buff(sim_info, "ProfitableTrade")
        elif pct <= -0.03:
            if self._has_trait(sim_info, "hotheaded"):
                self._buff(sim_info, "MarketRage")
            elif pct <= -0.20 or pnl <= -5000 or self._has_trait(sim_info, "gloomy"):
                self._buff(sim_info, "BrutalLoss")
            else:
                self._buff(sim_info, "SmallLoss")

    # ------------------------------------------------------------------ ui helpers
    def notify(self, title, text):
        try:
            from sims4.localization import LocalizationHelperTuning
            from ui.ui_dialog_notification import UiDialogNotification
            sim_info = services.active_sim_info()
            if sim_info is None:
                return
            raw = lambda t: (lambda *_, **__: LocalizationHelperTuning.get_raw_text(t))  # noqa: E731
            UiDialogNotification.TunableFactory().default(sim_info, title=raw(title), text=raw(text)).show_dialog()
        except Exception:
            logger.exception("notify")

    def _emit(self, event, **kw):
        for fn in list(self.listeners):
            try:
                fn(event, **kw)
            except Exception:
                logger.exception("listener")


def money(x):
    return "§" + format(int(round(x)), ",") if abs(x) >= 100 else "§%.2f" % x


def name_of(tk):
    if tk in C.COMPANIES:
        return C.COMPANIES[tk][0]
    return C.FUNDS[tk][0]


svc = StockMarketService()
