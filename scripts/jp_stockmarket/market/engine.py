"""Market simulation. Pure Python (no game imports) so it can be tested outside the game.

Time: the engine advances in whole sim hours (absolute game hours). Trading is Monday-Friday 9:00-17:00:
eight hourly steps plus an opening gap that prices in everything that happened overnight or at the weekend.
By default one sim year (4 seasons) is one market year; `pace="realistic"` makes one sim day one trading day.

Model per hourly step, for stock i in sector k (log returns):
    r_i = g_i dt                      long-run drift = earnings growth
        + beta_i * m                  market factor: regime drift + fat-tailed shocks scaled by market volatility
        + s_k                         sector factor: shocks + world/seasonal/rate effects
        + e_i                         company shocks + jumps + pending news drift
        + kappa ln(F_i / P_i) dt      pull toward fair value F = EPS x sector P/E (rates, growth, sentiment adjusted)
Market volatility follows a mean-reverting log process that jumps when prices fall (volatility clustering
and the leverage effect). Regimes (bull/normal/bear) switch rarely; crashes push into bear markets.
"""
import math
import random

from . import companies as C
from . import news as N

VERSION = 1
OPEN_HOUR, CLOSE_HOUR = 9, 17
HOURS_PER_DAY = CLOSE_HOUR - OPEN_HOUR
OVERNIGHT_WEIGHT, WEEKEND_WEIGHT = 2.0, 3.0
DAY_WEIGHT = HOURS_PER_DAY + OVERNIGHT_WEIGHT
HOURLY_KEEP = HOURS_PER_DAY * 5 + 1          # one trading week of hourly prices
DAILY_KEEP = 400                             # daily candles kept per stock
NEWS_KEEP = 80

REGIMES = {  # drift per year, volatility target multiplier, P/E sentiment multiplier
    "bull": (0.10, 0.85, 1.08),
    "normal": (0.00, 1.00, 1.00),
    "bear": (-0.18, 1.55, 0.86),
}
REGIME_SWITCH = {  # per market year
    "bull": {"normal": 0.55, "bear": 0.10},
    "normal": {"bull": 0.45, "bear": 0.18},
    "bear": {"normal": 0.90, "bull": 0.05},
}
MARKET_VOL = 0.12
EQUITY_PREMIUM = 0.042
LONG_RUN_GROWTH = 0.04
SECTOR_TYPICAL_GROWTH = 0.08
GROWTH_FADE = 0.12
SECTOR_VOL_SCALE = 0.6
EARNINGS_SURPRISE_SD = 0.035
VOL_REVERSION, VOL_OF_VOL, VOL_LEVERAGE = 6.0, 0.9, -0.65
FAIR_VALUE_PULL = 2.2
JUMPS_PER_YEAR = 1.2
COMPANY_NEWS_PER_DAY = 1.6
SECTOR_NEWS_PER_DAY = 0.25
MARKET_NEWS_PER_YEAR = 1.5
IDIO_VOL_SCALE = 0.72
CB_MEETING_EVERY_DAYS = 14
CIRCUIT_BREAKER = -0.07


def weekday(day):
    """Sims day of week: 0 = Sunday ... 6 = Saturday."""
    return day % 7


def is_trading_day(day):
    return 1 <= weekday(day) <= 5


