import time
from rpa_studio.models import (
    WorkflowCancelledError,
    WorkflowContext,
    format_readable_error,
    should_run_step,
    sleep_cancellable,
)
from rpa_studio.tools import EXECUTORS_BY_TYPE


class WorkflowRunner:
    """Runs workflow steps with step debugger hooks, conditions, retries, and timers."""

    def __init__(self, log_fn, status_fn, total_time_fn, step_time_fn, done_fn, debugger):
        self._log = log_fn
        self._set_status = status_fn
        self._set_total_time = total_time_fn
        self._set_step_time = step_time_fn
        self._on_done = done_fn
        self._debugger = debugger

    def run(self, steps, stop_event, run_start_time):
        ctx = WorkflowContext()
        total_steps = len(steps)
        self._debugger.attach_run(stop_event)

        def check_cancelled():
            if stop_event.is_set():
                raise WorkflowCancelledError("Workflow stopped by user.")

        idx = 0
        current_step = None

        try:
            for idx, step in enumerate(steps, 1):
                current_step = step
                check_cancelled()
                stype = step.get("type")
                executor = EXECUTORS_BY_TYPE.get(stype)
                if executor is None:
                    raise ValueError(f"Unknown step type '{stype}'.")

                self._debugger.before_step(idx, total_steps, step, check_cancelled)

                if not should_run_step(step, ctx, self._log):
                    self._set_step_time(idx - 1, 0.0)
                    self._debugger.after_step(idx, total_steps, step, 0.0)
                    continue

                retries = max(0, int(step.get("retries", 0)))
                retry_delay = max(0.0, float(step.get("retry_delay_sec", 1.0)))

                step_start = time.perf_counter()
                self._run_with_retries(
                    ctx, step, executor, retries, retry_delay, idx, total_steps, check_cancelled
                )
                step_elapsed = time.perf_counter() - step_start

                self._set_step_time(idx - 1, step_elapsed)
                self._debugger.after_step(idx, total_steps, step, step_elapsed)

            total_elapsed = time.perf_counter() - run_start_time
            self._set_total_time(total_elapsed)
            self._set_status(f"Completed in {total_elapsed:.2f}s")
            self._log(f"=== Workflow finished in {total_elapsed:.2f}s ===")

        except WorkflowCancelledError as exc:
            total_elapsed = time.perf_counter() - run_start_time
            self._set_total_time(total_elapsed)
            self._set_status(f"Stopped at {total_elapsed:.2f}s")
            self._log(format_readable_error(exc))

        except Exception as exc:
            total_elapsed = time.perf_counter() - run_start_time
            self._set_total_time(total_elapsed)
            self._set_status(f"Failed at {total_elapsed:.2f}s")
            self._log(
                format_readable_error(
                    exc, step=current_step, step_idx=idx, total_steps=total_steps
                )
            )

        finally:
            self._log("Cleaning up active resources...")
            ctx.close(self._log)
            self._log("Cleanup done.")
            self._on_done()

    def _run_with_retries(
        self, ctx, step, executor, retries, retry_delay, idx, total_steps, check_cancelled
    ):
        attempts = retries + 1
        for attempt in range(1, attempts + 1):
            check_cancelled()
            t0 = time.perf_counter()
            if retries > 0:
                self._log(f"[Step {idx}/{total_steps}] Attempt {attempt}/{attempts}...")
            try:
                executor(ctx, step, self._log, check_cancelled)
                dt = time.perf_counter() - t0
                if retries > 0:
                    self._log(
                        f"[Step {idx}/{total_steps}] Attempt {attempt}/{attempts} OK ({dt:.2f}s)."
                    )
                return
            except WorkflowCancelledError:
                raise
            except Exception as exc:
                dt = time.perf_counter() - t0
                readable = format_readable_error(exc)
                self._log(
                    f"[Step {idx}/{total_steps}] Attempt {attempt}/{attempts} failed ({dt:.2f}s): {readable}"
                )
                if attempt >= attempts:
                    raise
                self._log(f"[Step {idx}/{total_steps}] Retrying in {retry_delay:.2f}s...")
                sleep_cancellable(retry_delay, check_cancelled)