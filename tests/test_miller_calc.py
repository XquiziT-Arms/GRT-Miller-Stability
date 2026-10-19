"""Run: python3 -I -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import miller_calc as mc  # noqa: E402


def hand_sg(m, d, length, twist):
    """Miller's formula written out once more, independently of miller_calc."""
    t = twist / d
    l = length / d
    return 30.0 * m / (t * t * d * d * d * l * (1.0 + l * l))


class StabilityFactor(unittest.TestCase):
    # 30 cal 168 gr, 1.215 in long, 1:12 twist, at Miller's standard
    # conditions (2800 ft/s, 59 F, 29.92 inHg): every correction is 1.
    def test_168gr_308_at_standard_conditions(self):
        r = mc.stability_factor(168, 0.308, 1.215, 12, velocity_fps=2800,
                                temp_f=59, pressure_inhg=29.92)
        self.assertAlmostEqual(1.7394, r["sg"], places=4)
        self.assertAlmostEqual(hand_sg(168, 0.308, 1.215, 12), r["sg"], places=12)
        self.assertAlmostEqual(1.0, r["fv"], places=12)
        self.assertAlmostEqual(1.0, r["ft"], places=12)

    def test_corrections(self):
        base = hand_sg(168, 0.308, 1.215, 12)
        r = mc.stability_factor(168, 0.308, 1.215, 12, velocity_fps=3000,
                                temp_f=90, pressure_inhg=25.0)
        fv = (3000 / 2800.0) ** (1.0 / 3.0)
        ft = (90 + 460.0) / 519.0 * (29.92 / 25.0)
        self.assertAlmostEqual(base * fv * ft, r["sg"], places=12)

    def test_altitude_uses_standard_pressure(self):
        self.assertAlmostEqual(29.92, mc.standard_pressure_inhg(0), places=12)
        self.assertAlmostEqual(24.90, mc.standard_pressure_inhg(5000), delta=0.01)  # ICAO table: 24.90
        r = mc.stability_factor(168, 0.308, 1.215, 12, temp_f=59, altitude_ft=5000)
        self.assertAlmostEqual(29.92 / mc.standard_pressure_inhg(5000), r["ft"], places=12)

    def test_bad_geometry(self):
        with self.assertRaises(ValueError):
            mc.stability_factor(168, 0.308, 0, 12)


class RequiredTwist(unittest.TestCase):
    # Wikipedia's Miller twist rule example: 180 gr .30-06 Nosler Spitzer,
    # 0.308 in, 1.180 in long, SG 2.0 -> 39.2 calibers per turn (~12.1 in).
    def test_wikipedia_example(self):
        twist = mc.required_twist(180, 0.308, 1.180, target_sg=2.0)
        self.assertAlmostEqual(39.2, twist / 0.308, places=1)
        self.assertAlmostEqual(12.1, twist, places=1)

    def test_inverse_of_stability_factor(self):
        twist = mc.required_twist(168, 0.308, 1.215, target_sg=1.5,
                                  velocity_fps=2650, temp_f=40, altitude_ft=3000)
        r = mc.stability_factor(168, 0.308, 1.215, twist, velocity_fps=2650,
                                temp_f=40, altitude_ft=3000)
        self.assertAlmostEqual(1.5, r["sg"], places=9)


class TipAndRating(unittest.TestCase):
    def test_tip_corrected_length(self):
        self.assertAlmostEqual(1.115, mc.tip_corrected_length(1.215, 0.2, 50))
        self.assertEqual(1.215, mc.tip_corrected_length(1.215, 0, 50))
        self.assertAlmostEqual(1.015, mc.tip_corrected_length(1.215, 0.2, 150))

    def test_rating_thresholds(self):
        self.assertEqual("Unstable", mc.stability_rating(0.99)[0])
        self.assertEqual("Marginal", mc.stability_rating(1.0)[0])
        self.assertEqual("Adequate", mc.stability_rating(1.4)[0])
        self.assertEqual("Stable", mc.stability_rating(1.5)[0])


if __name__ == "__main__":
    unittest.main()
