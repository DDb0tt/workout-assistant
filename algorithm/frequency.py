"""Weekly reference bands from a tiny set-cover DP. No dates or pairings frozen."""
from math import ceil, floor


def frequency_reference(parts, modules, capacity):
    bits = {p: 1 << i for i, p in enumerate(parts)}
    masks = {sum(bits[p] for p in m["contributions"]) for m in modules.values()
             if not m.get("fixed") and m["contributions"].keys() <= bits.keys()}
    full = 0
    for mask in masks:
        full |= mask
    missing = [p for p in parts if not bits[p] & full]
    costs = {0: 0}
    for mask in range(full + 1):
        if mask in costs:
            for option in masks:
                new = mask | option
                costs[new] = min(costs.get(new, len(parts)+1), costs[mask]+1)
    minimum = costs[full]
    ratio = max(1, capacity / minimum) if minimum else 0
    return dict(weekly_capacity=capacity, minimum_sessions=minimum, uncoverable=missing,
                lower=floor(ratio), upper=ceil(ratio))
