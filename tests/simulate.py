"""Offline market check: run the engine for several market years and print realism statistics.

    D:/Sims4ModKit/tools/python37/python.exe -I tests/simulate.py [years] [seed]

Targets (real-world ballpark): index ~6-10%/yr with ~15-20% vol, single stocks 20-45% vol,
fat tails (kurtosis > 3), volatility clustering (autocorrelated |returns|), positive stock correlations
(~0.2-0.5, higher within a sector), drawdowns of 20%+ happening now and then.
"""
import json
import math
import os
import statistics as st
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
from jp_stockmarket.market.engine import Market  # noqa: E402
from jp_stockmarket.market import companies as C  # noqa: E402


def corr(a, b):
    ma, mb = st.mean(a), st.mean(b)
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return num / den if den else 0.0


def main():
    years = float(sys.argv[1]) if len(sys.argv) > 1 else 5
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 7
    m = Market(seed=seed, days_per_year=28)
    events = {"dividend": 0, "split": 0, "earnings": 0, "news": 0}
    m.listeners.append(lambda ev, **kw: events.__setitem__(ev, events[ev] + 1) if ev in events else None)
    hours = int(years * 28 * 24)
    t0 = time.time()
    m.advance_to(24 * 7)            # start on a Sunday
    for h in range(24 * 7, 24 * 7 + hours, 24 * 14):  # catch-up is capped, so advance in chunks
        m.advance_to(h, world=lambda day: {})
    m.advance_to(24 * 7 + hours, world=lambda day: {})
    elapsed = time.time() - t0
    idx = [b[4] for b in m.s["index"]["daily"]]
    tdy = m.trading_days_per_year
    rets = [math.log(b / a) for a, b in zip(idx, idx[1:])]
    ann_ret = (idx[-1] / idx[0]) ** (tdy / len(idx)) - 1
    ann_vol = st.pstdev(rets) * math.sqrt(tdy)
    kurt = st.mean([(r - st.mean(rets)) ** 4 for r in rets]) / (st.pvariance(rets) ** 2)
    absr = [abs(r) for r in rets]
    clustering = corr(absr[:-1], absr[1:])
    peak, mdd = idx[0], 0.0
    for v in idx:
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    print("simulated %.1f market years (%d trading days) in %.1fs" % (years, len(idx), elapsed))
    print("index: %.0f -> %.0f  ann.return %+.1f%%  ann.vol %.1f%%  kurtosis %.1f  vol-clustering %.2f  max drawdown %.0f%%"
          % (idx[0], idx[-1], ann_ret * 100, ann_vol * 100, kurt, clustering, mdd * 100))
    daily = {}
    print("%-5s %-26s %9s %9s %7s %7s %6s" % ("tk", "name", "start", "end", "ret/yr", "vol", "P/E"))
    for tk, s in m.stocks.items():
        closes = [b[4] for b in s["daily"]]
        r = [math.log(b / a) for a, b in zip(closes, closes[1:])]
        daily[tk] = r
        split_adj = s["split"]
        tot = (closes[-1] * split_adj / closes[0]) if closes else 1
        pe = m.pe_ratio(tk)
        print("%-5s %-26s %9.2f %9.2f %+6.1f%% %6.1f%% %6.1f" % (
            tk, C.COMPANIES[tk][0][:26], closes[0], closes[-1], (tot ** (tdy / len(closes)) - 1) * 100,
            st.pstdev(r) * math.sqrt(tdy) * 100, pe or 0))
    tks = list(daily)
    pairs = [(a, b) for i, a in enumerate(tks) for b in tks[i + 1:]]
    same = [corr(daily[a], daily[b]) for a, b in pairs if C.COMPANIES[a][1] == C.COMPANIES[b][1]]
    diff = [corr(daily[a], daily[b]) for a, b in pairs if C.COMPANIES[a][1] != C.COMPANIES[b][1]]
    print("avg correlation same sector %.2f, different sector %.2f" % (st.mean(same), st.mean(diff)))
    for f in ("MSXI", "SAFE", "GOLD"):
        bars = m.s["funds"][f]["daily"]
        print("fund %s: %.2f -> %.2f" % (f, bars[0][4], bars[-1][4]))
    print("events:", events, " regime now:", m.s["regime"], " rate %.2f%%" % (m.s["macro"]["rate"] * 100),
          " VIX-like %.1f" % m.market_volatility())
    size = len(json.dumps(m.s))
    print("state size %.0f KB" % (size / 1024))
    print("latest news:")
    for n in m.s["news"][:8]:
        print("  day %d %02d:00  %s  (%+.1f%%)" % (n["day"], n["hour"], n["headline"], n["impact"] * 100))
    # round-trip the state
    m2 = Market(state=json.loads(json.dumps(m.s)))
    m2.advance_to(m.s["hour"] + 48)
    print("state round-trip OK, continues to day", m2.s["day"])


if __name__ == "__main__":
    main()
