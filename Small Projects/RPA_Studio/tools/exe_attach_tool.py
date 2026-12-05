from pathlib import Path
from tkinter import messagebox, simpledialog
from PIL import ImageOps
from rpa_studio.models import sleep_cancellable

try:
    import pyautogui
    HAS_PYAUTOGUI = True
except ImportError:
    HAS_PYAUTOGUI = False

try:
    import pydirectinput
    HAS_PYDIRECTINPUT = True
except ImportError:
    HAS_PYDIRECTINPUT = False

try:
    from pywinauto.application import Application
    HAS_PYWINAUTO = True
except ImportError:
    HAS_PYWINAUTO = False

try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

try:
    import pytesseract
    HAS_PYTESSERACT = True
except ImportError:
    HAS_PYTESSERACT = False


def _find_pids_by_exe_name(exe_name):
    target = exe_name.strip().lower()
    if not target or not HAS_PSUTIL:
        return []
    pids = []
    for proc in psutil.process_iter(["pid", "name"]):
        try:
            pname = (proc.info.get("name") or "").lower()
            if pname == target or pname == f"{target}.exe":
                pids.append(proc.info["pid"])
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return pids


def refresh_attached_rect(ctx):
    win, _ = ctx.require_attached_window()
    rect = win.rectangle()
    ctx.attached_rect = (rect.left, rect.top, rect.right, rect.bottom)
    return ctx.attached_rect


def capture_window_or_section(
    ctx,
    scope="WINDOW",
    dx=0,
    dy=0,
    width=0,
    height=0,
    save_path="",
    default_save="rpa_watch_capture.png",
):
    if not HAS_PYAUTOGUI:
        raise RuntimeError("pyautogui and Pillow are required for screen capture.")

    w_left, w_top, w_right, w_bottom = refresh_attached_rect(ctx)
    win_w = max(1, w_right - w_left)
    win_h = max(1, w_bottom - w_top)

    clean_scope = (scope or "WINDOW").upper()
    if clean_scope == "SECTION":
        cap_left = w_left + int(dx)
        cap_top = w_top + int(dy)
        cap_w = max(1, int(width))
        cap_h = max(1, int(height))
    else:
        cap_left, cap_top, cap_w, cap_h = w_left, w_top, win_w, win_h

    region = (cap_left, cap_top, cap_w, cap_h)
    shot = pyautogui.screenshot(region=region)
    rgb_shot = shot.convert("RGB")
    avg_rgb = rgb_shot.resize((1, 1)).getpixel((0, 0))
    brightness = sum(avg_rgb) / 3.0

    out_path = Path(save_path.strip() or default_save)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    shot.save(out_path)

    return {
        "image": shot,
        "rgb_image": rgb_shot,
        "region": region,
        "saved_path": str(out_path),
        "avg_rgb": avg_rgb,
        "brightness": round(brightness, 2),
    }


def extract_ocr_from_image(rgb_image, psm=6):
    if not HAS_PYTESSERACT:
        raise RuntimeError(
            "pytesseract is not installed. Install pytesseract and the Tesseract OCR engine."
        )
    gray = ImageOps.grayscale(rgb_image)
    w, h = gray.size
    scaled = gray.resize((max(1, w * 2), max(1, h * 2)))
    config = f"--psm {int(psm)}"
    raw_text = pytesseract.image_to_string(scaled, config=config) or ""
    return " ".join(raw_text.split())


def prompt_exe_attach(existing):
    target = simpledialog.askstring(
        "EXE: Attach (No-Inject)",
        "Running .exe name (e.g., game.exe / notepad.exe) or PID:",
        initialvalue=existing.get("target", "notepad.exe"),
    )
    if not target:
        return None
    title_regex = simpledialog.askstring(
        "EXE: Window Title Filter",
        "Optional window title filter (leave blank for top window):",
        initialvalue=existing.get("title_regex", ""),
    )
    if title_regex is None:
        return None
    bring_front = messagebox.askyesno(
        "EXE: Focus Window",
        "Bring window to front before watching or acting?",
    )
    clean_target = target.strip()
    return {
        "type": "EXE_ATTACH",
        "target": clean_target,
        "title_regex": title_regex.strip(),
        "bring_front": bool(bring_front),
        "summary": f"Attach '{clean_target}' (no-inject)",
    }


