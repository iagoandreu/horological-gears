import os
import traceback
import datetime

import adsk.core

app = adsk.core.Application.get()
ui = app.userInterface

# Errors also go to a log file next to the add-in, because a message box is
# easy to dismiss before reading and impossible to copy out of.
LOG_PATH = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "last_error.log")


def log(message):
    try:
        with open(LOG_PATH, "a") as fh:
            fh.write("[%s] %s\n" % (datetime.datetime.now().isoformat(timespec="seconds"),
                                     message))
    except Exception:
        pass


def handle_error(name, show=True):
    tb = traceback.format_exc()
    log("%s:\n%s" % (name, tb))
    if show and ui:
        ui.messageBox("{}:\n{}".format(name, tb))
