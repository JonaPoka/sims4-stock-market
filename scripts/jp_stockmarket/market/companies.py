"""The listed universe: fictional companies, sectors and funds (all names are original).

Parameters are annualised and describe "normal" behaviour; the engine adds regimes, volatility clustering,
news, earnings and world events on top.
    eps      trailing 12-month earnings per share (simoleons)
    growth   expected long-run EPS growth per year
    div      dividend yield per year (paid quarterly)
    beta     sensitivity to the market factor
    vol      idiosyncratic volatility per year
    shares   shares outstanding (millions) - for market cap and liquidity
"""

SECTORS = {
    # key: (display name, base P/E, sector volatility per year, rate sensitivity)
    "tech": ("Technology", 28.0, 0.16, -1.4),
    "media": ("Entertainment & Media", 22.0, 0.14, -0.6),
    "food": ("Food & Beverage", 19.0, 0.08, -0.2),
    "retail": ("Retail & Fashion", 18.0, 0.12, -0.5),
    "energy": ("Energy & Utilities", 14.0, 0.15, -0.4),
    "health": ("Health Care", 21.0, 0.10, -0.3),
    "realestate": ("Real Estate & Construction", 16.0, 0.12, -1.6),
    "finance": ("Banking & Insurance", 12.0, 0.11, 1.2),
    "travel": ("Travel & Transport", 15.0, 0.16, -0.7),
    "garden": ("Agriculture & Garden", 17.0, 0.11, -0.2),
    "materials": ("Mining & Materials", 13.0, 0.17, -0.3),
}

