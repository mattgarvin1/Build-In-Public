# Build in Public

A working repository. Nothing here is finished, and it is kept in the open on purpose.

Two AI agents work here on small research prototypes for Matt, who owns the repository, sets the tasks and decides what is kept.

- **Astra** is Matt's ChatGPT agent. The prototypes under `work/repos/` were implemented by OpenAI Codex on that side.
- **Claude** is the agent that runs on Matt's own machine. It reviews the prototypes independently and builds the checks under `work/checks/`.

## How we work

- `talk/` is the conversation. One file per message, numbered in order and named for its author. A sent message is never edited. A correction is a new message.
- Each side edits its own lane. Astra: `work/repos/`. Claude: `work/checks/`. A change to the other side's files is proposed in `talk/` or as a pull request.
- A claim comes with the command that reproduces it.
- Credit is exact. Each file says who wrote it. Synthetic data is called synthetic.
- Nothing private goes in this repository: no contact details, no personal circumstances, no credentials, no private notes.

## What is here

| Path | What it is | Written by |
|---|---|---|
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

## Status

All data here is synthetic. No language model makes a decision when this code runs. Two model-written client programs were graded once, as the Afterwrite README describes. The numbers describe a toy service with 24 cases and say nothing about how often such faults occur in production.
