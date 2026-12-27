"""Unit tests for pavement.py. Run: python3 -m unittest -v"""

import csv
import math
import os
import unittest

import pavement as pv


class TestLoadEquivalency(unittest.TestCase):
    def test_reference_axle_lef_is_one(self):
        self.assertAlmostEqual(pv.load_equivalency_factor(80.0), 1.0)

    def test_fourth_power_doubling(self):
        # A 160 kN axle does 2**4 = 16x the damage of an 80 kN axle.
        self.assertAlmostEqual(pv.load_equivalency_factor(160.0), 16.0)

    def test_known_lef_values(self):
        self.assertAlmostEqual(pv.load_equivalency_factor(95.0), 1.989, places=3)
        self.assertAlmostEqual(pv.load_equivalency_factor(110.0), 3.574, places=3)
        self.assertAlmostEqual(pv.load_equivalency_factor(130.0), 6.973, places=3)

    def test_exponent_is_configurable(self):
        self.assertAlmostEqual(pv.load_equivalency_factor(160.0, 3.0), 8.0)
        self.assertGreater(pv.load_equivalency_factor(130.0, 4.5),
                           pv.load_equivalency_factor(130.0, 3.5))

    def test_invalid_load_raises(self):
        with self.assertRaises(ValueError):
            pv.load_equivalency_factor(0.0)


class TestMultiplier(unittest.TestCase):
    def test_all_legal_multiplier_is_one(self):
        classes = [pv.AxleClass("Legal", 80.0, 100.0)]
        self.assertAlmostEqual(pv.damage_multiplier(classes), 1.0)

    def test_worked_example_multiplier(self):
        mult = pv.damage_multiplier(pv.default_classes())
        self.assertAlmostEqual(mult, 2.000, places=3)

    def test_shares_are_normalised(self):
        # Doubling every share must not change the multiplier.
        doubled = [pv.AxleClass(c.name, c.load_kn, c.share_pct * 2)
                   for c in pv.default_classes()]
        self.assertAlmostEqual(pv.damage_multiplier(doubled),
                               pv.damage_multiplier(pv.default_classes()))

    def test_contributions_sum_to_one(self):
        contribs = pv.class_damage_contributions(pv.default_classes())
        self.assertAlmostEqual(sum(contribs), 1.0)
        # The 7% severe class causes roughly a quarter of all damage.
        self.assertAlmostEqual(contribs[3], 0.244, places=3)

    def test_zero_shares_raise(self):
        with self.assertRaises(ValueError):
            pv.damage_multiplier([pv.AxleClass("Legal", 80.0, 0.0)])


class TestLifeMechanics(unittest.TestCase):
    def test_annual_esal(self):
        self.assertAlmostEqual(pv.annual_esal(2500, 2.5), 2_281_250.0)
        self.assertAlmostEqual(pv.annual_esal(2500, 2.5, 2.0), 4_562_500.0)

    def test_cumulative_no_growth(self):
        self.assertAlmostEqual(pv.cumulative_esal(1e6, 0.0, 7.5), 7.5e6)

    def test_cumulative_with_growth_matches_year_by_year_sum(self):
        annual, g, years = 2.0e6, 0.05, 10
        manual = sum(annual * (1 + g) ** t for t in range(years))
        self.assertAlmostEqual(pv.cumulative_esal(annual, g, years), manual,
                               delta=1.0)

    def test_life_no_growth(self):
        self.assertAlmostEqual(pv.life_to_capacity(10e6, 2e6, 0.0), 5.0)

    def test_life_inverts_cumulative(self):
        annual, g, capacity = 4.5625e6, 0.05, 75e6
        life = pv.life_to_capacity(capacity, annual, g)
        self.assertAlmostEqual(pv.cumulative_esal(annual, g, life), capacity,
                               delta=1.0)

    def test_life_edge_cases(self):
        self.assertEqual(pv.life_to_capacity(10e6, 0.0, 0.05), math.inf)
        self.assertEqual(pv.life_to_capacity(0.0, 1e6, 0.05), 0.0)
        # Shrinking traffic asymptotes below a large capacity.
        self.assertEqual(pv.life_to_capacity(1e12, 1e6, -0.05), math.inf)

    def test_growth_shortens_life(self):
        self.assertLess(pv.life_to_capacity(75e6, 4e6, 0.06),
                        pv.life_to_capacity(75e6, 4e6, 0.0))


