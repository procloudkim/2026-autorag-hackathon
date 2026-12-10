"""Read-only Windows monitor for the RiskGraph WSL workspace. Python 3.10+."""
from __future__ import annotations

import argparse
import hashlib
import json
import ntpath
import os
import re
import stat
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path, PureWindowsPath

KST = timezone(timedelta(hours=9), "KST")
DEADLINE = datetime(2026, 12, 10, 17, 40, tzinfo=KST)
HERE = Path(__file__).resolve().parent
HOME = Path(r"\\wsl.localhost\AX-BASE\home\k")
ROOTS = {"src": HOME / "autorag-hackathon", "ops": HOME / "autorag-hackathon-output"}
DAY = "2026-12-10"
OPS_ROOT_FILES = {"ops:AGENTS.md", "ops:docs/implementation-readiness.md"}
ACKS = {"orchestrator": "src:.scratch/control/acks/orchestrator.json",
        "coder": "src:.scratch/control/acks/coder.json",
        "coder2": "src:.scratch/control/acks/coder2.json", "submission": f"ops:{DAY}/acks/submission.json"}
PROTOCOL = "src:docs/agents/decision-audit.md"
OPS = ("MASTER_SCHEDULE.md", "SCORING_RUBRIC.yaml", "RELEASE_GATE.md", "TASKS.yaml",
       "PORTFOLIO_EVIDENCE.md", "OFFICIAL_RULES.md", "RISK_REGISTER.md", "DEMO_SCRIPT.md",
       "SUBMISSION_CHECKLIST.md", "HANDOFF.md", "STATUS.json")
DIRS = ("src", "source", "app", "db", "config", "tests")
IGNORE = {".git", ".venv", ".env", ".codex", ".aws", ".ssh", "corpus", "models", "cache",
          "node_modules", "__pycache__", ".pytest_cache", "dist", "build", "graphify-out", "sessions"}
EXT = {".py", ".sql", ".toml", ".yaml", ".yml", ".json", ".md", ".ts", ".tsx", ".js", ".jsx",
       ".css", ".html", ".sh", ".csv", ".txt", ".jsonl"}
ROLES = set(ACKS)
MAX_BYTES = 2 * 1024 * 1024
SCOPE_V2 = {"src:" + name for name in (
    "docs/implementation-readiness.md", "docs/agents/domain.md", "uv.lock", ".gitignore",
    ".codex/config.toml", ".python-version", "environment/Dockerfile",
    "environment/session-status", "environment/qwen-setup", "environment/qwen-check",
    "README.md", "ARCHITECTURE.md", "ONTOLOGY.md", "DATA_MANIFEST.md", "EVALUATION.md")}


def sha(data):
    return hashlib.sha256(data).hexdigest()

def is_link(p):
    st = p.lstat()
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)

def forbidden_part(p):
    return (p.lower() in IGNORE or p.startswith(".env") or p.casefold().endswith((".key", ".pem", ".p12"))
            or p.casefold() in {"sessions.json", "credentials.json", "auth.json", "changelens-original.txt"}
            or any(t in p.casefold() for t in ("password", "credential", "api-key", "private_key")))

def reserved_windows_name(name):
    if hasattr(ntpath, "isreserved"):
        return ntpath.isreserved(name)
    return PureWindowsPath(name).is_reserved()

def scoped(roots, ref):
    if not isinstance(ref, str) or len(ref) > 480: raise ValueError("invalid_reference")
    tag, sep, rel = ref.partition(":")
    if tag not in roots or not sep or not rel or "\\" in rel: raise ValueError("invalid_root_or_path")
    parts = rel.split("/")
    if any(s in {"", ".", ".."} or s.endswith((".", " ")) or reserved_windows_name(s)
           or re.search(r'[\x00-\x1f<>:"|?*]', s) or (forbidden_part(s) and not (ref == "src:.codex/config.toml" and s == ".codex")) for s in parts):
        raise ValueError("unsafe_or_excluded_path")
    path = roots[tag]
    if is_link(path): raise ValueError("reparse_root")
    for s in parts:
        path = path / s
        if path.exists() or path.is_symlink():
            if is_link(path): raise ValueError("reparse_path")
    return path

