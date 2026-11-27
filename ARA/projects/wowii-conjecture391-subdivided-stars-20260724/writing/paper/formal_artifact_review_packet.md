# Exact artifact review packet

This packet makes the computer-assisted claim directly auditable inside the
ARA review prompt.  The full files are also present under `supplement/`.
Universal radius-two statements are proved in the paper and proof note; the
checker supplies regression tests and the finite Graph Atlas certificate.

## Complete executable verifier

The verifier appears first so that it remains complete even in review systems
that cap the length of individual attachments.

```python
#!/usr/bin/env python3
"""Exact certificates for the subdivided-star counterexamples to WOWII 391.

The conjectured inequality is

    gamma_2(G) <= rho(G) + 1 + mu(G[D_2]) + |E(G[D_ge_3])|,

where rho is the vertex-disjoint path-covering number, D_2 is the set of
degree-two vertices, and D_ge_3 is the set of vertices of degree at least
three.

All optimization routines use exhaustive integer subset enumeration or subset
dynamic programming.  NetworkX is used for graph representation and to read
the complete Read--Wilson Graph Atlas through seven vertices.  The checker
also audits the closed formulas in the radius-at-most-two tree classification
on finite grids of stars, double stars, and centered depth-two trees.
"""

from __future__ import annotations

import argparse
import json
import platform
from collections import Counter
from itertools import combinations, combinations_with_replacement
from pathlib import Path
from typing import Any, Iterable

import networkx as nx


def subdivided_star(r: int) -> nx.Graph:
    """Return K_{1,r} with one edge subdivided once, for r >= 2."""
    if r < 2:
        raise ValueError("r must be at least 2")
    graph = nx.Graph()
    center = 0
    subdivision = r
    terminal_leaf = r + 1
    graph.add_edges_from((center, leaf) for leaf in range(1, r))
    graph.add_edges_from([(center, subdivision), (subdivision, terminal_leaf)])
    return graph


def star(q: int) -> nx.Graph:
    """Return K_{1,q}, for q >= 2."""
    if q < 2:
        raise ValueError("q must be at least 2")
    graph = nx.Graph()
    graph.add_edges_from((0, leaf) for leaf in range(1, q + 1))
    return graph


def double_star(a: int, b: int) -> nx.Graph:
    """Return the double star S_{a,b}, for a,b >= 1."""
    if a < 1 or b < 1:
        raise ValueError("a and b must be positive")
    graph = nx.Graph()
    left_center = 0
    right_center = 1
    graph.add_edge(left_center, right_center)
    graph.add_edges_from(
        (left_center, leaf) for leaf in range(2, a + 2)
    )
    graph.add_edges_from(
        (right_center, leaf) for leaf in range(a + 2, a + b + 2)
    )
    return graph


def centered_depth_two_tree(
    direct_leaves: int,
    branch_leaf_counts: tuple[int, ...],
) -> nx.Graph:
    """Return the centered depth-two tree T(q; a_1,...,a_k).

    Vertex 0 is the center, ``direct_leaves`` leaves are adjacent to it, and
    every entry a_i creates a support neighbor with a_i pendant leaves.
    Canonical diameter-four instances have at least two branch entries.
    """
    if direct_leaves < 0:
        raise ValueError("direct_leaves must be nonnegative")
    if any(count < 1 for count in branch_leaf_counts):
        raise ValueError("every branch leaf count must be positive")
    graph = nx.Graph()
    graph.add_node(0)
    next_vertex = 1
    for _ in range(direct_leaves):
        graph.add_edge(0, next_vertex)
        next_vertex += 1
    for count in branch_leaf_counts:
        support = next_vertex
        next_vertex += 1
        graph.add_edge(0, support)
        for _ in range(count):
            graph.add_edge(support, next_vertex)
            next_vertex += 1
    return graph


def subdivided_spine_caterpillar(m: int) -> nx.Graph:
    """Return B_m: a subdivided m-center path with two leaves per center."""
    if m < 2:
        raise ValueError("m must be at least 2")
    graph = nx.Graph()
    graph.add_nodes_from(range(m))
    next_vertex = m
    for index in range(m - 1):
        subdivision = next_vertex
        next_vertex += 1
        graph.add_edges_from(
            [
                (index, subdivision),
                (subdivision, index + 1),
            ]
        )
    for center in range(m):
        graph.add_edge(center, next_vertex)
        next_vertex += 1
        graph.add_edge(center, next_vertex)
        next_vertex += 1
    return graph


def adjacency_masks(graph: nx.Graph) -> tuple[int, ...]:
    nodes = sorted(graph.nodes())
    position = {node: index for index, node in enumerate(nodes)}
    masks = [0] * len(nodes)
    for left, right in graph.edges():
        u = position[left]
        v = position[right]
        masks[u] |= 1 << v
        masks[v] |= 1 << u
    return tuple(masks)


def two_domination_number(
    graph: nx.Graph,
) -> tuple[int, list[tuple[int, ...]]]:
    """Return gamma_2 and all minimum witnesses."""
    adjacency = adjacency_masks(graph)
    order = len(adjacency)
    for size in range(order + 1):
        witnesses: list[tuple[int, ...]] = []
        for vertices in combinations(range(order), size):
            chosen = sum(1 << vertex for vertex in vertices)
            if all(
                chosen & (1 << vertex)
                or (adjacency[vertex] & chosen).bit_count() >= 2
                for vertex in range(order)
            ):
                witnesses.append(vertices)
        if witnesses:
            return size, witnesses
    raise AssertionError("the full vertex set is always 2-dominating")


def path_covering_number(
    graph: nx.Graph,
) -> tuple[int, list[tuple[int, ...]]]:
    """Return rho and one minimum cover as vertex sets of paths."""
    adjacency = adjacency_masks(graph)
    order = len(adjacency)
    full = (1 << order) - 1

    # endpoints[mask] records possible final vertices of a simple path whose
    # vertex set is exactly mask.  Starting from every singleton makes this a
    # complete path detector.
    endpoints = [0] * (1 << order)
    for vertex in range(order):
        endpoints[1 << vertex] = 1 << vertex
    for mask in range(1, 1 << order):
        possible = endpoints[mask]
        while possible:
            endpoint_bit = possible & -possible
            possible ^= endpoint_bit
            endpoint = endpoint_bit.bit_length() - 1
            unused_neighbors = adjacency[endpoint] & (full ^ mask)
            while unused_neighbors:
                next_bit = unused_neighbors & -unused_neighbors
                unused_neighbors ^= next_bit
                endpoints[mask | next_bit] |= next_bit

    path_masks = [mask for mask in range(1, 1 << order) if endpoints[mask]]
    best = [order + 1] * (1 << order)
    chosen_paths: list[list[int] | None] = [None] * (1 << order)
    best[0] = 0
    chosen_paths[0] = []
    for mask in range(1, 1 << order):
        anchor = mask & -mask
        for path_mask in path_masks:
            if path_mask & anchor and path_mask & mask == path_mask:
                remainder = mask ^ path_mask
                candidate = 1 + best[remainder]
                if candidate < best[mask]:
                    best[mask] = candidate
                    chosen_paths[mask] = [path_mask] + (
                        chosen_paths[remainder] or []
                    )

    witness = [
        tuple(vertex for vertex in range(order) if mask & (1 << vertex))
        for mask in (chosen_paths[full] or [])
    ]
    return best[full], witness


def induced_matching_number(graph: nx.Graph, vertices: set[int]) -> int:
    """Return the maximum matching cardinality in the induced subgraph."""
    adjacency = adjacency_masks(graph)
    remaining = sum(1 << vertex for vertex in vertices)
    memo = {0: 0}

    def solve(mask: int) -> int:
        if mask in memo:
            return memo[mask]
        first_bit = mask & -mask
        vertex = first_bit.bit_length() - 1
        rest = mask ^ first_bit
        value = solve(rest)
        neighbors = adjacency[vertex] & rest
        while neighbors:
            neighbor_bit = neighbors & -neighbors
            neighbors ^= neighbor_bit
            value = max(value, 1 + solve(rest ^ neighbor_bit))
        memo[mask] = value
        return value

    return solve(remaining)


def induced_edge_count(graph: nx.Graph, vertices: set[int]) -> int:
    return sum(
        left in vertices and right in vertices
        for left, right in graph.edges()
    )


def atlas_representative_graph6(graph: nx.Graph) -> str:
    """Return graph6 for the first isomorphic Read--Wilson Atlas record.

    The returned string encodes the Atlas representative's vertex ordering;
    graph6 is not an isomorphism-canonical encoding in general.
    """
    order = graph.number_of_nodes()
    for atlas_graph in nx.graph_atlas_g():
        if (
            atlas_graph.number_of_nodes() == order
            and nx.is_isomorphic(graph, atlas_graph)
        ):
            return (
                nx.to_graph6_bytes(atlas_graph, header=False)
                .decode("ascii")
                .strip()
            )
    raise ValueError("graph is not represented in the Graph Atlas")


def graph_certificate(
    graph: nx.Graph,
    *,
    include_witnesses: bool = False,
) -> dict[str, Any]:
    # Every bit-mask routine below uses positions 0,...,n-1.  Relabel here so
    # callers may safely supply arbitrary sortable integer labels.
    graph = nx.convert_node_labels_to_integers(graph, ordering="sorted")
    gamma_2, dominating_sets = two_domination_number(graph)
    rho, path_cover = path_covering_number(graph)
    degree_two = {vertex for vertex, degree in graph.degree() if degree == 2}
    degree_high = {vertex for vertex, degree in graph.degree() if degree >= 3}
    local_matching = induced_matching_number(graph, degree_two)
    high_edges = induced_edge_count(graph, degree_high)
    full_matching = induced_matching_number(graph, set(graph.nodes()))
    right_hand_side = rho + 1 + local_matching + high_edges
    result: dict[str, Any] = {
        "order": graph.number_of_nodes(),
        "size": graph.number_of_edges(),
        "edges": [list(edge) for edge in sorted(graph.edges())],
        "degree_sequence": sorted(dict(graph.degree()).values()),
        "gamma_2": gamma_2,
        "path_covering_number": rho,
        "degree_2_vertices": sorted(degree_two),
        "matching_number_of_degree_2_subgraph": local_matching,
        "degree_at_least_3_vertices": sorted(degree_high),
        "edges_in_degree_at_least_3_subgraph": high_edges,
        "full_matching_number": full_matching,
        "conjectured_right_hand_side": right_hand_side,
        "violation_gap": gamma_2 - right_hand_side,
        "violates_conjecture": gamma_2 > right_hand_side,
    }
    if include_witnesses:
        result["minimum_2_dominating_sets"] = [
            list(vertices) for vertices in dominating_sets
        ]
        result["minimum_path_cover_vertex_sets"] = [
            list(vertices) for vertices in path_cover
        ]
    return result


def connected_atlas_graphs(max_order: int = 7) -> Iterable[nx.Graph]:
    for graph in nx.graph_atlas_g():
        order = graph.number_of_nodes()
        if 3 <= order <= max_order and nx.is_connected(graph):
            yield graph


def atlas_audit(max_order: int = 7) -> dict[str, Any]:
    if not 3 <= max_order <= 7:
        raise ValueError("the Graph Atlas audit supports max_order from 3 to 7")
    tested: Counter[int] = Counter()
    violations: Counter[int] = Counter()
    violating_records: dict[int, list[str]] = {
        order: [] for order in range(3, max_order + 1)
    }
    for graph in connected_atlas_graphs(max_order):
        order = graph.number_of_nodes()
        tested[order] += 1
        if graph_certificate(graph)["violates_conjecture"]:
            violations[order] += 1
            violating_records[order].append(
                nx.to_graph6_bytes(graph, header=False)
                .decode("ascii")
                .strip()
            )

    violating_orders = [
        order for order in range(3, max_order + 1) if violations[order]
    ]
    minimum_order = min(violating_orders) if violating_orders else None
    return {
        "atlas_scope": "all connected unlabelled simple graphs",
        "maximum_order": max_order,
        "total_graphs_tested": sum(tested.values()),
        "connected_unlabelled_graphs_tested_by_order": {
            str(order): tested[order] for order in range(3, max_order + 1)
        },
        "violations_by_order": {
            str(order): violations[order]
            for order in range(3, max_order + 1)
        },
        "minimum_counterexample_order": minimum_order,
        "minimum_counterexample_atlas_graph6_records": (
            violating_records[minimum_order] if minimum_order else []
        ),
    }


def family_audit(max_r: int = 9) -> list[dict[str, Any]]:
    if max_r < 3:
        raise ValueError("max_r must be at least 3")
    records: list[dict[str, Any]] = []
    for r in range(3, max_r + 1):
        certificate = graph_certificate(subdivided_star(r))
        expected = {
            "gamma_2": r + 1,
            "path_covering_number": r - 1,
            "matching_number_of_degree_2_subgraph": 0,
            "edges_in_degree_at_least_3_subgraph": 0,
            "full_matching_number": 2,
            "conjectured_right_hand_side": r,
            "violation_gap": 1,
        }
        observed = {key: certificate[key] for key in expected}
        records.append(
            {
                "r": r,
                "order": r + 2,
                "expected": expected,
                "observed": observed,
                "all_formula_checks_pass": observed == expected,
            }
        )
    return records


def unbounded_gap_family_audit(max_m: int = 5) -> list[dict[str, Any]]:
    if max_m < 2:
        raise ValueError("max_m must be at least 2")
    records: list[dict[str, Any]] = []
    for m in range(2, max_m + 1):
        certificate = graph_certificate(subdivided_spine_caterpillar(m))
        expected = {
            "order": 4 * m - 1,
            "gamma_2": 3 * m - 1,
            "path_covering_number": 2 * m - 1,
            "matching_number_of_degree_2_subgraph": 0,
            "edges_in_degree_at_least_3_subgraph": 0,
            "full_matching_number": m,
            "conjectured_right_hand_side": 2 * m,
            "violation_gap": m - 1,
            "violates_conjecture": True,
        }
        observed = {key: certificate[key] for key in expected}
        records.append(
            {
                "m": m,
                "expected": expected,
                "observed": observed,
                "all_formula_checks_pass": observed == expected,
            }
        )
    return records


def diameter_three_classification_audit(
    max_parameter: int = 6,
) -> dict[str, Any]:
    """Check the closed formulas for stars and double stars on a finite grid."""
    if max_parameter < 2:
        raise ValueError("max_parameter must be at least 2")
    star_records: list[dict[str, Any]] = []
    for q in range(2, max_parameter + 1):
        certificate = graph_certificate(star(q))
        expected = {
            "gamma_2": q,
            "path_covering_number": q - 1,
            "matching_number_of_degree_2_subgraph": 0,
            "edges_in_degree_at_least_3_subgraph": 0,
            "conjectured_right_hand_side": q,
            "violation_gap": 0,
        }
        observed = {key: certificate[key] for key in expected}
        star_records.append(
            {
                "q": q,
                "expected": expected,
                "observed": observed,
                "all_formula_checks_pass": observed == expected,
            }
        )

    double_star_records: list[dict[str, Any]] = []
    for a in range(1, max_parameter + 1):
        for b in range(a, max_parameter + 1):
            certificate = graph_certificate(double_star(a, b))
            one_side_is_one = min(a, b) == 1
            both_are_one = a == b == 1
            both_at_least_two = a >= 2 and b >= 2
            gamma_2 = a + b + int(one_side_is_one)
            rho = a + b - (1 if one_side_is_one else 2)
            local_matching = int(both_are_one)
            high_edges = int(both_at_least_two)
            rhs = rho + 1 + local_matching + high_edges
            expected = {
                "gamma_2": gamma_2,
                "path_covering_number": rho,
                "matching_number_of_degree_2_subgraph": local_matching,
                "edges_in_degree_at_least_3_subgraph": high_edges,
                "conjectured_right_hand_side": rhs,
                "violation_gap": gamma_2 - rhs,
                "violates_conjecture": (
                    one_side_is_one and not both_are_one
                ),
            }
            observed = {key: certificate[key] for key in expected}
            double_star_records.append(
                {
                    "a": a,
                    "b": b,
                    "expected": expected,
                    "observed": observed,
                    "all_formula_checks_pass": observed == expected,
                }
            )
    return {
        "scope": (
            "stars K_{1,q} for 2 <= q <= m and double stars "
            "S_{a,b} for 1 <= a <= b <= m; the ordered convention "
            "removes the center-swap isomorphism"
        ),
        "max_parameter": max_parameter,
        "star_records": star_records,
        "double_star_records": double_star_records,
        "all_formula_checks_pass": all(
            record["all_formula_checks_pass"]
            for record in star_records + double_star_records
        ),
    }


def radius_two_expected_values(
    direct_leaves: int,
    branch_leaf_counts: tuple[int, ...],
) -> dict[str, Any]:
    """Return the formulas proved for a canonical diameter-four tree."""
    q = direct_leaves
    counts = branch_leaf_counts
    k = len(counts)
    if k < 2:
        raise ValueError("a canonical diameter-four tree has at least two branches")
    leaf_count = q + sum(counts)
    thin_branches = sum(count == 1 for count in counts)
    thick_branches = k - thin_branches
    center_degree = q + k
    extra_dominator = int(not (q >= 2 and thin_branches == 0))
    gamma_2 = leaf_count + extra_dominator
    rho = (
        leaf_count
        + 1
        - thick_branches
        - min(2, q + thin_branches)
    )
    local_matching = int(center_degree == 2 and thin_branches >= 1)
    high_edges = thick_branches if center_degree >= 3 else 0
    right_hand_side = rho + 1 + local_matching + high_edges
    violates = (
        center_degree == 2
        and q == 0
        and k == 2
        and thin_branches == 0
    ) or (
        center_degree >= 3
        and thin_branches >= 1
        and q + thin_branches >= 2
    )
    return {
        "leaf_count": leaf_count,
        "thin_branch_count": thin_branches,
        "thick_branch_count": thick_branches,
        "center_degree": center_degree,
        "gamma_2": gamma_2,
        "path_covering_number": rho,
        "matching_number_of_degree_2_subgraph": local_matching,
        "edges_in_degree_at_least_3_subgraph": high_edges,
        "conjectured_right_hand_side": right_hand_side,
        "violation_gap": gamma_2 - right_hand_side,
        "violates_conjecture": violates,
    }


def radius_two_classification_audit(
    max_direct_leaves: int = 3,
    max_branches: int = 4,
    max_branch_leaves: int = 3,
    max_order: int = 11,
) -> dict[str, Any]:
    """Check the diameter-four formulas on a finite, exactly solved grid."""
    if max_direct_leaves < 0:
        raise ValueError("max_direct_leaves must be nonnegative")
    if max_branches < 2:
        raise ValueError("max_branches must be at least 2")
    if max_branch_leaves < 1:
        raise ValueError("max_branch_leaves must be positive")
    if max_order < 5:
        raise ValueError("max_order must be at least 5")

    records: list[dict[str, Any]] = []
    for q in range(max_direct_leaves + 1):
        for k in range(2, max_branches + 1):
            for counts in combinations_with_replacement(
                range(1, max_branch_leaves + 1),
                k,
            ):
                graph = centered_depth_two_tree(q, counts)
                if graph.number_of_nodes() > max_order:
                    continue
                certificate = graph_certificate(graph)
                expected = radius_two_expected_values(q, counts)
                compared_keys = (
                    "gamma_2",
                    "path_covering_number",
                    "matching_number_of_degree_2_subgraph",
                    "edges_in_degree_at_least_3_subgraph",
                    "conjectured_right_hand_side",
                    "violation_gap",
                    "violates_conjecture",
                )
                observed = {
                    key: certificate[key]
                    for key in compared_keys
                }
                expected_invariants = {
                    key: expected[key]
                    for key in compared_keys
                }
                records.append(
                    {
                        "direct_leaves": q,
                        "branch_leaf_counts": list(counts),
                        "order": graph.number_of_nodes(),
                        "structural_parameters": {
                            key: expected[key]
                            for key in (
                                "leaf_count",
                                "thin_branch_count",
                                "thick_branch_count",
                                "center_degree",
                            )
                        },
                        "expected": expected_invariants,
                        "observed": observed,
                        "all_formula_checks_pass": (
                            observed == expected_invariants
                        ),
                    }
                )

    return {
        "scope": (
            "canonical diameter-four trees T(q; a_1,...,a_k) with "
            "0 <= q <= q_max, 2 <= k <= k_max, "
            "1 <= a_1 <= ... <= a_k <= a_max, and order at most n_max; "
            "the nondecreasing tuples represent distinct tree isomorphism types"
        ),
        "max_direct_leaves": max_direct_leaves,
        "max_branches": max_branches,
        "max_branch_leaves": max_branch_leaves,
        "max_order": max_order,
        "record_count": len(records),
        "records": records,
        "all_formula_checks_pass": all(
            record["all_formula_checks_pass"] for record in records
        ),
    }


def build_certificate(
    max_order: int,
    family_max_r: int,
    unbounded_family_max_m: int,
    classification_max_parameter: int,
    radius_two_max_order: int,
) -> dict[str, Any]:
    witness = subdivided_star(3)
    result = {
        "schema_version": "wowii391.exact_certificate.v1",
        "environment": {
            "python": platform.python_version(),
            "networkx": nx.__version__,
            "arithmetic": "exact integer and bit-mask operations",
            "randomized_steps": 0,
        },
        "conjecture": (
            "gamma_2(G) <= rho(G) + 1 + "
            "mu(G[D_2]) + |E(G[D_ge_3])|"
        ),
        "counterexample_families": [
            "H_r is obtained by subdividing one edge of K_{1,r} once, r >= 3",
            (
                "B_m is obtained from an m-vertex path by subdividing every "
                "path edge and attaching two leaves to every original path "
                "vertex, m >= 2"
            ),
        ],
        "five_vertex_witness": {
            "name": "H_3",
            "atlas_representative_graph6": (
                atlas_representative_graph6(witness)
            ),
            "certificate": graph_certificate(
                witness,
                include_witnesses=True,
            ),
        },
        "finite_family_formula_audit": family_audit(family_max_r),
        "unbounded_gap_caterpillar_formula_audit": (
            unbounded_gap_family_audit(unbounded_family_max_m)
        ),
        "diameter_at_most_three_tree_formula_audit": (
            diameter_three_classification_audit(
                classification_max_parameter
            )
        ),
        "diameter_four_tree_formula_audit": (
            radius_two_classification_audit(
                max_order=radius_two_max_order,
            )
        ),
        "graph_atlas_audit": atlas_audit(max_order),
    }
    witness_certificate = result["five_vertex_witness"]["certificate"]
    assert (
        result["five_vertex_witness"]["atlas_representative_graph6"]
        == "DBc"
    )
    assert witness_certificate["gamma_2"] == 4
    assert witness_certificate["path_covering_number"] == 2
    assert witness_certificate["full_matching_number"] == 2
    assert witness_certificate["conjectured_right_hand_side"] == 3
    assert witness_certificate["violation_gap"] == 1
    assert witness_certificate["violates_conjecture"]
    assert all(
        record["all_formula_checks_pass"]
        for record in result["finite_family_formula_audit"]
    )
    assert all(
        record["all_formula_checks_pass"]
        for record in result["unbounded_gap_caterpillar_formula_audit"]
    )
    assert result[
        "diameter_at_most_three_tree_formula_audit"
    ]["all_formula_checks_pass"]
    assert result[
        "diameter_four_tree_formula_audit"
    ]["all_formula_checks_pass"]
    if max_order == 7:
        audit = result["graph_atlas_audit"]
        assert audit["total_graphs_tested"] == 994
        assert audit["connected_unlabelled_graphs_tested_by_order"] == {
            "3": 2,
            "4": 6,
            "5": 21,
            "6": 112,
            "7": 853,
        }
        assert audit["violations_by_order"] == {
            "3": 0,
            "4": 0,
            "5": 1,
            "6": 4,
            "7": 16,
        }
        assert audit["minimum_counterexample_order"] == 5
        assert audit[
            "minimum_counterexample_atlas_graph6_records"
        ] == ["DBc"]
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--max-order",
        type=int,
        default=7,
        help="maximum Graph Atlas order, from 3 to 7",
    )
    parser.add_argument(
        "--family-max-r",
        type=int,
        default=9,
        help="largest finite family member checked directly",
    )
    parser.add_argument(
        "--unbounded-family-max-m",
        type=int,
        default=5,
        help="largest subdivided-spine caterpillar checked directly",
    )
    parser.add_argument(
        "--classification-max-parameter",
        type=int,
        default=6,
        help="largest star/double-star parameter checked directly",
    )
    parser.add_argument(
        "--radius-two-max-order",
        type=int,
        default=11,
        help="largest centered depth-two tree order checked directly",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="optional JSON certificate path",
    )
    parser.add_argument(
        "--compare-to",
        type=Path,
        help=(
            "optional archived certificate; compare all mathematical data "
            "while ignoring environment version strings"
        ),
    )
    parser.add_argument(
        "--quiet",
        action="store_true",
        help="do not print the generated JSON certificate to standard output",
    )
    args = parser.parse_args()

    result = build_certificate(
        args.max_order,
        args.family_max_r,
        args.unbounded_family_max_m,
        args.classification_max_parameter,
        args.radius_two_max_order,
    )
    rendered = json.dumps(
        result,
        indent=2,
        ensure_ascii=False,
        sort_keys=True,
    ) + "\n"
    if args.compare_to:
        reference = json.loads(
            args.compare_to.read_text(encoding="utf-8")
        )
        result_invariants = dict(result)
        result_invariants["environment"] = dict(result["environment"])
        reference_invariants = dict(reference)
        reference_invariants["environment"] = dict(
            reference["environment"]
        )
        for field in ("python", "networkx"):
            result_invariants["environment"].pop(field, None)
            reference_invariants["environment"].pop(field, None)
        if result_invariants != reference_invariants:
            raise SystemExit(
                "regenerated invariant certificate differs from "
                f"{args.compare_to}"
            )
        print(
            "Invariant certificate matches "
            f"{args.compare_to} (Python/NetworkX versions ignored)."
        )
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
    if not args.quiet:
        print(rendered, end="")


if __name__ == "__main__":
    main()

```

