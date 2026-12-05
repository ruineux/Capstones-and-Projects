import json
from pathlib import Path
import queue
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog
from rpa_studio.debugger import StepDebugger
from rpa_studio.engine import WorkflowRunner
from rpa_studio.models import prompt_decision_condition, timestamp_now
from rpa_studio.tools import LOG_AWARE_PROMPTERS, PROMPTERS_BY_TYPE, TOOL_DEFINITIONS


class MiniUiPathStudio:
    """Modular Tkinter RPA Studio with step debugger, timers, and .exe inspection."""

    def __init__(self, root):
        self.root = root
        self.root.title("Python RPA Studio (Modular Debugger)")
        self.root.geometry("1120x680")

        self.workflow = []
        self.ui_queue = queue.Queue()
        self.stop_event = threading.Event()
        self.is_running = False
        self.run_start_time = None

        self._debugger = StepDebugger(
            log_fn=self.log,
            status_fn=self._enqueue_status,
        )
        self._runner = WorkflowRunner(
            log_fn=self.log,
            status_fn=self._enqueue_status,
            total_time_fn=self._enqueue_total_time,
            step_time_fn=self._enqueue_step_time,
            done_fn=self._enqueue_done,
            debugger=self._debugger,
        )

        self._build_ui()
        self._poll_ui_queue()
        self.log("Ready. Toggle 'Step Mode' and click 'Step Next' to debug step by step.")

    def _build_ui(self):
        toolbar = tk.Frame(self.root, bg="#2c3e50", pady=8)
        toolbar.pack(fill=tk.X)

        self.run_btn = tk.Button(
            toolbar,
            text="Run",
            bg="#27ae60",
            fg="white",
            font=("Arial", 10, "bold"),
            command=self.run_workflow_thread,
        )
        self.run_btn.pack(side=tk.LEFT, padx=(10, 5))

        self.stop_btn = tk.Button(
            toolbar,
            text="Stop",
            bg="#c0392b",
            fg="white",
            font=("Arial", 10, "bold"),
            state=tk.DISABLED,
            command=self.stop_workflow,
        )
        self.stop_btn.pack(side=tk.LEFT, padx=5)

        self.step_mode_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            toolbar,
            text="Step Mode",
            variable=self.step_mode_var,
            bg="#2c3e50",
            fg="white",
            selectcolor="#34495e",
            activebackground="#2c3e50",
            activeforeground="white",
            command=lambda: self._debugger.set_step_mode(self.step_mode_var.get()),
        ).pack(side=tk.LEFT, padx=(15, 5))

        self.step_next_btn = tk.Button(
            toolbar,
            text="Step Next",
            bg="#2980b9",
            fg="white",
            font=("Arial", 9, "bold"),
            command=self._debugger.step_next,
        )
        self.step_next_btn.pack(side=tk.LEFT, padx=5)

        tk.Button(toolbar, text="Save JSON", command=self.save_workflow).pack(
            side=tk.LEFT, padx=(15, 5)
        )
        tk.Button(toolbar, text="Load JSON", command=self.load_workflow).pack(
            side=tk.LEFT, padx=5
        )
        tk.Button(toolbar, text="Clear", command=self.clear_workflow).pack(
            side=tk.RIGHT, padx=10
        )

        status_bar = tk.Frame(self.root, bg="#ecf0f1", padx=10, pady=4)
        status_bar.pack(fill=tk.X)

        self.status_label = tk.Label(
            status_bar, text="Status: Idle", bg="#ecf0f1", anchor="w"
        )
        self.status_label.pack(side=tk.LEFT)

        self.total_timer_label = tk.Label(
            status_bar,
            text="Total Time: 0.00s",
            bg="#ecf0f1",
            font=("Consolas", 10, "bold"),
        )
        self.total_timer_label.pack(side=tk.RIGHT)

        main_pane = tk.PanedWindow(self.root, orient=tk.HORIZONTAL)
        main_pane.pack(fill=tk.BOTH, expand=True)

        left_frame = tk.LabelFrame(
            main_pane, text="Activities Toolbox", padx=10, pady=10, width=275
        )
        main_pane.add(left_frame)

        for label, step_type, _, _ in TOOL_DEFINITIONS:
            tk.Button(
                left_frame,
                text=label,
                anchor="w",
                width=29,
                command=lambda st=step_type: self.add_step(st),
            ).pack(pady=2)

        center_frame = tk.LabelFrame(
            main_pane, text="Workflow Sequence", padx=10, pady=10
        )
        main_pane.add(center_frame)

        self.sequence_listbox = tk.Listbox(
            center_frame, font=("Consolas", 10), selectmode=tk.SINGLE
        )
        self.sequence_listbox.pack(fill=tk.BOTH, expand=True)

        controls_row = tk.Frame(center_frame)
        controls_row.pack(fill=tk.X, pady=5)

        tk.Button(controls_row, text="Move Up", command=self.move_step_up).pack(
            side=tk.LEFT, padx=(0, 5)
        )
        tk.Button(controls_row, text="Move Down", command=self.move_step_down).pack(
            side=tk.LEFT, padx=5
        )
        tk.Button(controls_row, text="Edit Step", command=self.edit_step).pack(
            side=tk.LEFT, padx=5
        )
        tk.Button(controls_row, text="Remove", command=self.remove_step).pack(
            side=tk.RIGHT
        )

        log_frame = tk.LabelFrame(
            self.root, text="Debugger & Execution Log", padx=5, pady=5, height=180
        )
        log_frame.pack(fill=tk.X, padx=5, pady=5)

        self.log_text = tk.Text(
            log_frame, height=8, bg="#1e1e1e", fg="#00ff00", font=("Consolas", 9)
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

    def log(self, message):
        self.ui_queue.put(("log", f"[{timestamp_now()}] {message}"))

    def _enqueue_status(self, text):
        self.ui_queue.put(("status", text))

    def _enqueue_total_time(self, seconds):
        self.ui_queue.put(("total_time", float(seconds)))

    def _enqueue_step_time(self, step_index, seconds):
        self.ui_queue.put(("step_time", (int(step_index), float(seconds))))

    def _enqueue_done(self):
        self.ui_queue.put(("done", None))

    def _poll_ui_queue(self):
        while not self.ui_queue.empty():
            kind, payload = self.ui_queue.get_nowait()
            if kind == "log":
                self.log_text.insert(tk.END, f"> {payload}\n")
                self.log_text.see(tk.END)
            elif kind == "status":
                self.status_label.config(text=f"Status: {payload}")
            elif kind == "total_time":
                self.total_timer_label.config(text=f"Total Time: {payload:.2f}s")
            elif kind == "step_time":
                idx, sec = payload
                if 0 <= idx < len(self.workflow):
                    self.workflow[idx]["last_duration"] = sec
                    self.refresh_sequence()
            elif kind == "done":
                self.is_running = False
                self.run_btn.config(state=tk.NORMAL)
                self.stop_btn.config(state=tk.DISABLED)

        if self.is_running and self.run_start_time is not None:
            elapsed = time.perf_counter() - self.run_start_time
            self.total_timer_label.config(text=f"Total Time: {elapsed:.2f}s")

        self.root.after(100, self._poll_ui_queue)

    def refresh_sequence(self):
        self.sequence_listbox.delete(0, tk.END)
        for idx, step in enumerate(self.workflow, 1):
            last_sec = step.get("last_duration")
            retries = int(step.get("retries", 0))
            cond = (step.get("run_when") or "ALWAYS").upper()
            timing = f" [{last_sec:.2f}s]" if isinstance(last_sec, (int, float)) else ""
            retry_tag = f" [retries={retries}]" if retries > 0 else ""
            cond_tag = f" [when={cond}]" if cond != "ALWAYS" else ""
            self.sequence_listbox.insert(
                tk.END, f"{idx}. [{step['type']}] {step['summary']}{cond_tag}{retry_tag}{timing}"
            )

    def _prompt_retry(self, existing):
        retries = simpledialog.askinteger(
            "Retry Count",
            "Retries on failure (0 = none):",
            minvalue=0,
            maxvalue=20,
            initialvalue=int(existing.get("retries", 0)),
        )
        if retries is None:
            return None
        retry_delay = 1.0
        if retries > 0:
            delay_val = simpledialog.askfloat(
                "Retry Delay",
                "Seconds between retries:",
                minvalue=0.0,
                maxvalue=60.0,
                initialvalue=float(existing.get("retry_delay_sec", 1.0)),
            )
            if delay_val is None:
                return None
            retry_delay = float(delay_val)
        return int(retries), retry_delay

    def _build_step(self, step_type, existing=None):
        existing = existing or {}
        prompter = PROMPTERS_BY_TYPE.get(step_type)
        if prompter is None:
            return None

        if step_type in LOG_AWARE_PROMPTERS:
            step = prompter(self.log, existing)
        else:
            step = prompter(existing)

        if step is None:
            return None

        run_when = prompt_decision_condition(existing)
        if run_when is None:
            return None

        retry_cfg = self._prompt_retry(existing)
        if retry_cfg is None:
            return None

        step["run_when"] = run_when
        step["retries"], step["retry_delay_sec"] = retry_cfg
        step["last_duration"] = None
        return step

    def _can_edit(self):
        if self.is_running:
            messagebox.showwarning("Busy", "Stop or wait for the workflow to finish.")
            return False
        return True

    def add_step(self, step_type):
        if not self._can_edit():
            return
        step = self._build_step(step_type)
        if step:
            self.workflow.append(step)
            self.refresh_sequence()
            self.log(f"Added step #{len(self.workflow)} [{step['type']}]: {step['summary']}")

    def edit_step(self):
        if not self._can_edit():
            return
        sel = self.sequence_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        updated = self._build_step(self.workflow[idx]["type"], existing=self.workflow[idx])
        if updated:
            self.workflow[idx] = updated
            self.refresh_sequence()
            self.sequence_listbox.selection_set(idx)
            self.log(f"Updated step #{idx + 1}: {updated['summary']}")

    def move_step_up(self):
        if not self._can_edit():
            return
        sel = self.sequence_listbox.curselection()
        if not sel or sel[0] == 0:
            return
        idx = sel[0]
        self.workflow[idx - 1], self.workflow[idx] = self.workflow[idx], self.workflow[idx - 1]
        self.refresh_sequence()
        self.sequence_listbox.selection_set(idx - 1)

    def move_step_down(self):
        if not self._can_edit():
            return
        sel = self.sequence_listbox.curselection()
        if not sel or sel[0] >= len(self.workflow) - 1:
            return
        idx = sel[0]
        self.workflow[idx + 1], self.workflow[idx] = self.workflow[idx], self.workflow[idx + 1]
        self.refresh_sequence()
        self.sequence_listbox.selection_set(idx + 1)

    def remove_step(self):
        if not self._can_edit():
            return
        sel = self.sequence_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        removed = self.workflow.pop(idx)
        self.refresh_sequence()
        self.log(f"Removed step #{idx + 1}: {removed['summary']}")

    def clear_workflow(self):
        if not self._can_edit():
            return
        self.workflow.clear()
        self.refresh_sequence()
        self.log("Cleared workflow.")

    def save_workflow(self):
        path = filedialog.asksaveasfilename(
            defaultextension=".json", filetypes=[("JSON Files", "*.json")]
        )
        if not path:
            return
        try:
            Path(path).write_text(json.dumps(self.workflow, indent=2), encoding="utf-8")
            self.log(f"Saved workflow to '{path}'.")
        except OSError as exc:
            messagebox.showerror("Save Error", str(exc))

    def load_workflow(self):
        path = filedialog.askopenfilename(filetypes=[("JSON Files", "*.json")])
        if not path:
            return
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
            if not isinstance(data, list) or not all(
                isinstance(item, dict) and "type" in item and "summary" in item
                for item in data
            ):
                raise ValueError("JSON must be a list of step objects.")
            for item in data:
                item.setdefault("run_when", "ALWAYS")
                item.setdefault("retries", 0)
                item.setdefault("retry_delay_sec", 1.0)
                item.setdefault("last_duration", None)
            self.workflow = data
            self.refresh_sequence()
            self.log(f"Loaded {len(self.workflow)} step(s) from '{path}'.")
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            messagebox.showerror("Load Error", str(exc))

    def run_workflow_thread(self):
        if self.is_running:
            return
        if not self.workflow:
            messagebox.showwarning("Empty", "Add at least one step first.")
            return

        for step in self.workflow:
            step["last_duration"] = None
        self.refresh_sequence()

        self.stop_event.clear()
        self.is_running = True
        self.run_start_time = time.perf_counter()
        self._enqueue_total_time(0.0)
        self._enqueue_status("Running")
        self.run_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.NORMAL)

        snapshot = [dict(s) for s in self.workflow]
        threading.Thread(
            target=self._runner.run,
            args=(snapshot, self.stop_event, self.run_start_time),
            daemon=True,
        ).start()

    def stop_workflow(self):
        if self.is_running and not self.stop_event.is_set():
            self.stop_event.set()
            self._debugger.step_next()
            self._enqueue_status("Stopping...")
            self.log("Stop requested.")


def main():
    root = tk.Tk()
    MiniUiPathStudio(root)
    root.mainloop()


if __name__ == "__main__":
    main()