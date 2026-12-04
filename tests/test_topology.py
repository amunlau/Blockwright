"""Check the generated routes, including partial last levels of a reduction tree."""
import itertools
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_model import model_warnings
from inspect_artifact import compare, inspect
from topology_view import generate


def config(rows, cols):
    return dict(rows=rows, columns=cols, payload_bits=13, detail_row=rows-1,
                detail_column=cols-1)


def route_word(model, rows, cols, destinations):
    # Use (row, destination) as the payload token; None represents an invalid word.
    drives = {e["target"]: e["source"] for e in model["edges"]}
    outputs = {f"i{r}.head": None if dest is None else (r, dest)
               for r, dest in enumerate(destinations)}
    for c in range(cols):
        outputs[f"seed{c}.empty"] = None
    for r in range(rows):
        for c in range(cols):
            key = f"tile_{r}_{c}"
            row = outputs[drives[key+".west"]]
            above = outputs[drives[key+".north"]]
            outputs[key+".east"] = row
            outputs[key+".south"] = above if above is not None else (
                row if row is not None and row[1] == c else None)
    winners = []
    for c in range(cols):
        winner = outputs[drives[f"o{c}.word"]]
        winners.append(winner)
        outputs[f"o{c}.mask"] = 0 if winner is None else 1 << winner[0]

    def mask(port):
        if port in outputs:
            return outputs[port]
        node = port.split(".")[0]
        return mask(drives[node+".l"]) | mask(drives[node+".r"])

    root = mask(drives["acksplit.all"])
    pops = []
    for r in range(rows):
        bit = drives[f"i{r}.pop"].removeprefix("acksplit.r")
        if (root >> int(bit)) & 1:
            pops.append(r)
    return winners, pops


class TopologyTests(unittest.TestCase):
    def test_tokens_cross_the_array_and_pop_the_correct_queue(self):
        rows, cols = 3, 5
        model = generate(config(rows,cols))
        for targets in itertools.product([None, *range(cols)], repeat=rows):
            winners = [next(((r, dst) for r, dst in enumerate(targets) if dst==c),None)
                       for c in range(cols)]
            expected_pops = sorted(w[0] for w in winners if w is not None)
            self.assertEqual(route_word(model,rows,cols,targets),(winners,expected_pops))

    def test_sizes_slices_and_hierarchy(self):
        for rows in (2,3,4,7,8):
            for cols in (2,3,4,7,8):
                cfg = config(rows,cols)
                model = generate(cfg)
                self.assertEqual(model_warnings(model),[])
                self.assertEqual(len([n for n in model["nodes"] if n["id"].startswith("or_")]),cols-1)
                index = {n["id"]:n for n in model["nodes"]}
                cell = index[f"tile_{rows-1}_{cols-1}"]
                self.assertEqual(set(cell["interface_map"]),{"west","north","south"})
                for pin, end in cell["interface_map"].items():
                    node, local = end.split(".")
                    a = next(p for p in cell["ports"] if p["id"]==pin)
                    b = next(p for p in index[node]["ports"] if p["id"]==local)
                    self.assertEqual(index[node]["parent"],cell["id"])
                    self.assertEqual((a["width"],a["protocol"]),(b["width"],b["protocol"]))
                self.assertEqual(model,generate(cfg))

    def test_checked_in_artifact_matches_config(self):
        examples = ROOT / "examples"
        cfg = json.loads((examples/"switch-array.config.json").read_text(encoding="utf-8"))
        model = generate(cfg)
        self.assertEqual(compare(inspect(examples/"switch-array.pptx"),model),[])

    def test_invalid_parameters(self):
        for updates in ({"rows":1},{"rows":True},{"columns":9},{"payload_bits":0},
                        {"detail_row":4},{"detail_column":-1},{"depth":64}):
            with self.subTest(updates=updates), self.assertRaises(ValueError):
                generate(dict(config(4,4),**updates))


if __name__ == "__main__":
    unittest.main()
