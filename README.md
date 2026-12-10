# Local Image Generator

A desktop app for making images on your own graphics card, with optional paid cloud models
through OpenRouter. The local models and their settings follow
[Open-Generative-AI](https://github.com/Anil-matcha/Open-Generative-AI).

## Requirements

- Windows 10 or 11, 64-bit
- A graphics card with 4 GB of memory or more. NVIDIA is the tested path. AMD and Intel use
  the Vulkan engine, which has **not** been tested on their hardware.
- About 8 GB of disk space for one model, 25 to 30 GB for all of them
- Internet for setup. Python does **not** need to be installed.

## Install

1. Double-click **install.bat**. It downloads a private Python into this folder, then opens
   the setup window. If Windows warns about the file, choose *More info* then *Run anyway*,
   after reading the script if you wish.
2. Tick the models you want and press **Install**. Each is then tested on your GPU.
3. Press **Start the app**. Next time, double-click **start.bat**.

If you already have the model files, press **Use model files I already have...** and pick
their folder. Files are checked and reused without downloading.

Everything goes inside this folder. To uninstall, delete the folder. If you move it, run
`start.bat` and it repairs the Python environment.

## Local models

Times and memory were measured on an RTX 4060 (8 GB) for a square image.

| Model | Download | Time | Memory used | Good for |
| --- | --- | --- | --- | --- |
| Z-Image Turbo | 6.3 GB | 23 s | 4.4 GB | Best all-rounder, writes text |
| Z-Image Base | 6.3 GB | 3 min | 4.3 GB | Detail and negative prompts |
| SDXL Base 1.0 | 6.5 GB | 36 s | 5.5 GB | General purpose |
| Dreamshaper 8 | 2.0 GB | 6 s | 1.9 GB | Artistic, 512 px |
| Realistic Vision v5.1 | 2.0 GB | 6 s | 1.9 GB | People, 512 px |
| Anything v5 | 2.0 GB | 6 s | 1.9 GB | Anime, 512 px |

The two Z-Image models share 2.7 GB of files. Each model has its own licence: read it on its
Hugging Face page (linked in `app/manifest.json`) before using images commercially.

## OpenRouter (optional, paid)

Enter your key in the setup window; it is saved to `.env`, which git ignores. In the app,
choose **OpenRouter (paid)**. Your prompt is sent to OpenRouter, each image is billed, and a
sent request cannot be cancelled. Prices are listed next to each model and can change.

## Privacy

Local generation works offline. Images are saved in `outputs/`, and PNG files from local
models contain the prompt in their metadata. `engine.log` holds the last run's prompt.

## Troubleshooting

- **Out of memory:** close other programs using the GPU (games, LM Studio) or choose a
  smaller model.
- **A model fails its GPU test:** update your graphics driver, then run setup again. Details
  are in `engine/gpu-test.log`.
- **Setup was interrupted:** run it again. Downloads resume.

## Layout

| Path | Contents |
| --- | --- |
| `install.bat`, `start.bat` | Set up, and run |
| `scripts/bootstrap.ps1` | Creates the private Python environment |
| `requirements.txt` | Python packages |
| `app/main.py` | The app |
| `app/branding.py`, `app/assets/` | The logo shown by both windows |
| `app/installer.py` | The setup window |
| `app/models.py`, `app/openrouter.py` | Local and cloud model lists |
| `app/engine.py` | GPU detection, engine commands, GPU test |
| `app/downloads.py` | Resumable, checksum-verified downloads |
| `app/manifest.json` | Pinned download addresses and checksums |

Created by setup and ignored by git: `.runtime/`, `.venv/`, `engine/`, `models/`,
`outputs/`, `config.json`, `.env`.

## Credits

Model selection and settings:
[Open-Generative-AI](https://github.com/Anil-matcha/Open-Generative-AI) (MIT). Engine:
[stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp). Python setup:
[uv](https://github.com/astral-sh/uv).

## License

The code in this repository is under the [MIT License](LICENSE). The models, the engine and
the other downloads keep their own licences.
