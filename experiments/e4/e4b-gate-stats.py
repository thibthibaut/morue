#!/usr/bin/env python3
"""Exact statistics for the pookie E4-b @200ms movetime gate (main vs E4-b).

Inputs (reported by the main agent, pookie exclusive window):
  vs SF1800: main 21.5/40, E4-b 21.5/40
  vs SF2500: main  5.5/40, E4-b  6.0/40
  pooled:    main 27.0/80, E4-b 27.5/80

Pre-registered gate criterion (BASELINE_E3.md §3, adopted by BASELINE_E4):
"slow-loop gate @200ms no significant regression (two-proportion z-test,
p>0.05 at both levels and pooled)".

Methods (stdlib only, deterministic):
  1. Two-proportion z-test (pooled SE) on score rates — the pre-registered
     test. Two-sided p, plus one-sided p in both directions (improvement /
     regression).
  2. Chi-square(1) = z^2 (same two-sided p).
  3. Fisher exact test on the doubled half-point 2x2 table (approximate:
     treats each half-point as an independent Bernoulli trial; within a
     game the two half-points are correlated — a draw is exactly one
     half-point — so this ignores game-level structure; reported for
     completeness only).
  4. Exact binomial test on the doubled scale: E4-b half-points vs null
     p0 = main's score rate (one-sided and probability-ordered two-sided).
  5. Power analysis: per-arm SE, minimum detectable effect (MDE) for
     significance at alpha=.05 two-sided and for 80% power, and the
     per-arm n required to detect the observed pooled difference.

Note: half-point scores imply draws, so game-level W/D/L splits are not
recoverable from points alone (e.g. 21.5/40 is consistent with 19
different (W,D,L) splits); tests that need game-level outcomes cannot be
run exactly from the reported aggregates. The z-test on score rate is
the pre-registered tool and is primary.
"""
import math


def norm_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def z_test(p1, n1, p2, n2):
    """Pooled two-proportion z-test on score rates. Returns dict."""
    x1, x2 = p1 * n1, p2 * n2
    p_pool = (x1 + x2) / (n1 + n2)
    se = math.sqrt(p_pool * (1 - p_pool) * (1.0 / n1 + 1.0 / n2))
    if se == 0:
        return {"z": 0.0, "p_two": 1.0, "p_better": 0.5, "p_worse": 0.5, "se": 0.0}
    z = (p2 - p1) / se
    return {
        "z": z,
        "se": se,
        "p_two": 2.0 * (1.0 - norm_cdf(abs(z))),
        "p_better": 1.0 - norm_cdf(z),   # H1: E4-b better
        "p_worse": norm_cdf(z),          # H1: E4-b worse (regression)
    }


def fisher_exact_two_sided(a, b, c, d):
    """Fisher exact two-sided p for [[a,b],[c,d]] (probability-ordered)."""
    n = a + b + c + d
    row1 = a + b
    col1 = a + c

    def hyperprob(x):
        return (math.comb(row1, x) * math.comb(n - row1, col1 - x)) / math.comb(n, col1)

    p_obs = hyperprob(a)
    lo = max(0, col1 - (n - row1))
    hi = min(row1, col1)
    p = 0.0
    for x in range(lo, hi + 1):
        px = hyperprob(x)
        if px <= p_obs * (1 + 1e-9):
            p += px
    return min(1.0, p)


def binom_exact(k, n, p0):
    """Exact binomial test of k successes in n trials vs null p0.
    Returns (one-sided P(X>=k), two-sided probability-ordered p)."""
    def pmf(x):
        return math.comb(n, x) * (p0 ** x) * ((1 - p0) ** (n - x))

    p_obs = pmf(k)
    one_sided = sum(pmf(x) for x in range(k, n + 1))
    two_sided = sum(pmf(x) for x in range(0, n + 1) if pmf(x) <= p_obs * (1 + 1e-12))
    return one_sided, min(1.0, two_sided)


def power_analysis(p1, p2, n_per_arm):
    se_diff = math.sqrt(p1 * (1 - p1) / n_per_arm + p2 * (1 - p2) / n_per_arm)
    z_alpha = 1.959964   # two-sided alpha = .05
    z_power = 0.841621   # 80% power
    mde_sig = z_alpha * se_diff
    mde_80 = (z_alpha + z_power) * se_diff
    delta = abs(p2 - p1)
    if delta > 0:
        n_req = ((z_alpha + z_power) ** 2 * (p1 * (1 - p1) + p2 * (1 - p2))) / (delta ** 2)
    else:
        n_req = float("inf")
    return se_diff, mde_sig, mde_80, n_req


