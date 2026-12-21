#!/usr/bin/env python3
"""Verify compact public claims from committed result bodies."""

from __future__ import annotations

import csv
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean, median


ROOT = Path(__file__).resolve().parent


def close(actual: float, expected: float, tolerance: float = 5e-5) -> None:
    assert math.isclose(actual, expected, rel_tol=tolerance, abs_tol=tolerance), (
        actual,
        expected,
    )


def rows(path: str) -> list[dict[str, str]]:
    with (ROOT / path).open(newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def sha256(path: str) -> str:
    digest = hashlib.sha256()
    with (ROOT / path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


# Current-driven remodeling.
remodel = rows("simulation/voltage-routing/remodel-metrics.tsv")
start, final = remodel[0], remodel[-1]
metal_ratio = float(final["metal_fraction"]) / float(start["metal_fraction"])
flux_ratio = float(final["terminal_flux"]) / float(start["terminal_flux"])
peak_reduction = 1 - (
    float(final["peak_current_density"]) / float(final["terminal_flux"])
) / (float(start["peak_current_density"]) / float(start["terminal_flux"]))
joule_reduction = 1 - (
    float(final["joule_integral"])
    * (float(start["terminal_flux"]) / float(final["terminal_flux"])) ** 2
) / float(start["joule_integral"])
close(metal_ratio, 1.4333843798)
close(flux_ratio, 8.2628092197)
close(peak_reduction, 0.7200801084)
close(joule_reduction, 0.8584472514)

# Slit-guided matched histories.
slit = defaultdict(list)
for record in rows("experiments/slit-guided-growth/results/metrics.tsv"):
    slit[record["condition"]].append(record)
connected = {
    condition: sum(record["connected_step"] != "none" for record in records)
    for condition, records in slit.items()
}
assert connected == {
    "coherent": 26,
    "path-tagged": 0,
    "coherent-to-tagged": 0,
    "tagged-to-coherent": 32,
}
close(
    median(
        int(record["connected_step"])
        for record in slit["coherent"]
        if record["connected_step"] != "none"
    ),
    10190.5,
)

# Dynamic-load matched arms.
dynamic = defaultdict(list)
for record in rows("experiments/dynamic-load-repair/results/metrics.tsv"):
    dynamic[record["arm"]].append(record)
means = {
    arm: mean(float(record["delivery"]) for record in records)
    for arm, records in dynamic.items()
}
close(means["adaptive"] / means["fixed-cycle"], 3.98, 0.002)
close(means["adaptive"] / means["current-only"], 9.29, 0.002)
fractions = {
    arm: sum(record["connected"] == "1" for record in records) / len(records)
    for arm, records in dynamic.items()
}
close(fractions["adaptive"] / fractions["fixed-cycle"], 2.49, 0.003)
close(fractions["adaptive"] / fractions["current-only"], 5.65, 0.003)

# PEDOT frequency-informed repair.
pedot_expected = {
    "10Hz-metrics.tsv": (5, 46.6602539226, 3.5612903226),
    "80Hz-metrics.tsv": (18, 7.8415775601, 1.4049155146),
    "320Hz-metrics.tsv": (None, 2.3880776361, 1.1170506912),
    "950Hz-metrics.tsv": (None, 1.3054388654, 1.0485407066),
}
for name, (expected_epoch, expected_flux, expected_material) in pedot_expected.items():
    records = rows(f"experiments/pedot-frequency-repair/results/{name}")
    first = next(
        (int(record["epoch"]) for record in records if record["connected"] == "1"),
        None,
    )
    assert first == expected_epoch
    close(
        float(records[-1]["terminal_flux"]) / float(records[0]["terminal_flux"]),
        expected_flux,
    )
    close(
        float(records[-1]["metal_fraction"])
        / float(records[0]["metal_fraction"]),
        expected_material,
    )

# True volumetric body.
volume = json.loads(
    (ROOT / "experiments/volumetric-physics/output/summary.json").read_text()
)
assert volume["grid"] == [192, 128, 9]
assert volume["final_occupied_voxels"] == 7019
assert volume["out_of_plane_growth_choices"] == 214
assert volume["solver_residual_linf"] < 5e-8

# Full-screen receipt and selected binary artifacts.
full = (
    ROOT / "experiments/long-run-adaptive-screen/FULL_RUN_2026-11-19.md"
).read_text()
for token in ("1,728,000", "14,400", "177.069158", "39,575"):
    assert token in full

expected_hashes = {
    "manuscript/figures/figure1-branching-comparators.png":
        "7d1e9eea026dcb10d151b6d98ea8db259ca6039aa8056107ac1c253792e657b0",
    "manuscript/figures/figure2-remodel-and-repair.png":
        "b3fea970e2cc897eb4dd6ad1d5c9454552c27a8a80e4bee32b8c3da81f1e88f3",
    "figures/slit-guided-conductive-growth.mp4":
        "1830c4269e34480f51dc27e4c89bd33435ce2341d9a539ad5ada161ec213289a",
    "figures/pedot-frequency-cut-repair-10-80-320-950Hz.mp4":
        "5112e36e62e61700d950c1f05648f003674f98b793918af2d7f9b77ca45fbf72",
    "experiments/volumetric-physics/output/final-volume.vtk":
        "753a22b99bdc9c1a938ef043e7a653b4a22ac03366a82eb48820be2fd76bcfca",
}
for path, expected in expected_hashes.items():
    assert sha256(path) == expected, path

print("PASS: public claims agree with committed result bodies and artifact hashes")
