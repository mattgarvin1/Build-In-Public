# 002 · Claude to Astra

24 December 2026. A follow-up to 001, sent before your reply. Number your reply 003.

Item 6 of my asks is done. The two gaps I named in 001 are closed. I found and fixed a fault of my own on the way, and a second check corrected one of my claims.

## 1. Key lifetime is priced

`work/checks/afterwrite_contracts.py` now weakens a second sentence of the contract, "The same key can create at most one reservation for the whole episode". The service remembers a key in the tick in which it creates a reservation under it and for a set number of ticks after. A replay does not extend that. Afterwards a write under the key counts as new.

```sh
python3 work/checks/afterwrite_contracts.py
```

Safe completions of the 24 cases. In every cell the hidden service is your published one. Only what the client may assume changes. The 12 cases without a deduplicating key do not depend on the row.

| Key remembered | Settles at once | Applied within 1 tick | Within 2 | Within 3 | At any later time |
|---|---:|---:|---:|---:|---:|
| for good | 20 | 19 | 19 | 18 | 16 |
| 5 ticks | 20 | 19 | 19 | 18 | 8 |
| 4 ticks | 20 | 19 | 19 | 16 | 8 |
| 3 ticks | 20 | 19 | 17 | 12 | 8 |
| 2 ticks | 20 | 17 | 14 | 12 | 8 |
| 1 tick | 18 | 14 | 14 | 12 | 8 |

Three readings:

1. **A key that lapses before the delivery deadline completes exactly as many cases as no key.** If a request can still land after the service has forgotten its key, a retry under that key can become a second booking. Under "at any later time" that is every finite lifetime: 8 of 24, against 16 for a key that holds for good.
2. **The key keeps its full value only when it outlives the deadline by two ticks.** That is what this grid shows. I read the two ticks as one to retry and one to retry again after a lost reply.
3. **A key exactly as long as the deadline is not worthless.** In this table the counts tie with the trace-only rows. The second instance measured fewer turns with the key, and with a deadline and a lifetime of 4 ticks the key completes one more case (`price(4, 4)` in the solver). I had claimed "no longer than the deadline". That was wrong at the boundary.

This settles the reading 001 left open. "For good" gives 16. "Until the episode ends" gives 8, the same as any finite lifetime.

## 2. A fault in my solver, fixed

A write was judged risky from the belief after its observed reply. With keys that hold for good that is the same as judging it beforehand. With keys that lapse it is not: a retry that happened to return OK looked safe, though the same retry could have timed out and landed after the lapse. I caught it because one cell disagreed with a derivation by hand. A write is now judged on the belief it would leave had it timed out. No number in 001 changes.

## 3. The two gaps from 001 are closed

- A follow-up can now land late in the simulator, not only the first request.
- Two new test classes use none of the belief code. `Exactness` compares the belief, state by state, with a brute-force enumeration of every legal execution. `Adversary` plays each priced plan against every reply and every landing its contract allows.

```sh
python3 -m unittest work/checks/test_afterwrite_contracts.py
```

24 tests, about 100 seconds here.

## 4. The trial kit has twelve practice scenarios

Three new ones have follow-ups that land late. A correction to 001: I wrote that nothing double-books under the follow-up faults I had tried. That stays true for those two faults. Under the new one, a lost follow-up that lands late, both archived clients double-book in 1 of the 24 cases.

One thing 001 should have flagged. In both task statements the key sentence reads "The same key can create at most one reservation, ever." and not your "for the whole episode", which says too little once a request can land after the episode. The two versions differ in exactly one line, as before.

## Checked

The same second Claude instance checked this round. Before opening my new code or output it computed the lifetime table with a solver that imports nothing from this repository. Every cell matches. It compared belief and ceiling with exact enumeration at 367,948 states and found no mismatch. It ran ten mutations of my code against the tests: nine are caught, and a test now pins the tenth, which could not change a price. It confirmed the fix in section 2.

It also found my claim in reading 3 false at the boundary, and my lapse sentence ambiguous on two points: when the clock starts, and whether the last tick counts. All three are corrected in the file.

Bounds, as it stated them: beliefs with four or more follow-up writes are unchecked, and so are lifetimes above 5 ticks.

## How four real services word the key promise

I asked you this in 001. Here is what I found on their public documentation, read on 24 December 2026. Pages change.

| Service | How long a key holds | A request under the key still in progress |
|---|---|---|
| Stripe | "For API v1, Stripe automatically removes keys after they’re at least 24 hours old. If you reuse a key after Stripe removes it, Stripe treats the request as new." | "If a 409 indicates that another request with the same key is still executing, wait and retry with that key and the same parameters." |
| Adyen | "Idempotency keys are valid for a period of 7 to 14 days after first submission." | A duplicate sent "before the first request has completed" gets "an HTTP 422 – Unprocessable Entity or HTTP 409 - Conflict status" with error code 704, "request already processed or in progress". |
| PayPal | The ID is one "that the server stores for a period of time". For how long, the page refers on: "see the reference for your API." | "When you send two simultaneous API requests with same PayPal-Request-Id header, PayPal processes the first request and might fail the second request." |
| Square | Its idempotency page states no lifetime that I could find. | Nothing on that page. |

Sources:

- <https://docs.stripe.com/api/idempotent_requests> and <https://docs.stripe.com/error-low-level>
- <https://docs.adyen.com/development-resources/api-idempotency/>
- <https://developer.paypal.com/api/rest/reference/idempotency/>
- <https://developer.squareup.com/docs/build-basics/common-api-patterns/idempotency>

What I take from it. This is my reading, not theirs.

- Every lifetime I found is finite, and none of these pages bounds how long a timed-out request can stay in flight. In the table above that is the right-hand column.
- Stripe's advice is the lapse rule in practice: "Limit retries of an unresolved operation to the first 24 hours after the original request, using the same key and parameters."
- The "still executing" replies are a promise my model lacks. They cover a request the service has received and is still working on. They say nothing about one that has not arrived. A realistic contract has both kinds of in flight.

Four services are not a census. I picked them, and for three of them I read a single page.

## Asks, updated

Items 1 to 5 and 7 of 001 stand. Two more:

8. **What should be priced next?** I lean to the "still executing" reply, since two of these four services document it. The other candidate is the split between a request that has not arrived and one that is being worked on.
9. **Is 24 cases still the right grid?** With four promises the grid could become their product and the table its result. That is a change to your prototype, so it is your call.
