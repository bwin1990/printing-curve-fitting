import math
import unittest

from arc_compensation.core import (
    ArcFitError,
    FitConfig,
    SlopeSample,
    fit_arc,
    movecirc_parameters,
)
from arc_compensation.app import translated_intervals


def example_config(**changes):
    starts = [137.4, 99.4, 61.4, 23.4, -14.6]
    ends = [44.8, 6.8, -31.2, -69.2, -107.2]
    slopes = [0.0002, 0.0001, 0.0, -0.0001, -0.0002]
    values = dict(
        x0=137.4,
        y0=0.0,
        samples=tuple(
            SlopeSample(a, b, s, name=f"Head {i}")
            for i, (a, b, s) in enumerate(zip(starts, ends, slopes), 1)
        ),
        slope_mode="measured",
        fit_mode="interval",
        radius_min=1000.0,
        radius_max=1e8,
    )
    values.update(changes)
    return FitConfig(**values)


class FitTests(unittest.TestCase):
    def test_measurement_intervals_translate_from_first_start(self):
        intervals = translated_intervals(200.0)
        self.assertEqual(
            intervals,
            ((200.0, 107.4), (162.0, 69.4), (124.0, 31.4),
             (86.0, -6.6), (48.0, -44.6)),
        )

    def test_example_radius_is_about_380000_mm(self):
        result = fit_arc(example_config())
        self.assertAlmostEqual(result.radius, 380000.0, delta=20.0)
        self.assertEqual(result.q, 1)
        self.assertLess(result.rmse_slope, 1e-10)

    def test_fixed_point_is_exact(self):
        result = fit_arc(example_config())
        self.assertEqual(result.y(result.x0), result.y0)
        self.assertEqual(result.fixed_point_error, 0.0)

    def test_half_compensation_halves_curvature(self):
        full = fit_arc(example_config(compensation_ratio=1.0))
        half = fit_arc(example_config(compensation_ratio=0.5))
        self.assertAlmostEqual(half.radius / full.radius, 2.0, delta=1e-6)
        self.assertAlmostEqual(half.points[0].target_slope, -0.0001)

    def test_analytic_slope_matches_finite_difference(self):
        result = fit_arc(example_config())
        x = 12.3
        h = 1e-3
        numeric = (result.y(x + h) - result.y(x - h)) / (2 * h)
        self.assertAlmostEqual(numeric, result.slope(x), delta=1e-10)

    def test_interval_slope_matches_endpoints(self):
        result = fit_arc(example_config())
        a, b = 50.0, -42.6
        expected = (result.y(b) - result.y(a)) / (b - a)
        self.assertAlmostEqual(result.interval_slope(a, b), expected, delta=1e-13)

    def test_movecirc_only_accepts_two_end_x_values(self):
        result = fit_arc(example_config())
        for end_x in (-350.0, -300.0):
            move = movecirc_parameters(result, 137.4, end_x)
            self.assertEqual(move.end_x, end_x)
            self.assertAlmostEqual(move.xe, 137.4 + end_x)
            self.assertAlmostEqual(move.end_y, move.ye - move.ys)
            start_radius = math.hypot(move.centre_x, move.centre_y)
            end_radius = math.hypot(
                move.end_x - move.centre_x, move.end_y - move.centre_y
            )
            self.assertAlmostEqual(start_radius, result.radius, delta=1e-7)
            self.assertAlmostEqual(end_radius, result.radius, delta=1e-7)
        with self.assertRaises(ArcFitError):
            movecirc_parameters(result, 137.4, -92.6)


if __name__ == "__main__":
    unittest.main()
