"""Acceptance for the participant inventory (issue #924, unit A)."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "tools"))
import qikvrt_participant_inventory as I  # noqa: E402

MESH = {"nodes": [{"guid": "node-a", "effective_status": "ACTIVE"},
                  {"guid": "node-b", "effective_status": "STALE"}]}
CODEOWNERS = "* @ingolf-lohmann @qik-vrt-executor[bot]\n/docs @ingolf-lohmann\n"


class ParticipantInventory(unittest.TestCase):
    def test_merges_mesh_nodes_and_codeowners_dedup(self):
        inv = I.build_inventory(MESH, CODEOWNERS)
        ids = [p["id"] for p in inv["participants"]]
        self.assertIn("node-a", ids)
        self.assertIn("ingolf-lohmann", ids)
        self.assertEqual(ids.count("ingolf-lohmann"), 1)  # deduped across two CODEOWNERS lines

    def test_kind_classification(self):
        inv = {p["id"]: p for p in I.build_inventory(MESH, CODEOWNERS)["participants"]}
        self.assertEqual(inv["ingolf-lohmann"]["kind"], "NATURAL")
        self.assertEqual(inv["qik-vrt-executor[bot]"]["kind"], "ARTIFICIAL")
        self.assertEqual(inv["node-a"]["kind"], "NODE")

    def test_reference_status_separates_delivery_receipt_application(self):
        receipts = {"ingolf-lohmann": {"delivered": True, "received": True, "applied": False}}
        inv = {p["id"]: p for p in I.build_inventory(MESH, CODEOWNERS, receipts)["participants"]}
        self.assertEqual(inv["ingolf-lohmann"]["reference"]["state"], "RECEIVED")  # delivered+received, NOT applied
        self.assertEqual(inv["node-a"]["reference"]["state"], "UNKNOWN")           # no receipt -> not assumed

    def test_all_applied_only_when_every_participant_has_application_receipt(self):
        inv = I.build_inventory(MESH, CODEOWNERS)
        self.assertFalse(inv["all_applied"])
        self.assertEqual(inv["n_applied"], 0)

    def test_mesh_status_preserved(self):
        inv = {p["id"]: p for p in I.build_inventory(MESH, CODEOWNERS)["participants"]}
        self.assertEqual(inv["node-b"]["mesh_status"], "STALE")

    def test_real_registries_load_without_error(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        inv = I.build_inventory(I._read_json(str(root / "registry/NODEMESH_INDEX.json")),
                                I._read_text(str(root / ".github/CODEOWNERS")))
        self.assertEqual(inv["schema"], "qikvrt_participant_inventory_v1")
        self.assertIn("ingolf-lohmann", [p["id"] for p in inv["participants"]])


if __name__ == "__main__":
    unittest.main()
