"""Saving market + accounts alongside the player's save games.

The save file format has no room for mod data, so we keep compressed snapshots in
    Documents/Electronic Arts/The Sims 4/JP Mods Data/StockMarket/<save guid>/<game ticks>.json.z
(outside the Mods folder, so updating or reinstalling the mod never wipes anyone's portfolio).

* On every game save we write a snapshot stamped with the current game time.
* On load we take the newest snapshot that is not newer than the loaded game time, so reloading an older
  save (or quitting without saving) restores the matching portfolio instead of the latest one.
"""
import json
import os
import zlib

import services

from jp_stockmarket.utils.log import logger

KEEP = 24


def data_root():
    # logger.path = <user folder>/Mods/<mod folder>/JP_StockMarket.log
    user_dir = os.path.dirname(os.path.dirname(os.path.dirname(logger.path)))
    if not os.path.isdir(os.path.join(user_dir, "Mods")):
        user_dir = os.path.join(os.path.expanduser("~"), "Documents", "Electronic Arts", "The Sims 4")
    path = os.path.join(user_dir, "JP Mods Data", "StockMarket")
    os.makedirs(path, exist_ok=True)
    return path


def save_guid():
    try:
        guid = services.get_persistence_service().get_save_slot_proto_guid()
        return str(guid) if guid else None
    except Exception:
        return None


def now_ticks():
    return int(services.time_service().sim_now.absolute_ticks())


def _folder(guid):
    path = os.path.join(data_root(), guid)
    os.makedirs(path, exist_ok=True)
    return path


def write_snapshot(state):
    guid = save_guid()
    if not guid:
        return None
    folder = _folder(guid)
    ticks = now_ticks()
    path = os.path.join(folder, "%020d.json.z" % ticks)
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(zlib.compress(json.dumps(state, separators=(",", ":")).encode("utf-8"), 6))
    os.replace(tmp, path)
    snaps = sorted(n for n in os.listdir(folder) if n.endswith(".json.z"))
    for old in snaps[:-KEEP]:
        try:
            os.remove(os.path.join(folder, old))
        except OSError:
            pass
    logger.info("saved snapshot {} ({} KB)", os.path.basename(path), os.path.getsize(path) // 1024)
    return path


def read_snapshot():
    """Newest snapshot not newer than the loaded game time, or None."""
    guid = save_guid()
    if not guid:
        return None
    folder = _folder(guid)
    limit = now_ticks() + 60 * 60 * 1000  # one sim hour of slack (saving happens a moment before the stamp)
    best = None
    for name in os.listdir(folder):
        if not name.endswith(".json.z"):
            continue
        try:
            ticks = int(name.split(".")[0])
        except ValueError:
            continue
        if ticks <= limit and (best is None or ticks > best[0]):
            best = (ticks, name)
    if best is None:
        return None
    with open(os.path.join(folder, best[1]), "rb") as f:
        state = json.loads(zlib.decompress(f.read()).decode("utf-8"))
    logger.info("loaded snapshot {}", best[1])
    return state