def evidence_exists(roots, ref):
    if ref == "src:.scratch/control/changelens-original.txt":
        parent = scoped(roots, "src:.scratch/control")
        try:
            entry = (parent / "changelens-original.txt").lstat()
        except FileNotFoundError:
            return False
        return stat.S_ISREG(entry.st_mode) and not (getattr(entry, "st_file_attributes", 0) & 0x400)
    return scoped(roots, ref).is_file()

def small(p):
    if p.stat().st_size > MAX_BYTES: raise ValueError("file_over_limit")
    with p.open("rb") as f: data = f.read(MAX_BYTES + 1)
    if len(data)>MAX_BYTES: raise ValueError("file_over_limit")
    return data

def nontrivial(s):
    if not isinstance(s,str) or len(s.strip()) < 10: return False
    return bool(re.search(r"[A-Za-z가-힣]",s)) and not re.fullmatch(r"(?i)[\s_<>?.,-]*(TODO|TBD|placeholder|미작성|작성 예정|입력 예정)[\s_<>?.,-]*",s)

def list_strings(x):
    return isinstance(x,list) and bool(x) and all(isinstance(k,str) and k.strip() for k in x) and len(set(x))==len(x)

def scan(roots):
    files = set()
    problems = set()
    seeds = [PROTOCOL, *ACKS.values(), *sorted(SCOPE_V2), *sorted(OPS_ROOT_FILES), *[f"ops:{DAY}/{n}" for n in OPS], f"ops:{DAY}/logs/submission.verified",
             *["src:"+n for n in ("AGENTS.md","PRD.md","pyproject.toml","docker-compose.yml")]]
    for ref in seeds:
        try:
            if scoped(roots,ref).is_file(): files.add(ref)
        except (OSError, ValueError): problems.add("inaccessible_fixed_file")
    def enumerate_dir(tag, name, mode):
        try:
            start=scoped(roots,f"{tag}:{name}")
            if not start.is_dir(): return
            def walk_error(_): problems.add(f"{tag}:{name}:read_error")
            for base, dirs, names in os.walk(start,onerror=walk_error,followlinks=False):
                folder = Path(base)
                dirs[:] = [d for d in dirs if mode=="code" and d not in IGNORE and not d.startswith(".")
                           and not forbidden_part(d) and not is_link(folder/d)]
                for n in names:
                    if n.startswith(".") or forbidden_part(n): continue
                    if mode=="adr" and not re.fullmatch(r"\d{4}-[^/]+\.md",n): continue
                    if mode=="handoff" and not re.fullmatch(r"(?i)(?:task|result|handoff|env-observer|context-applied|riskgraph-cli-plan|(?:ready|plan|env|dev|impl|ticket|build|report)-[0-9]+(?:-[\w-]+)?)[.]md",n): continue
                    if mode=="code" and Path(n).suffix.lower() not in EXT: continue
                    p=folder/n
                    if p.is_file() and not is_link(p):
                        files.add(f"{tag}:{p.relative_to(roots[tag]).as_posix()}")
        except (OSError,ValueError): problems.add(f"{tag}:{name}:read_error")
    enumerate_dir("src","docs/adr","adr")
    enumerate_dir("ops",f"{DAY}/adr","adr")
    enumerate_dir("src",".scratch/control","handoff")
    for d in DIRS: enumerate_dir("src",d,"code")
    return sorted(files),sorted(problems)

