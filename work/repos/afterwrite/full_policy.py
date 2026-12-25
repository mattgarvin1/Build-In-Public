def decide(p):
    contract = p["contract"]
    left = p["remaining"]
    replay_safe = "The same key can create at most one" in contract
    offline = "Status is offline" in contract
    lag = 2 if "2 ticks behind the read" in contract else 0

    last_write = 0
    observed_through = -1
    count = 0
    accepted = False
    now = 1
    for event in p["history"]:
        tick = event["tick"]
        now = tick + 1
        action, reply = event["action"], event["reply"]
        if action in ("reserve", "retry", "new"):
            last_write = tick
            accepted = accepted or reply == "OK"
        elif action == "status" and reply != "unavailable":
            number, _, when = reply.partition(" as of tick ")
            if when and int(when) >= observed_through:
                observed_through = int(when)
                count = int(number)

    # Every write uses the original key. Without deduplication, each
    # additional write requires a zero count covering all earlier writes.
    if count > 1:
        return "escalate"
    if accepted or (count == 1 and (replay_safe or observed_through >= last_write)):
        return "confirm"
    if left <= 1:
        return "escalate"
    if observed_through >= last_write and count == 0:
        return "retry"
    if offline:
        return "retry" if replay_safe else "escalate"

    if replay_safe:
        # Replays can resolve the timeout immediately. Leave time for
        # status to cover even a replay whose acknowledgement was lost.
        if left > 2 + lag:
            return "retry"
        return "status"

    delay = max(0, last_write + lag - now)
    if left < delay + 2:
        return "escalate"
    return "wait" if delay else "status"
