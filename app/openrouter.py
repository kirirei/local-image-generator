"""Cloud image generation through OpenRouter's Image API. Each image costs money.

The key is read from OPENROUTER_API_KEY in the environment or in the .env file here.
"""
import base64
import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass, field

from paths import ENV_FILE
API = "https://openrouter.ai/api/v1"


class OpenRouterError(Exception):
    pass


RATIOS = ["1:1", "4:3", "3:4", "16:9", "9:16"]


@dataclass(frozen=True)
class CloudModel:
    name: str
    id: str
    price: float  # dollars for one 1K square image, as billed in testing (Dec 2026)
    about: str
    params: dict = field(default_factory=dict)

    @property
    def label(self):
        return f"{self.name}  (${self.price:.3f})"


# Best first: ranked from one image each of the same poster prompt.
# Prices and models change; check openrouter.ai/models.
CLOUD_MODELS = [
    CloudModel("MAI Image 2.7 Flash", "microsoft/mai-image-2.7-flash", 0.011,
               "Best overall in testing: clean text, cheap."),
    CloudModel("Muse Image", "meta/muse-image", 0.010,
               "Close second: expressive faces, larger image."),
    CloudModel("GPT Image 2.6 Flare", "openai/gpt-image-2.6-flare", 0.044,
               "Most cinematic lighting and mood.", {"quality": "medium"}),
    CloudModel("FLUX 3.1 Image", "black-forest-labs/flux-3-1-image", 0.0075,
               "Cheapest good one: clean and simple.", {"quality": "low", "resolution": "1K"}),
    CloudModel("Grok Imagine 2.0", "x-ai/grok-imagine-image-2.0", 0.060,
               "Strong poster design, but slow and the dearest.",
               {"quality": "medium", "resolution": "1K"}),
    CloudModel("Seedream 5.0 Flash", "bytedance-seed/seedream-5-0-flash", 0.018,
               "Expressive faces; small text can be garbled.", {"resolution": "1K"}),
    CloudModel("Nano Banana 3", "google/gemini-nano-banana-3", 0.048,
               "Very clean text, conservative style.", {"resolution": "1K"}),
]


def api_key():
    key = os.environ.get("OPENROUTER_API_KEY", "")
    if not key and ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.partition("=")
            if name.strip() == "OPENROUTER_API_KEY":
                key = value.strip().strip("\"'")
    return key


def _call(path, payload=None, timeout=60):
    key = api_key()
    if not key:
        raise OpenRouterError("No OpenRouter key. Add OPENROUTER_API_KEY=... to the .env file.")
    request = urllib.request.Request(
        API + path,
        data=json.dumps(payload).encode() if payload else None,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")
        try:
            detail = json.loads(body)["error"]
            message = detail.get("message", body)
            raw = (detail.get("metadata") or {}).get("raw")
            if raw:
                message += f" ({str(raw)[:300]})"
        except (ValueError, KeyError, TypeError, AttributeError):
            message = body[:300]
        raise OpenRouterError(f"{error.code}: {message}") from None
    except (urllib.error.URLError, TimeoutError) as error:
        raise OpenRouterError(f"Could not reach OpenRouter: {error}") from None


def save_key(key):
    """Write the key to .env, keeping any other lines."""
    lines = ENV_FILE.read_text(encoding="utf-8-sig").splitlines() if ENV_FILE.exists() else []
    lines = [l for l in lines if l.partition("=")[0].strip() != "OPENROUTER_API_KEY"]
    ENV_FILE.write_text("\n".join(lines + [f"OPENROUTER_API_KEY={key}"]) + "\n", encoding="utf-8")


def credit_left():
    """Dollars left on the key's limit, or None if the key has no limit."""
    return _call("/key")["data"].get("limit_remaining")


def generate(model_id, prompt, params=None):
    """Return (image bytes, cost in dollars or None)."""
    result = _call("/images", {"model": model_id, "prompt": prompt, "n": 1, **(params or {})},
                   timeout=300)
    try:
        image = base64.b64decode(result["data"][0]["b64_json"])
    except (KeyError, IndexError, TypeError, ValueError):
        raise OpenRouterError("No image came back: " + json.dumps(result)[:300]) from None
    return image, (result.get("usage") or {}).get("cost")
