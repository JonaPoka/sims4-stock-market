"""Generate the emotion buffs (tuning + SimData + English strings) from one table.

    python tools/gen_buffs.py      -> tuning/buffs/*.xml, *.SimData.xml, merges keys into strings/en_US.json
Structure copied from EA's buff_Career_Business_MadetheSale (Buff tuning + "Buff" SimData schema 0xDCE584D3).
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MOODS = {  # mood: (tuning id, duration category, EA icon instance)
    "Happy": (14640, "Happy_Buffs", "99fd25a0e602f017"),
    "Confident": (14634, "Confident_Buffs", "62e9abfa7033c299"),
    "Sad": (14643, "Sad_Buffs", "8ca4b540b287bcdb"),
    "Stressed": (14645, "Stressed_Buffs", "83e5c5d83bf38860"),
    "Angry": (14632, "Angry_Buffs", "cda91ab2fff94c94"),
    "Energized": (14636, "Energized_Buffs", "7662f28605db26ed"),
    "Uncomfortable": (14646, "Uncomfortable_Buffs", "74c0799a258dac2d"),
}
# key, mood, weight, minutes, name, description
BUFFS = [
    ("ProfitableTrade", "Confident", 2, 240, "Profitable Trade",
     "Bought low, sold high. This Sim is feeling like a financial genius."),
    ("JackpotTrade", "Happy", 3, 360, "Jackpot Trade",
     "That trade paid off in a big way! Time to celebrate."),
    ("SmallLoss", "Sad", 1, 180, "Lost Money on a Trade",
     "Not every trade is a winner. Sigh."),
    ("BrutalLoss", "Sad", 2, 360, "Brutal Loss",
     "Sold at a painful loss. Maybe the market just isn't fair."),
    ("MarketRage", "Angry", 2, 240, "Market Rage",
     "Who do these analysts think they are?! That loss was rigged!"),
    ("PortfolioSoaring", "Happy", 2, 480, "Portfolio Soaring",
     "The portfolio is way up today. Everything is coming up simoleons!"),
    ("MarketJitters", "Stressed", 2, 480, "Market Jitters",
     "The portfolio is tanking today. Must... not... check... prices..."),
    ("DayTradersRush", "Energized", 1, 120, "Day Trader's Rush",
     "Buy! Sell! Buy! The thrill of rapid-fire trading is better than coffee."),
    ("DividendDay", "Happy", 1, 240, "Dividend Day",
     "Getting paid just for owning stock? This Sim could get used to this."),
    ("CrashPanic", "Uncomfortable", 3, 600, "Market Crash Panic",
     "The market is in free fall and so is this Sim's stomach."),
]

TUNING = """<?xml version="1.0" encoding="utf-8"?>
<I c="Buff" i="buff" m="buffs.buff" n="{name}" s="auto">
  <V n="_temporary_commodity_info" t="enabled">
    <U n="enabled">
      <L n="categories">
        <E>{category}</E>
      </L>
      <T n="max_duration">{minutes}</T>
    </U>
  </V>
  <T n="audio_sting_on_add" p="InGame\\Audio\\Stings\\sting_buff_gain.propx">39b2aa4a:00000000:8af8b916cf64c646</T>
  <T n="audio_sting_on_remove" p="InGame\\Audio\\Stings\\sting_buff_loss.propx">39b2aa4a:00000000:3bf33216a25546ea</T>
  <T n="buff_description">{{{{string:buff_{key}_desc}}}}</T>
  <T n="buff_name">{{{{string:buff_{key}}}}}</T>
  <T n="icon">2f7d0004:00000000:{icon}</T>
  <T n="mood_type">{mood_id}</T>
  <T n="mood_weight">{weight}</T>
</I>
"""

SIMDATA = """<?xml version="1.0" encoding="utf-8"?>
<SimData version="0x00000101" u="0x00000000">
  <Instances>
    <I name="{name}" schema="Buff" type="Object">
      <T name="audio_sting_on_add">FD04E3BE-001407EC-8AF8B916CF64C646</T>
      <T name="audio_sting_on_remove">FD04E3BE-001407EC-3BF33216A25546EA</T>
      <T name="buff_description">{{{{string:buff_{key}_desc}}}}</T>
      <T name="buff_name">{{{{string:buff_{key}}}}}</T>
      <T name="cas_vfx"></T>
      <T name="icon">00B2D882-00000000-{icon_upper}</T>
      <T name="mood_type">{mood_id}</T>
      <T name="mood_weight">{weight}</T>
      <T name="plumbob_vfx"></T>
      <T name="timeout_string">0x00000000</T>
      <T name="timeout_string_no_next_buff">0x00000000</T>
      <T name="ui_sort_order">1</T>
    </I>
  </Instances>
  <Schemas>
    <Schema name="Buff" schema_hash="0xDCE584D3">
      <Columns>
        <Column name="audio_sting_on_add" type="ResourceKey" flags="0x00000000"/>
        <Column name="audio_sting_on_remove" type="ResourceKey" flags="0x00000000"/>
        <Column name="buff_description" type="LocalizationKey" flags="0x00000000"/>
        <Column name="buff_name" type="LocalizationKey" flags="0x00000000"/>
        <Column name="cas_vfx" type="String" flags="0x00000000"/>
        <Column name="icon" type="ResourceKey" flags="0x00000000"/>
        <Column name="mood_type" type="TableSetReference" flags="0x00000000"/>
        <Column name="mood_weight" type="Int32" flags="0x00000000"/>
        <Column name="plumbob_vfx" type="String" flags="0x00000000"/>
        <Column name="timeout_string" type="LocalizationKey" flags="0x00000000"/>
        <Column name="timeout_string_no_next_buff" type="LocalizationKey" flags="0x00000000"/>
        <Column name="ui_sort_order" type="Int32" flags="0x00000000"/>
      </Columns>
    </Schema>
  </Schemas>
</SimData>
"""


def main():
    out = os.path.join(ROOT, "tuning", "buffs")
    os.makedirs(out, exist_ok=True)
    strings_path = os.path.join(ROOT, "strings", "en_US.json")
    strings = json.load(open(strings_path, encoding="utf-8"))
    for key, mood, weight, minutes, title, desc in BUFFS:
        mood_id, category, icon = MOODS[mood]
        name = "JP_Buff_StockMarket_" + key
        fields = dict(name=name, key=key, category=category, minutes=minutes, icon=icon, icon_upper=icon.upper(),
                      mood_id=mood_id, weight=weight)
        with open(os.path.join(out, name + ".xml"), "w", encoding="utf-8", newline="\n") as f:
            f.write(TUNING.format(**fields))
        with open(os.path.join(out, name + ".SimData.xml"), "w", encoding="utf-8", newline="\n") as f:
            f.write(SIMDATA.format(**fields))
        strings["buff_" + key] = title
        strings["buff_%s_desc" % key] = desc
    with open(strings_path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(strings, f, indent=2, ensure_ascii=False)
        f.write("\n")
    print("generated %d buffs" % len(BUFFS))


if __name__ == "__main__":
    main()
