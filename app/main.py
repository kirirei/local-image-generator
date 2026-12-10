"""Desktop GUI for image generation: local (stable-diffusion.cpp) or cloud (OpenRouter)."""
import io
import os
import queue
import random
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from collections import deque
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

import branding
import engine  # noqa: E402
import openrouter  # noqa: E402
from models import installed  # noqa: E402
from monitor import Monitor  # noqa: E402
from paths import APP, ENGINE_LOG, OUTPUTS, ROOT  # noqa: E402

# Sampling progress looks like "| 3/8 - 1.52s/it"; model loading uses other units.
LOCAL, CLOUD = "local", "cloud"
STEP = re.compile(r"\|\s*(\d+)/(\d+)\s*-\s*[\d.]+\s*(?:s/it|it/s)")


class App:
    def __init__(self, window):
        self.window = window
        self.process = None
        self.cancelled = False
        self.setup = None  # the setup window, while it is open
        self.config = engine.load_config()
        self.cloud_busy = False
        self.spent = 0.0  # dollars spent on cloud images since the app opened
        self.events = queue.Queue()
        self.image = None
        self.photo = None

        window.title("Local Image Generator")
        branding.apply_icon(window)
        self.header_logo = branding.logo(40)
        self.empty_logo = branding.logo(160)
        window.geometry("1200x920")
        window.minsize(1000, 820)
        window.columnconfigure(1, weight=1)
        window.rowconfigure(0, weight=1)

        side = ttk.Frame(window, padding=12)
        side.grid(row=0, column=0, sticky="ns")
        side.rowconfigure(14, weight=1)

        self.local_models = self.find_local_models()
        self.cloud_models = {m.label: m for m in openrouter.CLOUD_MODELS}
        self.models = self.local_models
        self.chosen = {}  # last model picked for each source
        picker = ttk.Frame(side)
        picker.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        picker.columnconfigure(1, weight=1)
        self.source = tk.StringVar(value=LOCAL)
        switch = ttk.Frame(picker)
        switch.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        for text, value in (("This PC (free)", LOCAL), ("OpenRouter (paid)", CLOUD)):
            ttk.Radiobutton(switch, text=text, value=value, variable=self.source,
                            command=self.change_source).pack(side="left", padx=(0, 10))
        ttk.Label(picker, image=self.header_logo).grid(row=0, column=1, sticky="e", pady=(0, 8))
        ttk.Label(picker, text="Model").grid(row=1, column=0, sticky="w", padx=(0, 8))
        self.model_name = tk.StringVar(value=next(iter(self.models), ""))
        self.chooser = chooser = ttk.Combobox(
            picker, textvariable=self.model_name, values=list(self.models), state="readonly")
        chooser.grid(row=1, column=1, sticky="ew")
        chooser.bind("<<ComboboxSelected>>", self.apply_model)
        self.about = tk.StringVar()
        ttk.Label(picker, textvariable=self.about, foreground="gray", wraplength=300).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(2, 0))
        ttk.Label(side, text="Describe the image").grid(row=1, column=0, columnspan=2, sticky="w")
        self.prompt = tk.Text(side, width=40, height=8, wrap="word", undo=True,
                              font=("Segoe UI", 10))
        self.prompt.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 12))
        self.prompt.focus_set()

        ttk.Label(side, text="Aspect ratio").grid(row=3, column=0, sticky="w", pady=3)
        self.size = tk.StringVar()
        self.size_box = ttk.Combobox(side, textvariable=self.size, state="readonly", width=24)
        self.size_box.grid(row=3, column=1, sticky="ew", pady=3)

        ttk.Label(side, text="Steps").grid(row=4, column=0, sticky="w", pady=3)
        self.steps = tk.StringVar(value="8")
        ttk.Spinbox(side, from_=1, to=50, textvariable=self.steps).grid(
            row=4, column=1, sticky="ew", pady=3)

        ttk.Label(side, text="Seed").grid(row=5, column=0, sticky="w", pady=3)
        self.seed = tk.StringVar()
        ttk.Entry(side, textvariable=self.seed).grid(row=5, column=1, sticky="ew", pady=3)
        ttk.Label(side, text="Leave the seed empty for a new image each time.",
                  foreground="gray").grid(row=6, column=0, columnspan=2, sticky="w")
        ttk.Button(side, text="Randomize seed",
                   command=lambda: self.seed.set(str(random.randrange(10**9)))).grid(
            row=7, column=1, sticky="ew", pady=3)

        ttk.Label(side, text="Guidance").grid(row=8, column=0, sticky="w", pady=(8, 3))
        self.guidance = tk.StringVar(value="1.0")
        ttk.Spinbox(side, from_=1, to=20, increment=0.5, textvariable=self.guidance).grid(
            row=8, column=1, sticky="ew", pady=(8, 3))
        ttk.Label(side, text="Negative prompt").grid(row=9, column=0, sticky="w", pady=3)
        self.negative = tk.StringVar()
        ttk.Entry(side, textvariable=self.negative).grid(row=9, column=1, sticky="ew", pady=3)
        ttk.Label(side, text="Choosing a model sets its steps and guidance. The negative\n"
                             "prompt only works when guidance is above 1.0.",
                  foreground="gray").grid(row=10, column=0, columnspan=2, sticky="w")

        self.generate_button = ttk.Button(side, text="Generate  (Ctrl+Enter)",
                                          command=self.generate)
        self.generate_button.grid(row=11, column=0, columnspan=2, sticky="ew", pady=(12, 4),
                                  ipady=6)
        self.cancel_button = ttk.Button(side, text="Cancel", command=self.cancel,
                                        state="disabled")
        self.cancel_button.grid(row=12, column=0, columnspan=2, sticky="ew")

        ttk.Button(side, text="Add or check models...", command=self.open_setup).grid(
            row=15, column=0, columnspan=2, sticky="ew", pady=(0, 4))
        ttk.Button(side, text="Open images folder", command=self.open_outputs).grid(
            row=16, column=0, columnspan=2, sticky="ew")

        self.canvas = tk.Canvas(window, background="#202225", highlightthickness=0)
        self.canvas.grid(row=0, column=1, sticky="nsew")
        self.canvas.bind("<Configure>", lambda _event: self.draw())

        bottom = ttk.Frame(window, padding=(12, 6))
        bottom.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.build_usage_panel()
        bottom.columnconfigure(0, weight=1)
        self.status = tk.StringVar(value="Ready")
        ttk.Label(bottom, textvariable=self.status).grid(row=0, column=0, sticky="w")
        self.progress = ttk.Progressbar(bottom, length=260, maximum=100)
        self.progress.grid(row=0, column=1, sticky="e")

        window.bind("<Control-Return>", self.generate)
        self.prompt.bind("<Control-Return>", self.generate)
        window.protocol("WM_DELETE_WINDOW", self.close)
        # Steps, seed, guidance and negative prompt only mean something to the local engine.
        self.local_only = [
            w for w in side.winfo_children()
            if isinstance(w, (ttk.Spinbox, ttk.Entry)) and not isinstance(w, ttk.Combobox)
            or isinstance(w, ttk.Button) and w.cget("text") == "Randomize seed"]
        self.apply_model()
        window.after(100, self.poll)
        threading.Thread(target=self.sample_usage, daemon=True).start()

    def find_local_models(self):
        return {m.name: m for m in installed()} if self.config else {}

    def open_setup(self):
        if self.setup and self.setup.poll() is None:
            return
        self.setup = subprocess.Popen([sys.executable, str(APP / "installer.py")], cwd=ROOT)
        self.window.after(1000, self.wait_for_setup)

    def wait_for_setup(self):
        """Pick up newly installed models once the setup window is closed."""
        if self.setup.poll() is None:
            self.window.after(1000, self.wait_for_setup)
            return
        self.config = engine.load_config()
        self.local_models = self.find_local_models()
        if self.source.get() == LOCAL:
            self.models = self.local_models
            self.chooser.config(values=list(self.models))
            if self.model_name.get() not in self.models:
                self.model_name.set(next(iter(self.models), ""))
            self.apply_model()

    def change_source(self):
        cloud = self.source.get() == CLOUD
        self.chosen[LOCAL if cloud else CLOUD] = self.model_name.get()
        self.models = self.cloud_models if cloud else self.local_models
        self.chooser.config(values=list(self.models))
        self.model_name.set(self.chosen.get(self.source.get()) or next(iter(self.models), ""))
        for widget in self.local_only:
            widget.config(state="disabled" if cloud else "normal")
        self.apply_model()
        self.status.set("Cloud images cost money and your prompt is sent to OpenRouter."
                        if cloud else "Ready")

    def apply_model(self, _event=None):
        """Load the chosen model's sizes and recommended settings."""
        model = self.models.get(self.model_name.get())
        if not model:
            self.about.set("No local models yet. Press \"Add or check models\".")
            return
        self.about.set(model.about)
        cloud = self.source.get() == CLOUD
        ratio = self.size.get().split(" ")[0]
        sizes = openrouter.RATIOS if cloud else list(model.sizes)
        self.size_box.config(values=sizes)
        self.size.set(next((s for s in sizes if s.split(" ")[0] == ratio), sizes[0]))
        self.generate_button.config(
            text=f"Generate  (about ${model.price:.3f})" if cloud else "Generate  (Ctrl+Enter)")
        if cloud:
            return
        self.steps.set(str(model.steps))
        self.guidance.set(str(model.guidance))

    def build_usage_panel(self):
        panel = ttk.LabelFrame(self.window, text=" Usage by this app ", padding=(12, 6))
        panel.grid(row=1, column=0, columnspan=2, sticky="ew", padx=12, pady=(6, 0))
        self.meters = {}
        titles = {"gpu": "GPU", "vram": "GPU memory (VRAM)", "cpu": "CPU", "ram": "Memory (RAM)"}
        for column, (key, title) in enumerate(titles.items()):
            panel.columnconfigure(column, weight=1, uniform="meter")
            cell = ttk.Frame(panel)
            cell.grid(row=0, column=column, sticky="ew", padx=8)
            cell.columnconfigure(0, weight=1)
            ttk.Label(cell, text=title).grid(row=0, column=0, sticky="w")
            value, total = tk.StringVar(value="-"), tk.StringVar()
            ttk.Label(cell, textvariable=value, font=("Segoe UI", 16, "bold")).grid(
                row=1, column=0, sticky="w")
            bar = ttk.Progressbar(cell, maximum=100)
            bar.grid(row=2, column=0, sticky="ew")
            ttk.Label(cell, textvariable=total, foreground="gray").grid(
                row=3, column=0, sticky="w")
            self.meters[key] = (value, bar, total)
        self.peak_text = tk.StringVar(value="Peak during the last image: none yet")
        ttk.Label(panel, textvariable=self.peak_text).grid(
            row=1, column=0, columnspan=4, sticky="w", padx=8, pady=(6, 0))
        self.peaks = {}

    def sample_usage(self):
        """Runs off the UI thread, once a second."""
        monitor = Monitor()
        while True:
            time.sleep(1)
            process = self.process
            usage = monitor.sample(process.pid if process else None)
            self.events.put(("usage", usage, process is not None))

    def show_usage(self, usage, generating):
        gib = 1024 ** 3

        def meter(key, app, whole, size=None):
            value, bar, total = self.meters[key]
            if app is None:
                value.set("n/a")
            elif size:
                value.set(f"{app / gib:.1f} GB")
                bar["value"] = 100 * app / size
            else:
                value.set(f"{app:.0f}%")
                bar["value"] = app
            if whole is None:
                total.set("Whole PC: n/a")
            elif size:
                total.set(f"Whole PC: {whole / gib:.1f} of {size / gib:.1f} GB")
            else:
                total.set(f"Whole PC: {whole:.0f}%")

        meter("gpu", usage["app_gpu"], usage["pc_gpu"])
        meter("vram", usage["app_vram"], usage["pc_vram"], usage["vram_total"])
        meter("cpu", usage["app_cpu"], usage["pc_cpu"])
        meter("ram", usage["app_ram"], usage["pc_ram"], usage["ram_total"])

        if generating:
            for key in ("app_gpu", "app_vram", "app_cpu", "app_ram"):
                self.peaks[key] = max(self.peaks.get(key, 0), usage[key] or 0)
            self.peak_text.set(
                f"Peak during the last image:  GPU {self.peaks['app_gpu']:.0f}%   "
                f"VRAM {self.peaks['app_vram'] / gib:.1f} GB   "
                f"CPU {self.peaks['app_cpu']:.0f}%   "
                f"RAM {self.peaks['app_ram'] / gib:.1f} GB")

    def generate(self, _event=None):
        if self.process or self.cloud_busy:
            return "break"
        prompt = self.prompt.get("1.0", "end").strip()
        if not prompt:
            self.status.set("Type a description first.")
            return "break"
        if self.source.get() == CLOUD:
            return self.generate_cloud(prompt)
        model = self.models.get(self.model_name.get())
        if not model or not model.installed or not engine.load_config():
            messagebox.showerror("Not installed",
                                 "This model is not ready. Press \"Add or check models\".")
            return "break"
        try:
            steps = int(self.steps.get())
            seed = int(self.seed.get()) if self.seed.get().strip() else random.randrange(2**31)
            guidance = float(self.guidance.get())
            if steps < 1 or seed < 0 or not 1 <= guidance <= 20:
                raise ValueError
        except ValueError:
            self.status.set("Steps and seed must be positive whole numbers, and guidance 1 to 20.")
            return "break"

        width, height = model.sizes[self.size.get()]
        OUTPUTS.mkdir(exist_ok=True)
        output = OUTPUTS / f"{time.strftime('%Y%m%d-%H%M%S')}_{seed}.png"
        try:
            self.process = subprocess.Popen(
                engine.build_command(self.config, model, prompt, width, height, steps, seed,
                                     output, guidance, self.negative.get().strip()),
                cwd=ROOT, env=engine.engine_env(), stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
                creationflags=subprocess.CREATE_NO_WINDOW)
        except OSError as error:
            messagebox.showerror("Could not start the engine", str(error))
            return "break"

        self.cancelled = False
        self.peaks = {}
        self.generate_button.config(state="disabled")
        self.cancel_button.config(state="normal")
        self.progress.config(mode="indeterminate")
        self.progress.start(12)
        self.status.set("Loading the model...")
        threading.Thread(target=self.watch, args=(self.process, output, seed, time.time()),
                         daemon=True).start()
        return "break"

    def generate_cloud(self, prompt):
        model = self.cloud_models.get(self.model_name.get())
        if not model:
            return "break"
        self.cloud_busy = True
        self.generate_button.config(state="disabled")
        self.progress.config(mode="indeterminate")
        self.progress.start(12)
        # No cancel: once a request is sent it is billed.
        self.status.set(f"Waiting for {model.name}... (a sent request cannot be cancelled)")
        threading.Thread(target=self.request_cloud, daemon=True,
                         args=(model, prompt, self.size.get(), time.time())).start()
        return "break"

    def request_cloud(self, model, prompt, ratio, started):
        """Runs off the UI thread. Saves the image as soon as it arrives."""
        try:
            data, cost = openrouter.generate(
                model.id, prompt, {**model.params, "aspect_ratio": ratio})
            with Image.open(io.BytesIO(data)) as picture:
                kind = picture.format.lower().replace("jpeg", "jpg")
            OUTPUTS.mkdir(exist_ok=True)
            output = OUTPUTS / f"{time.strftime('%Y%m%d-%H%M%S')}_{model.id.split('/')[1]}.{kind}"
            output.write_bytes(data)
        except Exception as error:  # anything wrong must reach the window, not vanish
            self.events.put(("cloud_failed", str(error)))
            return
        try:
            credit = openrouter.credit_left()
        except openrouter.OpenRouterError:
            credit = None
        self.events.put(("cloud_done", output, cost, credit, time.time() - started))

    def end_cloud(self):
        self.cloud_busy = False
        self.progress.stop()
        self.progress.config(mode="determinate", value=0)
        self.generate_button.config(state="normal")

    def finish_cloud(self, output, cost, credit, seconds):
        self.end_cloud()
        with Image.open(output) as picture:
            self.image = picture.convert("RGB")
        self.draw()
        self.spent += cost or 0
        text = f"Done in {seconds:.0f} s."
        if cost is not None:
            text += f"  Cost ${cost:.3f}, ${self.spent:.3f} this session."
        if credit is not None:
            text += f"  Credit left ${credit:.2f}."
        self.status.set(text + f"  Saved as {output.name}")

    def fail_cloud(self, message):
        self.end_cloud()
        self.status.set("The cloud request failed.")
        messagebox.showerror("OpenRouter", message)

    def watch(self, process, output, seed, started):
        """Runs off the UI thread: reads engine output and reports through the queue."""
        tail = deque(maxlen=200)
        # Text mode also splits on "\r", so each progress bar update arrives as a line.
        sampled = False  # tiled VAE decoding prints a second counter; ignore it
        for line in process.stdout:
            tail.append(line)
            match = STEP.search(line)
            if match and not sampled:
                sampled = match[1] == match[2]
                self.events.put(("step", int(match[1]), int(match[2])))
        code = process.wait()
        ENGINE_LOG.write_text("".join(tail), encoding="utf-8")
        self.events.put(("done", code, output, seed, time.time() - started))

    def poll(self):
        while not self.events.empty():
            kind, *data = self.events.get()
            if kind == "step":
                done, total = data
                self.progress.stop()
                self.progress.config(mode="determinate", value=100 * done / total)
                self.status.set(f"Generating: step {done} of {total}" if done < total
                                else "Finishing the image...")
            elif kind == "cloud_done":
                self.finish_cloud(*data)
            elif kind == "cloud_failed":
                self.fail_cloud(*data)
            elif kind == "usage":
                self.show_usage(*data)
            else:
                self.finish(*data)
        self.window.after(100, self.poll)

    def finish(self, code, output, seed, seconds):
        self.process = None
        self.progress.stop()
        self.progress.config(mode="determinate", value=0)
        self.generate_button.config(state="normal")
        self.cancel_button.config(state="disabled")
        if self.cancelled:
            self.status.set("Cancelled.")
        elif code == 0 and output.exists():
            with Image.open(output) as picture:
                self.image = picture.copy()
            self.draw()
            extrema = self.image.convert("RGB").getextrema()
            if all(low == high for low, high in extrema):
                self.status.set("The model returned a blank image. Try another seed, "
                                "lower guidance, or another model.")
            else:
                self.status.set(f"Done in {seconds:.0f} s.  Seed {seed}.  Saved as {output.name}")
        else:
            self.status.set("Generation failed. Details are in engine.log")
            messagebox.showerror(
                "Generation failed",
                "The engine stopped with an error. See engine.log in the app folder.\n\n"
                "If it ran out of memory, close other programs that use the GPU "
                "(such as a loaded LM Studio model) or choose a smaller size or model.")

    def draw(self):
        self.canvas.delete("all")
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if self.image is None:
            self.canvas.create_image(width / 2, height / 2 - 30, image=self.empty_logo)
            self.canvas.create_text(width / 2, height / 2 + 80, fill="#8e9297",
                                    font=("Segoe UI", 12), text="Your image will appear here")
            return
        picture = self.image.copy()
        picture.thumbnail((max(width - 24, 1), max(height - 24, 1)), Image.LANCZOS)
        self.photo = ImageTk.PhotoImage(picture)
        self.canvas.create_image(width / 2, height / 2, image=self.photo)

    def cancel(self):
        if self.process:
            self.cancelled = True
            self.process.terminate()

    def open_outputs(self):
        OUTPUTS.mkdir(exist_ok=True)
        os.startfile(OUTPUTS)

    def close(self):
        if self.cloud_busy and not messagebox.askyesno(
                "Image still on the way",
                "A paid cloud image is still being made. Close anyway and lose it?"):
            return
        self.cancel()
        self.window.destroy()


def main():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    branding.set_app_id()
    window = tk.Tk()
    App(window)
    window.mainloop()


if __name__ == "__main__":
    main()
