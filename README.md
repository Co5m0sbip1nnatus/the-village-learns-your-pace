# The Village Learns Your Pace

An onboarding jam for WellVerse AI.

A small village game where a player rehearses a social situation they find
difficult. Every player receives the same authored quest. What differs is how
that quest is assembled around them.

---

## What this is

The difficulty in building anything for social anxiety is that the condition
does not point at a shared scenario. Two people can carry the same avoidance and
have almost nothing in common about where it shows up, who is standing there, or
what they are bracing for. An intervention written for the average case ends up
addressed to nobody in particular, which is a large part of why this category of
tool gets abandoned so quickly.

This prototype takes the opposite approach. There is one village and one
authored quest. The specifics of the scene, the character the player meets, the
support they are offered, and the wording throughout are composed per player
from what they said about their own situation.

The ten minute presentation for this jam is in
[`docs/village_jam_deck.pptx`](docs/village_jam_deck.pptx).

## Why CBT

I did not want to invent a mechanic and attach a wellbeing claim to it, so I
started by looking at what non-pharmacological approaches are actually used for
social anxiety. Several came up: cognitive behavioral therapy, exposure therapy,
social skills training, mindfulness-based approaches, and relaxation training.
All of them have evidence behind them.

CBT works from the premise that thought, behavior, and emotion are linked.
Rather than targeting the feeling directly, it surfaces what a person believes
about a situation and then tests that belief against what actually happens.

It was chosen here on structure rather than on effectiveness. Mindfulness and
relaxation take place largely inside the person, which leaves a game very little
to render or respond to. Social skills training is closer to instruction.
Exposure therapy requires the feared situation itself, and a game can only
approximate one. CBT contains a discrete, repeatable cycle: state what you
expect will happen, act, then compare the outcome against the expectation. That
maps onto a game loop without distorting either side.

The cycle carries a requirement that is easy to overlook. The expectation has to
belong to the player. A prefabricated scenario about a stranger's workplace can
still be answered, but the answer costs nothing, so the comparison at the end
has no belief of the player's to overturn. Personalization is therefore
load-bearing in this design rather than decorative.

## How it works

Onboarding collects six structured answers along with a short free-text
description of the situation the player finds hard.

A control tower sits between the player and the model. It reads the profile and
composes the scene: selecting from a registry of scenes, characters, and support
configurations that a designer approved in advance, then generating the
narration, the character brief, and the prediction options for this specific
player. It cannot introduce a character or a location that does not already
exist in the content registry.

During the scene the character is a live model acting from that brief. It is not
a chatbot with a personality prompt. It has a scene goal, an allowed set of
actions it may recognize, and a list of things it must never do. The player can
type freely or use the suggested options, which stay available at every turn.

The tower also supervises the scene as it runs. Deterministic code counts turns,
injects a directive to wrap up when the scene has gone on long enough, drops to
a scripted fallback after repeated validation failures, and halts the scene
before the model is ever called if crisis language appears in the player's text.
Every one of those decisions is written to an audit log.

The model is called in three places: once to compose the scene, once per
conversation turn, and once to compose what changes in the world afterward.
Nothing else in the system is generated.

Two invariants hold throughout:

- **Deterministic code owns canonical state.** Model output is limited to
  proposals and surface text. It never writes to player state, world state, or
  progression directly. Every generated payload is schema validated, checked
  against the allowed ID set, and has a deterministic fixture standing behind it.
- **Private profile data never reaches the characters.** Narration may reference
  it obliquely. Character dialogue may not, at all. This is enforced by a
  per-turn validation gate rather than left to the model's discretion, because a
  villager who appears to know what the player disclosed privately would break
  the premise the whole scene rests on.

The experience is playable end to end with no model available. The live layer is
additive on top of a deterministic path that is complete on its own.

## Running it

### Requirements