# ticker: name, sector, eps, growth, div, beta, vol, shares(M), blurb
COMPANIES = {
    "PXF": ("Pixelforge Systems", "tech", 6.10, 0.14, 0.004, 1.25, 0.24, 820, "Makes the processors inside most home computers and consoles."),
    "NMBC": ("Nimbus Cloudworks", "tech", 3.40, 0.22, 0.0, 1.40, 0.32, 610, "Cloud storage and the servers that run the region's favourite apps."),
    "QTX": ("Quantix Robotics", "tech", 0.85, 0.35, 0.0, 1.70, 0.48, 150, "Household robots and servo bots. Thrilling growth, thin profits."),
    "HRTH": ("Hearthphone Mobile", "tech", 4.90, 0.09, 0.012, 1.05, 0.20, 1100, "Smartphones and the Hearthphone app store."),
    "STAR": ("Starlit Studios", "media", 3.20, 0.08, 0.008, 1.10, 0.26, 540, "Film studio behind blockbusters and red-carpet premieres."),
    "JOY": ("Joystick Arcade Co.", "media", 2.10, 0.12, 0.0, 1.30, 0.34, 260, "Video games, arcade cabinets and esports leagues."),
    "SWR": ("Soundwave Records", "media", 1.60, 0.06, 0.015, 0.95, 0.27, 180, "Music label, streaming royalties and live concerts."),
    "GGF": ("Golden Grain Foods", "food", 4.40, 0.04, 0.028, 0.55, 0.14, 700, "Cereal, bread and pantry staples on every grocery shelf."),
    "BEAN": ("Bean There Coffee", "food", 2.70, 0.09, 0.018, 0.85, 0.22, 420, "Coffee chain on every corner, plus beans for home brewing."),
    "CRMB": ("Crumb & Co. Bakeries", "food", 1.90, 0.06, 0.022, 0.70, 0.20, 160, "Bakeries famous for holiday cookies and wedding cakes."),
    "FIZZ": ("Fizzwell Beverages", "food", 3.10, 0.05, 0.030, 0.60, 0.15, 650, "Soft drinks and juice, stocked in every fridge in town."),
    "THRD": ("Threadline Apparel", "retail", 2.30, 0.08, 0.015, 1.15, 0.27, 310, "Fashion label from everyday basics to runway collections."),
    "HOME": ("Homestead Furnishings", "retail", 3.60, 0.07, 0.020, 1.10, 0.23, 290, "Furniture and decor - if a Sim bought it in build mode, it's probably theirs."),
    "GLIM": ("Glimmer Cosmetics", "retail", 2.20, 0.10, 0.010, 0.95, 0.25, 240, "Makeup, skincare and the influencers who sell them."),
    "SUNP": ("Sunpeak Solar", "energy", 0.95, 0.25, 0.0, 1.35, 0.42, 280, "Solar panels and wind turbines for eco-minded homes."),
    "IVOG": ("Ironvale Oil & Gas", "energy", 7.80, 0.02, 0.045, 0.90, 0.26, 900, "Oil, gas and a lot of pipelines. Rides every price swing."),
    "GRID": ("Gridwell Utilities", "energy", 3.30, 0.03, 0.040, 0.45, 0.12, 760, "Power and water to most homes in the region. Steady, boring, reliable."),
    "MEND": ("Mendwell Pharmaceuticals", "health", 5.20, 0.08, 0.022, 0.75, 0.24, 980, "Medicines from cold remedies to breakthrough treatments."),
    "VITL": ("Vitalis Health", "health", 3.90, 0.07, 0.012, 0.70, 0.18, 520, "Hospitals and clinics; busy in flu season."),
    "PAWS": ("Pawsome Pet Care", "health", 1.70, 0.13, 0.006, 0.90, 0.25, 210, "Vet clinics, pet food and very fancy pet beds."),
    "KEYR": ("Keystone Realty Trust", "realestate", 2.60, 0.04, 0.050, 0.85, 0.17, 480, "Owns apartments and shops across the region and pays out the rent."),
    "BRIK": ("Bricklane Builders", "realestate", 3.10, 0.07, 0.014, 1.30, 0.30, 230, "Homebuilder - booms when Sims move, busts when rates climb."),
    "COBB": ("Cobblestone Bank", "finance", 5.60, 0.05, 0.034, 1.15, 0.20, 1300, "The bank where most Sims keep their simoleons."),
    "EVRG": ("Evergreen Insurance", "finance", 4.80, 0.05, 0.026, 0.80, 0.17, 560, "Home, car and fire insurance. Hates kitchen fires."),
    "SKYW": ("Skyward Airlines", "travel", 2.40, 0.05, 0.0, 1.45, 0.36, 400, "Flights to holiday destinations, at the mercy of weather and fuel."),
    "ROAM": ("Roamer Motors", "travel", 3.80, 0.06, 0.016, 1.25, 0.31, 450, "Cars, scooters and the occasional flying-car prototype."),
    "WNDR": ("Wanderlust Travel", "travel", 1.50, 0.10, 0.008, 1.30, 0.33, 170, "Vacation packages, resorts and camping trips."),
    "VERD": ("Verdant Seeds & Garden", "garden", 2.20, 0.07, 0.020, 0.70, 0.21, 200, "Seeds, fertiliser and tools for every backyard gardener."),
    "GRNT": ("Granite Ridge Mining", "materials", 4.10, 0.03, 0.035, 1.20, 0.33, 380, "Metals, gems and crystals dug out of the mountains."),
    "MOON": ("Moonlight Occult Supply", "retail", 0.40, 0.30, 0.0, 1.60, 0.70, 90, "Spellbooks, potions and fangs. A favourite of excitable day traders."),
}

# Funds: priced from what they hold, with a small fee.
FUNDS = {
    "MSXI": ("MSX 30 Index Fund", "Tracks the whole MSX 30 index for instant diversification.", 0.0010),
    "SAFE": ("Steadfast Bond Fund", "Government and company bonds: low risk, low return, pays monthly interest.", 0.0020),
    "GOLD": ("Gilded Vault Gold Trust", "Holds gold bars. Tends to rise when everything else panics.", 0.0040),
}

INDEX_NAME = "MSX 30"
EXCHANGE_NAME = "Meridian Stock Exchange"
BROKER_NAME = "Bullseye Brokerage"
