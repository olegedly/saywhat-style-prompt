# saywhat-style-prompt

Whisper output style for saywhat: **persistence patch, recovery tool, and the upstream fix.**

You dictated a paragraph and got back lowercase text with no full stops and no question marks.
That is not the model failing to hear you — it is the *prompt* telling it what style to write in.

Whisper conditions on `initial_prompt` as if it were the preceding transcript. Saywhat's
`pre_transcription` hook built that prompt from your personal vocabulary alone
(`Vocabulary: kubectl, EKS, pgvector.`), which carries no sentence style, so longer clips drift into
all-lowercase text with sparse punctuation and unmarked questions. Prepending one punctuated
sentence fixes it.

Measured on a 150 s clip, faster-whisper turbo, `condition_on_previous_text=False`, RTX 4060:

| Prompt | Output |
|---|---|
| vocabulary only | `okay so the plan for this evening i want to open the cbt directory look at the session notes...` |
| style sentence + vocabulary | `Okay, so the plan for this evening. I want to open the CBT directory, look at the session notes...` |

Verified end to end in Hermes desktop voice mode: a 20.7 s dictation ending *"is this a question or
is the punctuation still broken?"* came back fully capitalised, with the question mark.

## Two ways to get the fix

### 1. Upstream (preferred)

The fix is a one-function change to `hooks.py` and is proposed to the plugin author as
[`fix/prompt-style-punctuation`](https://github.com/olegedly/saywhat/tree/fix/prompt-style-punctuation).
Until that lands in a release:

```
git clone https://github.com/olegedly/saywhat.git
cd saywhat
# point Hermes at this checkout instead of the catalog copy, or copy hooks.py over the install
cp hooks.py ~/.hermes/plugins/saywhat/hooks.py
```

Reinstall or `hermes plugins update saywhat` will overwrite it again — that is why this repo also
ships a patch tool.

### 2. Host config (no Python change)

Set a style prompt in Hermes and let it reach the recognizer:

```
hermes config set stt.prompt "Transcript of spoken English. Use correct capitalization, punctuation, and question marks."
```

This reaches the provider as `extra["prompt"]` → `initial_prompt`. **Caveat:** in the unpatched
plugin, `pre_transcription` *overwrites* that prompt with the vocabulary block, so once you have
taught saywhat a word the style is lost again. The host setting alone is enough only while your
personal dictionary is empty. That coupling is the reason for the patch.

## The patch tool

`saywhat_style_prompt.py` applies the same change to an installed `hooks.py`, idempotently, and
reverts it cleanly. Useful when you do not want to manage a checkout, or after an update wipes the
patch.

```bash
python -c "import saywhat_style_prompt as s; s.patch_file('~/.hermes/plugins/saywhat/hooks.py')"
python -c "import saywhat_style_prompt as s; s.revert_file('~/.hermes/plugins/saywhat/hooks.py')"
```

It refuses to touch a file that is not saywhat's `hooks.py`, and it never doubles the style
sentence on a second run. Restart the Hermes gateway afterwards — hooks are bound at startup.

`build_prompt(vocabulary, base)` is the same composition rule as a plain function, for anyone
feeding `initial_prompt` to a Whisper-family backend directly:

```python
>>> build_prompt(["EKS", "kubectl"])
'Transcript of spoken English. Use correct capitalization, punctuation, and question marks. Vocabulary: kubectl, EKS.'
```

Vocabulary goes last because whisper-family backends keep only the final ~224 prompt tokens — the
tail survives truncation, so the terms most likely to be misheard are the terms that get used.

## Tests

```
uv venv .venv && uv pip install --python .venv/bin/python pytest
.venv/bin/python -m pytest -q tests
```

## Licence

MIT, matching saywhat.
