"""Keep the power-up, recording, and trip paths together in the board example."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from check_model import check_model, model_warnings
from inspect_artifact import inspect, compare


class BoardSequencingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.graph = json.loads((ROOT / "examples/board-sequencing.json").read_text(encoding="utf-8"))
        cls.edges = {e["id"]: e for e in cls.graph["edges"]}

    def test_principal_paths_and_fault_recovery(self):
        self.assertEqual(check_model(self.graph), [])
        self.assertEqual(model_warnings(self.graph), [])
        for uid, source, target in (
                ("en", "seq.en", "pmic.en"), ("pg", "pmic.pg", "seq.pg"),
                ("adc_reset", "seq.adc_rst_n", "adc.rst_n"), ("adc_rdy", "adc.ready", "seq.adc_ready"),
                ("permit", "seq.run", "rx.run"), ("dco", "adc.dco", "rx.dco"),
                ("wrclk", "rx.dco_buf", "fifo.wclk"), ("sysrd", "osc.sys", "fifo.rclk"),
                ("fifo_write", "rx.write", "fifo.wr"),
                ("full", "fifo.full", "rx.full"), ("read_pop", "dma.pop", "fifo.pop"),
                ("retry", "svc.retry", "seq.retry"), ("restart", "trip.retry", "wait_core.retry")):
            self.assertEqual((self.edges[uid]["source"], self.edges[uid]["target"]), (source, target))
        states = ["wait_core", "wait_io", "wait_ana", "wait_lock", "wait_adc", "run"]
        for uid, source, target in zip(["ok_core", "ok_io", "ok_ana", "ok_ref", "ok_adc"], states, states[1:]):
            self.assertEqual((self.edges[uid]["source"], self.edges[uid]["target"]),
                             (source + ".advance", target + ".enter"))
        for state in states:
            self.assertEqual(self.edges["fail_" + state]["target"], "trip.from_" + state)

    def test_native_files_still_match_the_model(self):
        examples = ROOT / "examples"
        self.assertEqual(compare(inspect(examples / "board-sequencing.vsdx"), self.graph), [])
        self.assertEqual(compare(inspect(examples / "board-sequencing.svg"), self.graph, "board"), [])
