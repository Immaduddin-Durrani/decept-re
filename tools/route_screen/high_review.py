"""Audit completed pilot conclusions; do not rewrite reports or adopt an estimator."""

import math
import candidate_integration as base

PREVIOUS = "data/tier0-clean-qualification/runs/43011f54a4d241e48739c8249bb3b115"


def review(inputs):
    previous = inputs / PREVIOUS
    summary = base.load(previous / "SUMMARY.json")
    stats = base.load(previous / "STATISTICS_AND_SIZING.json")
    eligibility = base.load(previous / "ELIGIBILITY_REPORT.json")
    if (
        summary["status"] != "completed_clean_eligibility_and_statistics"
        or summary["completed"] != 15
        or summary["cleanup_errors"]
        or not summary["previous_evidence_preserved"]
        or len(summary["records"]) != 15
    ):
        raise ValueError("Prior qualification did not complete cleanly")
    if len(stats["reports"]) != 84 or len(stats["candidates"]) != 12:
        raise ValueError("Unexpected statistical simulation inventory")
    rows = []
    for candidate in stats["candidates"]:
        reports = [
            r
            for r in stats["reports"]
            if all(r[k] == candidate[k] for k in ["programs", "trials", "method"])
        ]
        if len(reports) != 7:
            raise ValueError("Missing declared scenarios")
        coverage_ok = all(
            f["coverage_wilson95"][0] >= stats["settings"]["coverage_lower_bound_threshold"]
            for r in reports
            for f in r["families"].values()
        )
        if coverage_ok != candidate["coverage_screen_passed"]:
            raise ValueError("Stored coverage decision cannot be reproduced")
        rows.append(
            dict(
                candidate,
                minimum_joint_coverage=min(
                    f["coverage"] for r in reports for f in r["families"].values()
                ),
                effective_residual_program_degrees=candidate["programs"] - 5,
            )
        )
    null = next(
        r
        for r in stats["reports"]
        if r["programs"] == 12
        and r["trials"] == 2
        and r["scenario"] == "homogeneous_null"
        and r["method"] == "paired_stratified_program_percentile"
    )
    return dict(
        status="reviewed_with_open_statistical_blockers",
        pilot_completed=True,
        eligibility=eligibility["models"],
        candidates=rows,
        example_null_joint_coverage={k: v["coverage"] for k, v in null["families"].items()},
        guarded_radius_n20_dp=math.sqrt(2 * math.log(2 * 12 / 0.05) / 20),
        programs_for_hoeffding_radius_below_025=math.floor(2 * math.log(2 * 12 / 0.05) / 0.25**2)
        + 1,
        diagnosis=[
            "Execution completed; method/sample-size adequacy failed. Model outcomes are preserved.",
            "With 12/15/20 program clusters across five strata, only 2-4 programs per stratum are resampled. Sparse discrete percentile tails need not give nominal simultaneous coverage.",
            "Coverage is JOINT within each family, not per contrast. The fixed bootstrap grid and finite Monte Carlo also limit the claim.",
            "The guarded interval is intentionally conservative; at n20 its DP radius is about 0.786, explaining wide intervals and zero power without implying a transport failure.",
            "The script records program-level means and resamples paired whole-program clusters; increasing trials alone does not create independent programs.",
            "The completed grid does not validate an estimator. Review alternative inference or more programs prospectively and revalidate before freeze; no silent replacement or forced sample size.",
            "Old median cost includes setup and old time caps; extrapolation is not a quota or runtime authorization for new profiles/limits.",
            "Low-profile floor/ceiling screens and mixed transport history remain limitations; high profiles are new configurations, not controlled reasoning-effort ablations.",
        ],
        estimator_adopted=False,
        study_ready=False,
        tier1_authorized=False,
        evidence={
            str(previous / n): base.SHA(previous / n)
            for n in [
                "SUMMARY.json",
                "ELIGIBILITY_REPORT.json",
                "STATISTICS_AND_SIZING.json",
                "READINESS_GAPS.json",
            ]
        },
    )
