from rpa_studio.tools.api_tool import exec_api_request, prompt_api_request
from rpa_studio.tools.delay_tool import exec_delay, prompt_delay
from rpa_studio.tools.desktop_tool import (
    exec_app_launch,
    exec_app_type,
    prompt_app_launch,
    prompt_app_type,
)
from rpa_studio.tools.exe_attach_tool import (
    exec_exe_attach,
    exec_exe_human_action,
    exec_exe_watch_ocr,
    prompt_exe_attach,
    prompt_exe_human_action,
    prompt_exe_watch_ocr,
)
from rpa_studio.tools.image_tool import (
    exec_img_find_click,
    exec_img_inspect,
    prompt_img_find_click,
    prompt_img_inspect,
)
from rpa_studio.tools.parallel_tool import exec_parallel_gather, prompt_parallel_gather
from rpa_studio.tools.web_tool import (
    exec_web_click,
    exec_web_inspect_click,
    exec_web_open,
    exec_web_type,
    prompt_web_click,
    prompt_web_inspect_click,
    prompt_web_open,
    prompt_web_type,
)

TOOL_DEFINITIONS = [
    ("Web: Open URL", "WEB_OPEN", prompt_web_open, exec_web_open),
    ("Web: Type Into", "WEB_TYPE", prompt_web_type, exec_web_type),
    ("Web: Click Element", "WEB_CLICK", prompt_web_click, exec_web_click),
    ("Web: Inspect & Click", "WEB_INSPECT_CLICK", prompt_web_inspect_click, exec_web_inspect_click),
    ("EXE: Attach (No-Inject)", "EXE_ATTACH", prompt_exe_attach, exec_exe_attach),
    ("EXE: Watch & OCR", "EXE_WATCH_OCR", prompt_exe_watch_ocr, exec_exe_watch_ocr),
    ("EXE: Repeat Input", "EXE_HUMAN_ACTION", prompt_exe_human_action, exec_exe_human_action),
    ("Parallel: Gather Info", "PARALLEL_GATHER", prompt_parallel_gather, exec_parallel_gather),
    ("Desktop: Launch App", "APP_LAUNCH", prompt_app_launch, exec_app_launch),
    ("Desktop: Silent Type", "APP_TYPE", prompt_app_type, exec_app_type),
    ("API: Request & Check", "API_REQUEST", prompt_api_request, exec_api_request),
    ("Image: Inspect File", "IMG_INSPECT", prompt_img_inspect, exec_img_inspect),
    ("Image: Screen Find/Click", "IMG_FIND_CLICK", prompt_img_find_click, exec_img_find_click),
    ("Delay / Wait", "DELAY", prompt_delay, exec_delay),
]

EXECUTORS_BY_TYPE = {step_type: executor for _, step_type, _, executor in TOOL_DEFINITIONS}
PROMPTERS_BY_TYPE = {step_type: prompter for _, step_type, prompter, _ in TOOL_DEFINITIONS}
LOG_AWARE_PROMPTERS = {"API_REQUEST", "PARALLEL_GATHER"}