class Market:
    def __init__(self, state=None, seed=None, days_per_year=28, pace="fast", volatility=1.0):
        self.listeners = []          # callables(event_name, **data): dividends, splits, fills, news...
        if state is not None:
            self.s = state
            self.rng = random.Random()
            self.rng.setstate(self._tuple(state["rng"]))
        else:
            self.s = self._new_state(seed if seed is not None else random.randrange(1 << 30), days_per_year, pace, volatility)
        self.configure(self.s["cfg"]["days_per_year"], self.s["cfg"]["pace"], self.s["cfg"]["volatility"])

    # ------------------------------------------------------------------ setup
    def _new_state(self, seed, days_per_year, pace, volatility):
        self.rng = random.Random(seed)
        s = {"v": VERSION, "seed": seed, "cfg": {"days_per_year": days_per_year, "pace": pace, "volatility": volatility},
             "hour": None, "day": None, "regime": "normal", "vol_x": 0.0,
             "macro": {"rate": 0.035, "rate_expected": 0.035, "inflation": 0.024, "growth": 0.02,
                       "unemployment": 0.05, "next_cb_day": None},
             "sectors": {k: {"world": 0.0, "pending": []} for k in C.SECTORS},
             "market_pending": [], "gap": 0.0, "halted": False, "day_open_index": None,
             "stocks": {}, "funds": {}, "index": {}, "news": [], "news_id": 0, "quarter": None, "earnings": {}}
        for tk, (name, sector, eps, growth, div, beta, vol, shares, _blurb) in C.COMPANIES.items():
            st = {"eps": eps, "g": growth, "g0": growth, "div": div, "beta": beta, "vol": vol, "shares": shares * 1e6,
                  "pending": [], "split": 1.0, "status": "listed"}
            st["price"] = round(self._fair_value_for(s, tk, st) * math.exp(self.rng.gauss(0, 0.08)), 2)
            self._init_bars(st)
            s["stocks"][tk] = st
        s["index"] = {"divisor": self._raw_index(s) / 1000.0, "value": 1000.0}
        s["index"]["hourly"] = [1000.0]
        s["index"]["daily"] = []
        s["funds"] = {
            "MSXI": {"price": 100.0, "div": 0.018, "fee": C.FUNDS["MSXI"][2]},
            "SAFE": {"price": 50.0, "div": s["macro"]["rate"] + 0.01, "fee": C.FUNDS["SAFE"][2]},
            "GOLD": {"price": 180.0, "div": 0.0, "fee": C.FUNDS["GOLD"][2]},
        }
        for f in s["funds"].values():
            self._init_bars(f)
        return s

    @staticmethod
    def _init_bars(st):
        st.update(prev_close=st["price"], o=st["price"], h=st["price"], l=st["price"], vol_today=0.0,
                  hourly=[st["price"]], daily=[])

    def configure(self, days_per_year=None, pace=None, volatility=None):
        cfg = self.s["cfg"]
        if days_per_year:
            cfg["days_per_year"] = max(4, int(days_per_year))
        if pace:
            cfg["pace"] = pace
        if volatility:
            cfg["volatility"] = float(volatility)
        calendar_days = cfg["days_per_year"] if cfg["pace"] == "fast" else 252 * 7 / 5.0
        self.trading_days_per_year = calendar_days * 5 / 7.0
        self.year_weight = self.trading_days_per_year * DAY_WEIGHT
        self.vol_mult = cfg["volatility"]

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _tuple(x):
        return tuple(Market._tuple(i) for i in x) if isinstance(x, list) else x

    def _t(self, df=4):
        """Student-t shock with unit variance (fat tails)."""
        z = self.rng.gauss(0, 1)
        chi = self.rng.gammavariate(df / 2.0, 2.0)
        return z / math.sqrt(chi / df) * math.sqrt((df - 2.0) / df)

    def _fair_value_for(self, s, tk, st):
        sector = C.COMPANIES[tk][1]
        _name, pe, _svol, rate_sens = C.SECTORS[sector]
        regime_pe = REGIMES[s["regime"]][2]
        rate_adj = math.exp(rate_sens * (s["macro"]["rate"] - 0.035) * 6.0)
        # P/E rises with expected growth (relative to the sector's typical company)
        growth_adj = (1.0 + 6.0 * max(-0.1, st["g"] - LONG_RUN_GROWTH)) / (1.0 + 6.0 * max(-0.1, SECTOR_TYPICAL_GROWTH - LONG_RUN_GROWTH))
        return max(0.5, st["eps"] * pe * regime_pe * rate_adj * max(0.3, growth_adj))

    def fair_value(self, tk):
        return self._fair_value_for(self.s, tk, self.s["stocks"][tk])

    def _raw_index(self, s=None):
        s = s or self.s
        return sum(st["price"] * st["shares"] for st in s["stocks"].values() if st["status"] == "listed")

    def _emit(self, event, **data):
        for fn in list(self.listeners):
            fn(event, **data)

    def _add_news(self, headline, body, tickers=(), kind="company", impact=0.0):
        self.s["news_id"] += 1
        item = {"id": self.s["news_id"], "day": self.s["day"], "hour": self.s["hour"] % 24 if self.s["hour"] is not None else 0,
                "headline": headline, "body": body, "tickers": list(tickers), "kind": kind, "impact": round(impact, 4)}
        self.s["news"].insert(0, item)
        del self.s["news"][NEWS_KEEP:]
        self._emit("news", item=item)
        return item

    def _schedule(self, pending, total, immediate_share, hours=None):
        """Book a news impact: part now (or at the next open), the rest spread over the coming trading hours."""
        now = total * immediate_share
        rest = total - now
        hours = hours or self.rng.randint(6, 16)
        if rest:
            pending.append([hours, rest / hours])
        return now

    # ------------------------------------------------------------------ public queries
    @property
    def stocks(self):
        return self.s["stocks"]

    def price(self, tk):
        if tk in self.s["stocks"]:
            return self.s["stocks"][tk]["price"]
        return self.s["funds"][tk]["price"]

    def info(self, tk):
        return self.s["stocks"].get(tk) or self.s["funds"].get(tk)

    def all_tickers(self):
        return [tk for tk, st in self.s["stocks"].items() if st["status"] == "listed"] + list(self.s["funds"])

    def is_open(self):
        h = self.s["hour"]
        return h is not None and is_trading_day(h // 24) and OPEN_HOUR <= h % 24 < CLOSE_HOUR and not self.s["halted"]

    def spread(self, tk):
        """Bid/ask spread as a fraction of price: wider for small companies, panics and after hours."""
        st = self.info(tk)
        mcap = st["price"] * st.get("shares", 5e8)
        base = 0.0006 + 0.003 / max(1.0, (mcap / 1e8) ** 0.35)
        base *= math.exp(self.s["vol_x"]) ** 0.7
        if not self.is_open():
            base *= 3.0
        return min(0.03, base)

    def quote(self, tk):
        p = self.price(tk)
        half = p * self.spread(tk) / 2
        return round(p - half, 2), round(p + half, 2)

    def market_volatility(self):
        """Fear gauge in the style of a VIX: annualised index volatility in percent."""
        return round(100 * MARKET_VOL * math.exp(self.s["vol_x"]) * REGIMES[self.s["regime"]][1] * self.vol_mult, 1)

    def avg_daily_volume(self, tk):
        st = self.info(tk)
        bars = st["daily"][-20:]
        if bars:
            return max(1.0, sum(b[5] for b in bars) / len(bars))
        return st.get("shares", 5e8) * 0.004

    # ------------------------------------------------------------------ time
    def advance_to(self, abs_hour, world=None):
        """Process every whole hour up to abs_hour. world: callable(day) -> dict of world conditions (see world.py)."""
        abs_hour = int(abs_hour)
        if self.s["hour"] is None:
            self.s["hour"] = abs_hour
            self.s["day"] = abs_hour // 24
            self.s["macro"]["next_cb_day"] = self.s["day"] + CB_MEETING_EVERY_DAYS
            self.s["quarter"] = self._quarter_of(self.s["day"])
            self._plan_earnings()
            return 0
        steps = 0
        max_hours = int(self.year_weight / DAY_WEIGHT * 7 / 5 * 24 * 2)  # never simulate more than ~2 market years at once
        if abs_hour - self.s["hour"] > max_hours:
            self.s["hour"] = abs_hour - max_hours
        while self.s["hour"] < abs_hour:
            self.s["hour"] += 1
            h = self.s["hour"]
            day, hod = h // 24, h % 24
            if day != self.s["day"]:
                self._new_calendar_day(day, world)
            trading_hour = is_trading_day(day) and OPEN_HOUR < hod <= CLOSE_HOUR
            # News arrives around the clock (1/24 of a day's worth per hour). During trading hours it is priced
            # in immediately; otherwise it piles up for the next opening gap.
            self._maybe_news(1.0 / 24, off_hours=not trading_hour)
            if is_trading_day(day):
                if hod == OPEN_HOUR:
                    self._open(world)
                if trading_hour and not self.s["halted"]:
                    self._step(1.0)
                    steps += 1
                if hod == CLOSE_HOUR:
                    self._close()
        self.s["rng"] = [list(x) if isinstance(x, tuple) else x for x in self._listify(self.rng.getstate())]
        return steps

    def _listify(self, x):
        return [self._listify(i) for i in x] if isinstance(x, tuple) else x

    def _quarter_of(self, day):
        q_days = max(1, self.s["cfg"]["days_per_year"] // 4) if self.s["cfg"]["pace"] == "fast" else 91
        return day // q_days

    def _new_calendar_day(self, day, world):
        s = self.s
        s["day"] = day
        q = self._quarter_of(day)
        if q != s["quarter"]:
            self._quarter_end()
            s["quarter"] = q
            self._plan_earnings()
        if world is not None:
            try:
                self._apply_world(world(day))
            except Exception:  # world data is best-effort; never stop the market for it
                pass

    # ------------------------------------------------------------------ trading day
    def _open(self, world):
        s = self.s
        s["halted"] = False
        dt_w = (WEEKEND_WEIGHT if weekday(s["day"]) == 1 else OVERNIGHT_WEIGHT)
        # Earnings reported after yesterday's close move the price at today's open.
        self._step(dt_w, opening=True)
        s["day_open_index"] = s["index"]["value"]
        for st in list(s["stocks"].values()) + list(s["funds"].values()):
            st["o"] = st["h"] = st["l"] = st["price"]
            st["vol_today"] = 0.0
        if s["day"] >= (s["macro"]["next_cb_day"] or 0):
            self._central_bank()
        self._emit("open", day=s["day"])

    def _close(self):
        s = self.s
        for tk, st in list(s["stocks"].items()) + list(s["funds"].items()):
            st["daily"].append([s["day"], round(st["o"], 2), round(st["h"], 2), round(st["l"], 2), round(st["price"], 2),
                                int(st["vol_today"])])
            del st["daily"][:-DAILY_KEEP]
            st["prev_close"] = st["price"]
        idx = s["index"]
        idx["daily"].append([s["day"], round(s["day_open_index"] or idx["value"], 2), round(idx.get("h", idx["value"]), 2),
                             round(idx.get("l", idx["value"]), 2), round(idx["value"], 2), 0])
        del idx["daily"][:-DAILY_KEEP]
        idx["h"] = idx["l"] = idx["value"]
        self._earnings_after_close()
        self._splits()
        self._regime_switch()
        s["halted"] = False
        self._emit("close", day=s["day"])

    def _step(self, weight, opening=False):
        """One hourly step (weight 1) or an opening gap (weight 2-3)."""
        s = self.s
        dt = weight / self.year_weight
        sq = math.sqrt(dt)
        regime_drift, regime_vol, _pe = REGIMES[s["regime"]]
        vm = math.exp(s["vol_x"]) * regime_vol * self.vol_mult
        z_m = self._t()
        m = regime_drift * dt + MARKET_VOL * vm * sq * z_m
        m += self._drain(s["market_pending"])
        if opening:
            m += s["gap"]
            s["gap"] = 0.0
        # volatility process: mean reverting, jumps up when the market falls
        z_v = VOL_LEVERAGE * z_m + math.sqrt(1 - VOL_LEVERAGE ** 2) * self.rng.gauss(0, 1)
        s["vol_x"] += -VOL_REVERSION * s["vol_x"] * dt + VOL_OF_VOL * sq * z_v
        s["vol_x"] = max(-0.7, min(1.6, s["vol_x"]))
        sector_moves = {}
        for k, sec in s["sectors"].items():
            _n, _pe, svol, rate_sens = C.SECTORS[k]
            sector_moves[k] = (sec["world"] * dt + SECTOR_VOL_SCALE * svol * (vm ** 0.7) * sq * self._t() * self.vol_mult
                               + self._drain(sec["pending"]))
        for tk, st in s["stocks"].items():
            if st["status"] != "listed":
                continue
            sector = C.COMPANIES[tk][1]
            e = IDIO_VOL_SCALE * st["vol"] * (vm ** 0.5) * sq * self._t() * self.vol_mult
            if self.rng.random() < JUMPS_PER_YEAR * dt:
                e += self.rng.gauss(0, 0.06) * st["vol"] / 0.25
            e += self._drain(st["pending"])
            fv = self._fair_value_for(s, tk, st)
            pull = FAIR_VALUE_PULL * math.log(fv / st["price"]) * dt
            # expected return = risk-free + beta x equity premium (CAPM); growth is already in the price via P/E
            mu = s["macro"]["rate"] + st["beta"] * EQUITY_PREMIUM - st["div"]
            r = mu * dt + st["beta"] * m + sector_moves[sector] + e + pull
            r -= 0.5 * (st["vol"] ** 2 + (st["beta"] * MARKET_VOL) ** 2) * dt
            st["eps"] *= math.exp((st["g"] + 0.5 * (s["macro"]["growth"] - 0.02)) * dt)
            st["g"] += GROWTH_FADE * (LONG_RUN_GROWTH - st["g"]) * dt  # growth fades: high flyers mature
            self._move(st, r, weight)
        self._update_funds(m, dt, sq, vm, weight)
        self._update_index()
        if not opening and s["day_open_index"]:
            if s["index"]["value"] / s["day_open_index"] - 1 < CIRCUIT_BREAKER and not s["halted"]:
                s["halted"] = True
                self._add_news("Trading halted: circuit breaker triggered",
                               "The MSX 30 fell more than 7% today. Trading is suspended until tomorrow's open.",
                               kind="market", impact=CIRCUIT_BREAKER)
        self._emit("step", opening=opening)

    def _move(self, st, r, weight):
        r = max(-0.6, min(0.6, r))
        st["price"] = max(0.05, st["price"] * math.exp(r))
        st["h"] = max(st["h"], st["price"])
        st["l"] = min(st["l"], st["price"])
        base = st.get("shares", 4e8) * 0.004 / HOURS_PER_DAY
        sigma = st.get("vol", 0.2) / math.sqrt(self.year_weight)
        st["vol_today"] += base * weight * (1 + 1.5 * abs(r) / max(1e-6, sigma)) * math.exp(self.rng.gauss(0, 0.3))
        st["hourly"].append(round(st["price"], 2))
        del st["hourly"][:-HOURLY_KEEP]

    def _drain(self, pending):
        total = 0.0
        for item in pending:
            total += item[1]
            item[0] -= 1
        pending[:] = [p for p in pending if p[0] > 0]
        return total

    def _update_funds(self, m, dt, sq, vm, weight):
        f = self.s["funds"]
        idx = self._raw_index() / self.s["index"]["divisor"]
        prev_idx = self.s["index"]["value"]
        r_idx = math.log(idx / prev_idx) if prev_idx > 0 else 0.0
        self._move(f["MSXI"], r_idx - f["MSXI"]["fee"] * dt, weight)
        rate = self.s["macro"]["rate"]
        self._move(f["SAFE"], (rate + 0.01) * dt * 0.3 + 0.03 * sq * self.rng.gauss(0, 1), weight)
        gold_r = 0.03 * dt - 0.25 * m + 0.14 * vm ** 0.5 * sq * self._t() + (self.s["macro"]["inflation"] - 0.02) * dt
        self._move(f["GOLD"], gold_r, weight)
        f["SAFE"]["div"] = rate + 0.01

    def _update_index(self):
        idx = self.s["index"]
        idx["value"] = round(self._raw_index() / idx["divisor"], 2)
        idx["h"] = max(idx.get("h", idx["value"]), idx["value"])
        idx["l"] = min(idx.get("l", idx["value"]), idx["value"])
        idx["hourly"].append(idx["value"])
        del idx["hourly"][:-HOURLY_KEEP]

    # ------------------------------------------------------------------ news & events
    def _maybe_news(self, frac, off_hours=False):
        s = self.s
        if self.rng.random() < COMPANY_NEWS_PER_DAY * frac:  # per calendar day, whole universe
            self._company_news(off_hours)
        if self.rng.random() < SECTOR_NEWS_PER_DAY * frac:
            self._sector_news(off_hours)
        if self.rng.random() < MARKET_NEWS_PER_YEAR * frac * 5 / 7.0 / self.trading_days_per_year * (2.0 if s["regime"] == "bear" else 1):
            self._market_news(off_hours)

    def _pick(self, table, sector=None):
        options = [row for row in table if row[2] is None or (sector and sector in row[2])]
        total = sum(row[1] for row in options)
        x = self.rng.random() * total
        for row in options:
            x -= row[1]
            if x <= 0:
                return row
        return options[-1]

    def _company_news(self, off_hours=False):
        s = self.s
        listed = [tk for tk, st in s["stocks"].items() if st["status"] == "listed"]
        tk = self.rng.choice(listed)
        st = s["stocks"][tk]
        name, sector = C.COMPANIES[tk][0], C.COMPANIES[tk][1]
        key, _w, _sec, mean, sd, now_share, headline, body = self._pick(N.COMPANY_EVENTS, sector)
        impact = self.rng.gauss(mean, sd) * self.vol_mult
        if key in ("meme",):
            st["pending"].append([10, -impact * 0.7 / 10])  # meme spikes tend to fade
        now = self._schedule(st["pending"], impact, now_share)
        if off_hours:
            st["pending"].insert(0, [1, now])
        else:
            self._move(st, now, 0.5)
        if key in ("scandal", "rejection", "accident"):
            st["g"] = max(-0.05, st["g"] - abs(impact) * 0.3)
        elif key in ("approval", "launch", "partnership", "discovery"):
            st["g"] = min(0.45, st["g"] + abs(impact) * 0.2)
        self._add_news(headline.format(name=name, tk=tk, sector=C.SECTORS[sector][0]), body, [tk], "company", impact)

    def _sector_news(self, off_hours=False):
        s = self.s
        sector = self.rng.choice(list(C.SECTORS))
        key, _w, _secs, mean, sd, now_share, headline, body = self._pick(N.SECTOR_EVENTS, sector)
        impact = self.rng.gauss(mean, sd) * self.vol_mult
        pending = s["sectors"][sector]["pending"]
        now = self._schedule(pending, impact, now_share)
        pending.insert(0, [1, now])
        tickers = [tk for tk, c in C.COMPANIES.items() if c[1] == sector]
        self._add_news(headline.format(sector=C.SECTORS[sector][0]), body, tickers, "sector", impact)

    def _market_news(self, off_hours=False):
        s = self.s
        total = sum(row[1] for row in N.MARKET_EVENTS)
        x = self.rng.random() * total
        for row in N.MARKET_EVENTS:
            x -= row[1]
            if x <= 0:
                break
        key, _w, mean, sd, headline, body = row
        impact = self.rng.gauss(mean, sd) * self.vol_mult
        if key == "crash":
            s["regime"] = "bear"
            s["vol_x"] = min(1.6, s["vol_x"] + 0.8)
            s["market_pending"].append([24, impact * 0.35 / 24])
            impact *= 0.65
        elif key == "melt_up":
            s["regime"] = "bull"
        if off_hours:
            s["gap"] += impact
        else:
            s["market_pending"].append([3, impact / 3])
        if impact < 0:
            s["vol_x"] = min(1.6, s["vol_x"] + abs(impact) * 4)
        self._add_news(headline, body, (), "market", impact)

    def _central_bank(self):
        """Every two weeks the central bank sets the interest rate from inflation and unemployment."""
        s = self.s
        mac = s["macro"]
        mac["next_cb_day"] = s["day"] + CB_MEETING_EVERY_DAYS
        target = 0.025 + 1.5 * (mac["inflation"] - 0.02) - 0.5 * (mac["unemployment"] - 0.05)
        target = max(0.0, min(0.09, target))
        move = 0.0
        if target > mac["rate"] + 0.004:
            move = 0.0025 if target - mac["rate"] < 0.015 else 0.005
        elif target < mac["rate"] - 0.004:
            move = -0.0025 if mac["rate"] - target < 0.015 else -0.005
        expected = mac["rate_expected"] - mac["rate"]
        mac["rate"] = round(max(0.0, mac["rate"] + move), 4)
        surprise = move - expected
        s["market_pending"].append([4, -surprise * 6.0 / 4])
        for k, (_n, _pe, _v, sens) in C.SECTORS.items():
            s["sectors"][k]["pending"].append([4, sens * surprise * 3.0 / 4])
        if move > 0:
            headline = "Central bank raises interest rates to %.2f%%" % (mac["rate"] * 100)
            body = "Policymakers cite inflation of %.1f%%. Higher rates weigh on builders, real estate and tech; banks benefit." % (mac["inflation"] * 100)
        elif move < 0:
            headline = "Central bank cuts interest rates to %.2f%%" % (mac["rate"] * 100)
            body = "With unemployment at %.1f%%, cheaper borrowing should support growth stocks and homebuilders." % (mac["unemployment"] * 100)
        else:
            headline = "Central bank holds rates at %.2f%%" % (mac["rate"] * 100)
            body = "Policymakers see inflation (%.1f%%) and jobs (%.1f%% unemployed) in balance." % (mac["inflation"] * 100, mac["unemployment"] * 100)
        # what the market expects next time
        mac["rate_expected"] = mac["rate"] + (0.0025 if target > mac["rate"] + 0.004 else -0.0025 if target < mac["rate"] - 0.004 else 0.0)
        self._add_news(headline, body, (), "macro", -surprise * 6.0)

    # ------------------------------------------------------------------ world (game) influence
    def _apply_world(self, w):
        """w: dict from world.py. Sets per-sector drift for the day and may publish a headline."""
        s = self.s
        mac = s["macro"]
        effects = {k: 0.0 for k in C.SECTORS}
        for sector, amount in (w.get("sector_drift") or {}).items():
            if sector in effects:
                effects[sector] += amount
        for k in effects:
            s["sectors"][k]["world"] = effects[k]
        if w.get("unemployment") is not None:
            mac["unemployment"] += 0.3 * (w["unemployment"] - mac["unemployment"])
        mac["inflation"] += 0.02 * (0.024 - mac["inflation"]) + self.rng.gauss(0, 0.0012) + 0.004 * max(0.0, effects["energy"])
        mac["inflation"] = max(-0.01, min(0.12, mac["inflation"]))
        mac["growth"] = 0.025 - 0.6 * (mac["unemployment"] - 0.05) + {"bull": 0.01, "normal": 0.0, "bear": -0.02}[s["regime"]]
        for headline, body, sectors, impact in w.get("headlines", ()):
            tickers = [tk for tk, c in C.COMPANIES.items() if c[1] in sectors]
            for sector in sectors:
                s["sectors"][sector]["pending"].append([6, impact / 6])
            self._add_news(headline, body, tickers, "world", impact)

    # ------------------------------------------------------------------ earnings, dividends, splits
    def _plan_earnings(self):
        """Each company reports once per quarter after the close of a trading day early in the quarter."""
        s = self.s
        q_days = max(1, s["cfg"]["days_per_year"] // 4) if s["cfg"]["pace"] == "fast" else 91
        start = s["quarter"] * q_days
        days = [d for d in range(start + 1, start + q_days) if is_trading_day(d)] or [start + 1]
        s["earnings"] = {}
        for tk, st in s["stocks"].items():
            if st["status"] != "listed":
                continue
            day = self.rng.choice(days[: max(1, len(days) * 2 // 3)])
            q_eps = st["eps"] / 4 * math.exp(st["g"] / 4)
            consensus = q_eps * math.exp(self.rng.gauss(0, 0.03))
            s["earnings"][tk] = {"day": day, "consensus": round(consensus, 2)}

    def next_earnings(self, tk):
        e = self.s["earnings"].get(tk)
        return e if e and e["day"] >= (self.s["day"] or 0) else None

    def _earnings_after_close(self):
        s = self.s
        for tk, e in list(s["earnings"].items()):
            if e["day"] != s["day"] or e.get("done"):
                continue
            e["done"] = True
            st = s["stocks"][tk]
            if st["status"] != "listed":
                continue
            true_q = st["eps"] / 4
            actual = true_q * math.exp(self.rng.gauss(0.01, EARNINGS_SURPRISE_SD) + 0.5 * (s["macro"]["growth"] - 0.02))
            surprise = (actual - e["consensus"]) / max(0.01, abs(e["consensus"]))
            surprise = max(-0.6, min(0.6, surprise))
            guidance = self.rng.gauss(0, 0.012) + 0.25 * surprise
            st["g"] = max(-0.05, min(0.45, st["g"] + 0.3 * guidance + 0.15 * (st["g0"] - st["g"])))
            st["eps"] = max(0.05, st["eps"] * (1 + surprise / 4))
            reaction = (1.3 * surprise + 1.2 * guidance) * self.vol_mult
            st["pending"].append([1, reaction * 0.75])
            st["pending"].append([8, reaction * 0.25 / 8])
            name = C.COMPANIES[tk][0]
            beat = "beats" if surprise > 0.01 else "misses" if surprise < -0.01 else "matches"
            self._add_news("%s %s earnings estimates" % (name, beat),
                           "Quarterly EPS of %s%.2f vs. %s%.2f expected (%+.1f%%). Guidance %s." % (
                               "§", actual, "§", e["consensus"], surprise * 100,
                               "raised" if guidance > 0.01 else "cut" if guidance < -0.01 else "unchanged"),
                           [tk], "earnings", reaction)
            self._emit("earnings", ticker=tk, actual=actual, consensus=e["consensus"], surprise=surprise)

    def _quarter_end(self):
        """Dividends: every dividend payer goes ex-dividend at quarter end; holders are paid right away."""
        s = self.s
        for tk, st in list(s["stocks"].items()) + list(s["funds"].items()):
            if st.get("status", "listed") != "listed" or st["div"] <= 0:
                continue
            per_share = round(st["price"] * st["div"] / 4, 2)
            if per_share <= 0:
                continue
            st["price"] = max(0.05, st["price"] - per_share)
            st["prev_close"] = st["price"]
            self._emit("dividend", ticker=tk, per_share=per_share)
        self._update_index()

    def _splits(self):
        s = self.s
        for tk, st in s["stocks"].items():
            if st["status"] != "listed" or st["price"] < 900:
                continue
            ratio = 3 if st["price"] >= 1800 else 2
            for key in ("price", "prev_close", "o", "h", "l"):
                st[key] = round(st[key] / ratio, 2)
            st["hourly"] = [round(p / ratio, 2) for p in st["hourly"]]
            st["daily"] = [[b[0], round(b[1] / ratio, 2), round(b[2] / ratio, 2), round(b[3] / ratio, 2),
                            round(b[4] / ratio, 2), int(b[5] * ratio)] for b in st["daily"]]
            st["eps"] /= ratio
            st["shares"] *= ratio
            st["split"] *= ratio
            for e in [s["earnings"].get(tk)]:
                if e:
                    e["consensus"] = round(e["consensus"] / ratio, 2)
            self._add_news("%s announces a %d-for-1 stock split" % (C.COMPANIES[tk][0], ratio),
                           "Each share becomes %d shares. The total value of your holding does not change." % ratio,
                           [tk], "company", 0.0)
            self._emit("split", ticker=tk, ratio=ratio)

    def _regime_switch(self):
        s = self.s
        dt_year = 1.0 / self.trading_days_per_year
        for target, rate in REGIME_SWITCH[s["regime"]].items():
            if self.rng.random() < rate * dt_year:
                old, s["regime"] = s["regime"], target
                if target == "bear":
                    s["vol_x"] = min(1.6, s["vol_x"] + 0.4)
                    self._add_news("Analysts warn a bear market has begun",
                                   "Earnings forecasts are falling and investors are getting cautious.", (), "market", -0.02)
                elif target == "bull":
                    self._add_news("A new bull market is under way",
                                   "Strong profits and cheap money are drawing investors back in.", (), "market", 0.02)
                elif old == "bear":
                    self._add_news("Markets steady after the downturn",
                                   "Volatility is easing as the worst of the selling appears to be over.", (), "market", 0.01)
                break

    # ------------------------------------------------------------------ stats for the UI
    def change(self, tk, period="day"):
        st = self.info(tk)
        if period == "day":
            ref = st["prev_close"]
        else:
            n = {"week": 5, "month": int(self.trading_days_per_year / 12) or 2, "year": int(self.trading_days_per_year)}[period]
            bars = st["daily"]
            ref = bars[-n][4] if len(bars) >= n else (bars[0][1] if bars else st["prev_close"])
        return st["price"] / ref - 1 if ref else 0.0

    def range_52w(self, tk):
        st = self.info(tk)
        bars = st["daily"][-int(self.trading_days_per_year):] or [[0, st["price"], st["price"], st["price"], st["price"], 0]]
        return min(b[3] for b in bars + [[0, 0, 0, st["price"], 0, 0]]), max(max(b[2] for b in bars), st["price"])

    def pe_ratio(self, tk):
        st = self.s["stocks"].get(tk)
        return st["price"] / st["eps"] if st and st["eps"] > 0 else None

    def market_cap(self, tk):
        st = self.s["stocks"].get(tk)
        return st["price"] * st["shares"] if st else None
