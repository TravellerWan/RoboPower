"""复核生成时间以外的原生内容，尤其保留图元本身的版本、数值及网络。"""
import json
import unittest

from replay import canonical


class ReplayTest(unittest.TestCase):
    def test_only_header_time_is_ignored(self):
        def pcb(number, net="A", ticket=1):
            h = {"version": str(number), "updateTime": number, "docType": "PCB"}
            obj = {"version": ticket, "netName": net}
            return ('{"type":"DOCHEAD"}||' + json.dumps(h) + '|\n{"type":"LINE"}||' + json.dumps(obj) + '|').encode()
        first = canonical("board.epcb2", pcb(1))
        self.assertEqual(first, canonical("board.epcb2", pcb(2)))
        self.assertNotEqual(first, canonical("board.epcb2", pcb(2, net="B")))
        self.assertNotEqual(first, canonical("board.epcb2", pcb(2, ticket=3)))

    def test_stamp_only_at_index_record(self):
        def project(version, time, title):
            data = {"version": version, "updateTime": time, "title": title}
            return canonical("p.eprj3", json.dumps({"profile": {"pcbs": {"pcb": data}}}).encode())
        self.assertEqual(project("1", 1, "A"), project("2", 2, "A"))
        self.assertNotEqual(project("1", 1, "A"), project("2", 2, "B"))
        with self.assertRaises(ValueError):
            project("3", 4, "A")


if __name__ == "__main__":
    unittest.main()
