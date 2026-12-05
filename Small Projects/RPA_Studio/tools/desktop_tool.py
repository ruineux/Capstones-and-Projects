from tkinter import simpledialog

try:
    from pywinauto.application import Application
    HAS_PYWINAUTO = True
except ImportError:
    HAS_PYWINAUTO = False


def prompt_app_launch(existing):
    exe = simpledialog.askstring(
        "Desktop: Launch",
        "Executable name or path (e.g., notepad.exe):",
        initialvalue=existing.get("exe", ""),
    )
    if not exe:
        return None
    clean_exe = exe.strip()
    return {
        "type": "APP_LAUNCH",
        "exe": clean_exe,
        "summary": f"Start {clean_exe} silently",
    }


def prompt_app_type(existing):
    control = simpledialog.askstring(
        "Desktop: Silent Type",
        "Control type or name (e.g., Edit):",
        initialvalue=existing.get("control", ""),
    )
    if not control:
        return None
    text = simpledialog.askstring(
        "Desktop: Silent Type",
        "Text to inject via API:",
        initialvalue=existing.get("text", ""),
    )
    if text is None:
        return None
    clean_ctrl = control.strip()
    return {
        "type": "APP_TYPE",
        "control": clean_ctrl,
        "text": text,
        "summary": f"Set text on '{clean_ctrl}' without mouse",
    }


def exec_app_launch(ctx, step, log, check_cancelled):
    check_cancelled()
    if not HAS_PYWINAUTO:
        raise RuntimeError("pywinauto is only available on Windows.")
    exe = step["exe"]
    log(f"Launching '{exe}' via UIA...")
    ctx.desktop_app = Application(backend="uia").start(exe)
    log(f"Launched '{exe}'.")


def exec_app_type(ctx, step, log, check_cancelled):
    check_cancelled()
    if not HAS_PYWINAUTO:
        raise RuntimeError("pywinauto is only available on Windows.")
    if ctx.desktop_app is None:
        raise RuntimeError("No active desktop app. Run 'Desktop: Launch App' first.")
    control = step["control"]
    log(f"Setting text on control '{control}'...")
    dlg = ctx.desktop_app.top_window()
    dlg.child_window(control_type=control).set_edit_text(step["text"])
    log(f"Updated control '{control}'.")