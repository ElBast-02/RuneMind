"""Regression tests for the declared synthetic mathematical model."""
import unittest

from backend.services.combat import Scenario, per_hit, scaling_bonus, simulate, simulate_trial


class CombatTests(unittest.TestCase):
    def test_decimal_stamina_and_multi_channel_boundary(self):
        scenario = Scenario(duration=1, trials=1, interval=.1, opening=1, recovery=0,
                            stamina=1, stamina_cost=.1, regeneration=0, hit_chance=1)
        result = simulate_trial(0, 100, 0, scenario, 1)
        self.assertEqual(result["attacks"], 10)
        self.assertEqual(result["stamina_spent"], 1)
        self.assertEqual(result["remaining_stamina"], 0)
        self.assertEqual(result["dps"], 0)
        near = simulate_trial(0, 100, 0, Scenario(duration=1, stamina=1,
                              stamina_cost=1.0000000001, regeneration=0), 1)
        self.assertEqual(near["attacks"], 0)
        recovered = simulate_trial(0, 100, 0, Scenario(duration=1, interval=.1, opening=1,
                                   recovery=0, stamina=1, stamina_cost=1, regeneration=10), 1)
        self.assertEqual(recovered["attacks"], 10)
        row = simulate({"base_damage": {"physical": 40, "magic": 10}},
                       {"health": 166, "damage_negation": {"physical": 17, "magic": 100}},
                       Scenario(duration=5, trials=1, opening=5, hit_chance=1, stamina_cost=0))
        self.assertEqual(row["completed"], 1)
        self.assertEqual(row["damage"]["median"], 166)

    def test_multiple_procs_and_extreme_valid_parameters(self):
        scenario = Scenario(duration=1, interval=.1, opening=1, recovery=0, stamina_cost=0,
                            hit_chance=1, status="blood_loss", threshold=.1, proc_damage=1)
        result = simulate_trial(0, 100, .25, scenario, 4)
        self.assertEqual(result["procs"], 25)
        self.assertEqual(result["damage"], 25)
        result = simulate({"base_damage": {"physical": 10000}},
                          {"health": 100000, "damage_negation": {"physical": -100}},
                          Scenario(duration=180, trials=40, seed=2147483647, interval=.1,
                                   stamina=1000, stamina_cost=0, regeneration=1000,
                                   scaling_bonus=10, upgrade_multiplier=10, hit_chance=1))
        self.assertEqual(result["completed"], 40)
        self.assertEqual(result["damage"]["median"], 100000)
    def setUp(self):
        self.weapon = {"base_damage": {"physical": 100, "magic": 50}, "status_buildup": {"blood_loss": 30}}
        self.boss = {"health": 1000, "damage_negation": {"physical": 20, "magic": -20},
                     "flat_defense": {"physical": 10, "magic": 5}, "status_response": {"blood_loss": "susceptible"}}

    def test_channels_and_explicit_synthetic_flat_model(self):
        channels, warnings = per_hit(self.weapon, self.boss, Scenario())
        self.assertEqual(channels, {"physical": 80, "magic": 60})
        self.assertTrue(warnings)
        channels, _ = per_hit(self.weapon, self.boss, Scenario(flat_defense=True, scaling_bonus=.5, upgrade_multiplier=2))
        self.assertEqual(channels, {"physical": 232, "magic": 174})
        with self.assertRaisesRegex(ValueError, "resistance"):
            per_hit(self.weapon, {"damage_negation": {"physical": 20}}, Scenario())
        with self.assertRaisesRegex(ValueError, "base damage"):
            simulate({}, self.boss, Scenario())
        with self.assertRaisesRegex(ValueError, "health"):
            simulate(self.weapon, {}, Scenario())

    def test_stamina_and_attack_openings(self):
        scenario = Scenario(duration=4, trials=1, hit_chance=1, opening=1, recovery=1,
                            interval=.5, stamina=20, stamina_cost=10, regeneration=0)
        result = simulate_trial(10, 100, 0, scenario, 1)
        self.assertEqual(result["attacks"], 2)
        self.assertEqual(result["health"], [100, 80, 80, 80, 80])
        result = simulate_trial(10, 100, 0, Scenario(duration=2, stamina=5, stamina_cost=6), 1)
        self.assertEqual(result["attacks"], 0)

    def test_reproducible_comparison_and_immunity(self):
        scenario = Scenario(duration=20, trials=8, seed=123, status="blood_loss", threshold=60, proc_damage=200)
        first = simulate(self.weapon, self.boss, scenario)
        self.assertEqual(first, simulate(self.weapon, self.boss, scenario))
        without = simulate(self.weapon, self.boss | {"status_response": {"blood_loss": "immune"}}, scenario)
        self.assertEqual(without["procs"]["maximum"], 0)
        self.assertGreater(first["procs"]["maximum"], 0)
        self.assertGreaterEqual(first["dps"]["median"], without["dps"]["median"])
        self.assertTrue(all(x["minimum"] <= x["median"] <= x["maximum"] for x in first["health"]))

    def test_censoring_and_parameter_limits(self):
        result = simulate(self.weapon, self.boss, Scenario(duration=1, hit_chance=0))
        self.assertIsNone(result["defeat"])
        self.assertEqual(result["completed"], 0)
        self.assertEqual(result["dps"]["median"], 0)
        for kwargs in ({"trials": 41}, {"interval": 0}, {"regeneration": float("nan")}, {"status": "blood_loss"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                Scenario(**kwargs)


    def test_explicit_coefficient_corrections(self):
        scenario = Scenario(coefficient_mode=True, strength_correction=.5, dexterity_correction=.25)
        self.assertEqual(scaling_bonus({"scaling_coefficients": {"strength": 1, "dexterity": .8}}, scenario), .7)
        with self.assertRaisesRegex(ValueError, "dexterity"):
            scaling_bonus({"scaling_coefficients": {"strength": 1}, "scaling": {"dexterity": "S"}}, scenario)

    def test_exact_final_hit_and_near_miss(self):
        scenario = Scenario(duration=5, trials=1, hit_chance=1, opening=5, stamina_cost=0)
        weapon = {"base_damage": {"physical": 40}}
        boss = {"health": 166, "damage_negation": {"physical": 17}}
        result = simulate(weapon, boss, scenario)
        self.assertEqual(result["completed"], 1)
        self.assertEqual(result["defeat"]["median"], 4.1)
        self.assertEqual(result["health"][-1]["median"], 0)
        self.assertEqual(result["dps"]["median"], 40.488)
        near = simulate_trial(33.199999, 166, 0, scenario, 1)
        self.assertIsNone(near["defeat"])
        self.assertGreater(near["health"][-1], 0)

    def test_decimal_buildup_triggers_at_threshold(self):
        scenario = Scenario(duration=10, trials=1, opening=10, hit_chance=1,
                            stamina_cost=0, status="blood_loss", threshold=1, proc_damage=10)
        result = simulate_trial(0, 10, .1, scenario, 1)
        self.assertEqual((result["procs"], result["defeat"]), (1, 9.1))
