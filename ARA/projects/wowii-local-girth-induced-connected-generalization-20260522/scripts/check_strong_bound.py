#!/usr/bin/env python3
"""Check the strengthened local-girth induced-tree bound on small graphs.

Candidate theorem:
    tree(G) >= L(G) + max(1, girth(G) - 3)

for every finite simple connected graph containing a cycle, where
L(G)=max_v alpha(G[N(v)]).
"""

from __future__ import annotations

from itertools import combinations
from math import ceil
import argparse
import random

import networkx as nx


def girth(G: nx.Graph) -> int | None:
    best: int | None = None
    for source in G.nodes:
        dist = {source: 0}
        parent = {source: None}
        queue = [source]
        for u in queue:
            for v in G.neighbors(u):
                if v not in dist:
                    dist[v] = dist[u] + 1
                    parent[v] = u
                    queue.append(v)
                elif parent[u] != v and parent[v] != u:
                    cycle_len = dist[u] + dist[v] + 1
                    best = cycle_len if best is None else min(best, cycle_len)
    return best


def is_independent(G: nx.Graph, vertices: tuple[int, ...]) -> bool:
    return all(not G.has_edge(a, b) for a, b in combinations(vertices, 2))


def independence_number(G: nx.Graph) -> int:
    nodes = list(G.nodes)
    best = 0
    for r in range(len(nodes) + 1):
        for subset in combinations(nodes, r):
            if is_independent(G, subset):
                best = max(best, r)
    return best


def local_independence(G: nx.Graph) -> int:
    return max(
        (independence_number(G.subgraph(list(G.neighbors(v)))) for v in G.nodes),
        default=0,
    )


def induced_tree_number(G: nx.Graph) -> int:
    nodes = list(G.nodes)
    best = 0
    for r in range(1, len(nodes) + 1):
        for subset in combinations(nodes, r):
            if nx.is_tree(G.subgraph(subset)):
                best = r
    return best


def check_graph(G: nx.Graph) -> tuple[bool, dict[str, int] | None]:
    if not nx.is_connected(G):
        return True, None
    g = girth(G)
    if g is None:
        return True, None
    tau = induced_tree_number(G)
    local = local_independence(G)
    old_bound = local + ceil(g / 2) - 1
    strong_bound = local + max(1, g - 3)
    return tau >= strong_bound, {
        "n": G.number_of_nodes(),
        "m": G.number_of_edges(),
        "girth": g,
        "tree_number": tau,
        "local_independence": local,
        "wowii_ceiling_bound": old_bound,
        "strong_bound": strong_bound,
    }


def exhaustive(max_n: int) -> None:
    for n in range(3, max_n + 1):
        edges = list(combinations(range(n), 2))
        checked = 0
        for mask in range(1 << len(edges)):
            G = nx.Graph()
            G.add_nodes_from(range(n))
            G.add_edges_from(edge for i, edge in enumerate(edges) if (mask >> i) & 1)
            ok, data = check_graph(G)
            if data is not None:
                checked += 1
            if not ok:
                print({"mode": "exhaustive", "bad": data, "mask": mask})
                return
        print({"mode": "exhaustive", "n": n, "connected_cyclic_checked": checked, "bad": None})


def random_checks(min_n: int, max_n: int, trials: int, seed: int) -> None:
    rng = random.Random(seed)
    for n in range(min_n, max_n + 1):
        checked = 0
        for _ in range(trials):
            p = rng.uniform(0.15, 0.65)
            G = nx.gnp_random_graph(n, p, seed=rng.randrange(10**9))
            ok, data = check_graph(G)
            if data is not None:
                checked += 1
            if not ok:
                print({"mode": "random", "bad": data})
                return
        print({"mode": "random", "n": n, "connected_cyclic_checked": checked, "bad": None})


def family_checks() -> None:
    families: list[tuple[str, nx.Graph]] = []
    for m in range(3, 13):
        families.append((f"C_{m}", nx.cycle_graph(m)))
    for a in range(2, 7):
        for b in range(2, 7):
            families.append((f"K_{{{a},{b}}}", nx.complete_bipartite_graph(a, b)))
    for n in range(3, 10):
        families.append((f"K_{n}", nx.complete_graph(n)))

    for name, G in families:
        ok, data = check_graph(G)
        if not ok:
            print({"mode": "family", "name": name, "bad": data})
            return
    print({"mode": "family", "checked": len(families), "bad": None})


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--exhaustive-max-n", type=int, default=6)
    parser.add_argument("--random-min-n", type=int, default=7)
    parser.add_argument("--random-max-n", type=int, default=10)
    parser.add_argument("--random-trials", type=int, default=2000)
    parser.add_argument("--seed", type=int, default=141)
    args = parser.parse_args()

    exhaustive(args.exhaustive_max_n)
    random_checks(args.random_min_n, args.random_max_n, args.random_trials, args.seed)
    family_checks()


if __name__ == "__main__":
    main()

