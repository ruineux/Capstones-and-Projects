import json
import time
from tkinter import messagebox, simpledialog
from rpa_studio.models import extract_json_path, prompt_json_dict


def prompt_api_request(log, existing):
    method_raw = simpledialog.askstring(
        "API: HTTP Method",
        "Method (GET, POST, PUT, PATCH, DELETE):",
        initialvalue=existing.get("method", "GET"),
    )
    if not method_raw:
        return None
    method = method_raw.strip().upper()
    if method not in {"GET", "POST", "PUT", "PATCH", "DELETE"}:
        messagebox.showerror("Invalid Method", f"Unsupported HTTP method: {method}")
        return None

    url = simpledialog.askstring(
        "API: Endpoint URL",
        "URL (e.g., https://httpbin.org/get):",
        initialvalue=existing.get("url", "https://httpbin.org/get"),
    )
    if not url:
        return None

    ok_headers, headers = prompt_json_dict(
        log,
        "API: Headers (JSON)",
        "Headers JSON object:",
        existing.get("headers", {}),
    )
    if not ok_headers:
        return None

    ok_params, params = prompt_json_dict(
        log,
        "API: Query Params (JSON)",
        "Query params JSON object:",
        existing.get("params", {}),
    )
    if not ok_params:
        return None

    body = simpledialog.askstring(
        "API: Request Body",
        "Optional JSON or text body:",
        initialvalue=existing.get("body", ""),
    )
    if body is None:
        return None

    expected_status = simpledialog.askinteger(
        "API: Expected Status",
        "Expected HTTP status code (0 to skip):",
        minvalue=0,
        maxvalue=599,
        initialvalue=int(existing.get("expected_status", 200)),
    )
    if expected_status is None:
        return None

    max_time_sec = simpledialog.askfloat(
        "API: Max Response Time",
        "Max response time in seconds (0 to skip):",
        minvalue=0.0,
        initialvalue=float(existing.get("max_time_sec", 5.0)),
    )
    if max_time_sec is None:
        return None

    body_check = simpledialog.askstring(
        "API: Body Check",
        "JSON path 'key.subkey=value' or substring (optional):",
        initialvalue=existing.get("body_check", ""),
    )
    if body_check is None:
        return None

    header_check = simpledialog.askstring(
        "API: Header Check",
        "Response header check 'Header-Name: expected' (optional):",
        initialvalue=existing.get("header_check", ""),
    )
    if header_check is None:
        return None

    timeout_sec = simpledialog.askfloat(
        "API: Request Timeout",
        "Read timeout in seconds:",
        minvalue=1.0,
        initialvalue=float(existing.get("timeout_sec", 15.0)),
    )
    if timeout_sec is None:
        return None

    clean_url = url.strip()
    status_label = f"status={expected_status}" if expected_status > 0 else "any status"
    return {
        "type": "API_REQUEST",
        "method": method,
        "url": clean_url,
        "headers": headers,
        "params": params,
        "body": body.strip(),
        "expected_status": int(expected_status),
        "max_time_sec": float(max_time_sec),
        "body_check": body_check.strip(),
        "header_check": header_check.strip(),
        "timeout_sec": float(timeout_sec),
        "summary": f"{method} {clean_url} ({status_label})",
    }


def exec_api_request(ctx, step, log, check_cancelled):
    check_cancelled()
    method = step["method"]
    url = step["url"]
    headers = step.get("headers") or {}
    params = step.get("params") or {}
    raw_body = step.get("body") or ""
    timeout_sec = float(step.get("timeout_sec", 15.0))
    expected_status = int(step.get("expected_status", 200))
    max_time_sec = float(step.get("max_time_sec", 0.0))
    body_check = (step.get("body_check") or "").strip()
    header_check = (step.get("header_check") or "").strip()

    req_kwargs = {
        "headers": headers,
        "params": params,
        "timeout": (min(5.0, timeout_sec), timeout_sec),
    }
    if raw_body:
        try:
            req_kwargs["json"] = json.loads(raw_body)
            body_mode = "JSON"
        except json.JSONDecodeError:
            req_kwargs["data"] = raw_body
            body_mode = "TEXT"
    else:
        body_mode = "NONE"

    log(
        f"Sending {method} '{url}' | params={list(params.keys())} | headers={list(headers.keys())} | body={body_mode}"
    )
    t0 = time.perf_counter()
    resp = ctx.http_session.request(method, url, **req_kwargs)
    elapsed = time.perf_counter() - t0
    check_cancelled()

    log(
        f"Response HTTP {resp.status_code} ({resp.reason}) in {elapsed:.3f}s | bytes={len(resp.content)}"
    )

    if expected_status > 0 and resp.status_code != expected_status:
        raise AssertionError(
            f"Expected HTTP {expected_status}, got {resp.status_code}. Body: {resp.text[:200]!r}"
        )
    if expected_status > 0:
        log(f"API Check OK: status == {expected_status}")

    if max_time_sec > 0.0 and elapsed > max_time_sec:
        raise AssertionError(
            f"Response time {elapsed:.3f}s exceeded max {max_time_sec:.3f}s."
        )
    if max_time_sec > 0.0:
        log(f"API Check OK: time {elapsed:.3f}s <= {max_time_sec:.3f}s")

    if header_check:
        if ":" not in header_check:
            raise ValueError(f"Invalid header_check '{header_check}'. Use 'Header: value'.")
        h_name, h_val = [part.strip() for part in header_check.split(":", 1)]
        actual = resp.headers.get(h_name)
        if actual is None or h_val not in actual:
            raise AssertionError(
                f"Header '{h_name}' expected '{h_val}', got {actual!r}."
            )
        log(f"API Check OK: header '{h_name}' contains '{h_val}'")

    if body_check:
        if "=" in body_check:
            json_path, expected_val = [part.strip() for part in body_check.split("=", 1)]
            actual_val = extract_json_path(resp.json(), json_path)
            if str(actual_val) != expected_val:
                raise AssertionError(
                    f"JSON '{json_path}' expected '{expected_val}', got '{actual_val}'."
                )
            log(f"API Check OK: JSON '{json_path}' == '{expected_val}'")
        else:
            if body_check not in resp.text:
                raise AssertionError(f"Body text '{body_check}' not found.")
            log(f"API Check OK: body contains '{body_check}'")