"""Update check: tells the player when a newer version of this mod is out.

At game start a background thread downloads version.json from this mod's public GitHub repo
(the URL is baked in at build time, see _modinfo.py). After the first household finishes
loading, if that file announces a newer version, a popup offers to open the download page.

- Only reads one small public JSON file; sends nothing about the player.
- Never raises into the game; offline or blocked just means no popup.
- Opens only https links on an allowlist of hosts.
- Players can turn it off: cheat console `jp_stockmarket.updates off` (or `on`).
"""
import json
import os
import threading

from jp_stockmarket import _modinfo
from jp_stockmarket.utils.log import logger

ALLOWED_HOSTS = ("www.curseforge.com", "curseforge.com", "github.com")
_state = {"latest": None, "shown": False}


def _parse_version(text):
    parts = []
    for p in str(text).strip().lstrip("vV").split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts + [0] * (3 - len(parts)))


# ------------------------------------------------------------------ settings
def _settings_path():
    return os.path.join(os.path.dirname(logger.path), "JP_StockMarket_settings.json")


def _load_settings():
    try:
        with open(_settings_path(), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def set_enabled(enabled):
    settings = _load_settings()
    settings["update_check"] = bool(enabled)
    try:
        with open(_settings_path(), "w", encoding="utf-8") as f:
            json.dump(settings, f)
    except Exception:
        logger.exception("could not save settings")


def is_enabled():
    return _load_settings().get("update_check", True)


# ------------------------------------------------------------------ download
def _fetch_wininet(url):
    """HTTPS via Windows' own WinINet. Needs the ctypes package, which the game does not ship (kept for setups that have it)."""
    import ctypes
    from ctypes import wintypes
    wininet = ctypes.WinDLL("wininet")
    wininet.InternetOpenW.restype = ctypes.c_void_p
    wininet.InternetOpenW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD]
    wininet.InternetOpenUrlW.restype = ctypes.c_void_p
    wininet.InternetOpenUrlW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
                                         wintypes.DWORD, ctypes.c_void_p]
    wininet.InternetReadFile.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
    wininet.InternetCloseHandle.argtypes = [ctypes.c_void_p]
    session = wininet.InternetOpenW(_modinfo.TITLE + " update check", 0, None, None, 0)
    if not session:
        raise OSError("InternetOpen failed")
    try:
        flags = 0x80000000 | 0x04000000 | 0x00000200  # RELOAD | NO_CACHE_WRITE | NO_UI
        handle = wininet.InternetOpenUrlW(session, url, None, 0, flags, None)
        if not handle:
            raise OSError("InternetOpenUrl failed")
        try:
            chunks, buf, read = [], ctypes.create_string_buffer(8192), wintypes.DWORD(0)
            while wininet.InternetReadFile(handle, buf, 8192, ctypes.byref(read)) and read.value:
                chunks.append(buf.raw[:read.value])
                if sum(len(c) for c in chunks) > 65536:
                    raise OSError("response too large")
            return b"".join(chunks)
        finally:
            wininet.InternetCloseHandle(handle)
    finally:
        wininet.InternetCloseHandle(session)


def _fetch_curl(url):
    """The OS's own curl (Windows 10+ System32, macOS /usr/bin). Runs hidden, 10 s limit."""
    import subprocess
    import sys
    if sys.platform == "win32":
        exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "curl.exe")
        flags = 0x08000000  # CREATE_NO_WINDOW
    else:
        exe, flags = "/usr/bin/curl", 0
    r = subprocess.run([exe, "-fsSL", "--max-time", "10", "--max-filesize", "65536", url],
                       stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15, creationflags=flags)
    if r.returncode:
        raise OSError("curl exit %d" % r.returncode)
    return r.stdout


def _fetch(url):
    """The game's Python has no ssl (and no ctypes package), so HTTPS goes through curl, then WinINet."""
    errors = []
    for fetch in (_fetch_urllib, _fetch_curl, _fetch_wininet):
        try:
            return fetch(url)
        except Exception as e:
            errors.append("%s: %s" % (fetch.__name__, e))
    raise OSError("; ".join(errors))


def _fetch_urllib(url):
    import urllib.request
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.read(65536)


def _check():
    try:
        data = json.loads(_fetch(_modinfo.UPDATE_URL).decode("utf-8"))
        latest = str(data.get("version", "0"))
        if _parse_version(latest) > _parse_version(_modinfo.VERSION):
            _state["latest"] = data
            logger.info("update available: {} -> {}", _modinfo.VERSION, latest)
        else:
            logger.info("up to date ({})", _modinfo.VERSION)
    except Exception as e:
        logger.warn("update check failed: {}", e)


# ------------------------------------------------------------------ in-game popup
def _safe_url(url):
    try:
        from urllib.parse import urlparse
        u = urlparse(url)
        return u.scheme == "https" and u.hostname in ALLOWED_HOSTS
    except Exception:
        return False


def _open_url(url):
    if not _safe_url(url):
        logger.warn("refusing to open url {}", url)
        return
    try:
        os.startfile(url)
    except Exception:
        try:
            import webbrowser
            webbrowser.open(url)
        except Exception:
            logger.exception("could not open {}", url)


def show_update_popup():
    data = _state["latest"]
    if not data or _state["shown"]:
        return
    import services
    from sims4.localization import LocalizationHelperTuning
    from ui.ui_dialog import UiDialogOkCancel
    sim_info = services.active_sim_info()
    if sim_info is None:
        return
    _state["shown"] = True
    url = data.get("url") or _modinfo.PAGE_URL
    notes = data.get("notes", "")
    body = "A new version of {} is available.\n\nYou have v{}, the latest is v{}.{}\n\nUpdating keeps it working with the latest game patch.".format(
        _modinfo.TITLE, _modinfo.VERSION, data.get("version"), ("\n\nWhat's new: " + notes) if notes else "")

    def raw(text):
        return lambda *_, **__: LocalizationHelperTuning.get_raw_text(text)

    dialog = UiDialogOkCancel.TunableFactory().default(
        sim_info, title=raw("{} - update available".format(_modinfo.TITLE)), text=raw(body),
        text_ok=raw("Open download page"), text_cancel=raw("Later"))

    def on_response(d):
        if d.accepted:
            _open_url(url)

    dialog.add_listener(on_response)
    dialog.show_dialog()


def start():
    """Called once at script load."""
    if not _modinfo.UPDATE_URL or not is_enabled():
        return
    threading.Thread(target=_check, name="jp_stockmarket update check", daemon=True).start()

    import zone
    from jp_stockmarket.utils.injector import inject_to

    @inject_to(zone.Zone, "on_loading_screen_animation_finished")
    def _after_load(original, self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        try:
            show_update_popup()
        except Exception:
            logger.exception("update popup failed")
        return result
