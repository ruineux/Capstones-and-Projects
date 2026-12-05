import threading


class StepDebugger:
    """Coordinates step-by-step pauses and before/after step trace logs."""

    def __init__(self, log_fn, status_fn):
        self._log = log_fn
        self._set_status = status_fn
        self.step_mode = False
        self._step_gate = threading.Event()
        self._stop_event = None

    def set_step_mode(self, enabled):
        self.step_mode = bool(enabled)
        if not self.step_mode:
            self._step_gate.set()
        self._log(f"Debugger Step Mode {'ENABLED' if self.step_mode else 'DISABLED'}.")

    def step_next(self):
        """Advance one step when paused in Step Mode."""
        self._step_gate.set()

    def attach_run(self, stop_event):
        self._stop_event = stop_event
        self._step_gate.set()

    def before_step(self, step_idx, total_steps, step, check_cancelled):
        check_cancelled()
        stype = step.get("type", "UNKNOWN")
        summary = step.get("summary", "")
        self._log(
            f"[DEBUGGER -> ABOUT TO RUN] Step {step_idx}/{total_steps} | Tool={stype} | {summary}"
        )

        if self.step_mode:
            self._step_gate.clear()
            self._set_status(
                f"Paused before Step {step_idx}/{total_steps} [{stype}] - click 'Step Next'"
            )
            self._log(f"[DEBUGGER PAUSED] Waiting for 'Step Next' before [{stype}]...")
            while not self._step_gate.is_set():
                check_cancelled()
                self._step_gate.wait(timeout=0.1)
            check_cancelled()
            self._set_status(f"Running Step {step_idx}/{total_steps} [{stype}]")
            self._log(f"[DEBUGGER RESUMED] Executing [{stype}] now.")

    def after_step(self, step_idx, total_steps, step, elapsed_sec):
        stype = step.get("type", "UNKNOWN")
        self._log(
            f"[DEBUGGER <- FINISHED] Step {step_idx}/{total_steps} | Tool={stype} | Elapsed={elapsed_sec:.2f}s"
        )