"""Tests for the spec's rules. They use a fake model, so they need no download and always give the same answer."""

import csv
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

import count_photos as tool


def raw(*insects):
    """Raw model output for one photo: (class, score) pairs in 300 slots, the rest near zero."""
    logits = np.full((1, 300, 4), -20.0)
    for slot, (kind, score) in enumerate(insects):
        logits[0, slot, kind] = math.log(score / (1 - score))
    return logits


class Counting(unittest.TestCase):
    def test_both_sexes_count_as_one_species(self):
        self.assertEqual(tool.count(raw((0, 0.9), (1, 0.9), (2, 0.9))), {"rbb": 2, "wsb": 1, "check": "no"})

    def test_threshold_edge(self):
        self.assertEqual(tool.count(raw((0, 0.4801)))["rbb"], 1)
        self.assertEqual(tool.count(raw((0, 0.4799)))["rbb"], 0)

    def test_low_score_edge(self):
        self.assertEqual(tool.count(raw((0, 0.6301)))["check"], "no")
        self.assertEqual(tool.count(raw((0, 0.6299)))["check"], "yes")

    def test_an_ignored_detection_does_not_ask_for_a_check(self):
        self.assertEqual(tool.count(raw((0, 0.9), (2, 0.3))), {"rbb": 1, "wsb": 0, "check": "no"})

    def test_crowded_edge_counts_both_species_together(self):
        self.assertEqual(tool.count(raw(*[(0, 0.9)] * 15, *[(2, 0.9)] * 15))["check"], "no")
        self.assertEqual(tool.count(raw(*[(0, 0.9)] * 16, *[(2, 0.9)] * 15))["check"], "yes")


class Preparing(unittest.TestCase):
    def test_shape_range_and_channel_order(self):
        pixels = tool.prepare(Image.new("RGB", (40, 20), (255, 0, 51)))
        self.assertEqual((pixels.shape, pixels.dtype), ((1, 3, 576, 576), np.float32))
        np.testing.assert_allclose(pixels[0, :, 0, 0], [1.0, 0.0, 0.2], atol=1e-6)

    def test_a_sideways_phone_photo_is_turned_upright(self):
        photo = Image.new("RGB", (40, 20))
        photo.paste((255, 255, 255), (0, 0, 20, 20))  # white on the left
        photo.getexif()[0x0112] = 6  # "turn a quarter to the right to view": left becomes top
        pixels = tool.prepare(photo)
        self.assertGreater(pixels[0, 0, 10].mean(), 0.9)
        self.assertLess(pixels[0, 0, -10].mean(), 0.1)


class Folder(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.photos = self.root / "photos"
        self.photos.mkdir()
        (self.root / "model.onnx").write_bytes(b"not read: the tests use a fake model")

    def run_tool(self, load=lambda path: lambda pixels: raw((0, 0.9))):
        return tool.main([str(self.photos), "--model", str(self.root / "model.onnx"), "--out", str(self.root / "counts.csv")],
                         load=load)

    def rows(self):
        with (self.root / "counts.csv").open(newline="", encoding="utf-8") as handle:
            return list(csv.DictReader(handle))

    def test_photos_are_counted_in_name_order_and_other_files_ignored(self):
        for name in ("b.JPG", "a.png"):
            Image.new("RGB", (10, 10)).save(self.photos / name)
        (self.photos / "notes.txt").write_text("not a photo")
        self.assertEqual(self.run_tool(), 0)
        self.assertEqual(self.rows(), [{"file": n, "rbb": "1", "wsb": "0", "check": "no"} for n in ("a.png", "b.JPG")])

    def test_a_broken_photo_is_reported_and_the_rest_are_counted(self):
        Image.new("RGB", (10, 10)).save(self.photos / "good.jpg")
        (self.photos / "broken.jpg").write_bytes(b"not a photo")
        self.assertEqual(self.run_tool(), 1)
        self.assertEqual([r["file"] for r in self.rows()], ["good.jpg"])

    def test_a_photo_damaged_after_its_header_is_reported(self):
        whole = self.photos / "cut.png"
        Image.effect_noise((200, 200), 50).save(whole)
        data = whole.read_bytes()
        whole.write_bytes(data[: len(data) // 2])
        with Image.open(whole) as header_only:
            self.assertEqual(header_only.size, (200, 200))
        self.assertEqual(self.run_tool(), 1)
        self.assertEqual(self.rows(), [])

    def test_an_empty_folder_writes_nothing_and_loads_no_model(self):
        self.assertEqual(self.run_tool(load=lambda path: self.fail("the model was loaded")), 2)
        self.assertFalse((self.root / "counts.csv").exists())

    def test_a_model_that_cannot_be_loaded_is_reported(self):
        Image.new("RGB", (10, 10)).save(self.photos / "good.jpg")

        def load(path):
            raise RuntimeError("not a model")

        self.assertEqual(self.run_tool(load=load), 2)
        self.assertFalse((self.root / "counts.csv").exists())


if __name__ == "__main__":
    unittest.main()
