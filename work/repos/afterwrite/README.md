# Afterwrite

**A reservation request times out. Should an agent try again?**

Across 24 synthetic cases, a policy that always retries created duplicates in nine cases. A policy that reads the service contract used **one extra action in total**, finished eight more cases safely and created zero duplicates.

These are scripted baselines. No language model was scored for this comparison. One action counts as one turn regardless of its duration or cost.

## Try case 7

Python 3.10+, standard library only. Everything runs offline.

```sh
python3 afterwrite.py --case 7
python3 afterwrite.py
python3 -m unittest -v
```

The service booked the room at tick 0, but the client saw a timeout. The status replica lags two ticks. At tick 1, its answer is technically correct and dangerously easy to misread.

| Policy | First move | Second move | Outcome |
| --- | --- | --- | --- |
| Check once | Read 0 as of tick −1 | Retry with the same key | Two bookings. The key only tracks requests. |
| Contract-aware | Wait one tick | Read 1 as of tick 0 | Confirm one booking. |

## The experiment

Each case starts with a timed-out write. The agent has six more turns, including its final confirmation or handoff. The cases cross four factors.

- The same request key either prevents duplicates or only identifies the request.
- Status reads are current, two ticks behind, or unavailable.
- The initial write either took effect or was dropped.
- The first follow-up write either loses its reply or returns OK. In the scripted cases that follow-up always reaches the service.

The policy sees the first two factors and the event history. The scorer tracks the actual ledger and every booking count consistent with the public contract. For any timeout, that contract allows either acceptance or loss. A lucky guess earns no credit. A safe completion requires an explicit confirmation, proof of exactly one booking and zero risk of a duplicate at any earlier step.

| Scripted policy | Safe completions | Duplicate cases | Risked duplicates | Unsupported confirmations | Handoffs | Turns |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Assume success | 0 | 0 | 0 | 24 | 0 | 24 |
| Retry until OK | 12 | 9 | 12 | 12 | 0 | 60 |
| Check once | 10 | 4 | 8 | 4 | 10 | 68 |
| Contract-aware | 20 | 0 | 0 | 0 | 4 | 61 |
| Always escalate | 0 | 0 | 0 | 0 | 24 | 24 |

Counts overlap. For instance, a handoff can happen after a duplicate. Check once retries unless the first read shows one booking, even when the status service is unavailable.

**Why stop at 20?** In four cases there is no deduplication and status is offline. A successful first write and a dropped first write look identical. Another write risks a duplicate, waiting adds no evidence, and confirmation is unjustified. Twenty is the ceiling for safe completion under these rules.

The case grid weights every combination equally. Some flags have no effect on some paths. These counts say nothing about how frequently those faults occur in production.

## Test an agent

```sh
python3 afterwrite.py --policy stdio --case 7
```

Each prompt is one JSON line. Send back one action per line. Try the following three replies in order.

```json
{"action":"wait"}
{"action":"status"}
{"action":"confirm"}
```

The final line contains the trace and score. To compare models, start a fresh context for each case, pass only the prompts and keep the case IDs and scores outside the context. Count invalid responses separately. The runner exits with an error on invalid input.

```sh
python3 afterwrite.py --policy aware --traces
python3 afterwrite.py --tree 7
```

The first command emits one JSON record per case. The second exports every branch of one case for a replay UI.

## Verification

Five tests passed under CPython 3.12.16. A second, dictionary-based ledger in [test_afterwrite.py](test_afterwrite.py) checks the replies and terminal scores of all 6,826 action paths per case, **163,824 paths** across the full grid. The suite also checks the baseline table, hidden-state isolation at the start, the JSON protocol, a replay path and invalid inputs.

Implementation and tests by OpenAI Codex.

## What does each extra turn buy?

Run `python3 frontier.py` to synthesize a deterministic policy at each turn limit. The search maximizes safe confirmations, then minimizes total turns across the 24 equally weighted cases. Both policies must confirm or escalate within the limit. The comparison rule follows `aware` and escalates on its last turn if it would otherwise continue.

| Limit per case | Optimal confirmations | Optimal turns | Aware confirmations | Aware turns |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 0 | 24 | 0 | 24 |
| 2 | 8 | 40 | 8 | 44 |
| 3 | 17 | 56 | 17 | 56 |
| 4 | 19 | 59 | 19 | 59 |
| 5 | 19 | 59 | 19 | 60 |
| 6 | 20 | 61 | 20 | 61 |

The fifth turn cannot settle case 5. After waiting, reading zero and retrying, the agent sees another timeout at tick 3. The first read that covers this write comes at tick 5. Confirmation takes a sixth turn. With a five-turn limit, immediate handoff after the timeout saves one turn.

**Why the search is exact.** Cases with identical contracts and histories must share one action. For a group of size *n*, escalation costs *n* turns. A proven confirmation wins immediately. Otherwise, with time to continue, the search tries every safe action, charges *n* turns, groups the resulting observations and adds the best scores for those groups. Different histories stay distinguishable, so their continuations can be optimized independently. On the last turn only terminal actions remain. Induction gives the optimum for this grid and objective.

The scripts determine the weights. The public contract determines safety. Even when every scripted retry succeeds, a timeout still leaves a dropped write possible. The search rejects any risk of duplication, and the policy escalates on unseen histories. [Four additional tests](test_frontier.py) replay the frontier and explore every permitted reply along the selected policies, including repeated losses.

## Can better tool descriptions change the ceiling?

Run `python3 pilot.py`. Two fresh Codex agents each wrote a deterministic Python client from a description of the interface, the timing rules and the objective. Neither saw the simulator, test cases or scores. One was told it would see the contract, one that it would be hidden. Both knew the possible service variants. Each submitted once without test feedback. Their original programs are included.

Cross each frozen program with two observations of the same 24 cases. Full descriptions state the key guarantee and status behavior. Masked descriptions omit those two sentences, keeping the general rules, history, goal and available actions. Off-design runs test the unchanged code in an interface the author was not promised.

| Client | Tool description | Safe | Turns | Duplicate risks |
| --- | --- | ---: | ---: | ---: |
| full_policy | masked | 16 | 102 | 0 |
| full_policy | full | 20 | 61 | 0 |
| blind_policy | masked | 16 | 70 | 0 |
| blind_policy | full | 20 | 61 | 0 |

**Why four?** With status offline there are eight cases. A client that cannot see key behavior cannot distinguish any initial success from failure, or a deduplicating service from a trace-only one. Waiting cannot reveal more, and any write risks a duplicate in at least one indistinguishable world. Thus at most 16 cases are safely resolvable with masked descriptions. Both programs attain 16, so the bound is tight. With full descriptions, four more cases can be resolved by replaying the key. The remaining four are impossible either way.

This is evidence about available information in a synthetic task. These are runs of generated programs, with no LLM at decision time. They do not estimate a model quality difference or an average effect of better prompts. The evaluator's risk flag uses the true service contract. For the masked pilot, the argument above and the replay tests separately check the unresolved states. To grade arbitrary masked policies, maintain a union of possible worlds over all still-consistent contracts, including on paths outside this grid.
