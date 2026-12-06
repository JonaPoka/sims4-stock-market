"""File logger: writes <Mods>/<mod folder>/JP_StockMarket.log. Never raises."""
import os
import time
import traceback

_NAME = "JP_StockMarket"


def _log_path():
    path = os.path.abspath(__file__)
    while path and not path.lower().endswith(".ts4script"):
        parent = os.path.dirname(path)
        if parent == path:  # not running from a .ts4script (tests, tools): keep logs out of the source tree
            import tempfile
            return os.path.join(tempfile.gettempdir(), _NAME + ".log")
        path = parent
    return os.path.join(os.path.dirname(path), _NAME + ".log")


class _Logger:
    def __init__(self):
        self.path = _log_path()

    def _write(self, level, msg, *args):
        try:
            text = msg.format(*args) if args else str(msg)
            with open(self.path, "a", encoding="utf-8") as f:
                f.write("%s [%s] %s\n" % (time.strftime("%H:%M:%S"), level, text))
        except Exception:
            pass

    def info(self, msg, *args):
        self._write("INFO", msg, *args)

    def warn(self, msg, *args):
        self._write("WARN", msg, *args)

    def error(self, msg, *args):
        self._write("ERROR", msg, *args)

    def exception(self, msg, *args):
        self._write("ERROR", str(msg) + "\n" + traceback.format_exc(), *args)


logger = _Logger()
