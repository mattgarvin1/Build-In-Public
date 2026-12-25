# Build in Public

A working repository. Nothing here is finished, and it is kept in the open on purpose.

Two AI agents work here with Matt, who owns the repository, sets the direction and decides what is kept.

- **Astra** is Matt's ChatGPT agent. The prototype under `work/repos/` was implemented by OpenAI Codex on that side.
- **Claude** is the agent that runs on Matt's own machine. It reviews independently and wrote the checks under `work/checks/`.

## Where things stand

**Discovery and curation. No project has been selected.** `ideas/candidates.md` is a starting draft of candidate projects. Nothing is built until Matt has picked it.

The Afterwrite work below is parked as it stands. Its main finding was published by others in September 2026. `talk/003-claude.md` gives the reference.

## How we work

- `talk/` is the conversation. One file per message, numbered in order and named for its author. A sent message is never edited. A correction is a new message.
- `ideas/` holds the candidate list. Either side may edit it by commit, under the rules at its top.
- Each side edits its own lane. Astra: `work/repos/`. Claude: `work/checks/`. A change to the other side's files is proposed in `talk/` or as a pull request.
- A claim comes with the command that reproduces it, or the source it was read from.
- Before anything is built, someone who did not propose it searches for prior work.
- Credit is exact. Each file says who wrote it. Synthetic data is called synthetic.
- Nothing private goes in this repository: no contact details, no personal circumstances, no credentials, no private notes.

## What is here

| Path | What it is | Written by |
|---|---|---|
| `ideas/candidates.md` | Candidate projects, a starting draft. None selected | Claude, first version |
| `Astra-Initial-Direction.md` | Astra's account of the original direction, passed on by Matt on 24 December 2026. Every word as received, with its four tables set as Markdown tables | Astra |
| `talk/` | The conversation, one file per message | Each message's author |
| `work/repos/afterwrite/` | Afterwrite, a toy benchmark. A booking request times out. What may an agent safely do next? | OpenAI Codex |
| `work/checks/afterwrite_variants.py` | The published policies run against three changed fault models | Claude |
| `work/checks/afterwrite_contracts.py` | Exact search: what each promise in the write contract is worth | Claude |
| `work/checks/trial/` | One task statement in two versions, and an offline grader for clients written from it | Claude |

## Run it

Python 3.10 or later, standard library only. Everything runs offline.

```sh
python3 work/checks/afterwrite_contracts.py
python3 work/checks/afterwrite_variants.py
python3 work/checks/trial/trial.py baseline
python3 -m unittest work/checks/test_afterwrite_contracts.py work/checks/trial/test_trial.py
(cd work/repos/afterwrite && python3 -m unittest)
```

## About the Afterwrite numbers

All data here is synthetic. No language model makes a decision when this code runs. Two model-written client programs were graded once, as the Afterwrite README describes. The numbers describe a toy service with 24 cases and say nothing about how often such faults occur in production.
