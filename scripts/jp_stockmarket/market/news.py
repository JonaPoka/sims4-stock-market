"""News templates. Impact = total log-return move; `immediate` share hits at once (or at the next open),
the rest drifts in over the following hours (markets under-react to news, then catch up).

{name} company name, {tk} ticker, {sector} sector name, {pct} the move.
"""

# (key, weight, sectors or None=any, impact mean, impact sd, immediate share, headline, body)
COMPANY_EVENTS = [
    ("launch", 10, None, 0.06, 0.04, 0.6, "{name} unveils a new flagship product",
     "Early reviews are glowing and preorders are reportedly strong."),
    ("launch_flop", 5, None, -0.07, 0.04, 0.6, "{name}'s big launch falls flat",
     "Critics call the new lineup 'forgettable'; analysts trim sales forecasts."),
    ("upgrade", 9, None, 0.035, 0.015, 0.8, "Analysts upgrade {tk} to Buy",
     "A major brokerage cites improving margins and raises its price target."),
    ("downgrade", 9, None, -0.035, 0.015, 0.8, "Analysts downgrade {tk} to Sell",
     "Concerns about slowing demand prompt a lower price target."),
    ("scandal", 3, None, -0.14, 0.06, 0.7, "{name} CEO resigns amid scandal",
     "The board has opened an investigation; the interim CEO promises 'full transparency'."),
    ("lawsuit", 4, None, -0.06, 0.03, 0.7, "{name} hit with class-action lawsuit",
     "Plaintiffs allege misleading claims. The company says the suit is without merit."),
    ("partnership", 6, None, 0.05, 0.03, 0.7, "{name} signs a major partnership deal",
     "The multi-year agreement is expected to boost revenue starting next quarter."),
    ("buyback", 5, None, 0.03, 0.015, 0.6, "{name} announces a share buyback",
     "The company will repurchase stock, signalling confidence in its future."),
    ("takeover", 1, None, 0.22, 0.06, 0.9, "{name} agrees to be acquired at a premium",
     "A larger rival is paying well above the current share price. Shares jump toward the offer."),
    ("merger_rumor", 2, None, 0.09, 0.05, 0.8, "Rumours swirl of a takeover bid for {name}",
     "Neither company has commented. Traders pile in."),
    ("recall", 4, ("food", "retail", "travel", "tech", "health"), -0.08, 0.04, 0.7, "{name} issues a product recall",
     "The recall affects several product lines; costs are expected to hit this quarter's profits."),
    ("data_breach", 3, ("tech", "finance", "retail"), -0.07, 0.03, 0.7, "{name} reports a data breach",
     "Customer data may have been exposed. Regulators are asking questions."),
    ("approval", 3, ("health",), 0.16, 0.07, 0.8, "Regulators approve {name}'s new treatment",
     "The approval opens a large new market for the company."),
    ("rejection", 2, ("health",), -0.18, 0.07, 0.8, "Regulators reject {name}'s lead drug candidate",
     "The company plans to appeal, but analysts slash revenue estimates."),
    ("strike", 3, ("travel", "materials", "food", "retail"), -0.05, 0.025, 0.6, "Workers strike at {name}",
     "Operations are disrupted while unions and management negotiate."),
    ("viral", 3, ("media", "food", "retail", "tech"), 0.07, 0.05, 0.5, "{name} goes viral on SimSocial",
     "A trend featuring the company's products takes over feeds across the region."),
    ("meme", 2, ("retail", "media", "tech"), 0.18, 0.12, 0.6, "Day traders pile into {tk}",
     "Online forums are hyping the stock. Volatility is extreme - this could cut both ways."),
    ("discovery", 2, ("materials", "energy"), 0.10, 0.05, 0.7, "{name} reports a major new discovery",
     "Survey results point to a large untapped deposit."),
    ("accident", 2, ("energy", "materials", "travel"), -0.09, 0.04, 0.7, "Accident halts operations at {name}",
     "Investigators are on site; the company expects a temporary shutdown."),
]

SECTOR_EVENTS = [
    ("regulation", 3, None, -0.04, 0.02, 0.6, "New regulations target the {sector} sector",
     "Compliance costs are expected to rise for companies in the industry."),
    ("subsidy", 3, ("energy", "garden", "realestate", "health"), 0.04, 0.02, 0.6, "Government announces {sector} subsidies",
     "The new programme should support sales across the industry."),
    ("oil_spike", 3, ("energy",), 0.06, 0.03, 0.7, "Oil prices spike on supply worries",
     "Energy producers rally while fuel-hungry industries brace for higher costs."),
    ("tech_rally", 3, ("tech",), 0.05, 0.03, 0.6, "Tech shares surge on strong demand data",
     "Chip orders and app spending both beat expectations."),
    ("consumer_slump", 3, ("retail", "media", "food"), -0.04, 0.02, 0.6, "Consumer spending slows",
     "Shoppers are tightening their belts, a survey finds."),
    ("travel_boom", 3, ("travel",), 0.05, 0.025, 0.6, "Vacation bookings hit a record",
     "Airlines and resorts report packed reservations."),
]

# Market-wide shocks (market factor), rare.
MARKET_EVENTS = [
    ("rally", 5, 0.035, 0.015, "Stocks rally as optimism returns", "Broad buying lifts every sector of the MSX 30."),
    ("selloff", 5, -0.035, 0.015, "Stocks slide in a broad sell-off", "Nervous investors dump shares across the board."),
    ("crash", 1, -0.11, 0.04, "MARKET CRASH: panic selling grips the exchange", "The MSX 30 is in free fall as investors rush for the exits."),
    ("melt_up", 1, 0.07, 0.02, "Euphoria: stocks rocket to new highs", "Analysts warn of froth as everyone piles in."),
]
