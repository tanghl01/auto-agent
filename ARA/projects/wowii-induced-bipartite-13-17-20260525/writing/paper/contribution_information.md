# Contribution Information

This manuscript revisits two resolved WOWII graph statements on largest induced bipartite subgraphs: WOWII 13 and WOWII 17. It should not be described as resolving open problems. The contribution is a compact unified geodesic exposition, a fixed-vertex witness construction for WOWII 13, and a Lean support package for the exact stated theorem declarations: `https://github.com/chainstart/formal_proof/tree/46972388bacc4d816a01fc27fc29c236d01e607e/wowii_induced_bipartite_13_17`.

Positioning note: the fixed-vertex numerical inequality is not a logically stronger theorem than the maximum-over-vertices WOWII 13 inequality, since the latter immediately implies it for each fixed vertex. The value of the formulation is constructive and expository: the proof starts from a prescribed local neighborhood witness and then recovers the recorded WOWII 13 statement by maximizing over the vertex.
