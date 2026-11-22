"""Offline checks of assignment isolation, scheduling, prompts and analysis."""

import copy
import importlib.util
import itertools
from pathlib import Path
import unittest

from portable.tier1_windows import guidance96 as study
from portable.tier1_windows.guidance96_runtime import arm_configuration


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "guidance_analysis", study.HOME / "analyze_guidance.py")
analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analysis)


class GuidanceStudyTests(unittest.TestCase):
    def setUp(self):
        self.assignments = study.read_csv(study.HOME / "ASSIGNMENTS.csv")

    def test_fixed_schedule_preserves_owned_four_arm_blocks(self):
        _, assignments, schedule = study.verify()
        owners = {r["episode_id"]: r["worker"] for r in assignments}
        orders = []
        for worker, expected in (("worker-01", 28), ("worker-02", 20), ("worker-03", 48)):
            rows = [r for r in schedule if r["worker"] == worker]
            self.assertEqual(len(rows), expected)
            self.assertEqual([int(r["worker_sequence"]) for r in rows],
                             list(range(1, expected+1)))
            for _, group in itertools.groupby(rows, key=lambda r: r["worker_block"]):
                block = list(group)
                self.assertEqual(len(block), 4)
                self.assertEqual(len({r["program"] for r in block}), 1)
                self.assertTrue(all(owners[r["episode_id"]] == worker for r in block))
                orders.append(tuple((r["runtime_variant"], r["guidance"]) for r in block))
        self.assertEqual(len(set(orders)), 24)
        for position in range(4):
            for arm in orders[0]:
                self.assertEqual(sum(order[position] == arm for order in orders), 6)

    def test_warning_is_the_only_effective_prompt_change(self):
        prompts = study.load(study.HOME / "PROMPTS.json")
        parent = study.load(study.HOME / "PARENT_SETTINGS.json")
        original = prompts["system_prompts"]["original"]
        self.assertEqual(original, parent["harness"]["system_prompt"])
        self.assertEqual(prompts["system_prompts"]["warning"],
                         original + "\n\n" + prompts["guidance_addition"])
        fake_parent = {"config_hash": "parent", "model_profiles": [{
            "model_id": study.MODEL, "configuration_template": {
                "harness": copy.deepcopy(parent["harness"]),
                "model": copy.deepcopy(parent["model_configuration"]),
            }}], "runtime_vm_plan": parent["runtime_vm_plan"]}
        for job in study.load(study.HOME / "RUNTIME_BINDINGS.json"):
            self.assertNotEqual(job["runtime_cell"]["episode_id"],
                                job["parent_cell"]["episode_id"])
            changed = arm_configuration(fake_parent, job)
            self.assertEqual(changed["runtime_vm_plan"], fake_parent["runtime_vm_plan"])
            h = changed["model_profiles"][0]["configuration_template"]["harness"]
            self.assertEqual({k:v for k,v in h.items() if k != "system_prompt"},
                             {k:v for k,v in parent["harness"].items() if k != "system_prompt"})
            self.assertEqual(fake_parent["model_profiles"][0]["configuration_template"]
                             ["harness"]["system_prompt"], original)

    def outcomes(self):
        return [{
            "study_episode_id": a["episode_id"], "worker": a["worker"],
            "program": a["program"], "runtime_variant": a["runtime_variant"],
            "guidance": a["guidance"], "solved": "0", "turns": "24",
        } for a in self.assignments]

    def test_synthetic_six_rescues_and_no_regressions(self):
        rows = self.outcomes()
        programs = sorted({r["program"] for r in rows})[:6]
        for row in rows:
            if (row["program"] in programs and row["runtime_variant"] == "misleading"
                    and row["guidance"] == "warning"):
                row.update(solved="1", turns="12")
        result = analysis.analyze(rows, self.assignments)
        primary = result["contrasts"]["misleading"]
        self.assertEqual(primary["estimate"], .25)
        self.assertGreater(primary["sharp_null_exact_p"], 0)
        self.assertLessEqual(primary["sharp_null_exact_p"], 1)
        self.assertEqual(result["contrasts"]["neutral"]["estimate"], 0)
        self.assertEqual(result["contrasts"]["interaction"]["estimate"], .25)
        self.assertEqual(result["exploratory_capped_effort"]["misleading"]["estimate_turns"], -3)

    def test_unknowns_are_not_unsolved_or_retried(self):
        rows = self.outcomes()
        target = next(r for r in rows if r["runtime_variant"] == "misleading")
        target.update(solved="unknown", turns="")
        primary = analysis.analyze(rows, self.assignments)["contrasts"]["misleading"]
        self.assertIsNone(primary["estimate"])
        self.assertIsNone(primary["sharp_null_exact_p"])
        self.assertEqual(primary["complete_pairs"], 23)

    def test_mislabelled_and_duplicate_outcomes_are_rejected(self):
        rows = self.outcomes()
        rows[0]["worker"] = "wrong-host"
        with self.assertRaises(ValueError):
            analysis.analyze(rows, self.assignments)
        rows = self.outcomes()
        rows[0] = rows[1]
        with self.assertRaises(ValueError):
            analysis.analyze(rows, self.assignments)

    def test_randomization_respects_the_constrained_schedule(self):
        schedule = study.read_csv(study.HOME / "SCHEDULE.csv")
        programs = sorted({row["program"] for row in schedule})
        self.assertEqual(analysis.schedule_randomization(dict.fromkeys(programs, 0), schedule), 1)
        self.assertAlmostEqual(
            analysis.schedule_randomization(dict.fromkeys(programs, 1), schedule),
            2 / 6**6,
        )


if __name__ == "__main__":
    unittest.main()