def prompt_exe_watch_ocr(existing):
    label = simpledialog.askstring(
        "Watch Region Label",
        "Name for this watched area (e.g., hp_bar, quest_prompt, status_box):",
        initialvalue=existing.get("label", "watched_area"),
    )
    if not label:
        return None
    scope = simpledialog.askstring(
        "Watch Scope",
        "Capture 'WINDOW' (whole app) or 'SECTION' (specific area):",
        initialvalue=existing.get("scope", "SECTION"),
    )
    if not scope:
        return None
    clean_scope = scope.strip().upper()
    if clean_scope not in {"WINDOW", "SECTION"}:
        clean_scope = "SECTION"

    dx = dy = width = height = 0
    if clean_scope == "SECTION":
        dx = simpledialog.askinteger(
            "Section X Offset",
            "Left offset (px) from attached window left:",
            initialvalue=int(existing.get("dx", 20)),
        )
        if dx is None:
            return None
        dy = simpledialog.askinteger(
            "Section Y Offset",
            "Top offset (px) from attached window top:",
            initialvalue=int(existing.get("dy", 20)),
        )
        if dy is None:
            return None
        width = simpledialog.askinteger(
            "Section Width",
            "Width (px):",
            minvalue=1,
            initialvalue=int(existing.get("width", 280)),
        )
        if width is None:
            return None
        height = simpledialog.askinteger(
            "Section Height",
            "Height (px):",
            minvalue=1,
            initialvalue=int(existing.get("height", 90)),
        )
        if height is None:
            return None

    enable_ocr = messagebox.askyesno(
        "Extract Text (OCR)",
        "Extract readable text from this captured area using OCR?",
    )
    look_for_text = ""
    psm = 6
    if enable_ocr:
        look_for_text = simpledialog.askstring(
            "Text to Look For",
            "Text substring to look for in extracted text (optional):",
            initialvalue=existing.get("look_for_text", ""),
        )
        if look_for_text is None:
            return None
        psm = simpledialog.askinteger(
            "OCR Page Mode (--psm)",
            "Tesseract PSM (6 = block of text, 7 = single line, 11 = sparse text):",
            minvalue=3,
            maxvalue=13,
            initialvalue=int(existing.get("psm", 6)),
        )
        if psm is None:
            return None

    template_path = simpledialog.askstring(
        "Template Match (Optional)",
        "Optional template image path to look for inside area (or blank):",
        initialvalue=existing.get("template_path", ""),
    )
    if template_path is None:
        return None

    confidence = simpledialog.askfloat(
        "Match Confidence",
        "Template confidence threshold (0.1 to 1.0):",
        minvalue=0.1,
        maxvalue=1.0,
        initialvalue=float(existing.get("confidence", 0.85)),
    )
    if confidence is None:
        return None

    save_path = simpledialog.askstring(
        "Save Capture PNG",
        "Optional PNG file path to save captured area (or blank):",
        initialvalue=existing.get("save_path", ""),
    )
    if save_path is None:
        return None

    clean_label = label.strip()
    clean_tpl = template_path.strip()
    ocr_tag = " + OCR" if enable_ocr else ""
    tpl_tag = " + tpl" if clean_tpl else ""
    return {
        "type": "EXE_WATCH_OCR",
        "label": clean_label,
        "scope": clean_scope,
        "dx": int(dx or 0),
        "dy": int(dy or 0),
        "width": int(width or 0),
        "height": int(height or 0),
        "enable_ocr": bool(enable_ocr),
        "look_for_text": (look_for_text or "").strip(),
        "psm": int(psm),
        "template_path": clean_tpl,
        "confidence": float(confidence),
        "save_path": save_path.strip(),
        "summary": f"Watch '{clean_label}' [{clean_scope}]{ocr_tag}{tpl_tag}",
    }


