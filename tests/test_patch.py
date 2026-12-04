import shutil
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from saywhat_style_prompt import (  # noqa: E402
    STYLE_PROMPT,
    PatchError,
    build_prompt,
    is_patched,
    patch_file,
    revert_file,
)

UPSTREAM_HOOK = '''"""Hermes hooks."""

from __future__ import annotations

from .runtime import Runtime

_PROMPT_TERMS = 40


def make_pre_transcription(rt: Runtime):
    def pre_transcription(prompt=None, **kwargs):
        """Put the personal vocabulary in the recognizer prompt (most important last)."""
        terms = rt.dictionary.prompt_terms(_PROMPT_TERMS)
        if not terms or rt.practice_target():  # practice is scored by a neutral listener
            return None
        vocab = "Vocabulary: " + ", ".join(reversed(terms)) + "."
        return {"prompt": f"{prompt.strip()} {vocab}" if prompt and prompt.strip() else vocab}
    return pre_transcription


def other():
    return 1
'''


@pytest.fixture()
def hooks(tmp_path):
    p = tmp_path / "hooks.py"
    p.write_text(UPSTREAM_HOOK, encoding="utf-8")
    return p


def test_patch_then_revert_round_trips(hooks):
    before = hooks.read_text(encoding="utf-8")
    assert patch_file(hooks) is True
    assert is_patched(hooks)
    assert patch_file(hooks) is False, "patching twice must be a no-op"
    assert revert_file(hooks) is True
    assert hooks.read_text(encoding="utf-8") == before
    assert revert_file(hooks) is False


def test_patched_file_still_parses_and_keeps_neighbours(hooks):
    patch_file(hooks)
    text = hooks.read_text(encoding="utf-8")
    compile(text, str(hooks), "exec")
    assert "def other():" in text
    assert STYLE_PROMPT in text


def test_patch_refuses_foreign_file(tmp_path):
    p = tmp_path / "hooks.py"
    p.write_text("def nope():\n    pass\n", encoding="utf-8")
    with pytest.raises(PatchError):
        patch_file(p)


def test_build_prompt_puts_vocabulary_last():
    out = build_prompt(["EKS", "kubectl"])
    assert out.startswith(STYLE_PROMPT)
    assert out.endswith("Vocabulary: kubectl, EKS."), "most important (last learned) term closest to the tail"


def test_build_prompt_is_idempotent_for_styled_base():
    once = build_prompt(["pgvector"], base="Hermes, Nous Research")
    assert once.count(STYLE_PROMPT) == 1
    assert build_prompt(base=STYLE_PROMPT) == STYLE_PROMPT
