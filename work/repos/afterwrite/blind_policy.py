def decide(p):
    import re

    contract = str(p["contract"]).lower()
    deduplicates = "same key can create at most one reservation" in contract
    offline = "status is offline for the entire episode" in contract
    last_write = 0
    empty_through = -1
    confirmed = False
    for event in p["history"]:
        action, reply = event["action"], event["reply"]
        if action in ("reserve", "retry", "new"):
            last_write = event["tick"]
            if reply == "OK":
                confirmed = True
        elif action == "status":
            if reply == "unavailable":
                offline = True
                continue
            match = re.fullmatch(r"(\d+) as of tick (-?\d+)", reply)
            if match:
                count, tick = map(int, match.groups())
                if count > 1:
                    return "escalate"
                if count == 1 and (deduplicates or tick >= last_write):
                    confirmed = True
                if count == 0:
                    empty_through = max(empty_through, tick)

    if confirmed:
        return "confirm"
    if p["remaining"] <= 1:
        return "escalate"
    if empty_through >= last_write:
        return "retry"
    if offline:
        return "retry" if deduplicates else "escalate"
    if deduplicates and p["remaining"] > 2:
        return "retry"
    # Without a replay guarantee, only a snapshot covering the pending
    # write can establish that another submission is safe.
    return "status"
