# Drafting Brief

Write a mathematics manuscript for a Lean-verified proof of Written on the Wall II Conjecture 19. The theorem states that for every finite nontrivial connected simple graph G, the largest induced bipartite subgraph size b(G) is at least the floor of average vertex eccentricity plus the maximum local independence number.

Use the Lean theorem wowii19_formal_conjectures_original_shape as the strict proof boundary. Explain the proof in two cases: if average eccentricity is strictly below the diameter, use the imported WOWII 13 diameter-local independence bound; if average eccentricity equals the diameter, construct an induced bipartite witness from a diametral geodesic and a maximum independent neighborhood.

Source provenance should cite the official WOWII open list and resolved list, and should state priority cautiously: the source lists WOWII 19 as open and AMRA found no public prior proof, but an absolute first-proof claim requires final external confirmation.
