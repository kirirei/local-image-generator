"""Setup window: pick models, install the engine, and check everything runs on the GPU."""
import json
import queue
import shutil
import subprocess
import sys
import threading
import tkinter as tk
import urllib.error
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import branding
import downloads
import engine
import openrouter
from models import MODELS
from paths import APP, ENGINE_DIR, MANIFEST, MODELS_DIR, ROOT, RUNTIME

GIB = 1024 ** 3
ENGINE_ASSETS = json.loads(MANIFEST.read_text(encoding="utf-8"))["engine"]


def unique_files(models):
    return list({f.name: f for m in models for f in m.files}.values())


class Setup:
    def __init__(self, window):
        self.window = window
        self.events = queue.Queue()
        self.cancel = threading.Event()
        self.busy = False

        self.gpu = engine.nvidia_gpu()
        # NVIDIA cards get the CUDA engine; AMD and Intel cards use Vulkan.
        self.build = "cuda" if self.gpu else "vulkan"
        self.vram_gb = self.gpu[1] / 1024 if self.gpu else None

        window.title("Setup - Local Image Generator")
        branding.apply_icon(window)
        self.header_logo = branding.logo(56)
        window.geometry("820x760")
        window.minsize(760, 700)
        window.columnconfigure(0, weight=1)
        window.rowconfigure(3, weight=1)
        self.build_computer_panel()
        self.build_model_panel()
        self.build_cloud_panel()
        self.build_progress_panel()
        window.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()
        window.after(100, self.poll)

    # ---- layout -----------------------------------------------------------

    def build_computer_panel(self):
        panel = ttk.LabelFrame(self.window, text=" Your computer ", padding=10)
        panel.grid(row=0, column=0, sticky="ew", padx=12, pady=(12, 6))
        if self.gpu:
            card = f"{self.gpu[0]}, {self.vram_gb:.0f} GB  (CUDA engine)"
        else:
            card = "No NVIDIA card found. The Vulkan engine will be tried (AMD or Intel)."
        free = shutil.disk_usage(ROOT).free / GIB
        panel.columnconfigure(0, weight=1)
        ttk.Label(panel, image=self.header_logo).grid(row=0, column=1, rowspan=3, sticky="e")
        ttk.Label(panel, text="Graphics card: " + card).grid(row=0, column=0, sticky="w")
        ttk.Label(panel, text=f"Free space on this drive: {free:.0f} GB").grid(
            row=1, column=0, sticky="w")
        ttk.Label(panel, text=f"Installing into: {ROOT}", foreground="gray", wraplength=640).grid(
            row=2, column=0, sticky="w")

    def build_model_panel(self):
        panel = ttk.LabelFrame(self.window, text=" Models to install ", padding=10)
        panel.grid(row=1, column=0, sticky="ew", padx=12, pady=6)
        panel.columnconfigure(3, weight=1)
        for column, title in enumerate(("Model", "Size", "GPU memory", "Status")):
            ttk.Label(panel, text=title, foreground="gray").grid(
                row=0, column=column, sticky="w", padx=(0, 18))
        self.choices, self.states, self.boxes = {}, {}, []
        fits = [m for m in MODELS if not self.vram_gb or m.vram_gb <= self.vram_gb + 0.5]
        for row, model in enumerate(MODELS, 1):
            # Start with the recommended model, plus whatever is already here.
            chosen = tk.BooleanVar(value=model.installed or (row == 1 and model in fits))
            box = ttk.Checkbutton(panel, text=model.name, variable=chosen, command=self.refresh)
            box.grid(row=row, column=0, sticky="w", padx=(0, 18), pady=1)
            size = sum(f.size for f in model.files) / GIB
            ttk.Label(panel, text=f"{size:.1f} GB").grid(row=row, column=1, sticky="w")
            note = f"{model.vram_gb:g} GB" + ("" if model in fits else "  (may not fit)")
            ttk.Label(panel, text=note).grid(row=row, column=2, sticky="w", padx=(0, 18))
            state = tk.StringVar()
            ttk.Label(panel, textvariable=state, wraplength=300).grid(row=row, column=3, sticky="w")
            self.choices[model.name], self.states[model.name] = chosen, state
            self.boxes.append(box)
        ttk.Label(panel, text="Z-Image Turbo and Base share two files (2.7 GB), downloaded once.",
                  foreground="gray").grid(row=len(MODELS) + 1, column=0, columnspan=4,
                                          sticky="w", pady=(6, 0))
        self.total = tk.StringVar()
        ttk.Label(panel, textvariable=self.total, font=("Segoe UI", 9, "bold")).grid(
            row=len(MODELS) + 2, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.reuse_button = ttk.Button(panel, text="Use model files I already have...",
                                       command=self.pick_folder)
        self.reuse_button.grid(row=len(MODELS) + 2, column=3, sticky="e")
        self.test_gpu = tk.BooleanVar(value=True)
        ttk.Checkbutton(panel, text="Test each selected model on the GPU after installing",
                        variable=self.test_gpu).grid(
            row=len(MODELS) + 3, column=0, columnspan=4, sticky="w", pady=(6, 0))

    def build_cloud_panel(self):
        panel = ttk.LabelFrame(self.window, text=" OpenRouter key (optional, paid models) ",
                               padding=10)
        panel.grid(row=2, column=0, sticky="ew", padx=12, pady=6)
        panel.columnconfigure(0, weight=1)
        self.key = tk.StringVar()
        ttk.Entry(panel, textvariable=self.key, show="*").grid(row=0, column=0, sticky="ew")
        ttk.Button(panel, text="Save key", command=self.save_key).grid(row=0, column=1, padx=(8, 0))
        self.key_state = tk.StringVar(
            value="A key is already saved." if openrouter.api_key()
            else "Leave empty to use only the free local models.")
        ttk.Label(panel, textvariable=self.key_state, foreground="gray").grid(
            row=1, column=0, columnspan=2, sticky="w")

    def build_progress_panel(self):
        panel = ttk.Frame(self.window, padding=(12, 6, 12, 12))
        panel.grid(row=3, column=0, sticky="nsew")
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(2, weight=1)
        self.status = tk.StringVar(value="Choose models, then press Install.")
        ttk.Label(panel, textvariable=self.status).grid(row=0, column=0, columnspan=3, sticky="w")
        self.progress = ttk.Progressbar(panel, maximum=100)
        self.progress.grid(row=1, column=0, columnspan=3, sticky="ew", pady=4)
        self.log = tk.Text(panel, height=6, state="disabled", font=("Consolas", 9))
        self.log.grid(row=2, column=0, columnspan=3, sticky="nsew", pady=(0, 8))
        self.install_button = ttk.Button(panel, text="Install", command=self.install)
        self.install_button.grid(row=3, column=0, sticky="ew", ipady=4)
        self.cancel_button = ttk.Button(panel, text="Cancel", command=self.cancel.set,
                                        state="disabled")
        self.cancel_button.grid(row=3, column=1, padx=8, ipady=4)
        self.launch_button = ttk.Button(panel, text="Start the app", command=self.launch)
        self.launch_button.grid(row=3, column=2, ipady=4)

    # ---- actions on the UI thread ----------------------------------------

    def selected(self):
        return [m for m in MODELS if self.choices[m.name].get()]

    def refresh(self):
        for model in MODELS:
            if not self.busy:
                self.states[model.name].set("Installed" if model.installed else "Not installed")
        needed = sum(f.size for f in unique_files(self.selected()) if not f.present) / GIB
        self.total.set(f"Still to download: {needed:.1f} GB")
        ready = bool(engine.load_config()) or bool(openrouter.api_key())
        self.launch_button.config(state="normal" if ready and not self.busy else "disabled")

    def save_key(self):
        key = self.key.get().strip()
        if not key:
            return
        openrouter.save_key(key)
        self.key.set("")
        self.key_state.set("Saved to .env. Checking...")
        threading.Thread(target=self.check_key, daemon=True).start()
        self.refresh()

    def check_key(self):
        try:
            left = openrouter.credit_left()  # free: this does not generate anything
            text = "Key saved and accepted."
            if left is not None:
                text += f" ${left:.2f} left on its limit."
        except openrouter.OpenRouterError as error:
            text = f"Saved, but the check failed: {error}"
        self.events.put(("key", text))

    def set_busy(self, busy):
        self.busy = busy
        state = "disabled" if busy else "normal"
        for widget in [*self.boxes, self.install_button, self.reuse_button, self.launch_button]:
            widget.config(state=state)
        self.cancel_button.config(state="normal" if busy else "disabled")
        if not busy:
            self.progress["value"] = 0

    def start(self, job, *args):
        self.cancel.clear()
        self.set_busy(True)
        threading.Thread(target=self.guard, args=(job, *args), daemon=True).start()

    def pick_folder(self):
        folder = filedialog.askdirectory(title="Folder that already contains model files")
        if folder:
            self.start(self.reuse_files, folder)

    def install(self):
        models = self.selected()
        if not models and not openrouter.api_key():
            messagebox.showinfo("Setup", "Select a model, or save an OpenRouter key.")
            return
        needed = sum(f.size for f in unique_files(models) if not f.present)
        if needed + 2 * GIB > shutil.disk_usage(ROOT).free:
            messagebox.showerror("Not enough space",
                                 f"About {needed / GIB + 2:.0f} GB of free space is needed.")
            return
        self.start(self.install_all, models, self.test_gpu.get())

    def launch(self):
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        subprocess.Popen([str(pythonw), str(APP / "main.py")], cwd=ROOT)
        self.window.destroy()

    def close(self):
        if self.busy and not messagebox.askyesno(
                "Setup is running",
                "Stop setup and close? Downloads resume where they stopped next time."):
            return
        self.cancel.set()
        self.window.destroy()

    def poll(self):
        while not self.events.empty():
            kind, *data = self.events.get()
            if kind == "status":
                self.status.set(data[0])
            elif kind == "log":
                self.log.config(state="normal")
                self.log.insert("end", data[0] + "\n")
                self.log.see("end")
                self.log.config(state="disabled")
            elif kind == "progress":
                stage, done, total = data
                self.progress["value"] = 100 * done / total if total else 0
                self.status.set(f"{stage}:  {done / GIB:.2f} of {total / GIB:.2f} GB")
            elif kind == "model":
                self.states[data[0]].set(data[1])
            elif kind == "select":
                self.choices[data[0]].set(True)
            elif kind == "key":
                self.key_state.set(data[0])
            elif kind == "finished":
                self.set_busy(False)
                results = {n: s.get() for n, s in self.states.items()}
                self.refresh()
                for name, text in results.items():
                    if text.startswith(("Ready", "Problem")):
                        self.states[name].set(text)  # keep test results visible
                self.status.set(data[0])
        self.window.after(100, self.poll)

    # ---- work done off the UI thread -------------------------------------

    def say(self, text):
        self.events.put(("log", text))

    def report(self, stage, done, total):
        self.events.put(("progress", stage, done, total))

    def guard(self, job, *args):
        try:
            message = job(*args)
        except downloads.Cancelled:
            message = "Cancelled. Run Install again to continue."
        except urllib.error.URLError as error:
            message = f"Download failed: {error}. Check the connection and try again."
        except Exception as error:  # every failure must be visible in the window
            message = f"Setup failed: {error}"
        self.say(message)
        self.events.put(("finished", message))

    def reuse_files(self, folder):
        brought = downloads.reuse(folder, unique_files(MODELS), self.cancel, self.report)
        for name in brought:
            self.say(f"Reused {name}")
        for model in MODELS:
            if model.installed and any(f.name in brought for f in model.files):
                self.events.put(("select", model.name))
        return f"Brought in {len(brought)} file(s) without downloading."

    def install_engine(self):
        if engine.engine_installed(self.build):
            self.say("Engine already installed.")
            return
        zips = []
        for asset in ENGINE_ASSETS[self.build]:
            self.say(f"Getting {asset['name']}")
            target = RUNTIME / "downloads" / asset["name"]
            downloads.fetch(asset["url"], target, asset["size"], asset["sha256"],
                            self.cancel, self.report)
            zips.append(target)
        self.events.put(("status", "Unpacking the engine..."))
        folder = engine.engine_dir(self.build)
        downloads.unpack_engine(zips, folder)
        (folder / "release.txt").write_text(engine.RELEASE)
        self.say("Engine installed.")

    def install_all(self, models, test):
        config = {}
        if models:
            self.install_engine()
            devices = engine.list_devices(self.build)
            if not devices:
                raise RuntimeError(
                    "The engine found no usable GPU. Update the graphics driver and try again.")
            device, name = devices[0]
            self.say(f"GPU for generation: {name} ({device})")
            config = {"build": self.build, "device": device, "gpu": name}
            engine.save_config(config)

            MODELS_DIR.mkdir(exist_ok=True)
            for item in unique_files(models):
                if item.present:
                    continue
                self.say(f"Getting {item.name}")
                downloads.fetch(item.url, item.path, item.size, item.sha256,
                                self.cancel, self.report)

        failures = 0
        if models and test:
            for model in models:
                if self.cancel.is_set():
                    raise downloads.Cancelled
                self.events.put(("status", f"Testing {model.name} on the GPU..."))
                self.events.put(("model", model.name, "Testing..."))
                ok, message = engine.gpu_test(config, model)
                failures += not ok
                self.events.put(("model", model.name,
                                 ("Ready: " if ok else "Problem: ") + message))
                self.say(f"{model.name}: {message}")
        if failures:
            return f"Finished, but {failures} model(s) failed the GPU test."
        return "Setup complete. Press \"Start the app\"."


def main():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    branding.set_app_id()
    ENGINE_DIR.mkdir(exist_ok=True)
    window = tk.Tk()
    Setup(window)
    window.mainloop()


if __name__ == "__main__":
    main()