def prompt_exe_human_action(existing):
    action = simpledialog.askstring(
        "Repeat Input Action",
        "Action: KEY_PRESS, TYPE, MOVE, CLICK, or DOUBLE_CLICK:",
        initialvalue=existing.get("action", "KEY_PRESS"),
    )
    if not action:
        return None
    clean_action = action.strip().upper()
    if clean_action not in {"KEY_PRESS", "TYPE", "MOVE", "CLICK", "DOUBLE_CLICK"}:
        messagebox.showerror("Invalid Action", f"Unsupported action '{clean_action}'.")
        return None

    key_name = ""
    text_to_type = ""
    use_last_match = False
    offset_x = 0
    offset_y = 0

    if clean_action == "KEY_PRESS":
        key_name = simpledialog.askstring(
            "Key Name",
            "Key to press (e.g., space, enter, e, f, up, down, left, right, esc):",
            initialvalue=existing.get("key_name", "space"),
        )
        if not key_name:
            return None
        key_name = key_name.strip().lower()
    elif clean_action == "TYPE":
        text_to_type = simpledialog.askstring(
            "Text Sequence",
            "Text to type (repeated n times if repeat > 1):",
            initialvalue=existing.get("text", ""),
        )
        if text_to_type is None:
            return None
    else:
        use_last_match = messagebox.askyesno(
            "Target Anchor",
            "Anchor to last matched template center if available?\n\nChoose 'No' to anchor to attached window top-left.",
        )
        offset_x = simpledialog.askinteger(
            "X Offset",
            "X offset (px) from anchor:",
            initialvalue=int(existing.get("offset_x", 50)),
        )
        if offset_x is None:
            return None
        offset_y = simpledialog.askinteger(
            "Y Offset",
            "Y offset (px) from anchor:",
            initialvalue=int(existing.get("offset_y", 50)),
        )
        if offset_y is None:
            return None

    repeat_count = simpledialog.askinteger(
        "Repeat Count (n times)",
        "How many times (n) should this action run?",
        minvalue=1,
        maxvalue=1000,
        initialvalue=int(existing.get("repeat_count", 1)),
    )
    if repeat_count is None:
        return None

    interval_sec = simpledialog.askfloat(
        "Wait Between Presses (Seconds)",
        "Wait time in seconds between each repetition (e.g., 0.1 or 0.5):",
        minvalue=0.0,
        maxvalue=60.0,
        initialvalue=float(existing.get("interval_sec", 0.1)),
    )
    if interval_sec is None:
        return None

    move_duration_sec = simpledialog.askfloat(
        "Mouse Move Duration (Seconds)",
        "Smooth cursor travel time in seconds (for MOVE/CLICK/DOUBLE_CLICK):",
        minvalue=0.0,
        maxvalue=10.0,
        initialvalue=float(existing.get("move_duration_sec", 0.35)),
    )
    if move_duration_sec is None:
        return None

    detail = key_name if clean_action == "KEY_PRESS" else clean_action
    return {
        "type": "EXE_HUMAN_ACTION",
        "action": clean_action,
        "key_name": key_name,
        "text": text_to_type,
        "use_last_match": bool(use_last_match),
        "offset_x": int(offset_x or 0),
        "offset_y": int(offset_y or 0),
        "repeat_count": int(repeat_count),
        "interval_sec": float(interval_sec),
        "move_duration_sec": float(move_duration_sec),
        "summary": f"{detail} x{repeat_count} (every {interval_sec}s)",
    }


def exec_exe_attach(ctx, step, log, check_cancelled):
    check_cancelled()
    if not HAS_PYWINAUTO:
        raise RuntimeError("pywinauto is required to locate running .exe windows.")

    target = step["target"].strip()
    title_regex = (step.get("title_regex") or "").strip()
    bring_front = bool(step.get("bring_front", True))

    log(f"Locating running process/window '{target}' (no-inject watch)...")
    if target.isdigit():
        app = Application(backend="uia").connect(process=int(target))
    else:
        pids = _find_pids_by_exe_name(target)
        if pids:
            log(f"Found PID(s) {pids} for '{target}'. Connecting to PID {pids[0]}...")
            app = Application(backend="uia").connect(process=pids[0])
        elif title_regex:
            app = Application(backend="uia").connect(title_re=title_regex)
        else:
            app = Application(backend="uia").connect(path=target)

    win = app.window(title_re=title_regex) if title_regex else app.top_window()
    win.wait("exists", timeout=10)
    if bring_front:
        try:
            win.set_focus()
        except Exception:
            pass

    rect = win.rectangle()
    ctx.attached_app = app
    ctx.attached_window = win
    ctx.attached_target = target
    ctx.attached_rect = (rect.left, rect.top, rect.right, rect.bottom)

    try:
        wtitle = win.window_text()
    except Exception:
        wtitle = "<unknown>"

    log(
        f"Attached (watch mode) to '{wtitle}' | rect=({rect.left}, {rect.top}, {rect.right}, {rect.bottom}) size={rect.width()}x{rect.height()}"
    )