- Python 3.12
- [uv](https://docs.astral.sh/uv/)
- An Anthropic API key, only if you want the live layer

### Setup

```bash
git clone <repo-url>
cd jam

# create the virtualenv and install dependencies
uv sync

# environment
cp .env.example .env
# set ANTHROPIC_API_KEY and JAM_LIVE_LLM in .env
```

`.env` also selects the provider and the model used at each call site, so
changing models or vendors is a config change rather than a code change:

```
JAM_LLM_PROVIDER=anthropic
JAM_LLM_MODEL_COMPOSE=claude-opus-5
JAM_LLM_MODEL_DIALOGUE=claude-sonnet-5
JAM_LIVE_LLM=1
```

### Run

```bash
uv run streamlit run app.py
```

### Tests

```bash
uv run pytest
```

The suite covers the deterministic paths, both demo playthroughs, the validation
gate, and prompt injection regressions. It never calls the API.

### Offline mode

Set `JAM_LIVE_LLM=0` and the full demo plays through a scripted path with no API
key required. This is also where the live path falls back when a generated line
fails validation.

## Repo layout

```
app.py            entry point
core/             schemas, storage, world reducer, registry, validation gate
control_tower/    profile builder, scene selection and composition, NPC agent,
                  scene monitor, prompts, llm/ provider adapter
ui/               screens, theme, garden panel
content/          authored quests, characters, fallback plans, scripted scenes, copy
data/             runtime state, gitignored
tests/
docs/             presentation material
```

`control_tower/llm/` is the only package that imports a model SDK, and a test
enforces that. Everything else reaches the provider through a single protocol.

## Where this needs to go

**More than one practice module.** There is a single CBT cycle here, prediction
and outcome. The mechanic itself should be able to vary with the person instead
of taking the same shape for everyone.

**Longer arcs.** The village remembers across two days. Meaningful change takes
considerably longer than that, and the memory layer has to hold a much longer
history before it carries weight.

**Clinician review.** Nothing here has been looked at by a clinician, and that
needs to happen before this goes near a real user.

**Out of the app.** The moment a person cannot speak up happens in their life,
not in the village. Eventually the system should be able to say that enough
rehearsal has happened here, propose one small thing to attempt outside today,
and find out how it went.

## Challenges

Two problems surfaced during the jam that I could not resolve inside a week.
Both are closer to the center of this project than to its edges.

### 1. Quantifying the player's state in a way that holds up

There is currently no way to know whether the person using this is changing. The
system records what occurred in a scene, but it does not establish where the
player started, how their state moves across sessions, or whether anything
shifted at all.

That measurement matters for two separate reasons. The first is that without it,
engagement is the only available signal, and engagement is precisely the signal
that misleads you in this space. Someone can enjoy a session repeatedly and be
no better off.

The second reason matters more to me. The goal is not for anyone to stay inside
this app. It is for them to rehearse here and then do the thing in their actual
life. Which means that at some point the system has to judge that this person is
ready to attempt something outside, and that turns into a genuinely hard
question: what constitutes readiness, and what evidence justifies calling it?

I do not want that threshold to be a number I made up. It has to derive from
validated instruments and a method that survives scrutiny, because both failure
directions carry a real cost. Prompt someone too early and they have a bad
experience in the real world and stop. Never prompt at all and the rehearsal
stays a game indefinitely.

Building that measurement layer, grounding it in existing instruments rather
than in intuition, and defining readiness in defensible terms, is the piece this
prototype is missing.

### 2. AI alignment and security with untrusted input from vulnerable users

Everything downstream of the player's input is shaped by it. The scene framing,
the character brief, the prediction options, and the character's behavior during
the conversation are all derived from what they typed.

That input is untrusted, and there is no way to know in advance what will
arrive. Someone may describe a situation, or paste an instruction, or write
something the system was never designed to accommodate. The current build wraps
player text as delimited data, never places it in an instruction position, and
validates every generated line before it reaches the screen. I ran injection
attacks through both text inputs and the model refused all of them. But when I
simulated a model that complied rather than refused, I found seven gaps in my
own validation. The real exposure was never the prompt. It was the check that
runs after the model speaks.

The alignment problem is harder than the security one. People using something in
this category may or may not be vulnerable, and the system has no reliable way
to distinguish. A generated scene that is merely unhelpful is one failure mode. A
generated scene that quietly steers someone somewhere wrong for them is a
different and worse one, and it does not present as an error. Nothing crashes.
Validation passes. The person simply has a slightly worse experience than they
should have, and nobody finds out.

Keeping a generative system pointed at the user's actual interest, when the
input is unbounded and part of the population is vulnerable, seems to me like a
problem this whole category will have to solve. It is not a guardrail you attach
at the end.

## Boundary

This is not a diagnostic or therapeutic system and does not attempt to be. It is
a game that borrows one bounded mechanic from an evidence-based method. It does
not diagnose, does not claim clinical efficacy, does not measure severity, and
makes no claim that anything rehearsed here transfers to real life. It is not a
crisis tool and has not been reviewed by a clinician.
