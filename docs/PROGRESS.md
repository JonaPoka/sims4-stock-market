# [JP] Stock Market Overhaul - progress and next steps

Last updated: 2026-12-06. Read this first when resuming (together with the `sims4-modding` skill).

## Goal (from the user)
Overhaul the EP21 "Market Fund" investment account into a realistic investing simulator: pick companies and
share counts, realistic market that reacts to world events, real charts, buy/sell any time, and trades that
change Sims' emotions. The user wants **real in-game windows** (live-drawn charts, text inputs, buttons,
coloured text), built as a **reusable "JP UI Framework" dependency mod** for future mods - not plain
OK dialogs or Unicode text charts.

## Done (committed in this repo)
- `scripts/jp_stockmarket/market/engine.py` - market simulation (pure Python, tested offline):
  CAPM drift + fair-value pull (EPS x sector P/E, growth- and rate-adjusted), market/sector/company factors with
  fat-tailed shocks, volatility clustering + leverage effect, bull/normal/bear regimes, crashes, circuit breaker,
  intraday hourly steps + opening gaps, news (company/sector/market) with delayed price-in, quarterly earnings vs
  consensus, dividends, stock splits, central bank every 14 days (inflation/unemployment), OHLC + volume history.
  Calibration (tests/simulate.py, 4 seeds): index vol 16-25%, stocks 30-37%, P/E ~22, sector correlation 0.2-0.4.
- `market/companies.py` - 30 fictional companies in 11 sectors + 3 funds (MSXI index, SAFE bonds, GOLD).
- `market/news.py` - news templates. `market/portfolio.py` - accounts: market/limit/stop orders, spread, impact,
  commission, average cost, realized P&L, dividends, splits (tests/test_portfolio.py passes).
- `world.py` - live game drivers (verified in game): seasons, weather (heat/freeze/storm), holidays, employment
  from real Sims -> sector drift + headlines.
- `persistence.py` - compressed snapshots per save GUID in `Documents/Electronic Arts/The Sims 4/JP Mods Data/`.
- `service.py` + `hooks.py` - clock (Zone.update), load, save, travel, household money, order execution,
  dividends, daily summary, emotions, notifications. **Not yet run in game.**
- `tools/gen_buffs.py` -> 10 emotion buffs in `tuning/buffs/` (profit, jackpot, loss, brutal loss, rage for
  hot-headed, soaring, jitters, day-trader rush, dividend day, crash panic). Built OK, not yet tested in game.
- Template auto-updater, JP Mods pie category, README/CHANGELOG/CURSEFORGE.md scaffolding from `s4 new`.

## Not done yet
1. **UI** (the big open item - see "UI research" below).
2. Computer + phone interactions ("Trade Stocks", "Read Financial News") and adding them to `affordanceList_computer`
   (snippet 113907) / Sims.
3. EP21 integration: hide EA's `computer_Dynasty_MarketFund_*` interactions, migrate `statistic_Dynasty_MarketFund`
   balance (`loot_Dynasty_MarketFund_CloseAccount`).
4. `__init__.py` must import `hooks` (and later UI); `affordances.py` still holds the template SayHello.
5. Full in-game test (install with `s4 build --install`, game must be closed), README, CURSEFORGE.md, release.

## UI research (where to continue)
Findings (details also in the skill, section "Game UI"):
- The game UI is Scaleform (Flash). All 258 UI movies are extracted + decompiled + merged:
  `D:/Sims4ModKit/game/ui/src` (AS3), tools `extract_ui.js`, `merge_ui_sources.py`, `build_swf.py` (compile AS3
  to GFX with FFDec, works), `widgetlist_merge.py`.
- **Do not override `widgetlist.xml`**: the user's TwistedMexi T.O.O.L. mod overrides it too; our test froze the
  main menu (fixed by deleting the test mod). The widget loader also stalls on any failed non-on-demand widget.
- Flash movies used as icon images do not run (img:// only decodes images).
- EA's UI has an embedded web browser (`olympus.browser.BrowserControl`, widget `WebBrowser` in live mode) with
  `SetHTML`, `JSEvaluate`, `NavSetURI`, JS->Flash calls. Python can run an HTTP server on 127.0.0.1 inside the game
  (verified: `http.server` in a thread works).
- **Current experiment (no file overrides, safe):** a script-built `UiDialog` whose button is a `UiDialogResponse`
  with `ui_message_name="ShowWebBrowser"`, `ui_request=UiDialogUiRequest.SEND_UI_MESSAGE` (32, required - without it
  nothing happens) and `set_ui_message_args([("url", TYPE_STRING, "http://127.0.0.1:47291/spike"), ...])`.
  Test files: `D:/Sims4ModKit/scratch/uispike/open_test.py` (run with `s4 py --file`), `spike_server.py` (test page:
  candlestick canvas, coloured text, input, buy/sell posting to Python). The first try lacked `ui_request`; the
  corrected dialog was shown but the result was not observed yet.

**Result of the corrected test (end of 2026-12-06): EA's in-game browser window OPENED** from our dialog button
(white frame with close button, large browser area) - with no file overrides. But the browser area was solid bright
green and our server received **no request** (`sys._jp_spike_events` only had the button response). So the widget
shows, but it did not load `http://127.0.0.1:47291/spike` - likely a URL allow-list, a blocked scheme, or green =
"no content / not ready".

Next steps:
1. Find out why the URL didn't load: read `WebBrowserMain.Show/LoadWebpage` + `BrowserControl.Go` again and the
   client's URL handling; try other URLs in the `url` arg: `https://www.ea.com` (does anything load?),
   `data:text/html,<h1>hi</h1>`, `file:///...`, `http://localhost:47291/...`; try the `browserId` arg path.
   Each try = run `open_test.py` with a changed URL, click the button, check `s4 shot` + `sys._jp_spike_events`.
2. If an online/https page loads but local doesn't: consider whether `BrowserJSEvaluate`/`BrowserSetHTML` can be
   reached (they need code in the UI) or host the UI page on a public https URL that talks to the local server.
3. If EA's browser opens our page: build **JP UI Framework** as its own mod/repo (`s4 new UIFramework`):
   local server (fixed port + token), window/route API in Python, HTML/CSS/JS kit (Sims-like theme, buttons, inputs,
   tables, canvas charts), events back to Python on the main thread. Then build the brokerage app on it.
4. If the browser route fails: fall back to an on-demand custom widget (`onDemandLoad="true"`) only if it can be
   added without touching shared files - otherwise discuss options with the user.

## Test state of the user's game
Installed in Mods: `_ClaudeDevBridge` (dev only) and `JP_CozyTest` (test mod). Test packages JP_UISpike and
JP_SwfTest were removed. Nothing from this repo is installed yet.
