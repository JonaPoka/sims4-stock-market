"""Adds this mod's interactions to Sims' pie menus once tuning has loaded."""
import services
import sims4.resources
from sims4.tuning.instance_manager import InstanceManager

from jp_stockmarket.utils.ids import tuning_id
from jp_stockmarket.utils.injector import inject_to
from jp_stockmarket.utils.log import logger

SIM_OBJECT_ID = 14965  # object_sim: the object tuning every Sim uses
SIM_INTERACTIONS = ("JP_Interaction_StockMarket_SayHello",)


def _add_sim_interactions():
    affordance_manager = services.get_instance_manager(sims4.resources.Types.INTERACTION)
    sim_tuning = services.get_instance_manager(sims4.resources.Types.OBJECT).types.get(
        sims4.resources.get_resource_key(SIM_OBJECT_ID, sims4.resources.Types.OBJECT))
    if sim_tuning is None:
        logger.error("object_sim tuning not found")
        return
    to_add = []
    for name in SIM_INTERACTIONS:
        affordance = affordance_manager.get(tuning_id(name))
        if affordance is None:
            logger.error("interaction {} not loaded - is the .package installed?", name)
        elif affordance not in sim_tuning._super_affordances:
            to_add.append(affordance)
    if to_add:
        sim_tuning._super_affordances += tuple(to_add)
        logger.info("added {} interaction(s) to Sims", len(to_add))


@inject_to(InstanceManager, "load_data_into_class_instances")
def _on_tuning_loaded(original, self, *args, **kwargs):
    result = original(self, *args, **kwargs)
    if self.TYPE == sims4.resources.Types.OBJECT:
        _add_sim_interactions()
    return result
