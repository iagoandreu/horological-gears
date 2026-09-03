import importlib
import linecache
import sys
import traceback

import adsk.core

ADDIN_NAME = "Horological Gears"

# "HorologicalGears.HorologicalGears" -> "HorologicalGears"; also copes with
# the add-in being loaded as a top-level module.
_PKG = __name__.rsplit(".", 1)[0] if "." in __name__ else __name__


def _purge_submodules():
    """Drop our own submodules from sys.modules.

    Fusion keeps add-in modules cached across Stop/Run, so editing a file and
    pressing Stop then Run re-executes run() but re-uses the OLD module
    objects -- the classic "my fix isn't taking effect" trap, and the reason a
    fixed traceback kept reappearing. Dropping them here makes Stop/Run a real
    reload. linecache is cleared too, otherwise tracebacks keep printing the
    source lines as they were when the file was first read.
    """
    prefix = _PKG + "."
    for name in sorted((n for n in sys.modules if n.startswith(prefix)),
                       reverse=True):
        if name != __name__:
            del sys.modules[name]
    linecache.checkcache()


def _commands(fresh):
    if fresh:
        _purge_submodules()
    return importlib.import_module(_PKG + ".commands")


def run(context):
    try:
        # Unregister with whatever copy is currently loaded, so Fusion's
        # references to the old event handlers are released before we drop it.
        try:
            _commands(fresh=False).stop()
        except Exception:
            pass
        _commands(fresh=True).start()
    except Exception:
        app = adsk.core.Application.get()
        ui = app.userInterface
        if ui:
            ui.messageBox("{} failed to start:\n{}".format(
                ADDIN_NAME, traceback.format_exc()))


def stop(context):
    try:
        # Do NOT purge here: the loaded copy owns the handler objects Fusion
        # still references, and they must be released by its own stop().
        _commands(fresh=False).stop()
    except Exception:
        app = adsk.core.Application.get()
        ui = app.userInterface
        if ui:
            ui.messageBox("{} failed to stop cleanly:\n{}".format(
                ADDIN_NAME, traceback.format_exc()))
