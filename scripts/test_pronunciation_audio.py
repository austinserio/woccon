#!/usr/bin/env python3
"""Unit tests for pronunciation audio helpers."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from panel_api.services.pronunciation import normalize_pronunciation  # noqa: E402
from panel_api.services.pronunciation_audio import (  # noqa: E402
    audio_filename,
    audio_path_for_content_hash,
    is_publicly_fetchable_base,
    is_speakable_pronunciation,
    prepare_tts_text,
    pronunciation_audio_hash_url,
    pronunciation_content_hash,
    pronunciation_audio_url,
    public_base_url,
    slugify_label,
)


def test_prepare_tts_text():
    assert prepare_tts_text("(rue-sa-may)") == "rue sa may"
    assert prepare_tts_text("RUE-chay-ha") == "RUE chay ha"
    assert prepare_tts_text(None) is None


def test_is_speakable():
    assert is_speakable_pronunciation("rue-sa-may")
    assert is_speakable_pronunciation("hay")
    assert not is_speakable_pronunciation("mo= good and ne= questioning mode marker")
    assert not is_speakable_pronunciation("little man")
    assert not is_speakable_pronunciation("[Carter, 173]")
    assert not is_speakable_pronunciation("[Rudes(2000), 240]")
    assert not is_speakable_pronunciation("wind blowing angry")
    assert is_speakable_pronunciation("way ayk")
    assert is_speakable_pronunciation("hay")
    assert not is_speakable_pronunciation("")


def test_hash_stable():
    h1 = pronunciation_content_hash("rue-sa-may")
    h2 = pronunciation_content_hash("(rue-sa-may)")
    assert h1 == h2
    assert h1 and len(h1) == 40


def test_audio_filename():
    name = audio_filename("roosome", "Acorns", "rue-sa-may")
    assert name == "roosome - Acorns (rue-sa-may).mp3"


def test_audio_url_missing_file():
    assert pronunciation_audio_url("nonexistent-guide-xyz-abc") is None


def test_hash_url_for_a_clip():
    h = pronunciation_content_hash("rue-sa-may")
    assert pronunciation_audio_hash_url("rue-sa-may") == f"/api/pronunciation-audio/h/{h}.mp3"
    assert audio_path_for_content_hash(h).name.startswith("roosome - ") and "(rue-sa-may)" in audio_path_for_content_hash(h).name


def test_old_guides_follow_the_current_key():
    """An older guide reads as its new spelling and never plays the clip made for the old one."""
    changes = json.loads(Path("woccon_language/sound_guides.json").read_text(encoding="utf-8"))["changes"]
    olds = {c["old"] for c in changes}
    for c in changes:
        assert normalize_pronunciation(f"({c['old']})") == c["new"] and c["new"] not in olds, c
        assert pronunciation_content_hash(c["old"]) == pronunciation_content_hash(c["new"]), c
        clip = pronunciation_audio_url(c["old"])
        assert clip is None or f"({slugify_label(c['new'], 40)})" in unquote(clip), (c, clip)
    lexicon = json.loads(Path("woccon_language/dictionary_unified.json").read_text(encoding="utf-8"))["lexicon"]
    assert not [e["woccon"] for e in lexicon if (e.get("pronunciation") or "").strip("() ") in olds]


def test_public_base_url_rejects_localhost(monkeypatch=None):
    import os

    saved = {
        k: os.environ.get(k)
        for k in (
            "PUBLIC_WEBHOOK_BASE_URL",
            "AZURE_CONTAINER_APP_WEBHOOK_URL",
            "PANEL_PUBLIC_BASE_URL",
        )
    }
    try:
        os.environ.pop("PUBLIC_WEBHOOK_BASE_URL", None)
        os.environ.pop("AZURE_CONTAINER_APP_WEBHOOK_URL", None)
        os.environ["PANEL_PUBLIC_BASE_URL"] = "http://localhost:5173"
        assert public_base_url() is None

        os.environ.pop("PANEL_PUBLIC_BASE_URL", None)
        os.environ["PUBLIC_WEBHOOK_BASE_URL"] = "https://woccon-dev.example.com"
        assert public_base_url() == "https://woccon-dev.example.com"
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def test_is_publicly_fetchable_base():
    assert is_publicly_fetchable_base("https://woccon-dev.example.com")
    assert not is_publicly_fetchable_base("http://woccon-dev.example.com")
    assert not is_publicly_fetchable_base("https://localhost:8000")
    assert not is_publicly_fetchable_base("https://127.0.0.1")


def main() -> int:
    test_prepare_tts_text()
    test_is_speakable()
    test_hash_stable()
    test_audio_filename()
    test_audio_url_missing_file()
    test_hash_url_for_a_clip()
    test_old_guides_follow_the_current_key()
    test_public_base_url_rejects_localhost()
    test_is_publicly_fetchable_base()
    print("ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