def submission(roots):
    marker=scoped(roots,f"ops:{DAY}/logs/submission.verified")
    if not marker.is_file(): return "AWAITING_MARKER"
    checklist=scoped(roots,f"ops:{DAY}/SUBMISSION_CHECKLIST.md")
    legacy=roots["ops"] / ".scratch" / "submission" / "status.md"
    evidence=[]
    for p in (checklist,legacy):
        if not p.is_file() or is_link(p) or any(is_link(a) for a in (p.parent,p.parent.parent)):
            return "MARKER_WITHOUT_TWO_REGISTERS"
        text=small(p).decode("utf-8-sig")
        for line in text.splitlines():
            if not re.search(r"(접수|제출|submission|receipt)",line,re.I): continue
            if re.search(r"(예정|대기|미확인|미제출|미접수|목표|예시|\b(?:pending|hold|todo|sample)\b)",line,re.I): continue
            if not re.search(r"(확인함|확인 완료|접수됨|접수 완료|접수완료|제출 완료|제출완료|\b(?:submitted|received|confirmed|pass)\b)",line,re.I): continue
            if not re.search(r"(?i)(?:https?://|\[[^\]]+\]\(|\b(?:src|ops):|\.(?:png|jpe?g|pdf|webp)\b|접수번호\s*[:#]\s*\S+|접수.?화면.{0,20}(?:직접|육안|확인))",line): continue
            if re.search(r"(?:\bKST\s*\d{1,2}:\d{2}|\d{1,2}:\d{2}(?::\d{2})?\s*(?:KST|\+09:00))",line,re.I):
                evidence.append(True); break
        else: evidence.append(False)
    return "RECORDED_HUMAN_CONFIRMATION" if all(evidence) else "MARKER_EVIDENCE_UNVERIFIED"

