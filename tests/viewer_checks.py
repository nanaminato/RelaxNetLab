import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root / "src/RelaxNetLab.Linux")]
from viewer_probe import summarize
from probes import verify_path
from viewer_agent import sample


class ViewerChecks(unittest.TestCase):
    def test_aggregate_recovery_ports(self):
        msg = sample({"kind":"cleanup","ms":48000,"counts":{
            "udp50001Up":10,"udp50002Up":3,"udp50002Down":99,
            "udpDownDropped":50,"unrelated":999}})
        self.assertEqual(msg["kind"],"totals")
        self.assertEqual(msg["counts"]["udpUp"],13)
        self.assertEqual(msg["counts"]["udpDown"],99)
        self.assertNotIn("unrelated",msg["counts"])

    def test_return_requires_udp_after_tcp(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "run.jsonl"
            viewer = Mock()
            viewer.wait.return_value = 0
            data = ("gateway_frame utc_ms=1 transport=UDP sequence=1 key=True\n"
                    "gateway_present utc_ms=5\ngateway_frame utc_ms=3200 transport=TCP/TLS\n"
                    "gateway_present utc_ms=3205\ngateway_quic port=50002\n")
            log = path.with_suffix(".viewer.log")
            log.write_text(data+"PASS WPF\n")
            self.assertEqual(summarize(viewer,path,"N11",3100)["returned"],0)
            with self.assertRaises(RuntimeError):
                summarize(viewer,path,"N11",3100,"udp")
            log.write_text(data+"gateway_frame utc_ms=18200 transport=UDP\ngateway_present utc_ms=18205\nPASS WPF\n")
            result = summarize(viewer,path,"N11",3100)
            self.assertEqual(result["returned"],1)
            self.assertEqual(result["returnMs"],15000)

    def test_only_negotiated_port_counts(self):
        counts = dict(tcpUpBytes=5, tcpDownBytes=5, udp55000Up=1, udp55000Down=2, udpDownDropped=1)
        verify_path(counts, "N11", 55000)
        for port in (None, 55001):
            with self.assertRaises(RuntimeError):
                verify_path(counts, "N11", port)
        del counts["udpDownDropped"]
        with self.assertRaises(RuntimeError):
            verify_path(counts, "N11", 55000)

    def test_presentation_required_after_restoration(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "test.jsonl"
            viewer = Mock()
            viewer.wait.return_value = 0
            log = path.with_suffix(".viewer.log")
            data = ("gateway_frame utc_ms=100 transport=UDP\ngateway_present utc_ms=105\n"
                    "gateway_frame utc_ms=3400 transport=TCP/TLS\nPASS WPF\n")
            log.write_text(data)
            with self.assertRaises(RuntimeError):
                summarize(viewer, path, "N11", 3200)
            log.write_text(data + "gateway_present utc_ms=3405\n")
            summarize(viewer, path, "N11", 3200)
            viewer.wait.return_value = 1
            with self.assertRaises(RuntimeError):
                summarize(viewer, path, "N11", 3200)


if __name__ == "__main__":
    unittest.main()