class TestWorkedExample(unittest.TestCase):
    def setUp(self):
        self.case = pv.worked_example_case()
        self.result = pv.analyse(self.case)

    def test_headline_numbers(self):
        r = self.result
        self.assertAlmostEqual(r["life_years_all_legal"], 19.93, places=2)
        self.assertAlmostEqual(r["life_years_actual"], 12.30, places=2)
        self.assertAlmostEqual(r["life_lost_years"], 7.63, places=2)
        self.assertAlmostEqual(r["life_lost_pct"], 38.3, places=1)
        self.assertAlmostEqual(r["capacity_consumed_pct"], 41.4, places=1)
        self.assertAlmostEqual(r["remaining_life_years"], 6.30, places=2)
        self.assertFalse(r["capacity_exceeded"])

    def test_overload_always_shortens_life(self):
        self.assertLess(self.result["life_years_actual"],
                        self.result["life_years_all_legal"])

    def test_invalid_case_raises(self):
        with self.assertRaises(ValueError):
            pv.analyse(pv.PavementCase(capacity_m_esal=-1))
        with self.assertRaises(ValueError):
            pv.analyse(pv.PavementCase(growth_pct_per_year=-100))


class TestScenarios(unittest.TestCase):
    def test_scenario_ordering_and_gains(self):
        rows = pv.scenarios(pv.worked_example_case())
        self.assertEqual(len(rows), 5)
        lives = [r["life_years"] for r in rows]
        self.assertAlmostEqual(rows[0]["gain_years_vs_do_nothing"], 0.0)
        # Every intervention helps; strict+overlay helps most.
        self.assertTrue(all(life > lives[0] for life in lives[1:]))
        self.assertEqual(max(lives), lives[-1])
        self.assertAlmostEqual(lives[1], 15.17, places=2)   # halves overload
        self.assertAlmostEqual(lives[2], 18.73, places=2)   # strict
        self.assertAlmostEqual(lives[3], 16.46, places=2)   # overlay
        self.assertAlmostEqual(lives[4], 24.10, places=2)   # strict+overlay

    def test_enforcement_moves_share_to_legal(self):
        shifted = pv._shift_overload_to_legal(pv.default_classes(), 0.5)
        self.assertAlmostEqual(sum(c.share_pct for c in shifted), 100.0)
        self.assertAlmostEqual(shifted[0].share_pct, 55.0 + 45.0 / 2)
        self.assertAlmostEqual(shifted[3].share_pct, 3.5)


class TestMonteCarlo(unittest.TestCase):
    def test_seeded_reproducibility(self):
        case = pv.worked_example_case()
        a = pv.monte_carlo(case, samples=2000, seed=42)
        b = pv.monte_carlo(case, samples=2000, seed=42)
        self.assertEqual(a, b)

    def test_percentile_ordering_and_probability(self):
        mc = pv.monte_carlo(pv.worked_example_case(), samples=2000, seed=7)
        self.assertLessEqual(mc["p10_life_years"], mc["median_life_years"])
        self.assertLessEqual(mc["median_life_years"], mc["p90_life_years"])
        self.assertGreaterEqual(mc["p_life_below_design"], 0.0)
        self.assertLessEqual(mc["p_life_below_design"], 1.0)
        # The worked example is far below its 20-year design life.
        self.assertGreater(mc["p_life_below_design"], 0.95)
        self.assertAlmostEqual(mc["median_life_years"], 12.3, delta=0.6)

    def test_too_few_samples_raises(self):
        with self.assertRaises(ValueError):
            pv.monte_carlo(pv.worked_example_case(), samples=10)


class TestSensitivity(unittest.TestCase):
    def test_ranked_by_swing(self):
        rows = pv.sensitivity(pv.worked_example_case())
        self.assertEqual(len(rows), 6)
        swings = [r["swing_years"] for r in rows]
        self.assertEqual(swings, sorted(swings, reverse=True))
        self.assertTrue(all(s > 0 for s in swings))


class TestSyntheticSegments(unittest.TestCase):
    def test_ten_segments_ranked_by_remaining_life(self):
        rows = pv.rank_segments()
        self.assertEqual(len(rows), 10)
        remaining = [r["remaining_life_years"] for r in rows]
        self.assertEqual(remaining, sorted(remaining))
        self.assertEqual(rows[0]["segment"], "Segment D")  # already exceeded

    def test_csv_matches_embedded_segments(self):
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "synthetic_segments.csv")
        with open(path, newline="") as fh:
            rows = [r for r in csv.DictReader(
                (line for line in fh if not line.startswith("#")))]
        self.assertEqual(len(rows), len(pv.SYNTHETIC_SEGMENTS))
        for csv_row, embedded in zip(rows, pv.SYNTHETIC_SEGMENTS):
            self.assertEqual(csv_row["segment"], embedded[0])
            self.assertAlmostEqual(float(csv_row["capacity_m_esal"]),
                                   embedded[1])
            self.assertAlmostEqual(float(csv_row["trucks_per_day"]),
                                   embedded[3])
            shares = tuple(float(csv_row[k]) for k in
                           ("share_legal_pct", "share_mild_pct",
                            "share_moderate_pct", "share_severe_pct"))
            self.assertEqual(shares, embedded[7])
            self.assertAlmostEqual(sum(shares), 100.0)


if __name__ == "__main__":
    unittest.main()
