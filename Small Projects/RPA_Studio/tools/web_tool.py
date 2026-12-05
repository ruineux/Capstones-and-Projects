from pathlib import Path
from tkinter import messagebox, simpledialog


def prompt_web_open(existing):
    url = simpledialog.askstring(
        "Web: Open URL",
        "Enter URL (e.g., https://httpbin.org):",
        initialvalue=existing.get("url", ""),
    )
    if not url:
        return None
    headless = messagebox.askyesno(
        "Browser Visibility",
        "Run browser HEADLESS (invisible)?\n\nChoose 'No' to watch the browser UI (recommended for debugging).",
    )
    timeout_sec = simpledialog.askfloat(
        "Navigation Timeout",
        "Timeout in seconds:",
        minvalue=1.0,
        initialvalue=float(existing.get("timeout_sec", 30.0)),
    )
    if timeout_sec is None:
        return None
    snap_path = simpledialog.askstring(
        "Web: Optional Page Screenshot",
        "Optional PNG path after page load (or blank):",
        initialvalue=existing.get("snap_path", ""),
    )
    if snap_path is None:
        return None

    clean_url = url.strip()
    vis_tag = "headless" if headless else "visible-UI"
    return {
        "type": "WEB_OPEN",
        "url": clean_url,
        "headless": bool(headless),
        "timeout_sec": float(timeout_sec),
        "snap_path": snap_path.strip(),
        "summary": f"Open {clean_url} [{vis_tag}]",
    }


def prompt_web_type(existing):
    selector = simpledialog.askstring(
        "Web: Type Into",
        "CSS Selector (e.g., input[name='custname']):",
        initialvalue=existing.get("selector", ""),
    )
    if not selector:
        return None
    text = simpledialog.askstring(
        "Web: Type Into",
        "Text to type:",
        initialvalue=existing.get("text", ""),
    )
    if text is None:
        return None
    timeout_sec = simpledialog.askfloat(
        "Action Timeout",
        "Timeout in seconds:",
        minvalue=1.0,
        initialvalue=float(existing.get("timeout_sec", 10.0)),
    )
    if timeout_sec is None:
        return None
    clean_sel = selector.strip()
    return {
        "type": "WEB_TYPE",
        "selector": clean_sel,
        "text": text,
        "timeout_sec": float(timeout_sec),
        "summary": f"Type '{text}' into {clean_sel}",
    }


def prompt_web_click(existing):
    selector = simpledialog.askstring(
        "Web: Click",
        "CSS Selector (e.g., button[type='submit']):",
        initialvalue=existing.get("selector", ""),
    )
    if not selector:
        return None
    timeout_sec = simpledialog.askfloat(
        "Action Timeout",
        "Timeout in seconds:",
        minvalue=1.0,
        initialvalue=float(existing.get("timeout_sec", 10.0)),
    )
    if timeout_sec is None:
        return None
    clean_sel = selector.strip()
    return {
        "type": "WEB_CLICK",
        "selector": clean_sel,
        "timeout_sec": float(timeout_sec),
        "summary": f"Click {clean_sel}",
    }


def prompt_web_inspect_click(existing):
    selector = simpledialog.askstring(
        "Web: Inspect Element",
        "CSS Selector to inspect (e.g., a, button, #submit):",
        initialvalue=existing.get("selector", ""),
    )
    if not selector:
        return None
    attr_name = simpledialog.askstring(
        "Web: Inspect Attribute",
        "Attribute name to read (e.g., href, id, class, or blank):",
        initialvalue=existing.get("attr_name", "href"),
    )
    if attr_name is None:
        return None
    snap_path = simpledialog.askstring(
        "Web: Element Snapshot",
        "Optional PNG file path for element screenshot (or blank):",
        initialvalue=existing.get("snap_path", ""),
    )
    if snap_path is None:
        return None
    click_after = messagebox.askyesno(
        "Web: Click Element",
        "Click this element after inspecting its details?",
    )
    timeout_sec = simpledialog.askfloat(
        "Action Timeout",
        "Timeout in seconds:",
        minvalue=1.0,
        initialvalue=float(existing.get("timeout_sec", 10.0)),
    )
    if timeout_sec is None:
        return None
    clean_sel = selector.strip()
    verb = "Inspect & Click" if click_after else "Inspect"
    return {
        "type": "WEB_INSPECT_CLICK",
        "selector": clean_sel,
        "attr_name": attr_name.strip(),
        "snap_path": snap_path.strip(),
        "click_after": bool(click_after),
        "timeout_sec": float(timeout_sec),
        "summary": f"{verb} {clean_sel}",
    }


def exec_web_open(ctx, step, log, check_cancelled):
    check_cancelled()
    headless = bool(step.get("headless", False))
    page = ctx.ensure_page(log, headless=headless)
    timeout_ms = int(float(step.get("timeout_sec", 30.0)) * 1000)
    url = step["url"]
    log(f"Navigating to '{url}' (headless={headless}, timeout={timeout_ms}ms)...")
    page.goto(url, timeout=timeout_ms)
    check_cancelled()
    log(f"Loaded '{page.title()}' ({page.url}).")

    snap_path = (step.get("snap_path") or "").strip()
    if snap_path:
        out = Path(snap_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(out))
        log(f"Captured browser screenshot to '{out}'.")


def exec_web_type(ctx, step, log, check_cancelled):
    check_cancelled()
    page = ctx.require_page()
    timeout_ms = int(float(step.get("timeout_sec", 10.0)) * 1000)
    selector = step["selector"]
    log(f"Filling '{selector}'...")
    page.fill(selector, step["text"], timeout=timeout_ms)
    log(f"Filled '{selector}'.")


def exec_web_click(ctx, step, log, check_cancelled):
    check_cancelled()
    page = ctx.require_page()
    timeout_ms = int(float(step.get("timeout_sec", 10.0)) * 1000)
    selector = step["selector"]
    log(f"Clicking '{selector}'...")
    page.click(selector, timeout=timeout_ms)
    log(f"Clicked '{selector}'.")


def exec_web_inspect_click(ctx, step, log, check_cancelled):
    check_cancelled()
    page = ctx.require_page()
    timeout_ms = int(float(step.get("timeout_sec", 10.0)) * 1000)
    selector = step["selector"]
    attr_name = (step.get("attr_name") or "").strip()
    snap_path = (step.get("snap_path") or "").strip()
    click_after = bool(step.get("click_after", False))

    matches = page.locator(selector)
    target = matches.first
    log(f"Inspecting first match for '{selector}'...")
    target.wait_for(state="attached", timeout=timeout_ms)
    check_cancelled()

    count = matches.count()
    visible = target.is_visible()
    box = target.bounding_box()
    tag = target.evaluate("el => el.tagName.toLowerCase()")
    try:
        text = " ".join((target.inner_text(timeout=min(timeout_ms, 3000)) or "").split())[:120]
    except Exception:
        text = " ".join((target.text_content() or "").split())[:120]

    log(
        f"DOM Info -> tag=<{tag}> | matches={count} | visible={visible} | box={box} | text={text!r}"
    )
    if attr_name:
        val = target.get_attribute(attr_name, timeout=timeout_ms)
        log(f"DOM Attribute -> {attr_name}={val!r}")

    if snap_path:
        out = Path(snap_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        target.screenshot(path=str(out), timeout=timeout_ms)
        log(f"Saved element screenshot to '{out}'.")

    if click_after:
        check_cancelled()
        log(f"Clicking '{selector}'...")
        target.click(timeout=timeout_ms)
        log(f"Clicked '{selector}'.")