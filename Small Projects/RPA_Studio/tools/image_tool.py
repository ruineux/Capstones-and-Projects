from pathlib import Path
import time
from tkinter import messagebox, simpledialog
from PIL import Image

try:
    import pyautogui
    HAS_PYAUTOGUI = True
except ImportError:
    HAS_PYAUTOGUI = False


def prompt_img_inspect(existing):
    img_path = simpledialog.askstring(
        "Image: Inspect File",
        "Path to image file:",
        initialvalue=existing.get("img_path", ""),
    )
    if not img_path:
        return None
    expected_mode = simpledialog.askstring(
        "Image: Mode Check",
        "Optional expected mode (RGB, RGBA, L, or blank):",
        initialvalue=existing.get("expected_mode", ""),
    )
    if expected_mode is None:
        return None
    clean_path = img_path.strip()
    return {
        "type": "IMG_INSPECT",
        "img_path": clean_path,
        "expected_mode": expected_mode.strip().upper(),
        "summary": f"Inspect image '{clean_path}'",
    }


def prompt_img_find_click(existing):
    template_path = simpledialog.askstring(
        "Image: Screen Find & Click",
        "Path to template image:",
        initialvalue=existing.get("template_path", ""),
    )
    if not template_path:
        return None
    confidence = simpledialog.askfloat(
        "Image: Confidence",
        "Confidence threshold (0.1 to 1.0):",
        minvalue=0.1,
        maxvalue=1.0,
        initialvalue=float(existing.get("confidence", 0.85)),
    )
    if confidence is None:
        return None
    grayscale = messagebox.askyesno("Image: Grayscale", "Use grayscale matching?")
    click_match = messagebox.askyesno("Image: Click Match", "Click matched center?")
    timeout_sec = simpledialog.askfloat(
        "Image: Search Timeout",
        "Search timeout (seconds):",
        minvalue=0.5,
        maxvalue=120.0,
        initialvalue=float(existing.get("timeout_sec", 10.0)),
    )
    if timeout_sec is None:
        return None
    clean_tpl = template_path.strip()
    verb = "Find & Click" if click_match else "Find"
    return {
        "type": "IMG_FIND_CLICK",
        "template_path": clean_tpl,
        "confidence": float(confidence),
        "grayscale": bool(grayscale),
        "click_match": bool(click_match),
        "timeout_sec": float(timeout_sec),
        "summary": f"{verb} '{clean_tpl}' (conf={confidence:.2f})",
    }


def exec_img_inspect(ctx, step, log, check_cancelled):
    check_cancelled()
    img_path = Path(step["img_path"])
    expected_mode = (step.get("expected_mode") or "").strip().upper()
    if not img_path.exists():
        raise FileNotFoundError(str(img_path))

    with Image.open(img_path) as img:
        w, h = img.size
        mode = img.mode
        fmt = img.format
        avg_rgb = img.convert("RGB").resize((1, 1)).getpixel((0, 0))

    log(f"Image -> format={fmt} | size={w}x{h} | mode={mode} | avg_rgb={avg_rgb}")
    if expected_mode and mode != expected_mode:
        raise AssertionError(f"Expected mode '{expected_mode}', got '{mode}'.")


def exec_img_find_click(ctx, step, log, check_cancelled):
    check_cancelled()
    if not HAS_PYAUTOGUI:
        raise RuntimeError("pyautogui is required for screen image matching.")
    template_path = Path(step["template_path"])
    if not template_path.exists():
        raise FileNotFoundError(str(template_path))

    confidence = float(step.get("confidence", 0.85))
    grayscale = bool(step.get("grayscale", False))
    click_match = bool(step.get("click_match", True))
    timeout_sec = float(step.get("timeout_sec", 10.0))

    log(f"Searching screen for '{template_path}' (conf={confidence:.2f})...")
    deadline = time.perf_counter() + timeout_sec
    box = None
    last_exc = None

    while time.perf_counter() <= deadline:
        check_cancelled()
        try:
            box = pyautogui.locateOnScreen(
                str(template_path), confidence=confidence, grayscale=grayscale
            )
        except Exception as exc:
            last_exc = exc
            box = None
        if box is not None:
            break
        time.sleep(0.25)

    if box is None:
        raise TimeoutError(
            f"Image '{template_path}' not found within {timeout_sec:.1f}s ({last_exc or 'no match'})."
        )

    center = pyautogui.center(box)
    ctx.last_capture_state["matched"] = True
    ctx.last_capture_state["match_center"] = (center.x, center.y)
    log(f"Found image at box={box}, center=({center.x}, {center.y}).")
    if click_match:
        check_cancelled()
        pyautogui.click(center.x, center.y)
        log(f"Clicked ({center.x}, {center.y}).")