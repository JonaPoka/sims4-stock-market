"""Tuning IDs. The build tool gives every tuning s="auto" the ID fnv64(name) with the high bit set,
so scripts can compute the same ID from the tuning name instead of hard-coding numbers."""


def fnv64(text):
    h = 0xCBF29CE484222325
    for b in text.lower().encode("utf-8"):
        h = (h * 0x100000001B3) & 0xFFFFFFFFFFFFFFFF
        h ^= b
    return h


def tuning_id(name):
    return fnv64(name) | (1 << 63)


def fnv32(text):
    h = 0x811C9DC5
    for b in text.lower().encode("utf-8"):
        h = (h * 0x01000193) & 0xFFFFFFFF
        h ^= b
    return h


def string_key(key):
    """Same hash the build tool uses for strings/en_US.json keys."""
    return fnv32("JP_StockMarket:" + key)
