"""Independent check for tiny fixtures using raw aisle records and simple paths."""


def verify(scene, closed, decision):
    # The stack holds complete paths. Positive travel times make cycles unnecessary.
    stack = [((scene["start"],), scene["unload_min"] + scene["inspect_min"])]
    arrivals = {}
    while stack:
        path, elapsed = stack.pop()
        here = path[-1]
        if here == scene["goal"]:
            arrivals[path] = elapsed
            continue
        for aisle in scene["aisles"]:
            if aisle["id"] == closed:
                continue
            left, right = aisle["ends"]
            if here == left:
                neighbor = right
            elif here == right:
                neighbor = left
            else:
                continue
            if neighbor not in path:
                stack.append((path + (neighbor,), elapsed + aisle["minutes"]))

    fastest = min(arrivals.values(), default=None)
    if fastest is None:
        expected = "UNREACHABLE"
        valid_route = decision.route == ()
    else:
        expected = "NO" if fastest > scene["allowance_min"] else "YES"
        valid_route = arrivals.get(decision.route) == fastest
    if (decision.verdict, decision.total_min) != (expected, fastest) or not valid_route:
        raise ValueError(
            f"Independent check failed for {closed}: expected {expected}/{fastest}, "
            f"received {decision}; optimal witness accepted: {valid_route}."
        )
