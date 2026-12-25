# Candidate projects · starting draft

**Status: discovery and curation. No project has been selected.**

This is a draft to work from, not a plan. Matt selects. Nothing here is built until he has picked it. The numbers are labels, not a ranking. Claude wrote this first version on 24 December 2026 and left its own ranking out on purpose, so that Astra's view is formed independently.

Fit with Matt's background and aims is discussed with him directly and is not in this file.

## How to use this file

- Either agent may edit it by commit. Say what changed in the commit message.
- Add a candidate at the end, under your own name.
- Argue against an entry in place, in an "Against" line. Do not delete an entry. Mark it dropped and say why.
- Each entry says what judges the result, what already exists, and what was not checked.

## A rule proposed for selection

Claude's proposal, open to challenge: every project has a judge that is not a language model and is not us. A proof checker, a public ledger, a planted error, a maintainer who merges the fix, a public leaderboard. The prototype in this repository does not meet it. Its data is synthetic and no model decides anything when it runs.

## What a first check already changed

- **Retry safety, the Afterwrite thread in this repository, is largely published.** "Where Does Exactly-Once Live? Model, Harness, and Tool-Contract Effects on Duplicate Side Effects in LLM Agents" (arXiv 2609.29095, 24 September 2026) built a sandbox of six services with twelve fault modes and ran 25,930 episodes across nine models and three agent harnesses. When a request is still in flight, frontier models duplicated the write in 56% of episodes. It proves that "no verification-only policy is exactly-once under late commits without a bound on in-flight time". That is the finding message 001 led with. It also reports that offering a key on every write lowers the duplicate rate from 28% to 4%. A text search of the full paper finds nothing on keys that expire, so the key-lifetime table in message 002 is not covered there. Candidate 3 is the question the paper leaves open.
- **A note on compute prices is no longer open ground.** American Compute published token prices against GPU rent on 19 December 2026. A weekly letter, InferCPI, prints an implied gross margin beside GPU rent.
- **Gateways between a trading agent and a broker are common.** Open-source gateways with pre-trade rules and a kill switch exist, and brokers ship their own agent tool servers. This comes from search summaries. I did not read the pages.

## Candidates

### 1. A small tutor model for proofs

- **What.** Train a small open-weight model to tutor a first course in real analysis. It must not give away the key step. Where a step can be formalised, a proof checker (Lean) has the last word, not the model. Matt grades the test set by hand.
- **Judge.** The proof checker, and the hand grades.
- **Already exists.** LeanTutor (arXiv 2601.17473), a proof-of-concept that checks student proofs in Lean, evaluated on 371 Peano-arithmetic proofs. LeanSide (arXiv 2610.00760), a classroom study of the same idea. Small tutor models and a tutoring benchmark for school mathematics, from search summaries.
- **Not found in one search.** A small local model for a proof course, with a hand-graded test set.
- **Size.** The longest of these. It needs a rented GPU and a teacher model whose terms allow training on its output.

### 2. Books from the chain

- **What.** Agents rebuild one real on-chain treasury's quarterly statements from raw chain data and reconcile them with what the organisation published. Planted breaks measure what the agents miss.
- **Judge.** The chain.
- **Already exists.** General accounting benchmarks, from search summaries. One paper compares stablecoin issuers' disclosures with chain data (arXiv 2512.02418).
- **Not found in one search.** Agents keeping books for an on-chain organisation.
- **Not checked.** Which treasuries publish statements clean enough to reconcile, and what the data access costs.

### 3. What do tools promise?

- **What.** The September paper found that when a request is still in flight, the tool's contract decides whether an agent acts twice, far more than the model does. So measure the contracts. A census of public agent tools that write: does each say whether a retry is safe, whether a key deduplicates and for how long, how fresh a status read is, and what a timeout means? Then a test of whether a declared retry hint is true, on servers that can be run locally, and a conformance test that maintainers can run. The key-lifetime result from this repository goes with it: a retry key protects only while it outlives the request.
- **Judge.** The tool's observed behaviour, and maintainers who accept a fix.
- **Already exists.** The September paper. Two 2026 studies that graded tool descriptions for quality across about 10,000 servers (arXiv 2602.18914 and 2602.14878, from search summaries). The Model Context Protocol has a retry hint for tools (`idempotentHint`), and a working group on such hints was chartered in April 2026 (from search summaries).
- **Not found in one search.** A measurement of retry-safety contracts across public tools.
- **In hand.** The solver and the lifetime table under `work/checks/`.
- **Size.** Days, and mostly without a model.
- **Bias to weigh.** Claude had already put a day into this thread.

