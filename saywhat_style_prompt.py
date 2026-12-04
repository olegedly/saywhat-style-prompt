"""Whisper output-style prompt: recovery + host patch tooling.

Whisper conditions on ``initial_prompt`` as if it were the preceding transcript, so the
STYLE of that prompt sets the style of the output. Saywhat's ``pre_transcription`` hook
built the prompt from the user's personal vocabulary alone ("Vocabulary: a, b, c."), which
carries no sentence style: on clips longer than a few seconds the decoder drifts into
all-lowercase text with sparse or absent punctuation, and question intonation is not
marked. Prepending one punctuated sentence restores capitals and punctuation.

This package does two things that do not depend on each other:

``patch_file`` / ``revert_file``
    Add the style sentence to an installed saywhat ``hooks.py`` in place, idempotently, and
    undo it. Used because the installed plugin is the one Hermes actually loads.

``build_prompt``
    The same prompt-composition rule saywhat uses, usable by any other caller that wants
    to feed ``initial_prompt`` to a Whisper-family backend.
"""

from __future__ import annotations

import re
from pathlib import Path

__all__ = [
    "STYLE_PROMPT",
    "PatchError",
    "build_prompt",
    "is_patched",
    "patch_file",
    "revert_file",
]

#: One punctuated sentence. Deliberately short: Whisper-family backends only condition on
#: the final ~224 prompt tokens, so the tail -- your vocabulary -- must survive truncation.
STYLE_PROMPT = (
    "Transcript of spoken English. Use correct capitalization, punctuation, and question marks."
)

_MARKER = "# saywhat-style-prompt: patched pre_transcription hook"

_NEW_HOOK = '''_STYLE_PROMPT = {style!r}
_STYLE_PRESETTING = "style.prompt"  # store key: the user's prompt already carries the style sentence


def make_pre_transcription(rt: Runtime):
    def pre_transcription(prompt=None, **kwargs):
        """Put the personal vocabulary in the recognizer prompt (most important last).

        Whisper conditions on the prompt's STYLE as if it were the preceding transcript: an
        unpunctuated prompt makes long clips decode all-lowercase with no sentence punctuation.
        So a configured prompt is kept verbatim when it already carries the style sentence, and
        the style sentence is prepended when it doesn't.
        """
        terms = rt.dictionary.prompt_terms(_PROMPT_TERMS)
        if rt.practice_target():  # practice is scored by a neutral listener
            return None

        def styled(base):
            text = (base or "").strip()
            if not text:
                return _STYLE_PROMPT
            if _STYLE_PROMPT in text or rt.store.get(_STYLE_PRESETTING):
                return text
            return f"{{_STYLE_PROMPT}} {{text}}"

        if not terms:
            # No personal vocabulary yet: still anchor the output style.
            if prompt and prompt.strip():
                return {{"prompt": styled(prompt)}}
            return None
        vocab = "Vocabulary: " + ", ".join(reversed(terms)) + "."
        return {{"prompt": styled(f"{{prompt.strip()}} {{vocab}}" if prompt and prompt.strip() else vocab)}}
    return pre_transcription
'''

# The pristine upstream hook, matched loosely so a re-published plugin version still patches.
_ORIGINAL_HOOK = re.compile(
    r"def make_pre_transcription\(rt: Runtime\):.*?return pre_transcription\n",
    re.S,
)


class PatchError(RuntimeError):
    """The target file is not in a state this tool can patch or revert."""


def is_patched(path: str | Path) -> bool:
    """True when ``path`` already carries this patch."""
    return _MARKER in Path(path).read_text(encoding="utf-8")


def patch_file(path: str | Path, *, style: str = STYLE_PROMPT) -> bool:
    """Add the style sentence to ``hooks.py`` in place. Returns False when already patched."""
    target = Path(path)
    text = target.read_text(encoding="utf-8")
    if _MARKER in text:
        return False
    if "def make_pre_transcription(rt: Runtime):" not in text:
        raise PatchError(f"{target} has no make_pre_transcription hook; is this saywhat's hooks.py?")
    replacement = _MARKER + "\n" + _NEW_HOOK.format(style=style)
    patched, count = _ORIGINAL_HOOK.subn(replacement, text, count=1)
    if count != 1:
        raise PatchError(
            f"{target}: could not locate the make_pre_transcription hook body "
            f"(plugin version changed? patch by hand using the README diff)"
        )
    target.write_text(patched, encoding="utf-8")
    return True


def revert_file(path: str | Path) -> bool:
    """Remove the patch, restoring the upstream hook. Returns False when not patched."""
    target = Path(path)
    text = target.read_text(encoding="utf-8")
    if _MARKER not in text:
        return False
    start = text.find(_MARKER)
    end = text.find("    return pre_transcription\n", start)
    if end == -1:
        raise PatchError(f"{target}: patched block is malformed; restore from git or a reinstall")
    end += len("    return pre_transcription\n")
    original_hook = (
        "def make_pre_transcription(rt: Runtime):\n"
        "    def pre_transcription(prompt=None, **kwargs):\n"
        '        """Put the personal vocabulary in the recognizer prompt (most important last)."""\n'
        "        terms = rt.dictionary.prompt_terms(_PROMPT_TERMS)\n"
        "        if not terms or rt.practice_target():  # practice is scored by a neutral listener\n"
        "            return None\n"
        '        vocab = "Vocabulary: " + ", ".join(reversed(terms)) + "."\n'
        '        return {"prompt": f"{prompt.strip()} {vocab}" if prompt and prompt.strip() else vocab}\n'
        "    return pre_transcription\n"
    )
    target.write_text(text[:start] + original_hook + text[end:], encoding="utf-8")
    return True


def build_prompt(vocabulary: list[str] | tuple[str, ...] = (), base: str | None = None,
                 *, style: str = STYLE_PROMPT) -> str:
    """Compose an ``initial_prompt``: style sentence first, personal vocabulary last.

    Vocabulary goes last because Whisper truncates the prompt from the front, keeping the
    tail -- so the terms most likely to be misheard are the terms that survive.
    """
    parts = [] if (base and base.strip() == style) else [style]
    if base and base.strip():
        parts.append(base.strip())
    if vocabulary:
        parts.append("Vocabulary: " + ", ".join(reversed(list(vocabulary))) + ".")
    return " ".join(parts)
