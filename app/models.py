"""The sd.cpp image models listed by Open-Generative-AI, with its settings for each.

Source: electron/lib/modelCatalog.js and arToDimensions() in electron/lib/localInference.js
(https://github.com/Anil-matcha/Open-Generative-AI). Download addresses, sizes and
checksums are in manifest.json.
"""
import json
from dataclasses import dataclass

from paths import MANIFEST, MODELS_DIR

FILES = json.loads(MANIFEST.read_text(encoding="utf-8"))["files"]


@dataclass(frozen=True)
class ModelFile:
    name: str  # file name in models/

    @property
    def path(self):
        return MODELS_DIR / self.name

    @property
    def url(self):
        return FILES[self.name]["url"]

    @property
    def size(self):
        return FILES[self.name]["size"]

    @property
    def sha256(self):
        return FILES[self.name]["sha256"]

    @property
    def present(self):
        """Complete on disk. The checksum was verified when the file was added."""
        return self.path.is_file() and self.path.stat().st_size == self.size


@dataclass(frozen=True)
class Model:
    name: str
    file: ModelFile
    steps: int
    guidance: float
    sampler: str
    base: int  # shortest side in pixels
    vram_gb: float  # recommended graphics memory, from measured use plus headroom
    about: str
    scheduler: str = ""
    z_image: bool = False  # needs the separate text encoder and VAE
    extra_args: tuple = ()  # engine flags this model needs on top of the shared ones

    @property
    def files(self):
        return [self.file] + ([TEXT_ENCODER, VAE] if self.z_image else [])

    @property
    def installed(self):
        return all(f.present for f in self.files)

    @property
    def sizes(self):
        long_43 = round(self.base * 4 / 3 / 64) * 64
        long_169 = round(self.base * 16 / 9 / 64) * 64
        pixels = {
            "1:1": (self.base, self.base),
            "4:3": (long_43, self.base),
            "3:4": (self.base, long_43),
            "16:9": (long_169, self.base),
            "9:16": (self.base, long_169),
        }
        return {f"{ratio}  ({w} x {h})": (w, h) for ratio, (w, h) in pixels.items()}


TEXT_ENCODER = ModelFile("Qwen3-4B-Instruct-2507-UD-Q4_K_XL.gguf")
VAE = ModelFile("ae.safetensors")

MODELS = [
    Model("Z-Image Turbo", ModelFile("z_image_turbo-Q4_K.gguf"),
          steps=8, guidance=1.0, sampler="euler", scheduler="simple", base=1024, vram_gb=6,
          z_image=True, about="Best all-rounder: fast, detailed, can write text."),
    Model("Z-Image Base", ModelFile("z-image-Q4_K_M.gguf"),
          steps=50, guidance=7.5, sampler="euler", scheduler="simple", base=1024, vram_gb=6,
          z_image=True, about="More variety and negative prompts, but far slower.",
          # Without these the CUDA engine overflows and saves a pure white image
          # (stable-diffusion.cpp issue #1488, docs/troubleshooting.md).
          extra_args=("--linear-scale", "0.00390625", "--attn-scale", "0.00390625")),
    Model("Dreamshaper 8", ModelFile("DreamShaper_8_pruned.safetensors"),
          steps=20, guidance=7.5, sampler="euler_a", base=512, vram_gb=4,
          about="Artistic and fantasy styles. Small images, quick."),
    Model("Realistic Vision v5.1", ModelFile("realisticVisionV51_v51VAE.safetensors"),
          steps=25, guidance=7.0, sampler="euler_a", base=512, vram_gb=4,
          about="Photos of people. Small images, quick."),
    Model("Anything v5", ModelFile("Anything-v5.0-PRT.safetensors"),
          steps=20, guidance=7.0, sampler="euler_a", base=512, vram_gb=4,
          about="Anime and illustration. Small images, quick."),
    Model("SDXL Base 1.0", ModelFile("sd_xl_base_1.0.safetensors"),
          steps=30, guidance=7.5, sampler="dpm++2m", base=1024, vram_gb=8,
          about="General purpose, older generation than Z-Image."),
]


def installed():
    """The models whose files are all present."""
    return [m for m in MODELS if m.installed]
