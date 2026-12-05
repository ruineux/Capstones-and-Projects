from tkinter import simpledialog
from rpa_studio.models import sleep_cancellable


def prompt_delay(existing):
    sec = simpledialog.askfloat(
        "Delay",
        "Seconds to wait:",
        minvalue=0.1,
        initialvalue=float(existing.get("seconds", 1.0)),
    )
    if sec is None:
        return None
    return {
        "type": "DELAY",
        "seconds": float(sec),
        "summary": f"Wait {sec}s",
    }


def exec_delay(ctx, step, log, check_cancelled):
    sleep_cancellable(float(step["seconds"]), check_cancelled, log=log)
    log("Delay completed.")