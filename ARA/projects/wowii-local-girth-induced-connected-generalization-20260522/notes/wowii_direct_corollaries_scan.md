# WOWII Direct-Corollary Scan

Date: 2026-05-22

This is a quick scan for Written on the Wall II graph-theory conjectures that are
direct consequences of the strengthened induced-tree theorem under investigation.

## Theorem Under Comparison

For a finite simple connected graph `G`, with local independence

```text
L(G) = max_v alpha(G[N(v)])
```

and girth `g`, the current strengthened target gives, in the cyclic case,

```text
tree(G) >= L(G) + max(1, g - 3).
```

In particular, it gives

```text
tree(G) >= L(G) + 1
tree(G) >= L(G) + ceil(g / 2) - 1
```

for the relevant girth range. The first inequality is also supplied directly by
the induced-star lemma: a vertex together with an independent set in its
neighborhood induces a star.

## Direct Corollaries Found

1. WOWII Conjecture 140:

```text
If G is a simple connected graph, then tree(G) >= 1 + maximum of l(v).
```

This follows immediately from the induced-star lemma, and from the strengthened
girth theorem whenever the cyclic case is being used.

2. WOWII Conjecture 141:

```text
tree(G) >= ceil(girth(G) / 2) - 1 + max_v l(v)
```

The strengthened theorem implies this because

```text
max(1, g - 3) >= ceil(g / 2) - 1
```

for all graph girths `g >= 3`.

## Related But Not Directly Implied

The WOWII page records the chain

```text
b(G) >= f(G) >= tree(G) >= path(G).
```

Therefore the theorem also gives new immediate lower bounds for `f(G)` and
`b(G)` of the form

```text
f(G), b(G) >= L(G) + max(1, g - 3).
```

However, this does not directly settle the following WOWII-style statements,
because their right-hand sides involve parameters not controlled by this theorem
alone:

- Conjecture 13: `b(G) >= diam(G) + max_v l(v) - 1`.
- Conjecture 16: `b(G) >= 2(rad(G)-1) + max_v l(v)`.
- Conjecture 40: `f(G) >= ceil((p(G) + b(G) + 1)/2)`.
- Conjecture 58: `f(G) >= ceil(b(G) / average l(v))`.
- Conjecture 67: `f(G) >= diam(G) + max_v l(v) - 2`.
- Conjecture 200: if `tree(G) = ceil(1 + l_avg(G))`, then `G` has a
  Hamiltonian path.

These may still be related research targets, but additional inequalities
connecting girth/local independence to diameter, radius, path cover, or
Hamiltonicity would be needed.

## Sources Checked

- Official WOWII resolved conjectures page:
  `http://cms.dt.uh.edu/faculty/delavinae/research/wowII/resolvedT.htm`
- Local FormalConjectures WOWII Lean files:
  `FormalConjectures/WrittenOnTheWallII/GraphConjecture*.lean`
- Public FormalConjectures repository:
  `https://github.com/google-deepmind/formal-conjectures`
