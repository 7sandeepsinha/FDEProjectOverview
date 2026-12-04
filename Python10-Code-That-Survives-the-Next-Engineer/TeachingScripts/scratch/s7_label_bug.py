"""A prompt label that names no prompt. Works on the starter and on the final.

Run from a tree:  python scratch/s7_label_bug.py
"""

import re
import tempfile
from dataclasses import replace
from pathlib import Path

from meridian_workbench import config
from meridian_workbench.ai_client import build_prompt, cache_key, prompt_hash
from meridian_workbench.domain import SourceEvidence

note = SourceEvidence("N-01", "C-1001", "Parcel is stuck at the depot, customer wants a refund")
settings = config.load_settings()
prompt = build_prompt(note)
print("prompt text hash          :", prompt_hash(prompt))
print("cache key with label v2   :", cache_key(note, settings))
print(
    "cache key with label v9   :",
    cache_key(note, replace(settings, prompt_version="v9")),
)

# Now put the wrong label where a person would: in config/settings.toml.
text = config.SETTINGS_FILE.read_text(encoding="utf-8")
wrong = re.sub(r'prompt_version = "v2"', 'prompt_version = "v9"', text)
folder = Path(tempfile.mkdtemp())
(folder / "settings.toml").write_text(wrong, encoding="utf-8")
config.SETTINGS_FILE = folder / "settings.toml"
try:
    loaded = config.load_settings()
    print(
        "settings.toml says v9     : accepted, the run would start with prompt_version",
        loaded.prompt_version,
    )
except Exception as error:
    print("settings.toml says v9     :", type(error).__name__ + ":", error)
