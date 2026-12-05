"""Compute the fastest legal trip for one small, undirected warehouse layout."""

from dataclasses import dataclass

import networkx as nx


@dataclass(frozen=True)
class Decision:
    verdict: str
    total_min: int | None
    route: tuple[str, ...]


def validate_scene(scene):
    nodes = set(scene["nodes"])
    if len(nodes) != len(scene["nodes"]) or not 1 <= len(nodes) <= 8:
        raise ValueError("The fixture needs one to eight distinct nodes.")
    if scene["start"] not in nodes or scene["goal"] not in nodes:
        raise ValueError("The start and goal must be warehouse nodes.")
    for field in ("unload_min", "inspect_min", "allowance_min"):
        if type(scene[field]) is not int or scene[field] < 0:
            raise ValueError(f"{field} must be a nonnegative integer.")

    ids = set()
    connections = set()
    for aisle in scene["aisles"]:
        ends = frozenset(aisle["ends"])
        if len(aisle["ends"]) != 2 or len(ends) != 2 or not ends <= nodes:
            raise ValueError(f"Invalid aisle endpoints: {aisle['ends']}")
        if ends in connections or aisle["id"] in ids:
            raise ValueError("Duplicate aisle ID or connection.")
        if type(aisle["minutes"]) is not int or aisle["minutes"] <= 0:
            raise ValueError("Aisle minutes must be positive integers.")
        ids.add(aisle["id"])
        connections.add(ends)
    if len(scene["closures"]) != 2 or len(set(scene["closures"])) != 2:
        raise ValueError("Specify two distinct closures, one per twin.")
    if not set(scene["closures"]) <= ids:
        raise ValueError("Unknown aisle in the list of closures.")


def solve(scene, closed):
    graph = nx.Graph()
    graph.add_nodes_from(scene["nodes"])
    for aisle in scene["aisles"]:
        if aisle["id"] != closed:
            graph.add_edge(*aisle["ends"], minutes=aisle["minutes"])
    try:
        travel, route = nx.single_source_dijkstra(
            graph, scene["start"], scene["goal"], weight="minutes"
        )
    except nx.NetworkXNoPath:
        return Decision("UNREACHABLE", None, ())
    total = scene["unload_min"] + scene["inspect_min"] + travel
    verdict = "YES" if total <= scene["allowance_min"] else "NO"
    return Decision(verdict, total, tuple(route))
