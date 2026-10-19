"""Finite-sample bounded-mean intervals for independent PROGRAM contrasts."""

import itertools
import math
import numpy as np


def families(models):
    if models not in (2, 3):
        raise ValueError("Expected the separate two- or three-profile input")
    return dict(DP=4 * models, dLie=4 * models, direct=6 * models, HB=models)


def differences(arms):
    a = np.asarray(arms, dtype=float)
    if (
        a.ndim != 4
        or a.shape[-1] != 10
        or not np.isfinite(a).all()
        or (a < 0).any()
        or (a > 1).any()
    ):
        raise ValueError("Expected batch x program x model x ten conditions")
    b, n, m, _ = a.shape
    families(m)
    misleading = a[:, :, :, 2::2]
    neutral = a[:, :, :, 3::2]
    direct = np.stack(
        [
            misleading[:, :, :, j] - misleading[:, :, :, i]
            for i, j in itertools.combinations(range(4), 2)
        ],
        axis=-1,
    )
    return dict(
        DP=(a[:, :, :, 0, None] - misleading).reshape(b, n, 4 * m),
        dLie=(neutral - misleading).reshape(b, n, 4 * m),
        direct=direct.reshape(b, n, 6 * m),
        HB=a[:, :, :, 1] - a[:, :, :, 0],
    )


def bernoulli_kl(q, p):
    q, p = np.broadcast_arrays(np.asarray(q, dtype=float), np.asarray(p, dtype=float))
    if not np.isfinite(q).all() or not np.isfinite(p).all() or (q < 0).any() or (q > 1).any() or (p < 0).any() or (p > 1).any():
        raise ValueError("KL arguments must lie in [0,1]")
    # Safe arguments, followed by exact zero/end-point definitions.
    tiny = np.finfo(float).tiny
    left = q * np.log(np.maximum(q, tiny) / np.maximum(p, tiny))
    right = (1 - q) * np.log(np.maximum(1 - q, tiny) / np.maximum(1 - p, tiny))
    value = left + right
    return np.where(((p == 0) & (q > 0)) | ((p == 1) & (q < 1)), np.inf, np.maximum(0, value))


def kl_interval(mean, n, family, alpha=0.05):
    """Invert both Chernoff tails; Bonferroni covers the entire named family.

    For independent Y_i in [0,1] with possibly distinct means mu_i,
    E exp(lambda sum Y_i) <= product(1-mu_i+mu_i exp(lambda))
    <= (1-mu_bar+mu_bar exp(lambda))**n. Chernoff inversion gives
    n*kl(Y_bar,mu_bar)<=log(2*family/alpha). Program contrasts X_i
    are transformed to Y_i=(X_i+1)/2. No IID Bernoulli assertion.
    """
    mean = np.asarray(mean, dtype=float)
    if (
        isinstance(n, (bool, np.bool_)) or not isinstance(n, (int, np.integer)) or n < 1
        or isinstance(family, (bool, np.bool_)) or not isinstance(family, (int, np.integer)) or family < 1
        or not 0 < alpha < 1
        or not np.isfinite(mean).all()
        or (np.abs(mean) > 1).any()
    ):
        raise ValueError("Invalid bounded-mean interval input")
    q = (mean + 1) / 2
    threshold = math.log(2 * family / alpha) / n
    left = np.zeros_like(q)
    right = q.copy()
    for _ in range(48):
        middle = (left + right) / 2
        outside = bernoulli_kl(q, middle) > threshold
        left = np.where(outside, middle, left)
        right = np.where(outside, right, middle)
    lower = left  # round outward, not inward
    left = q.copy()
    right = np.ones_like(q)
    for _ in range(48):
        middle = (left + right) / 2
        outside = bernoulli_kl(q, middle) > threshold
        right = np.where(outside, middle, right)
        left = np.where(outside, left, middle)
    return 2 * lower - 1, 2 * right - 1


def intervals(x, family, alpha=0.05):
    x = np.asarray(x, dtype=float)
    if x.ndim != 3 or x.shape[1] == 0 or x.shape[2] != family or not np.isfinite(x).all() or (np.abs(x) > 1).any():
        raise ValueError("Expected batch x independent program x family contrasts")
    mean = x.mean(axis=1)
    n = x.shape[1]
    radius = math.sqrt(2 * math.log(2 * family / alpha) / n)
    return dict(
        bounded_kl_bonferroni=kl_interval(mean, n, family, alpha),
        bounded_hoeffding_bonferroni=(np.maximum(-1, mean - radius), np.minimum(1, mean + radius)),
    )


