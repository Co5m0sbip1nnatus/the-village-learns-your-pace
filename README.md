# Small Moments: The Village Learns Your Pace

A 7-day game jam vertical slice. A bounded AI control tower personalizes one
authored village quest around a player's practice profile, drives NPCs live
inside strict guardrails, and persists the player's contribution in the world.

Documentation:

- `docs/Jam_FULL_CONTEXT.md`: product, clinical, and design spec
- `docs/TECH_DESIGN.md`: architecture, data models, AI integration, milestones
- `CLAUDE.md`: working rules for this repo

## Setup

Requires [uv](https://docs.astral.sh/uv/). Python 3.12 is pinned via `.python-version`.

```sh
uv sync
```

Without uv: create a venv on Python 3.12 and `pip install pydantic streamlit pytest`.

## Run tests

```sh
uv run pytest
```

## Run the app

Available from milestone M1 onward:

```sh
uv run streamlit run app.py
```

Live LLM mode is off by default. To enable it, copy `.env.example` to `.env`,
set `ANTHROPIC_API_KEY`, and set `JAM_LIVE_LLM=1` and `JAM_LLM_PROVIDER=anthropic`.

Both modes play the same flow:

- **Live**: the control tower writes the scene framing, prediction options, and
  NPC brief for the player's own situation, and NPCs reply in real time under a
  per-turn validation gate.
- **Scripted** (no key, no network, or the toggle off): the same flow runs on
  authored fallbacks. The full demo completes offline.

For the presentation walkthrough and recovery moves, see `docs/DEMO_SCRIPT.md`.
