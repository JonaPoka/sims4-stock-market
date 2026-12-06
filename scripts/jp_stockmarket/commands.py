"""Cheat-console commands (open with Ctrl+Shift+C). Live commands work without testingcheats."""
import services
import sims4.commands

from jp_stockmarket import _modinfo
from jp_stockmarket.utils import updater
from jp_stockmarket.utils.log import logger


@sims4.commands.Command("jp_stockmarket.hello", command_type=sims4.commands.CommandType.Live)
def hello(_connection=None):
    output = sims4.commands.CheatOutput(_connection)
    sim_info = services.active_sim_info()
    output("Hello from {}! Active sim: {}".format(_modinfo.TITLE, sim_info.full_name if sim_info else "none"))
    logger.info("hello command run")


@sims4.commands.Command("jp_stockmarket.version", command_type=sims4.commands.CommandType.Live)
def version(_connection=None):
    output = sims4.commands.CheatOutput(_connection)
    output("{} v{} by {} - {}".format(_modinfo.TITLE, _modinfo.VERSION, _modinfo.AUTHOR, _modinfo.PAGE_URL))


@sims4.commands.Command("jp_stockmarket.updates", command_type=sims4.commands.CommandType.Live)
def updates(state: str = None, _connection=None):
    output = sims4.commands.CheatOutput(_connection)
    if state in ("on", "off"):
        updater.set_enabled(state == "on")
    output("{} update check is {} (use jp_stockmarket.updates on|off)".format(
        _modinfo.TITLE, "on" if updater.is_enabled() else "off"))