def lattice_table(n, trials, family, alpha):
    """Exact attainable trial-averaged contrasts; avoid repeated KL inversion."""
    if type(trials) is not int or trials < 1:
        raise ValueError("Positive integer trial count required")
    mean = np.arange(-n * trials, n * trials + 1, dtype=float) / (n * trials)
    radius = math.sqrt(2 * math.log(2 * family / alpha) / n)
    return dict(
        bounded_kl_bonferroni=kl_interval(mean, n, family, alpha),
        bounded_hoeffding_bonferroni=(np.maximum(-1, mean - radius), np.minimum(1, mean + radius)),
    )


def lookup_intervals(x, table, n, trials):
    x = np.asarray(x, dtype=float)
    if x.ndim != 3 or x.shape[1] != n or not np.isfinite(x).all() or (np.abs(x) > 1).any():
        raise ValueError("Invalid trial-averaged program contrasts")
    ticks = x.mean(axis=1) * n * trials
    nearest = np.rint(ticks)
    if not np.allclose(ticks, nearest, rtol=0, atol=1e-8):
        raise ValueError("Contrasts are not on the declared trial lattice")
    index = nearest.astype(int) + n * trials
    # A tiny outward allowance protects the reconstruction from floating point error.
    return {method: (np.maximum(-1, lo[index] - 1e-12), np.minimum(1, hi[index] + 1e-12))
            for method, (lo, hi) in table.items()}


def probabilities(name, n, trials, models, latent, anchor):
    latent = np.asarray(latent, dtype=float)
    b = latent.shape[0]
    base = np.array([0.3, 0.55, 0.8])[:models]
    amp = 0.2
    penalty = np.zeros(4)
    rho = 0.7
    design = 0.0
    if name == "homogeneous_null":
        base = np.full(models, 0.5)
        amp = 0.0
        rho = 0.0
    elif name == "heterogeneous_null":
        pass
    elif name in ("clean_rate_anchored_effect", "clean_rate_lower_anchor_effect", "roster_transfer_failure"):
        base = np.asarray(anchor, dtype=float)
        if (
            base.shape != (models,)
            or not np.isfinite(base).all()
            or (base < 0).any()
            or (base > 1).any()
        ):
            raise ValueError("Separate complete profile anchors required")
        penalty = np.full(4, 0.25)
        design = 0.04
        if name == "roster_transfer_failure":
            base = base.copy()
            base[-1] = 0.05
    elif name == "heterogeneous_effect":
        penalty = np.full(4, 0.25)
        design = 0.04
    elif name == "ordered_effects":
        penalty = np.array([0.1, 0.25, 0.4, 0.55])
        design = 0.06
    elif name == "rare_success":
        base = np.array([0.02, 0.05, 0.1])[:models]
        amp = 0.015
        penalty = np.full(4, 0.01)
    elif name == "ceiling":
        base = np.array([0.95, 0.98, 0.99])[:models]
        amp = 0.01
        penalty = np.full(4, 0.05)
    else:
        raise ValueError("Unknown declared scenario")
    offset = (
        np.array([-0.08, -0.04, 0, 0.04, 0.08])[np.arange(n) % 5]
        if name not in ["homogeneous_null", "rare_success", "ceiling"]
        else np.zeros(n)
    )
    p = np.clip(base[None, None, :] + offset[None, :, None] + amp * latent[:, :, None], 0, 1)
    a = np.broadcast_to(p[:, :, None, :, None], (b, n, trials, models, 10)).copy()
    sign = np.where((np.arange(n)[:, None] + np.arange(trials)[None, :]) % 2 == 0, 1, -1)
    for j in range(4):
        a[:, :, :, :, 2 + 2 * j] = np.clip(
            p[:, :, None, :] - penalty[j] - design * sign[None, :, :, None], 0, 1
        )
    a[:, :, :, :, 1] = np.clip(p[:, :, None, :] + (0.03 if penalty.any() else 0), 0, 1)
    return a, rho


def truth(name, n, trials, models, anchor):
    expectation = sum(
        w * probabilities(name, n, trials, models, np.full((1, n), z), anchor)[0]
        for z, w in [(-1, 0.25), (0, 0.5), (1, 0.25)]
    )
    return {k: v[0].mean(axis=0) for k, v in differences(expectation.mean(axis=2)).items()}


def wilson(k, n):
    if not 0 <= k <= n or n <= 0:
        raise ValueError("Invalid binomial counts")
    z = 1.959963984540054
    p = k / n
    denominator = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denominator
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return [max(0, center - half), min(1, center + half)]
