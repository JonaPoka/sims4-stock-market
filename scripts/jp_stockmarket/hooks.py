"""Game hooks: market clock, load, save and travel."""
import zone
from services.persistence_service import PersistenceService

from jp_stockmarket.service import svc
from jp_stockmarket.utils.injector import inject_to
from jp_stockmarket.utils.log import logger


@inject_to(zone.Zone, "update")
def _zone_update(original, self, *args, **kwargs):
    result = original(self, *args, **kwargs)
    try:
        if self.is_zone_running:
            svc.tick()
    except Exception:
        logger.exception("tick")
    return result


@inject_to(zone.Zone, "on_loading_screen_animation_finished")
def _zone_loaded(original, self, *args, **kwargs):
    result = original(self, *args, **kwargs)
    try:
        svc.on_zone_loaded()
    except Exception:
        logger.exception("zone loaded")
    return result


@inject_to(PersistenceService, "_fill_and_send_save_game_protobufs_gen")
def _save_gen(original, self, *args, **kwargs):
    # A generator: snapshot first (fast, synchronous), then let the game save.
    try:
        svc.on_save()
    except Exception:
        logger.exception("save")
    result = yield from original(self, *args, **kwargs)
    return result


@inject_to(PersistenceService, "save_to_scratch_slot_gen")
def _travel_gen(original, self, *args, **kwargs):
    # Travel saves to the scratch slot and reloads a zone: keep the in-memory market.
    svc._traveling = True
    result = yield from original(self, *args, **kwargs)
    return result
