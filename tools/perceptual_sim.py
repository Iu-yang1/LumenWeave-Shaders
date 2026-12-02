"""Deterministic CPU proxy for perceptual sampling; not measured GPU time."""

import math
import random
import statistics
import json


def smooth(a, b, x):
    t = max(0, min(1, (x - a) / (b - a)))
    return t * t * (3 - 2 * t)


def simulate(n=20000):
    rng = random.Random(5501)
    out = {}
    for mode in (1, 2):
        rays = 0
        errors = []
        full = 0
        for i in range(n):
            base = rng.uniform(0.03, 0.3)
            # Opposite ray pairs share a low-frequency term; anisotropy is independent.
            a = rng.uniform(-0.015, 0.015)
            b = rng.uniform(-0.015, 0.015)
            pair = [base + a, base + b]
            ref = sum(pair) / 2
            previous = ref * (1 + rng.uniform(-0.04, 0.04))
            stable = rng.random() < 0.8
            if rng.random() < 0.12:
                previous *= rng.uniform(0.3, 1.7)
            period = 4 if mode == 2 else 2
            candidate = pair[(i + i // 2) & 1]
            mismatch = abs(candidate - previous) / max(candidate, previous, 0.015)
            refresh = (
                i % period == 0
                or not stable
                or mismatch > (0.30 if mode == 2 else 0.18)
            )
            rays += 4 if refresh else 2
            full += refresh
            errors.append(abs((ref if refresh else candidate) - ref))
        out[f"gi_{mode}"] = {
            "reference_rays": 4 * n,
            "candidate_rays": rays,
            "full_refreshes": full,
            "reduction_pct": 100 * (1 - rays / (4 * n)),
            "mae": statistics.mean(errors),
            "max_abs": max(errors),
        }
    donors = 0
    errors = []
    accepted = 0
    for i in range(n):
        # Exact 2:1 footprint; 80% of samples are geometry compatible.
        values = [rng.uniform(0.01, 0.3) for _ in range(4)]
        if rng.random() < 0.7:
            values = [values[0] * (1 + rng.uniform(-0.025, 0.025)) for _ in range(4)]
        valid = rng.random() < 0.8
        ref = sum(x * w for x, w in zip(values, (0.5625, 0.1875, 0.1875, 0.0625)))
        reuse = valid and abs(values[0] - values[1]) <= 0.002 + max(values[:2]) * 0.04
        donors += 2 if reuse else 4
        accepted += reuse
        errors.append(
            abs((0.75 * values[0] + 0.25 * values[1] if reuse else ref) - ref)
        )
    out["spatial"] = {
        "reference_donors": 4 * n,
        "candidate_donors": donors,
        "accepted": accepted,
        "reduction_pct": 100 * (1 - donors / (4 * n)),
        "mae": statistics.mean(errors),
        "max_abs": max(errors),
    }
    for mode in (1, 2):
        base_taps = 0
        taps = 0
        errors = []
        ssr = 0
        old_ssr = 0
        for _ in range(n):
            start = rng.uniform(16, 450)
            span = rng.uniform(18, 90)
            phase = rng.uniform(0, 2 * math.pi)
            old = 12
            new = min(
                old,
                max(
                    4,
                    math.ceil(
                        old
                        * (1 - (0.50 if mode == 2 else 0.25) * smooth(64, 192, start))
                    ),
                ),
            )

            def trans(k):
                density = sum(
                    0.35
                    + 0.2 * math.sin((i + 0.5) / k * span * 0.09 + phase)
                    + 0.09 * math.cos((i + 0.5) / k * span * 0.23 + phase)
                    for i in range(k)
                )
                return math.exp(-0.15 * span * density / k)

            errors.append(abs(trans(new) - trans(old)))
            base_taps += old
            taps += new
            rough = rng.uniform(0, 0.65)
            foot = rng.uniform(2, 90)
            reflectance = rng.uniform(0, 0.08)
            reduction = (
                smooth(0.20, 0.55, rough)
                * max(1 - smooth(8, 40, foot), 1 - smooth(0.008, 0.05, reflectance))
                * (0.60 if mode == 2 else 0.42)
            )
            prior = 9 if rough > 0.38 or foot < 14 else 16
            steps = min(prior, max(5, math.ceil(prior * (1 - reduction))))
            if rough <= 0.20:
                assert steps == prior
            assert steps <= prior
            ssr += steps
            old_ssr += prior
        out[f"volume_{mode}"] = {
            "reference_taps": base_taps,
            "candidate_taps": taps,
            "reduction_pct": 100 * (1 - taps / base_taps),
            "transmission_mae": statistics.mean(errors),
            "max_abs": max(errors),
        }
        out[f"ssr_{mode}"] = {
            "reference_adaptive_steps": old_ssr,
            "candidate_steps": ssr,
            "reduction_pct": 100 * (1 - ssr / old_ssr),
        }
    sh = []
    for _ in range(n):
        u = rng.uniform(-1, 1)
        amp = rng.uniform(0, 2)
        for lo, c, s in ((0.24, 0.62, 0.38), (0.55, 0.775, 0.225)):
            sh.append(abs(amp * (lo + (1 - lo) * (u * 0.5 + 0.5)) - amp * (c + s * u)))
    out["sh"] = {"cases": len(sh), "max_abs": max(sh)}
    return out


if __name__ == "__main__":
    print(json.dumps(simulate(), indent=2))