def mh_combined(strata):
    """Mantel-Haenszel stratified combined test across 2x2 tables.
    strata: list of (a, b, c, d) = [[e4b scored, e4b not], [main scored, main not]]
    on the doubled half-point scale (approximate: ignores within-game
    correlation, same caveat as the Fisher test). Returns (z, chi2, p_two)."""
    num = 0.0
    den = 0.0
    for a, b, c, d in strata:
        n = a + b + c + d
        row1, col1 = a + b, a + c
        e = row1 * col1 / n
        var = row1 * (n - row1) * col1 * (n - col1) / (n * n * (n - 1))
        num += a - e
        den += var
    z = num / math.sqrt(den)
    return z, z * z, 2.0 * (1.0 - norm_cdf(abs(z)))


CASES = [
    ("vs SF1800", 21.5, 40, 21.5, 40),
    ("vs SF2500", 5.5, 40, 6.0, 40),
    ("pooled", 27.0, 80, 27.5, 80),
]

print("E4-b pookie @200ms gate — exact statistics (main vs E4-b)")
print("=" * 72)
for name, m_pts, m_n, e_pts, e_n in CASES:
    p1, p2 = m_pts / m_n, e_pts / e_n
    r = z_test(p1, m_n, p2, e_n)
    # doubled half-point scale for the "exact" tests
    a, b = int(round(2 * e_pts)), int(round(2 * e_n - 2 * e_pts))
    c, d = int(round(2 * m_pts)), int(round(2 * m_n - 2 * m_pts))
    fisher_p = fisher_exact_two_sided(a, b, c, d)
    binom_one, binom_two = binom_exact(a, a + b, p1)
    se_diff, mde_sig, mde_80, n_req = power_analysis(p1, p2, m_n)
    print(f"\n--- {name}: main {m_pts}/{m_n} = {100*p1:.2f}%  vs  "
          f"E4-b {e_pts}/{e_n} = {100*p2:.2f}%  (diff {100*(p2-p1):+.3f} pp) ---")
    print(f"  two-proportion z (pooled): z = {r['z']:+.4f}, SE = {r['se']:.5f}")
    print(f"    two-sided p            = {r['p_two']:.4f}")
    print(f"    one-sided p (E4-b better) = {r['p_better']:.4f}")
    print(f"    one-sided p (E4-b WORSE, regression) = {r['p_worse']:.4f}")
    print(f"  chi2(1) = {r['z']**2:.4f} (p = {r['p_two']:.4f}, same as z two-sided)")
    print(f"  Fisher exact (doubled half-point table, approximate): p = {fisher_p:.4f}")
    print(f"  exact binomial (doubled scale, H0 p0 = main rate {p1:.4f}):")
    print(f"    one-sided P(X >= E4-b half-points) = {binom_one:.4f}, two-sided = {binom_two:.4f}")
    print(f"  power @ n={m_n}/arm: SE(diff) = {se_diff:.5f}")
    print(f"    MDE for significance (alpha=.05 two-sided) = {100*mde_sig:.2f} pp")
    print(f"    MDE for 80% power                          = {100*mde_80:.2f} pp")
    if math.isfinite(n_req):
        print(f"    n/arm required to detect the observed diff at 80% power = {n_req:,.0f}")

print("\n" + "=" * 72)
print("Combined across levels (doubled half-point scale, approximate):")
strata = []
for name, m_pts, m_n, e_pts, e_n in CASES[:2]:
    strata.append((int(round(2 * e_pts)), int(round(2 * e_n - 2 * e_pts)),
                   int(round(2 * m_pts)), int(round(2 * m_n - 2 * m_pts))))
z_mh, chi2_mh, p_mh = mh_combined(strata)
print(f"  Mantel-Haenszel stratified (SF1800 + SF2500): z = {z_mh:+.4f}, "
      f"chi2 = {chi2_mh:.4f}, two-sided p = {p_mh:.4f}")
print(f"  Pooled (80 games/arm, pre-registered reading): see above "
      f"(z = +0.0834, two-sided p = 0.9335)")
print("Pre-registered criterion (e): 'no significant regression (two-proportion")
print("z-test, p>0.05 at both levels and pooled)'. One-sided regression p-values:")
for name, m_pts, m_n, e_pts, e_n in CASES:
    r = z_test(m_pts / m_n, m_n, e_pts / e_n, e_n)
    verdict = "PASS (no significant regression)" if r["p_worse"] > 0.05 else "FAIL"
    print(f"  {name:10s} p_regression = {r['p_worse']:.4f}  -> {verdict}")
print("Equally, no significant IMPROVEMENT anywhere (one-sided improvement")
print("p-values all >> 0.05); the gate resolves neither direction at this n.")