## Exact certificate digest

```json
{
  "diameter_at_most_three_formula_checks": {
    "all_pass": true,
    "double_stars": 21,
    "stars": 5
  },
  "diameter_four_formula_checks": {
    "all_pass": true,
    "max_order": 11,
    "record_count": 50
  },
  "environment": {
    "arithmetic": "exact integer and bit-mask operations",
    "networkx": "3.5",
    "python": "3.12.3",
    "randomized_steps": 0
  },
  "five_vertex_witness": {
    "atlas_representative_graph6": "DBc",
    "certificate": {
      "conjectured_right_hand_side": 3,
      "degree_2_vertices": [
        3
      ],
      "degree_at_least_3_vertices": [
        0
      ],
      "degree_sequence": [
        1,
        1,
        1,
        2,
        3
      ],
      "edges": [
        [
          0,
          1
        ],
        [
          0,
          2
        ],
        [
          0,
          3
        ],
        [
          3,
          4
        ]
      ],
      "edges_in_degree_at_least_3_subgraph": 0,
      "full_matching_number": 2,
      "gamma_2": 4,
      "matching_number_of_degree_2_subgraph": 0,
      "minimum_2_dominating_sets": [
        [
          0,
          1,
          2,
          4
        ],
        [
          1,
          2,
          3,
          4
        ]
      ],
      "minimum_path_cover_vertex_sets": [
        [
          0,
          1,
          2
        ],
        [
          3,
          4
        ]
      ],
      "order": 5,
      "path_covering_number": 2,
      "size": 4,
      "violates_conjecture": true,
      "violation_gap": 1
    },
    "name": "H_3"
  },
  "graph_atlas_audit": {
    "atlas_scope": "all connected unlabelled simple graphs",
    "connected_unlabelled_graphs_tested_by_order": {
      "3": 2,
      "4": 6,
      "5": 21,
      "6": 112,
      "7": 853
    },
    "maximum_order": 7,
    "minimum_counterexample_atlas_graph6_records": [
      "DBc"
    ],
    "minimum_counterexample_order": 5,
    "total_graphs_tested": 994,
    "violations_by_order": {
      "3": 0,
      "4": 0,
      "5": 1,
      "6": 4,
      "7": 16
    }
  },
  "schema_version": "wowii391.exact_certificate.v1",
  "subdivided_star_formula_checks": 7,
  "unbounded_gap_caterpillar_formula_checks": [
    {
      "gap": 1,
      "m": 2,
      "pass": true
    },
    {
      "gap": 2,
      "m": 3,
      "pass": true
    },
    {
      "gap": 3,
      "m": 4,
      "pass": true
    },
    {
      "gap": 4,
      "m": 5,
      "pass": true
    }
  ]
}
```

