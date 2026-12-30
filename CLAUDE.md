# CLAUDE.md

Guidance for Claude Code (claude.ai/code) in this repository. It covers rules and the reasons behind decisions that the code does not show; for the rest, read the code.

## Overview

A practice table for the Japanese hololive OFFICIAL CARD GAME: a rules engine in Python, a small neural network that plays and gives hints, and a web page. The goal is to help a beginner win real matches without hints, not to maximize the AI's win rate. The published site (`site/`) runs the same Python in the browser with Pyodide; there is no server. Pushing a change in `site/` to `master` publishes it to GitHub Pages (`.github/workflows/pages.yml`).

```bat
python -m http.server 8771 -b 127.0.0.1 -d site              & rem play the built site
python -I -X utf8 tools/build_site.py                        & rem rebuild into .cache/site
python -I -X utf8 -m unittest discover -s tests              & rem Python 3.13, numpy
python -I tools/stress.py 1000                               & rem random games; after engine or effect changes
```

## Working Rules

- Write the test before the rule. Name the rule number or the official Q&A number in the test.
- After changing code, run the full test suite once at the end. Don't re-run passing checks.
- `site/` is build output. Never edit it by hand.
- Don't change `data/` by hand; `tools/fetch_all.py` produces it.

## Rules and Cards

- The Japanese comprehensive rules (ver. 1.10.1) decide. Read card effects from the `jp` text; the data has no English.
- When the rules and Q&A don't answer something, add it to `docs/OPEN_QUESTIONS.md` instead of guessing.
- Arts damage (アーツダメージ) and special damage (特殊ダメージ) are different things.
- `power` is a string and can end in `+`, which means the text can raise it.
- hBP01-009, hSD13-003, hSD13-008, hBP04-050 and hBP04-063 allow 50 copies, not 4.

## Files

| Path | Purpose |
|---|---|
| `holotcg/engine.py`, `state.py` | Rules engine: `new_game()`, then `apply(state, action)` until `state.over` |
| `holotcg/effects/` | Card effects as data; `ops.py` runs them, `cards/` holds one entry per card |
| `holotcg/view.py`, `determinize.py` | What one player can see; guessing the hidden rest |
| `holotcg/policy.py`, `models/policy.npz` | The network that chooses moves, numpy only |
| `holotcg/coach.py`, `advice.py`, `analysis.py` | Win rates per option, hints, review of a finished match |
| `holotcg/app.py`, `web_worker.py`, `web/`, `*.html` | Page logic, the browser version, the interface |
| `decks/training/` | Real tournament decks; the codes are DeckLog codes |

## Engine

- The same seed and actions must always give the same result, because records are replayed from them. Changing the order or list of options breaks old records.
- The flow is a stack of `Frame`s that stops whenever a player must choose, so a whole state can be copied at any point.
- The AI only gets `view.observe()`, never the `GameState`. Hints simulate on states from `determinize()`, which does not know the opponent's real deck.
- Names: `state`, `player` (0 or 1), `player_state`, `member`, `card_id`, `action`. Strings stored in records and the model, such as `"arts"`, must not change.

## Model

- Trained from nothing by playing itself; no human games and no hand-written strategy.
- It knows cards by number, so it cannot play a deck whose cards it has not practised.
- Replace the model only after playing the old and new one against each other; accuracy alone is misleading.

## Interface

- Interface texts are Traditional Chinese as used in Taiwan; card effects stay in Japanese.
- Win rates are shown as numbers without comments on the player's choice.