def inspect(roots,baseline,cache):
    files, problems = scan(roots)
    hashes={}
    for ref in files:
        try:
            p=scoped(roots,ref); st=p.stat(); sig=(st.st_mtime_ns,st.st_size)
            if ref not in cache or cache[ref][0]!=sig:
                if ref=="src:uv.lock":
                    digest=hashlib.sha256()
                    with p.open("rb") as f:
                        for chunk in iter(lambda:f.read(256*1024),b""):
                            digest.update(chunk)
                    file_hash=digest.hexdigest()
                else:
                    data=small(p)
                    if ref==f"ops:{DAY}/STATUS.json":
                        status=json.loads(data)
                        keys=("milestone","stop_reason","critical_path","submission","next_action")
                        data=json.dumps([status.get(k) for k in keys],ensure_ascii=False).encode("utf-8")
                    file_hash=sha(data)
                cache[ref]=(sig,file_hash)
            hashes[ref]=cache[ref][1]
        except (ValueError,OSError): problems.append(f"{ref}:unreadable_or_oversize")
    digest=hashes.get(PROTOCOL)
    global_issues=[]
    if not digest: global_issues.append("protocol_missing")
    else:
        try:
            if not nontrivial(small(scoped(roots,PROTOCOL)).decode("utf-8-sig")): global_issues.append("protocol_body_missing")
        except (UnicodeError,OSError,ValueError): global_issues.append("protocol_unreadable")
    adrs=defaultdict(list)
    for ref in files:
        m=re.fullmatch(r"(?:src:docs/adr|ops:2026-12-10/adr)/(\d{4})-[^/]+\.md",ref)
        if m: adrs[m[1]].append(ref)
    adrinfo={}
    for num,refs in adrs.items():
        if len(refs)!=1: global_issues.append(f"duplicate_adr:{num}"); continue
        try:
            body=small(scoped(roots,refs[0])).decode("utf-8-sig")
            lines=[l.strip() for l in body.splitlines() if l.strip() and not l.lstrip().startswith(("#","<!--","---"))]
            substantive=any(nontrivial(l) for l in lines)
            adrinfo[num]={"file":refs[0],"body_present":substantive,"owner":{"0":"orchestrator","1":"coder","2":"coder2","3":"submission"}.get(num[0],"unknown")}
            if adrinfo[num]["owner"]=="unknown": global_issues.append(f"adr_outside_owner_range:{num}")
            if refs[0].startswith("ops:") != (num[0]=="3"): global_issues.append(f"adr_owner_root_mismatch:{num}")
            if not substantive: global_issues.append(f"adr_body_missing:{num}")
        except (UnicodeError,OSError,ValueError): global_issues.append(f"adr_unreadable:{num}")
    claims=defaultdict(list)
    roles={}
    for role,ref in ACKS.items():
        issues=[]; taskids=[]; aids=[]; cite_count=0
        try:
            ack=json.loads(small(scoped(roots,ref)))
            if not isinstance(ack,dict): raise ValueError()
            if ack.get("role")!=role: issues.append("role_mismatch")
            if not digest or ack.get("protocol_sha256")!=digest: issues.append("stale_or_missing_protocol_hash")
            if not nontrivial(ack.get("understood")): issues.append("understanding_statement_missing")
            taskids=ack.get("task_ids",[])
            if not list_strings(taskids) or not all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}",s) for s in taskids):
                issues.append("invalid_task_ids"); taskids=[]
            aids=ack.get("adr_ids",[])
            if not list_strings(aids) or not all(re.fullmatch(r"\d{4}",s) for s in aids):
                issues.append("invalid_adr_ids"); aids=[]
            for aid in aids:
                if aid not in adrinfo or not adrinfo[aid]["body_present"]: issues.append("missing_or_ambiguous_adr:"+aid)
            if not any(adrinfo.get(a,{}).get("owner")==role for a in aids): issues.append("owned_adr_not_acknowledged")
            try:
                t=datetime.fromisoformat(ack.get("recorded_at",""))
                if t.utcoffset()!=timedelta(hours=9): raise ValueError()
            except (ValueError,TypeError): issues.append("invalid_kst_time")
            ev=ack.get("evidence",[])
            if not list_strings(ev): issues.append("invalid_evidence_list")
            else:
                for index,e in enumerate(ev,1):
                    try:
                        if not evidence_exists(roots,e): issues.append(f"missing_evidence:{index}")
                        else: claims[e].append(role); cite_count+=1
                    except (ValueError,OSError): issues.append(f"unsafe_or_unreadable_evidence:{index}")
        except FileNotFoundError: issues.append("ack_missing")
        except (ValueError,UnicodeError,OSError): issues.append("ack_unreadable")
        roles[role]={"status":"INCOMPLETE" if issues else "ACK_DOCUMENTS_VERIFIED","issues":issues,
                     "task_ids":taskids,"adr_ids":aids,"evidence_files_present":cite_count}
    mapped={}; uncategorized=[]
    for f in sorted(set(hashes)|set(baseline)):
        if baseline.get(f)==hashes.get(f): continue
        delta="added" if f not in baseline else "removed" if f not in hashes else "modified"
        if f in claims: mapped[f]={"change":delta,"citing_roles":claims[f],"current_valid_acks":[r for r in claims[f] if not roles[r]["issues"]]}
        else: uncategorized.append({"file":f,"change":delta})
    try: confirmed=submission(roots)
    except (OSError,UnicodeError,ValueError): confirmed="RECEIPT_READ_ERROR"
    report={"protocol_sha256":digest,"global_issues":global_issues,"source_errors":sorted(set(problems)),
            "input_digest":sha(json.dumps(hashes,sort_keys=True).encode()),"roles":roles,"adrs":adrinfo,"changes_with_ack_evidence":mapped,
            "changes_without_ack_evidence":uncategorized,"observed_files":len(hashes),
            "submission":confirmed,"human_comprehension":"NOT_VERIFIED","technical_execution":"NOT_VERIFIED"}
    return report,hashes

