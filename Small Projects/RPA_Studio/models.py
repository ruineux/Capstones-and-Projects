from datetime import datetime
import json
import time
from tkinter import messagebox, simpledialog


class WorkflowCancelledError(Exception):
    """Raised when the user stops a running workflow."""


def format_readable_error(exc, step=None, step_idx=None, total_steps=None):
    """Convert raw exceptions into clear, actionable messages."""
    prefix = (
        f"Step {step_idx}/{total_steps} [{step.get('type', 'UNKNOWN')}] failed: "
        if step and step_idx and total_steps
        else ""
    )
    raw = str(exc).strip() or exc.__class__.__name__

    if isinstance(exc, WorkflowCancelledError):
        return f"{prefix}Stopped by user."

    if isinstance(exc, FileNotFoundError):
        return (
            f"{prefix}File or binary not found ({raw}). "
            "Check that the path exists or confirm Tesseract OCR is installed if using OCR."
        )

    if isinstance(exc, PermissionError):
        return (
            f"{prefix}Permission denied ({raw}). "
            "Check file or process permissions or run with needed privileges."
        )

    if isinstance(exc, TimeoutError) or "timeout" in raw.lower():
        return (
            f"{prefix}Timed out waiting for target or response ({raw}). "
            "Increase timeout_sec, verify the target window or element is visible, or check network reachability."
        )

    if isinstance(exc, AssertionError):
        return f"{prefix}Condition or check failed: {raw}"

    if "No active browser page" in raw:
        return f"{prefix}No browser page is open yet. Add a 'Web: Open URL' step first."

    if "No attached .exe window" in raw:
        return f"{prefix}No running .exe is attached yet. Add an 'EXE: Attach (No-Inject)' step first."

    return f"{prefix}{raw}"


def timestamp_now():
    return datetime.now().strftime("%H:%M:%S")


def prompt_json_dict(log, title, prompt, default_dict):
    raw = simpledialog.askstring(title, prompt, initialvalue=json.dumps(default_dict))
    if raw is None:
        return False, None
    cleaned = raw.strip()
    if not cleaned or cleaned == "{}":
        return True, {}
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        messagebox.showerror("Invalid JSON", f"{title}: {exc}")
        log(f"Invalid JSON in '{title}': {exc}")
        return False, None
    if not isinstance(parsed, dict):
        messagebox.showerror("Invalid JSON", f"{title} must be a JSON object ({{...}}).")
        log(f"Expected JSON object in '{title}'.")
        return False, None
    return True, parsed


def prompt_decision_condition(existing):
    choices = {
        "1": "ALWAYS",
        "2": "IF_MATCH",
        "3": "IF_NO_MATCH",
        "4": "IF_TEXT_FOUND",
        "5": "IF_BRIGHT",
        "6": "IF_DARK",
    }
    current = existing.get("run_when", "ALWAYS")
    ans = simpledialog.askstring(
        "Decision Condition",
        "Run this step when:\n"
        "1 = ALWAYS\n"
        "2 = IF_MATCH (template matched)\n"
        "3 = IF_NO_MATCH (template not matched)\n"
        "4 = IF_TEXT_FOUND (OCR target text found)\n"
        "5 = IF_BRIGHT (brightness >= 128)\n"
        "6 = IF_DARK (brightness < 128)",
        initialvalue=current,
    )
    if ans is None:
        return None
    val = ans.strip().upper()
    if val in choices:
        return choices[val]
    if val in choices.values():
        return val
    return "ALWAYS"


def should_run_step(step, ctx, log):
    cond = (step.get("run_when") or "ALWAYS").upper()
    if cond == "ALWAYS":
        return True

    state = ctx.last_capture_state or {}
    if cond == "IF_MATCH":
        ok = bool(state.get("matched"))
    elif cond == "IF_NO_MATCH":
        ok = not bool(state.get("matched"))
    elif cond == "IF_TEXT_FOUND":
        ok = bool(state.get("text_found"))
    elif cond == "IF_BRIGHT":
        ok = float(state.get("brightness", 0.0)) >= 128.0
    elif cond == "IF_DARK":
        ok = float(state.get("brightness", 255.0)) < 128.0
    else:
        ok = True

    if not ok:
        log(f"Skipped step because condition '{cond}' was not met (state={state}).")
    return ok


def extract_json_path(data, path):
    current = data
    for part in path.split("."):
        if isinstance(current, dict):
            if part not in current:
                raise KeyError(f"Key '{part}' not found in JSON path '{path}'.")
            current = current[part]
        elif isinstance(current, list):
            try:
                idx = int(part)
            except ValueError as exc:
                raise KeyError(f"Expected integer index at '{part}' in '{path}'.") from exc
            if idx < 0 or idx >= len(current):
                raise IndexError(f"Index {idx} out of range in '{path}'.")
            current = current[idx]
        else:
            raise TypeError(f"Cannot traverse '{part}' on non-container value.")
    return current


def sleep_cancellable(seconds, check_cancelled, log=None):
    remaining = max(0.0, float(seconds))
    if log and remaining > 0:
        log(f"Waiting {remaining:.3f}s...")
    while remaining > 0:
        check_cancelled()
        slice_sec = min(0.05, remaining)
        time.sleep(slice_sec)
        remaining -= slice_sec


class WorkflowContext:
    """Shared runtime state across a single workflow run."""

    def __init__(self):
        self.playwright = None
        self.browser = None
        self.page = None
        self.browser_headless = False

        self.desktop_app = None

        # Non-invasive attached process window tracking
        self.attached_app = None
        self.attached_window = None
        self.attached_rect = None  # (left, top, right, bottom)
        self.attached_target = None

        # Latest capture, OCR, decision, and parallel outputs
        self.last_capture_path = None
        self.last_capture_region = None
        self.last_capture_state = {}
        self.extracted_texts = {}
        self.parallel_results = {}

        import requests
        self.http_session = requests.Session()

    def ensure_page(self, log, headless=False):
        from playwright.sync_api import sync_playwright

        if self.playwright is not None and self.browser_headless != bool(headless):
            self.close_browser(log)
        if self.playwright is None:
            log("Starting Playwright engine...")
            self.playwright = sync_playwright().start()
        if self.browser is None:
            mode_label = "headless" if headless else "visible UI"
            log(f"Launching Chromium ({mode_label})...")
            self.browser = self.playwright.chromium.launch(headless=bool(headless))
            self.browser_headless = bool(headless)
        if self.page is None:
            log("Opening browser page...")
            self.page = self.browser.new_page()
        return self.page

    def require_page(self):
        if self.page is None:
            raise RuntimeError("No active browser page.")
        return self.page

    def require_attached_window(self):
        if self.attached_window is None or self.attached_rect is None:
            raise RuntimeError("No attached .exe window.")
        return self.attached_window, self.attached_rect

    def close_browser(self, log):
        if self.browser is not None:
            try:
                self.browser.close()
                log("Closed browser.")
            finally:
                self.browser = None
                self.page = None
        if self.playwright is not None:
            try:
                self.playwright.stop()
                log("Stopped Playwright.")
            finally:
                self.playwright = None

    def close(self, log):
        if self.http_session is not None:
            try:
                self.http_session.close()
                log("Closed HTTP session.")
            finally:
                self.http_session = None
        self.close_browser(log)
        self.attached_app = None
        self.attached_window = None
        self.attached_rect = None
        self.desktop_app = None