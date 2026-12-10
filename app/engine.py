"""The stable-diffusion.cpp engine: finding the GPU, building commands, load testing."""
import json
import os
import re
import subprocess

from models import TEXT_ENCODER, VAE
from paths import CONFIG, ENGINE_DIR, MANIFEST, ROOT

RELEASE = json.loads(MANIFEST.read_text(encoding="utf-8"))["engine"]["release"]
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def engine_dir(build):
    return ENGINE_DIR / build


def executable(build):
    return engine_dir(build) / "sd-cli.exe"


def engine_installed(build):
    marker = engine_dir(build) / "release.txt"
    return executable(build).is_file() and marker.is_file() and marker.read_text() == RELEASE


def run(command, timeout):
    return subprocess.run(command, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, creationflags=NO_WINDOW,
                          cwd=ROOT, env=engine_env())


def engine_env():
    env = os.environ.copy()
    env["CUDA_CACHE_PATH"] = str(ENGINE_DIR / "cuda-cache")
    return env


def nvidia_gpu():
    """(name, memory in MB) of the first NVIDIA card, or None."""
    try:
        result = run(["nvidia-smi", "--query-gpu=name,memory.total",
                      "--format=csv,noheader,nounits"], 30)
        name, memory = result.stdout.splitlines()[0].rsplit(",", 1)
        return name.strip(), int(memory)
    except (OSError, subprocess.TimeoutExpired, IndexError, ValueError):
        return None


def list_devices(build):
    """GPUs the installed engine can use, as (id, name), most capable first."""
    result = run([str(executable(build)), "--list-devices"], 120)
    found = re.findall(r"^((?:CUDA|Vulkan)\d+)\s+(.+?)\s*$", result.stdout + result.stderr,
                       re.MULTILINE | re.IGNORECASE)

    def rank(device):  # prefer a discrete card over graphics built into the processor
        name = device[1].lower()
        discrete = any(k in name for k in ("nvidia", "geforce", "radeon rx", "arc"))
        return 0 if discrete else 1

    return sorted(found, key=rank)


def load_config():
    """The engine chosen by setup, or {} if setup has not finished."""
    try:
        config = json.loads(CONFIG.read_text(encoding="utf-8"))
        return config if engine_installed(config["build"]) and config["device"] else {}
    except (OSError, ValueError, KeyError):
        return {}


def save_config(config):
    CONFIG.write_text(json.dumps(config, indent=2), encoding="utf-8")


def build_command(config, model, prompt, width, height, steps, seed, output, guidance,
                  negative=""):
    command = [
        str(executable(config["build"])),
        # Z-Image files hold only the diffusion part, so they load with a different flag.
        "--diffusion-model" if model.z_image else "-m", str(model.file.path),
        "-p", prompt,
        "-W", str(width),
        "-H", str(height),
        "--steps", str(steps),
        "--cfg-scale", str(guidance),
        "--sampling-method", model.sampler,
        "--seed", str(seed),
        "-o", str(output),
        # Compute on the chosen GPU. Weights wait in system RAM and move across in turn.
        "--backend", config["device"].lower(),
        "--offload-to-cpu",
        "--attn-type", "diffusion=flash",
        "--vae-tiling",
        "-v",
        *model.extra_args,
    ]
    if model.scheduler:
        command += ["--scheduler", model.scheduler]
    if model.z_image:
        command += ["--llm", str(TEXT_ENCODER.path), "--vae", str(VAE.path)]
    if negative:
        command += ["-n", negative]
    return command


def gpu_test(config, model):
    """Render one quick step and check that the model really ran on the GPU.

    Returns (ok, message).
    """
    from PIL import Image

    output = ENGINE_DIR / "gpu-test.png"
    output.unlink(missing_ok=True)
    side = max(model.base // 2, 384)
    command = build_command(config, model, "a red apple on a table", side, side, 1, 1, output,
                            model.guidance)
    try:
        result = run(command, 900)
    except subprocess.TimeoutExpired:
        return False, "timed out after 15 minutes"
    log = result.stdout + result.stderr
    (ENGINE_DIR / "gpu-test.log").write_text(log, encoding="utf-8")
    try:
        if result.returncode or not output.is_file():
            if "out of memory" in log.lower():
                return False, "not enough GPU memory"
            return False, f"engine error {result.returncode} (see engine/gpu-test.log)"
        # The compute buffer line names the model part and the device it ran on.
        device = re.escape(config["device"])
        used = [float(mb) for name, mb in re.findall(
            rf"(\w+) compute buffer size: ([\d.]+) MB\(VRAM\) on {device}", log, re.IGNORECASE)
            if name.lower() not in ("qwen3", "clip", "vae", "t5")]
        if not used or max(used) <= 0:
            return False, "the model did not run on the GPU (see engine/gpu-test.log)"
        with Image.open(output) as picture:
            if all(low == high for low, high in picture.convert("RGB").getextrema()):
                return False, "ran, but produced a blank image"
        return True, f"runs on {config['device']}"
    finally:
        output.unlink(missing_ok=True)
