import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from inspect_print import measurements


class PrintSizeTests(unittest.TestCase):
    def test_rotation_and_invisible_text(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=144, height=72)
            page.insert_text((10, 25), "Clock edge", fontsize=10)
            page.insert_text((10, 40), "OCR", fontsize=2, render_mode=3)
            pix = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 120, 60), False)
            pix.clear_with(200)
            page.insert_image((0, 40, 60, 70), pixmap=pix)
            for rotation, font, ppi in [(0, 5, 288), (90, 10, 144)]:
                page.set_rotation(rotation)
                text, images = measurements(page, 25.4)
                self.assertEqual([s for _, s in text], ["Clock edge"])
                self.assertAlmostEqual(text[0][0], font)
                self.assertAlmostEqual(images[0][0], ppi)

    def test_crop_excludes_off_page_text(self):
        with pymupdf.open() as doc:
            page = doc.new_page(width=200, height=100)
            page.insert_text((10, 25), "Outside", fontsize=2)
            page.insert_text((120, 40), "Inside", fontsize=9)
            page.set_cropbox((100, 0, 200, 100))
            text, images = measurements(page, 100 * 25.4 / 72)
            self.assertEqual(text, [(9, "Inside")])
            self.assertEqual(images, [])

    def test_crop_intersection_uses_transformed_glyph_box(self):
        cases = [
            (pymupdf.Matrix(1, 0, 0, 0.25, 0, 0), 44, []),
            (pymupdf.Matrix(0.25, 0, 0, 1, 0, 0), 46, [(3.0, "Alarm")]),
        ]
        for matrix, crop_bottom, expected in cases:
            with self.subTest(matrix=matrix), pymupdf.open() as doc:
                page = doc.new_page(width=144, height=100)
                origin = pymupdf.Point(30, 50)
                page.insert_text(origin, "Alarm", fontsize=12, morph=(origin, matrix))
                page.set_cropbox((0, 0, 144, crop_bottom))
                self.assertEqual(min(page.get_pixmap().samples) < 255, bool(expected))
                self.assertEqual(measurements(page, 50.8)[0], expected)

    def test_placed_pdf_thresholds(self):
        script = Path(__file__).resolve().parents[1] / "scripts" / "inspect_print.py"
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as temporary:
            pdf = Path(temporary.name)
        self.addCleanup(pdf.unlink, missing_ok=True)
        with pymupdf.open() as doc:
            for matrix in [None, pymupdf.Matrix(1, 0, 0, 0.25, 0, 0),
                           pymupdf.Matrix(0.25, 0, 0, 1, 0, 0)]:
                page = doc.new_page(width=144, height=100)
                origin = pymupdf.Point(20, 35)
                morph = (origin, matrix) if matrix is not None else None
                page.insert_text(origin, "Output", fontsize=10, morph=morph)
            page = doc.new_page(width=144, height=100)
            pix = pymupdf.Pixmap(pymupdf.csRGB, (0, 0, 300, 100), False)
            pix.clear_with(200)
            page.insert_image((0, 10, 72, 34), pixmap=pix)
            doc.save(pdf)

        cases = [
            (1, 50.8, "--min-pt", 7, 0, "10.00 pt"),
            (1, 25.4, "--min-pt", 7, 1, "5.00 pt"),
            (2, 50.8, "--min-pt", 7, 1, "2.50 pt"),
            (3, 50.8, "--min-pt", 7, 1, "2.50 pt"),
            (4, 50.8, "--min-ppi", 300, 0, "300.0 ppi"),
            (4, 101.6, "--min-ppi", 300, 1, "150.0 ppi"),
            (4, 50.8, "--min-pt", 7, 2, "No measurable PDF text"),
        ]
        for page, width, flag, minimum, status, message in cases:
            with self.subTest(page=page, width=width, flag=flag):
                result = subprocess.run(
                    [sys.executable, "-B", str(script), str(pdf), "--page", str(page),
                     "--width-mm", str(width), flag, str(minimum)],
                    capture_output=True, text=True,
                )
                self.assertEqual(result.returncode, status, result.stderr)
                self.assertIn(message, result.stdout)