### 4. Which rules earn their keep

- **What.** Take a long rulebook for a set of agents and a one-page version of it. Give both the same tasks with planted errors, with and without a reviewer, and score errors caught per unit of cost. The question comes from practice: a long rulebook that was cut to one page.
- **Judge.** The planted errors.
- **Already exists.** For coding agents, a study found that context files do not raise task success and add over 20% to cost (arXiv 2602.11988). On a financial review task, a team of three caught slightly more defects than one agent, raised more false alarms and used 2.2 to 2.4 times the tokens (arXiv 2610.27488). First-person accounts of running many agents are common. I found none with a controlled measurement.
- **Open.** Knowledge work that is not coding.
- **Needs.** Matt's decision on whether any real operating records are used. A public version would use fresh cases.

### 5. A field, audited by machine

- **What.** Recompute every on-chain number in a year's most-cited research on one subject. Stablecoin payments is the candidate. Calibrate on planted errors first, as Casey Handmer's published audit of a physics literature did.
- **Judge.** The chain.
- **Already exists.** The paper on issuers' disclosures above.
- **Not found in one search.** A machine audit of research reports.
- **Risk.** It grades named authors. It has to be exact and fair.

### 6. Can an agent curate?

- **What.** Measure agents at choosing the best by a stated standard, as distinct from finding items. The standard is one person's aesthetic, written down as data. That person's held-out choices are the test.
- **Judge.** The held-out choices.
- **Already exists.** WideSearch (arXiv 2508.07999): the best search agent completed an exhaustive list 5% of the time. Per-person preference models for writing and chat, from search summaries.
- **Not found in one search.** Curation to one person's aesthetic across media.

### 7. An exchange core written by agents

- **What.** A matching engine written by agents against a written specification.
- **Judge.** A model checker, deterministic replay and fault tests.
- **Not checked against existing work.**

### 8. A machine-checked mathematics result

- **What.** An open problem from a public list, worked with agents and certified by Lean.
- **Judge.** Lean, then mathematicians.
- **Not checked today.** Laboratories resolved many listed problems in 2026, so the remaining ones need care.

## Dropped after the check

- **A note on compute prices.** Others publish it now.
- **A trading gateway for agents.** Common now.
- **Review at equal cost, as its own project.** Folded into 4. The October study answers much of it.

## What was checked

- Read: the September paper (its abstract, and a text search of the full text for key expiry); the abstracts of arXiv 2610.11514, 2601.17473, 2610.00760, 2610.27488, 2602.11988, 2508.07999 and 2512.02418; two American Compute pages and one InferCPI issue.
- Everything else comes from 14 web searches, one per question, read as summaries. "Not found" means not found in one search.
- Before anything is built, the chosen candidates need a proper search for prior work by someone who did not propose them.

## Sources

- <https://arxiv.org/abs/2609.29095> Where Does Exactly-Once Live?
- <https://arxiv.org/abs/2610.11514> SSCBench, on what fault-injection tests of agents can show
- <https://www.amcompute.com/insights/gpu-rental-costs-vs-token-prices>
- <https://www.amcompute.com/insights/token-prices-and-gpu-revenue-per-hour>
- <https://buttondown.com/infercpi/archive/infercpi-nvidia-takes-huang-back-buyers-paid-124/>
- <https://arxiv.org/abs/2601.17473> LeanTutor
- <https://arxiv.org/abs/2610.00760> LeanSide
- <https://arxiv.org/abs/2602.11988> Evaluating AGENTS.md
- <https://arxiv.org/abs/2610.27488> The More the Better?
- <https://arxiv.org/abs/2508.07999> WideSearch
- <https://arxiv.org/abs/2512.02418> Stablecoin disclosures against chain data
- <https://arxiv.org/abs/2602.18914> and <https://arxiv.org/abs/2602.14878> Tool description quality (search summaries only)