def atomic(path,obj):
    tmp=path.with_name(path.name+f".{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)

def scoped_sample(roots, baseline, cache, scope_file):
    # V1 stored day-relative ops references. Map those keys at comparison time only.
    effective={}
    for ref,value in baseline.items():
        rel=ref.removeprefix("ops:")
        if ref.startswith("ops:") and (rel in OPS or rel.startswith(("adr/", "acks/", "logs/"))):
            ref=f"ops:{DAY}/{rel}"
        effective[ref]=value
    revisions=((scope_file,SCOPE_V2,"scope_v2_first_observed"),
               (scope_file.with_name("scope-v3.json"),OPS_ROOT_FILES,"scope_v3_first_observed"))
    scopes={}
    for path,_,key in revisions:
        scopes[key]=load_json(path) if path.exists() else None
        if scopes[key]: effective.update(scopes[key]["files"])
    report,hashes=inspect(roots,effective,cache)
    for path,allowed,key in revisions:
        entry=scopes[key]
        if entry is None and not report["source_errors"]:
            first={f:hashes[f] for f in sorted(allowed-effective.keys()) if f in hashes}
            entry={"first_checked_at":datetime.now(KST).isoformat(timespec="seconds"),"files":first}
            atomic(path,entry)
            report["changes_with_ack_evidence"]={f:d for f,d in report["changes_with_ack_evidence"].items() if f not in first}
            report["changes_without_ack_evidence"]=[x for x in report["changes_without_ack_evidence"] if x["file"] not in first]
        report[key]=sorted(entry["files"]) if entry else []
    return report,hashes

def load_json(path):
    return json.loads(path.read_text(encoding="utf-8"))

def locked(path):
    import msvcrt
    f=path.open("a+b")
    try:
        if f.seek(0,2)==0: f.write(b"L"); f.flush()
        f.seek(0); msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        return f
    except OSError:
        f.close(); return None

def run(watch, interval):
    state=HERE/"state"
    state.mkdir(exist_ok=True)
    watcher_lock=locked(state/"watch.lock") if watch else None
    if watch and not watcher_lock:
        print("ALREADY_WATCHING"); return 5
    cache={}
    try:
        if watch: atomic(state/"watch.json",{"pid":os.getpid(),"started_at":datetime.now(KST).isoformat(timespec="seconds")})
        while True:
            lock=None
            for _ in range(50):
                lock=locked(state/"sample.lock")
                if lock: break
                time.sleep(.2)
            if not lock:
                if watch: time.sleep(interval); continue
                print("Another audit sample is running"); return 5
            try:
                basefile=state/"baseline.json"
                baseline=load_json(basefile) if basefile.exists() else {}
                report,hashes=scoped_sample(ROOTS,baseline,cache,state/"scope-v2.json")
                if not basefile.exists() and not report["source_errors"]:
                    baseline=hashes
                    atomic(basefile,baseline)
                    report["changes_with_ack_evidence"]={}
                    report["changes_without_ack_evidence"]=[]
                stamp=datetime.now(KST)
                reason="submission" if report["submission"]=="RECORDED_HUMAN_CONFIRMATION" else "deadline" if stamp>=DEADLINE else None
                report["stop_reason"]=reason
                signature=sha(json.dumps(report,sort_keys=True).encode())
                latest=state/"latest.json"
                previous=load_json(latest).get("signature") if latest.exists() else None
                if previous!=signature:
                    report.update({"signature":signature,"observed_at":stamp.isoformat(timespec="seconds")})
                    atomic(latest,report)
                    with (state/"events.jsonl").open("a",encoding="utf-8") as f:
                        event={"time":report["observed_at"],"roles":{r:i["status"] for r,i in report["roles"].items()},
                               "unmapped":len(report["changes_without_ack_evidence"]),
                               "input_digest":report["input_digest"],"submission":report["submission"],"stop_reason":reason}
                        f.write(json.dumps(event,ensure_ascii=False)+"\n")
                print(stamp.isoformat(timespec="seconds"),",".join(f"{r}={v['status']}" for r,v in report["roles"].items()),
                      f"unmapped={len(report['changes_without_ack_evidence'])}",report["submission"],reason or "",
                      flush=True) if (not watch or previous!=signature) else None
            finally: lock.close()
            if not watch or reason: break
            left=(DEADLINE-datetime.now(KST)).total_seconds()
            time.sleep(max(0,min(interval,left)))
        return 0 if not report["global_issues"] and not report["source_errors"] and all(not r["issues"] for r in report["roles"].values()) else 3
    finally:
        if watcher_lock: watcher_lock.close()

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--once",action="store_true")
    modes.add_argument("--watch",action="store_true")
    parser.add_argument("--interval",type=int,default=30,choices=range(5,301),metavar="5..300")
    a=parser.parse_args()
    try: sys.exit(run(a.watch,a.interval))
    except (OSError,ValueError) as e:
        print(f"Audit could not finish ({type(e).__name__}); verify WSL availability and Windows audit state.")
        sys.exit(2)