def exec_exe_watch_ocr(ctx, step, log, check_cancelled):
    check_cancelled()
    label = step.get("label", "watched_area")
    cap = capture_window_or_section(
        ctx,
        scope=step.get("scope", "SECTION"),
        dx=step.get("dx", 0),
        dy=step.get("dy", 0),
        width=step.get("width", 0),
        height=step.get("height", 0),
        save_path=step.get("save_path", ""),
        default_save=f"rpa_watch_{label}.png",
    )
    check_cancelled()

    ctx.last_capture_path = cap["saved_path"]
    ctx.last_capture_region = cap["region"]

    matched = False
    match_center = None
    tpl_path = (step.get("template_path") or "").strip()
    confidence = float(step.get("confidence", 0.85))
    cap_left, cap_top, _, _ = cap["region"]

    if tpl_path:
        tpl_file = Path(tpl_path)
        if not tpl_file.exists():
            raise FileNotFoundError(str(tpl_file))
        try:
            box = pyautogui.locate(str(tpl_file), cap["rgb_image"], confidence=confidence)
        except Exception:
            box = None
        if box is not None:
            matched = True
            c = pyautogui.center(box)
            match_center = (cap_left + c.x, cap_top + c.y)
            log(f"Watch '{label}': template matched at screen center {match_center}.")
        else:
            log(f"Watch '{label}': template did not match.")

    extracted_text = ""
    text_found = False
    look_for = (step.get("look_for_text") or "").strip()
    if step.get("enable_ocr", False):
        psm = int(step.get("psm", 6))
        extracted_text = extract_ocr_from_image(cap["rgb_image"], psm=psm)
        ctx.extracted_texts[label] = extracted_text
        if look_for:
            text_found = look_for.lower() in extracted_text.lower()
        log(
            f"Watch '{label}' OCR text={extracted_text!r} | look_for={look_for!r} -> text_found={text_found}"
        )

    brightness = cap["brightness"]
    decision = "MATCH" if matched else ("BRIGHT" if brightness >= 128.0 else "DARK")
    ctx.last_capture_state = {
        "label": label,
        "region": cap["region"],
        "avg_rgb": cap["avg_rgb"],
        "brightness": brightness,
        "matched": matched,
        "match_center": match_center,
        "extracted_text": extracted_text,
        "text_found": text_found,
        "decision": decision,
    }
    log(
        f"Watch '{label}' summary -> region={cap['region']} | brightness={brightness} | matched={matched} | text_found={text_found} | decision={decision}"
    )


def _send_single_key(key_name):
    if HAS_PYDIRECTINPUT:
        pydirectinput.press(key_name)
    else:
        pyautogui.press(key_name)


def exec_exe_human_action(ctx, step, log, check_cancelled):
    check_cancelled()
    if not HAS_PYAUTOGUI and not HAS_PYDIRECTINPUT:
        raise RuntimeError("Install pyautogui (and optionally pydirectinput) for input actions.")

    w_left, w_top, _, _ = refresh_attached_rect(ctx)
    action = (step.get("action") or "KEY_PRESS").upper()
    repeat_count = max(1, int(step.get("repeat_count", 1)))
    interval_sec = max(0.0, float(step.get("interval_sec", 0.1)))
    move_duration = max(0.0, float(step.get("move_duration_sec", 0.35)))

    if action == "KEY_PRESS":
        key_name = step["key_name"]
        for i in range(1, repeat_count + 1):
            check_cancelled()
            _send_single_key(key_name)
            log(f"Key '{key_name}' pressed ({i}/{repeat_count}).")
            if i < repeat_count and interval_sec > 0:
                sleep_cancellable(interval_sec, check_cancelled)
        return

    if action == "TYPE":
        text = step.get("text", "")
        for i in range(1, repeat_count + 1):
            check_cancelled()
            if HAS_PYDIRECTINPUT:
                pydirectinput.typewrite(text, interval=0.02)
            else:
                pyautogui.write(text, interval=0.02)
            log(f"Typed text ({i}/{repeat_count}).")
            if i < repeat_count and interval_sec > 0:
                sleep_cancellable(interval_sec, check_cancelled)
        return

    use_last_match = bool(step.get("use_last_match", False))
    ox = int(step.get("offset_x", 0))
    oy = int(step.get("offset_y", 0))
    match_center = ctx.last_capture_state.get("match_center")

    if use_last_match and match_center is not None:
        target_x = int(match_center[0]) + ox
        target_y = int(match_center[1]) + oy
    else:
        target_x = w_left + ox
        target_y = w_top + oy

    tween_fn = getattr(pyautogui, "easeInOutQuad", pyautogui.linear)
    for i in range(1, repeat_count + 1):
        check_cancelled()
        pyautogui.moveTo(target_x, target_y, duration=move_duration, tween=tween_fn)
        check_cancelled()
        if action == "MOVE":
            log(f"Moved cursor to ({target_x}, {target_y}) ({i}/{repeat_count}).")
        elif action == "CLICK":
            if HAS_PYDIRECTINPUT:
                pydirectinput.click(target_x, target_y)
            else:
                pyautogui.click(target_x, target_y)
            log(f"Clicked ({target_x}, {target_y}) ({i}/{repeat_count}).")
        elif action == "DOUBLE_CLICK":
            pyautogui.doubleClick(target_x, target_y)
            log(f"Double-clicked ({target_x}, {target_y}) ({i}/{repeat_count}).")

        if i < repeat_count and interval_sec > 0:
            sleep_cancellable(interval_sec, check_cancelled)