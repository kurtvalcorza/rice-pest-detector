import unittest

from counting import count_photo


class TestCountPhoto(unittest.TestCase):
    def test_no_detections(self):
        self.assertEqual(count_photo([]), {"RBB": 0, "WSB": 0, "reasons": []})

    def test_counts_each_species(self):
        result = count_photo([("RBB", 0.9), ("WSB", 0.8), ("WSB", 0.7)])
        self.assertEqual(result, {"RBB": 1, "WSB": 2, "reasons": []})

    def test_a_low_score_is_ignored(self):
        self.assertEqual(count_photo([("RBB", 0.9), ("RBB", 0.2)])["RBB"], 1)

    def test_a_score_of_exactly_048_counts(self):
        self.assertEqual(count_photo([("RBB", 0.48)])["RBB"], 1)

    def test_a_doubtful_detection_asks_for_a_review(self):
        self.assertEqual(count_photo([("WSB", 0.55)])["reasons"], ["low_confidence"])

    def test_a_crowded_tray_asks_for_a_review(self):
        self.assertEqual(count_photo([("WSB", 0.9)] * 40)["reasons"], ["crowded"])

    def test_both_reasons_in_order(self):
        result = count_photo([("WSB", 0.9)] * 40 + [("RBB", 0.5)])
        self.assertEqual(result["reasons"], ["low_confidence", "crowded"])


if __name__ == "__main__":
    unittest.main()
