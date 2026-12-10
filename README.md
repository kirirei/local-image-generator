<p align="center"><img src="app/assets/logo.png" alt="Logo" width="120"></p>

# Local Image Generator

A Windows desktop app that makes images on your own graphics card, free and offline, with
optional paid cloud models through OpenRouter. A guided setup installs everything into one
folder. The local models and their settings follow
[Open-Generative-AI](https://github.com/Anil-matcha/Open-Generative-AI).

## Features

- **Guided setup:** pick the models you want, and each one is tested on your GPU.
- **Nothing installed system-wide:** its own Python, packages, engine and models.
- **Local or cloud:** switch with one click.
- **Live usage meters:** GPU, graphics memory, CPU and RAM, with the peak of your last image.
- **Controls:** aspect ratio, steps, seed, guidance and negative prompt for local models.
- **Safe downloads:** pinned versions, checksum-verified and resumable.

## Quick start

1. Get the code: **Code → Download ZIP** on GitHub and unzip it, or clone the repository.
2. Double-click **install.bat**. It fetches a private Python, then opens the setup window.
   If Windows warns about the file, choose *More info* then *Run anyway*.
3. Tick the models you want and press **Install**.
4. Press **Start the app**. Next time, double-click **start.bat**.

Already have the model files? Press **Use model files I already have...** in setup and pick
their folder. They are checked and reused without downloading.

## Requirements

- Windows 10 or 11, 64-bit. Python does **not** need to be installed.
- A graphics card with at least 4 GB of memory. NVIDIA is the tested path. AMD and Intel use
  the Vulkan engine, which has **not** been tested on their hardware.
- Disk space: about 4 GB with one small model, 8 GB with Z-Image Turbo, 26 GB with all.
- Internet for setup, and for cloud models.

## Model rankings

Rankings are a personal judgement from a few test images, so treat them as a starting point.

### Local models: free, private, work offline

Times and memory were measured on an RTX 4060 (8 GB) for a square image.

| Rank | Model | Quality | Text in images | Time | Memory used | Image size | Download |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | **Z-Image Turbo** | Excellent, best all-round | Good | 23 s | 4.4 GB | 1024 px | 6.3 GB |
| 2 | Z-Image Base | Excellent, most detail | Good | 3 min 20 s | 4.3 GB | 1024 px | 6.3 GB |
| 3 | SDXL Base 1.0 | Good | Poor | 36 s | 5.5 GB | 1024 px | 6.5 GB |
| 4 | Realistic Vision v5.1 | Good for people | Poor | 6 s | 1.9 GB | 512 px | 2.0 GB |
| 5 | Dreamshaper 8 | Fair, artistic | Poor | 6 s | 1.9 GB | 512 px | 2.0 GB |
| 6 | Anything v5 | Anime only, weak for photos | Poor | 6 s | 1.9 GB | 512 px | 2.0 GB |

The two Z-Image models share 2.7 GB of their download. Wide and tall images take longer and
use a little more memory.

**Which one?** Start with Z-Image Turbo. Use Z-Image Base when detail matters more than
time, and Realistic Vision or Dreamshaper on a 4 GB card.

### Cloud models (OpenRouter): paid per image

Prices and times are from December 2026, for one square image of about 1024 px. Prices
change, so check [openrouter.ai](https://openrouter.ai/models?output_modalities=image).

| Rank | Model | Quality | Text in images | Price per image | Images per $1 | Time |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | **MAI Image 2.7 Flash** | Excellent, best value | Excellent | $0.011 | 95 | 27 s |
| 2 | Muse Image | Excellent, expressive | Excellent | $0.010 | 100 | 34 s |
| 3 | GPT Image 2.6 Flare | Excellent, cinematic | Excellent | $0.044 | 22 | 20 s |
| 4 | FLUX 3.1 Image | Very good, simpler | Good | $0.0075 | 133 | 16 s |
| 5 | Grok Imagine 2.0 | Excellent, slow | Excellent | $0.060 | 16 | 2 min |
| 6 | Seedream 5.0 Flash | Good, expressive | Fair | $0.018 | 55 | 32 s |
| 7 | Nano Banana 3 | Very good, conservative | Excellent | $0.048 | 20 | 26 s |

**Which one?** MAI Image 2.7 Flash for most things, FLUX 3.1 for the lowest price, GPT Image
for the most polished look.

## Using cloud models

Enter your OpenRouter key in the setup window; it is saved to `.env`, which Git ignores.
In the app, choose **OpenRouter (paid)**. Your prompt is sent to OpenRouter, each image is
billed, a sent request cannot be cancelled, and each provider applies its own content rules.

## Privacy

Local generation stays on your PC. Images are saved in `outputs/`, and PNG files from local
models contain the prompt in their metadata. `engine.log` holds the last run's prompt.

## Troubleshooting

- **Out of memory:** close other programs using the GPU (games, LM Studio) or choose a
  smaller model.
- **A model fails its GPU test:** update your graphics driver and run setup again. Details
  are in `engine/gpu-test.log`.
- **Setup was interrupted:** run it again. Downloads resume.
- **You moved the folder:** run `start.bat` and it repairs itself.

To uninstall, delete the folder.

## Project layout

| Path | Contents |
| --- | --- |
| `install.bat`, `start.bat` | Set up, and run |
| `scripts/bootstrap.ps1` | Creates the private Python environment |
| `requirements.txt` | Python packages |
| `app/main.py` | The app |
| `app/installer.py` | The setup window |
| `app/models.py`, `app/openrouter.py` | Local and cloud model lists |
| `app/engine.py` | GPU detection, engine commands, GPU test |
| `app/downloads.py` | Resumable, checksum-verified downloads |
| `app/manifest.json` | Pinned download addresses and checksums |
| `app/branding.py`, `app/assets/` | Logo |

Setup creates `.runtime/`, `.venv/`, `engine/`, `models/`, `outputs/`, `config.json` and
`.env`. Git ignores all of them.

## Credits and license

Model selection and settings:
[Open-Generative-AI](https://github.com/Anil-matcha/Open-Generative-AI) (MIT). Engine:
[stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp). Python setup:
[uv](https://github.com/astral-sh/uv).

The code in this repository is under the [MIT License](LICENSE). The models, the engine and
the other downloads keep their own licences. Read a model's licence on its Hugging Face page
(linked in `app/manifest.json`) before using its images commercially.
