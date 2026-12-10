"""Synthetic fixtures only. Real sessions and receipts are never modified."""
import json
from pathlib import Path
import tempfile
import unittest

from audit import ACKS, inspect, sha

class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        p=Path(self.temp.name)
        self.roots={"src":p/"src","ops":p/"ops"}
        self.protocol=b"# Decision audit\nWorkers record evidence and decisions.\n"
        self.put("src:docs/agents/decision-audit.md",self.protocol)
        self.put("src:app/feature.py",b"meaningful implementation\n")
        for i,(role,ref) in enumerate(ACKS.items()):
            prefix="ops:2026-12-10/adr" if role=="submission" else "src:docs/adr"
            aid=f"{i}001"
            self.put(f"{prefix}/{aid}-fixture.md",b"# Decision\nOur team selected a typed interface.\n")
            self.put(ref,json.dumps({"role":role,"protocol_sha256":sha(self.protocol),"task_ids":["T-01"],
                    "adr_ids":[aid],"evidence":["src:app/feature.py"],"understood":"I will check our own documented evidence.",
                    "recorded_at":"2026-12-10T14:00:00+09:00"}).encode())
    def put(self,ref,data):
        tag,rel=ref.split(":",1)
        p=self.roots[tag]/rel;p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(data)
        return p
    def mutate(self,role,key,value):
        ref=ACKS[role];tag,rel=ref.split(":",1)
        obj=json.loads((self.roots[tag]/rel).read_bytes());obj[key]=value;self.put(ref,json.dumps(obj).encode())
    def audit(self,baseline=None): return inspect(self.roots,baseline or {},{})
    def test_current_complete(self):
        r,_=self.audit();self.assertFalse(r["global_issues"]);self.assertFalse(r["source_errors"])
        self.assertTrue(all(not item["issues"] for item in r["roles"].values()))
        self.assertEqual(r["technical_execution"],"NOT_VERIFIED")
    def test_missing(self):
        (self.roots["src"]/".scratch/control/acks/coder.json").unlink()
        self.assertIn("ack_missing",self.audit()[0]["roles"]["coder"]["issues"])
    def test_stale(self):
        self.mutate("coder","protocol_sha256","0"*64)
        self.assertIn("stale_or_missing_protocol_hash",self.audit()[0]["roles"]["coder"]["issues"])
    def test_escape(self):
        self.mutate("coder","evidence",["src:../ops/secrets.txt","src:C:/outside","src:.git/config"])
        self.assertEqual(len([x for x in self.audit()[0]["roles"]["coder"]["issues"] if "unsafe" in x]),3)
    def test_private_origin_evidence_checks_only_exact_file_metadata(self):
        from unittest.mock import patch
        name = "src:.scratch/control/changelens-original.txt"
        self.put(name, b"private source body")
        self.put("src:other/changelens-original.txt", b"other source")
        self.mutate("orchestrator", "evidence", [name])
        original = Path.open
        def guard(path, *args, **kwargs):
            if path.name == "changelens-original.txt":
                self.fail("Private source body opened")
            return original(path, *args, **kwargs)
        with patch.object(Path, "open", guard):
            report, hashes = self.audit()
        self.assertEqual(report["roles"]["orchestrator"]["issues"], [])
        self.assertNotIn(name, hashes)
        self.mutate("orchestrator", "evidence", ["src:other/changelens-original.txt"])
        self.assertIn("unsafe_or_unreadable_evidence:1", self.audit()[0]["roles"]["orchestrator"]["issues"])

    def test_duplicate_adr(self):
        self.put("src:docs/adr/1001-second.md",b"Duplicate record in the same number range.\n")
        r,_=self.audit();self.assertIn("duplicate_adr:1001",r["global_issues"])
        self.assertIn("missing_or_ambiguous_adr:1001",r["roles"]["coder"]["issues"])
    def test_reserved_windows_names_across_runtimes(self):
        from audit import scoped
        for ref in ("src:CON", "src:dir/PRN.txt", "src:dir/LPT1"):
            with self.subTest(ref=ref), self.assertRaises(ValueError):
                scoped(self.roots, ref)

    def test_foreign_adr(self):
        self.mutate("coder","adr_ids",["0001"])
        self.assertIn("owned_adr_not_acknowledged",self.audit()[0]["roles"]["coder"]["issues"])
    def test_change_attribution(self):
        _,b=self.audit();self.put("src:app/feature.py",b"Updated implementation\n");self.put("src:db/new.sql",b"SELECT 1")
        r,_=self.audit(b);self.assertIn("src:app/feature.py",r["changes_with_ack_evidence"])
        self.assertIn({"file":"src:db/new.sql","change":"added"},r["changes_without_ack_evidence"])
    def test_scope_v2_lock_and_private_exclusions(self):
        from audit import scoped_sample, MAX_BYTES
        _,original=self.audit()
        self.put("src:uv.lock",b"#"* (MAX_BYTES+1))
        self.put("src:.codex/config.toml",b"fixture configuration")
        self.put("src:.codex/auth.json",b"must never be scanned")
        self.put("src:.env",b"must never be scanned")
        self.put("src:environment/qwen-setup",b"setup fixture")
        sf=Path(self.temp.name)/"scope-v2.json"
        r,h=scoped_sample(self.roots,original,{},sf)
        self.assertFalse(r["source_errors"]);self.assertIn("src:uv.lock",h)
        self.assertIn("src:.codex/config.toml",r["scope_v2_first_observed"])
        self.assertFalse(r["changes_without_ack_evidence"])
        self.assertNotIn("src:.codex/auth.json",h);self.assertNotIn("src:.env",h)
        self.assertNotIn("src:environment/qwen-setup",original)
        self.put("src:environment/qwen-setup",b"modified fixture with new logic")
        r,_=scoped_sample(self.roots,original,{},sf)
        self.assertIn({"file":"src:environment/qwen-setup","change":"modified"},r["changes_without_ack_evidence"])
        self.put("src:.python-version",b"3.12")
        r,_=scoped_sample(self.roots,original,{},sf)
        self.assertIn({"file":"src:.python-version","change":"added"},r["changes_without_ack_evidence"])

    def test_new_scope_seeds(self):
        from audit import SCOPE_V2
        for ref in SCOPE_V2: self.put(ref,b"sample")
        _,h=self.audit()
        self.assertTrue(SCOPE_V2.issubset(h))
    def test_ops_root_migration_and_attribution(self):
        from audit import scoped_sample, DAY, OPS
        self.put("ops:2026-12-10/HANDOFF.md",b"Existing operations handoff")
        _,canonical=self.audit()
        legacy={}
        for ref,h in canonical.items():
            legacy[ref.replace("ops:"+DAY+"/","ops:")]=h
        file="ops:AGENTS.md"; other="ops:docs/implementation-readiness.md"
        self.put(file,b"Submission instructions")
        self.put(other,b"Readiness instructions")
        self.mutate("submission","evidence",[file,other,"ops:2026-12-10/HANDOFF.md"])
        sf=Path(self.temp.name)/"scope-v2.json"
        r,_=scoped_sample(self.roots,legacy,{},sf)
        self.assertFalse(r["roles"]["submission"]["issues"]);self.assertEqual(set(r["scope_v3_first_observed"]),{file,other})
        self.assertNotIn("ops:HANDOFF.md",r["changes_with_ack_evidence"])
        self.assertFalse(any(x["file"].endswith("/HANDOFF.md") for x in r["changes_without_ack_evidence"]))
        self.put("ops:2026-12-10/HANDOFF.md",b"Evidence for changed handoff")
        r,_=scoped_sample(self.roots,legacy,{},sf)
        self.assertEqual(r["changes_with_ack_evidence"]["ops:2026-12-10/HANDOFF.md"]["citing_roles"],["submission"])
        self.assertIn("ops:HANDOFF.md",legacy)

    def test_receipt(self):
        self.put("ops:2026-12-10/logs/submission.verified",b"")
        self.put("ops:2026-12-10/SUBMISSION_CHECKLIST.md",b"Pending submission confirmation")
        old=self.roots["ops"]/".scratch"/"submission"/"status.md"
        old.parent.mkdir(parents=True);old.write_text("Pending submission",encoding="utf-8")
        self.assertEqual(self.audit()[0]["submission"],"MARKER_EVIDENCE_UNVERIFIED")
        receipt=b"RiskGraph submission confirmed at 17:19 KST, receipt.png"
        old.write_bytes(receipt);self.put("ops:2026-12-10/SUBMISSION_CHECKLIST.md",receipt)
        self.assertEqual(self.audit()[0]["submission"],"RECORDED_HUMAN_CONFIRMATION")

if __name__=="__main__": unittest.main()