## Theorem-environment and macro definitions

```tex
\newcommand{\gammatwo}{\gamma_2}
\newcommand{\pc}{\rho}
\newcommand{\Dtwo}{D_2}
\newcommand{\Dhigh}{D_{\ge 3}}
\newcommand{\Hr}{H_r}
\newcommand{\Hthree}{H_3}
\newcommand{\Sab}{S_{a,b}}
\newcommand{\V}{V}
\newcommand{\E}{E}
\newcommand{\N}{N}
\newcommand{\card}[1]{\lvert #1\rvert}
\newcommand{\set}[1]{\left\{#1\right\}}
\newtheorem{conjecture}{Conjecture}
\newtheorem{computationalproposition}{Computational Proposition}
\crefname{conjecture}{conjecture}{conjectures}
\Crefname{conjecture}{Conjecture}{Conjectures}
\crefname{computationalproposition}{computational proposition}{computational propositions}
\Crefname{computationalproposition}{Computational Proposition}{Computational Propositions}

```

## SHA-256 inventory

```text
201ce7ae24b741a1217afe62d2c5b78bc945ac214f7b44a81074afb8601b4b0d  README_REPRODUCE.md
b7f8417ed8584341905d266386bb703988a894da0447294f377dcd112cfcbadf  literature_database_audit.json
63300c4aa0f26a9cc5c33ed72e3a8e621d29ab731260be0257f2eed168100f0a  literature_status_audit.md
0f20eeee326aa14b3a4b9b91bf16f385bfebaec8ec6df2ce50bbf3aeca724fdf  proof_certificate.md
d617f742c7feb29397a1f1e407db73a1d623b09b362c52e969f81358cfd167c5  requirements-lock.txt
4623f85d3813f253f07923c62c191557029de925cfb6d8baeabc9e8196b52169  verification_certificate.json
c7bc60ba0c9901ef7d3ee396c49706a491015d6403424bc95767f3ab8484241b  verify_wowii_391.py
ea3d26e1090ab5645f14eca7f8cf775d442923c3cb8c0df6c0b9eee9ef1de7d4  wowii_menu_20260724.html
33fe3f78d9430bc5e3154f106322d87c2f86bf4be23921797a77945c3127d634  wowii_open_20260724.html
```
