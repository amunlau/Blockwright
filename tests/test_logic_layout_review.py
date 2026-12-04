"""Physical slide scaling and actual glyph-versus-wire contact in a native-size PDF."""
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import logic_detail
from review_logic_layout import review


def model():
    return {
        "title": "Signal path", "width": 400, "height": 200,
        "parts": [{"id": "a", "type": "IN", "x": 10, "y": 30, "label": "A"},
                  {"id": "out", "type": "OUT", "x": 255, "y": 30, "label": "Z"}],
        "wires": [{"source": "a.Y", "target": "out.A"}],
    }


class LogicLayoutReview(unittest.TestCase):
    def test_mux_and_register_pins_remain_readable_at_the_arbiter_scale(self):
        import json
        from pptx import Presentation

        examples = Path(__file__).resolve().parents[1] / "examples"
        spec = json.loads((examples / "arbiter-round-robin.logic.json").read_text(encoding="utf-8-sig"))
        deck = Presentation(examples / "arbiter-round-robin.pptx")
        pin_type = [sh.text_frame.paragraphs[0].font.size.pt for sh in deck.slides[0].shapes
                    if sh.name.startswith(("pin-label:next:", "pin-label:prefer:"))]
        self.assertTrue(pin_type)
        self.assertGreaterEqual(min(pin_type), 7)
        scale = 72 / logic_detail.pptx_units_per_inch(spec)
        for part in ({"type":"MUX2"}, {"type":"DFF"},
                     {"type":"DFF", "async":{"PRE":0, "CLR":0}, "invertedOutput":True, "edge":"falling"}):
            labels = logic_detail.symbol(part)[2]
            for _, _, text, size in labels:
                with self.subTest(part=part, label=text):
                    self.assertGreaterEqual(size * scale, 7)

    def test_tighter_page_preserves_symbol_and_type_sizes(self):
        from pptx import Presentation

        def measure(spec):
            target = io.BytesIO()
            logic_detail.pptx(spec, logic_detail.prepare(spec), target)
            deck = Presentation(target)
            shapes = {shape.name: shape for shape in deck.slides[0].shapes}
            return (deck.slide_width.inches, deck.slide_height.inches, shapes["symbol:a"].width,
                    shapes["pin-label:a:A"].text_frame.paragraphs[0].font.size)

        spec = model()
        legacy = measure(spec)
        self.assertAlmostEqual(legacy[0], 13)
        spec["pptxUnitsPerInch"] = 400 / 13
        spec.update(width=365, height=180)
        compact = measure(spec)
        self.assertLess(compact[0], legacy[0])
        self.assertLess(compact[1], legacy[1])
        self.assertEqual(compact[2:], legacy[2:])
        for value in (False, float("nan"), 0, "120", 1000):
            spec["pptxUnitsPerInch"] = value
            with self.subTest(value=value), self.assertRaises(ValueError):
                logic_detail.prepare(spec)

    def test_pdf_review_distinguishes_ink_from_nearby_empty_text_space(self):
        try:
            import pymupdf as pdf
        except ImportError:
            self.skipTest("PDF review requires optional PyMuPDF")
        spec = dict(model(), pptxUnitsPerInch=72)
        with pdf.open() as document:
            page = document.new_page(width=400, height=200)
            page.draw_line((106, 62), (255, 62), width=2)
            page.insert_text((42, 65), "A")
            page.insert_text((288, 65), "Z")
            page.insert_text((150, 59), "CLEAR")
            self.assertEqual(review(spec, document)[0], [])
            page.insert_text((150, 65), "COLLISION")
            hits, size = review(spec, document)
            self.assertEqual([(a, b) for a, b, _ in hits], [("a.Y", "out.A")])
            self.assertAlmostEqual(size, 11)
            spec["width"] += 5
            with self.assertRaisesRegex(ValueError, "dimensions"):
                review(spec, document)


if __name__ == "__main__":
    unittest.main()
