from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import time
from tkinter import simpledialog
from PIL import Image
import requests
from rpa_studio.models import prompt_json_dict


def prompt_parallel_gather(log, existing):
    url = simpledialog.askstring(
        "Parallel Check 1: External API / URL",
        "External endpoint URL to query in parallel (or leave blank):",
        initialvalue=existing.get("url", "https://httpbin.org/get"),
    )
    if url is None:
        return None

    ok_params, params = prompt_json_dict(
        log,
        "Parallel Check 1: Query Params (JSON)",
        "Query params JSON object for endpoint:",
        existing.get("params", {}),
    )
    if not ok_params:
        return None

    ok_headers, headers = prompt_json_dict(
        log,
        "Parallel Check 1: Headers (JSON)",
        "Headers JSON object for endpoint:",
        existing.get("headers", {}),
    )
    if not ok_headers:
        return None

    img_path = simpledialog.askstring(
        "Parallel Check 2: Local Image File",
        "Optional local image path to inspect in parallel (or blank):",
        initialvalue=existing.get("img_path", ""),
    )
    if img_path is None:
        return None

    file_check_path = simpledialog.askstring(
        "Parallel Check 3: File / Folder Existence",
        "Optional file or folder path to check in parallel (or blank):",
        initialvalue=existing.get("file_check_path", ""),
    )
    if file_check_path is None:
        return None

    timeout_sec = simpledialog.askfloat(
        "Parallel Timeout",
        "Timeout in seconds per parallel task:",
        minvalue=1.0,
        maxvalue=60.0,
        initialvalue=float(existing.get("timeout_sec", 10.0)),
    )
    if timeout_sec is None:
        return None

    return {
        "type": "PARALLEL_GATHER",
        "url": url.strip(),
        "params": params,
        "headers": headers,
        "img_path": img_path.strip(),
        "file_check_path": file_check_path.strip(),
        "timeout_sec": float(timeout_sec),
        "summary": f"Parallel gather (api={bool(url.strip())}, img={bool(img_path.strip())}, path={bool(file_check_path.strip())})",
    }


def _task_http_check(url, params, headers, timeout_sec):
    t0 = time.perf_counter()
    resp = requests.get(url, params=params, headers=headers, timeout=timeout_sec)
    dt = time.perf_counter() - t0
    return {
        "source": "http_endpoint",
        "url": url,
        "status_code": resp.status_code,
        "elapsed_sec": round(dt, 3),
        "bytes": len(resp.content),
    }


def _task_image_info(img_path):
    p = Path(img_path)
    if not p.exists():
        raise FileNotFoundError(str(p))
    with Image.open(p) as im:
        rgb = im.convert("RGB").resize((1, 1)).getpixel((0, 0))
        return {
            "source": "image_file",
            "path": str(p),
            "size": im.size,
            "mode": im.mode,
            "avg_rgb": rgb,
        }


def _task_path_status(target_path):
    p = Path(target_path)
    return {
        "source": "filesystem_path",
        "path": str(p),
        "exists": p.exists(),
        "is_file": p.is_file(),
        "is_dir": p.is_dir(),
        "size_bytes": p.stat().st_size if p.is_file() else None,
    }


def exec_parallel_gather(ctx, step, log, check_cancelled):
    check_cancelled()
    timeout_sec = float(step.get("timeout_sec", 10.0))
    tasks = {}

    if ctx.attached_rect is not None:
        tasks["attached_window"] = lambda: {
            "source": "attached_exe",
            "target": ctx.attached_target,
            "rect": ctx.attached_rect,
            "last_capture_state": ctx.last_capture_state,
            "extracted_texts": ctx.extracted_texts,
        }

    url = (step.get("url") or "").strip()
    if url:
        params = step.get("params") or {}
        headers = step.get("headers") or {}
        tasks["external_api"] = lambda u=url, p=params, h=headers, t=timeout_sec: _task_http_check(
            u, p, h, t
        )

    img_path = (step.get("img_path") or "").strip()
    if img_path:
        tasks["image_check"] = lambda ip=img_path: _task_image_info(ip)

    file_check_path = (step.get("file_check_path") or "").strip()
    if file_check_path:
        tasks["path_check"] = lambda fp=file_check_path: _task_path_status(fp)

    if not tasks:
        log("Parallel gather had no active sources; saving current context snapshot.")
        ctx.parallel_results = {
            "attached_rect": ctx.attached_rect,
            "last_capture_state": ctx.last_capture_state,
            "extracted_texts": ctx.extracted_texts,
        }
        return

    log(f"Running {len(tasks)} parallel task(s): {list(tasks.keys())}...")
    results = {}

    with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        future_to_name = {pool.submit(fn): name for name, fn in tasks.items()}
        for fut in as_completed(future_to_name):
            check_cancelled()
            name = future_to_name[fut]
            try:
                res = fut.result(timeout=timeout_sec)
                results[name] = {"ok": True, "data": res}
                log(f"Parallel [{name}] OK -> {res}")
            except Exception as exc:
                results[name] = {"ok": False, "error": str(exc)}
                log(f"Parallel [{name}] FAILED -> {exc}")

    ctx.parallel_results = results
    ok_count = sum(1 for v in results.values() if v["ok"])
    log(f"Parallel gather completed ({ok_count}/{len(results)} succeeded).")