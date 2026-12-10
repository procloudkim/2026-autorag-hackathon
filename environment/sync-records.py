#!/usr/bin/env python3
"""Synchronize reviewed team records on WSL. Git and form submission are external."""
import argparse
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

KST = dt.timezone(dt.timedelta(hours=9))
DAY = "2026-12-10"
DEADLINE = dt.datetime(2026, 12, 10, 17, 40, tzinfo=KST)
PROJECT = Path(__file__).resolve().parents[1]
OPERATIONS = PROJECT.parent / "autorag-hackathon-output"
WINDOWS = Path("/mnt/d/KLab/2026-Hackathon/2026-autorag-해커톤")
MAX_FILE = 2 * 1024 * 1024
PERSONAL = re.compile(r"(?i)\b[\w.+-]+@[a-z0-9.-]+\.[a-z]{2,}\b|(?<!\d)01[016789][- .]?\d{3,4}[- .]?\d{4}(?!\d)")
SESSION = re.compile(r"(?i)\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b")
PRIVATE_LINK = re.compile(r"https?://(?:chatgpt\.com/(?:share|c)/|forms\.gle/|docs\.google\.com/forms/|discord\.gg/|discord\.com/invite/|drive\.google\.com/|[^\s/]+\.maas\.aliyuncs\.com/?)[^\s)\]>]*",re.I)
SECRET = re.compile(r"(?i)(?:\b(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-)[A-Za-z0-9_./=-]{14,}|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\bBearer\s+[A-Z0-9+/._=-]{12,}|-----BEGIN [A-Z ]*PRIVATE KEY-----)")
ASSIGNED = re.compile(r"(?im)^(?P<key>\s*[-*]?\s*(?:QWEN_API_KEY|DASHSCOPE_API_KEY|OPENAI_API_KEY|secret_access_key|credential|access_token|api_key|password)\s*[:=])\s*[^\r\n]+")
AUTH_URL = re.compile(r"(?i)https?://[^\s/]+:[^\s/@]+@[^\s)>]+|https?://[^\s)>]*[?&](?:token|api[_-]?key|credential|signature|access[_-]?key)=[^\s)>]+")
USER_FIELDS = re.compile(r"(?i)^\s*(?:\|\s*|[-*]\s*)?(?:대표자\s*(?:실명|성명|이름)|성명|계정\s*(?:이메일|ID)|제출\s*계정|이메일|연락처|전화번호|full name|email|phone number)\s*[:|]")
OPS_DOCS = ("DEMO_SCRIPT.md","SCORING_RUBRIC.yaml","SUBMISSION_CHECKLIST.md","PORTFOLIO_EVIDENCE.md","MASTER_SCHEDULE.md","RISK_REGISTER.md","HANDOFF.md","OFFICIAL_RULES.md","RELEASE_GATE.md","TASKS.yaml","FORM_DRAFT.md")
PREP = ("2026-12-10-후보별-공개원문-조사.md","2026-12-10-해커톤-아이디어와-워크플로-논의.md","2026-12-10-본선-규정과-WSL-Codex.md")
MANUAL = "공식 제출 폼은 사용자가 직접 제출합니다. 개발자와 기록 동기화 도구는 로컬 초안 및 증거를 준비합니다."
def clean(text):
    if re.search(r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----", text): raise ValueError("private key block")
    text=ASSIGNED.sub(r"\g<key> [private value omitted]",text)
    text=AUTH_URL.sub("[private link omitted]",text)
    text=PRIVATE_LINK.sub("[private link omitted]",text)
    text=SESSION.sub("[private session reference omitted]",text)
    text=PERSONAL.sub("[private contact omitted]",text)
    text=SECRET.sub("[private value omitted]",text)
    return text

def checked(root, relative):
    rel=Path(relative)
    if rel.is_absolute() or not rel.parts or any(x in {"", ".", ".."} for x in rel.parts):
        raise ValueError("invalid relative path")
    p=root
    if root.is_symlink(): raise ValueError("unsafe root")
    for part in rel.parts:
        p=p/part
        if p.is_symlink(): raise ValueError("link excluded")
    return p

def read_text(path):
    with path.open("rb") as f: b=f.read(MAX_FILE+1)
    if len(b)>MAX_FILE or b"\0" in b: raise ValueError("oversize or binary")
    return b.decode("utf-8-sig")

def replace_file(path, data, mode=0o644):
    if path.exists() and path.read_bytes()==data: return False
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,n=tempfile.mkstemp(prefix=".record-sync-",dir=path.parent)
    try:
        with os.fdopen(fd,"wb") as f:
            os.fchmod(f.fileno(),mode)
            f.write(data)
        os.replace(n,path)
    finally:
        Path(n).unlink(missing_ok=True)
    return True

def group_files(root, rel, pattern):
    directory=checked(root,rel)
    if not directory.is_dir(): return []
    return [str(Path(rel)/p.name) for p in sorted(directory.iterdir()) if re.fullmatch(pattern,p.name)]

def safe_form(text):
    return "\n".join(l for l in text.splitlines() if not USER_FIELDS.match(l))+"\n\n"+MANUAL+"\n"

def count_lines(path):
    if not path.is_file(): return 0
    with path.open("rb") as f: return sum(1 for _ in f)

def synchronize(project,ops,win):
    changed=[]; blocked=[]
    def publish(relative,t,mode=0o644):
        dst=checked(project,"records/"+relative)
        if replace_file(dst,t.encode("utf-8"),mode): changed.append("records/"+relative)
    def copy(root,relative,destination,code=False):
        try:
            path=checked(root,relative)
            if not path.is_file(): return
            original=read_text(path)
            text=clean(original)
            if code and text!=original: raise ValueError("sensitive code held")
            if destination.endswith(".md"):
                text=text.replace("/mnt/d/KLab/2026-Hackathon/2026-autorag-해커톤","<Windows project>").replace("/home/k/","~/")
                if destination.endswith("/FORM_DRAFT.md"): text=safe_form(text)
            publish(destination,text,0o755 if code and os.access(path,os.X_OK) else 0o644)
        except (OSError,ValueError): blocked.append(destination)
    control=".scratch/control"
    for f in group_files(project,control,r"(?:task|result|riskgraph-cli-plan|context-applied|env-observer|(?:dev|impl|plan|ready|env|handoff|report|build|ticket)-[\w.-]+)\.md"):
        copy(project,f,"control/"+Path(f).name)
    for role in ("orchestrator","coder","coder2"):
        copy(project,f"{control}/acks/{role}.json",f"control/acks/{role}.json")
    for s,d in (("AGENTS.md","AGENTS.md"),("docs/implementation-readiness.md","docs/implementation-readiness.md"),(".scratch/submission/status.md","submission-env-status.md")):
        copy(ops,s,"operations/"+d)
    for n in (*OPS_DOCS,"monitor.py","acks/submission.json"):
        copy(ops,f"{DAY}/{n}",f"operations/{DAY}/{n}",code=n=="monitor.py")
    for n in group_files(ops,f"{DAY}/adr",r"3\d{3}-[\w.-]+\.md"):
        copy(ops,n,"operations/"+n)
    copy(ops,DAY+"/video/creative-references.md","operations/"+DAY+"/video/creative-references.md")
    verification=DAY+"/video/windows-api-verification.json"
    try:
        src=checked(ops,verification)
        if src.is_file():
            raw=json.loads(read_text(src)); rows=[]
            for item in raw["results"]:
                row={key:item[key] for key in ("company","cutoff","http","cards","paths","autorag","graph","qwen","latency_seconds") if key in item}
                if not isinstance(row.get("company"),str) or row["company"] not in {"신라젠","태영건설","영풍제지","대양금속","영풍제지·대양금속"}: raise ValueError("company")
                for key in ("http","cards","paths","latency_seconds"):
                    if key in row and (isinstance(row[key],bool) or not isinstance(row[key],(float,int))): raise ValueError("numeric field")
                for key in ("cutoff","autorag","graph","qwen"):
                    if key in row and row[key] is not None:
                        if not isinstance(row[key],str) or len(row[key])>100 or clean(row[key])!=row[key]: raise ValueError("invalid status")
                rows.append(row)
            date=raw.get("observed_date_kst"); minute=raw.get("observed_minute_kst")
            if not isinstance(date,str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}",date) or not isinstance(minute,str) or not re.fullmatch(r"\d{2}:\d{2}(?::\d{2})?",minute): raise ValueError("timestamp")
            safe={"observed_date_kst":date,"observed_minute_kst":minute,"caller":"Windows observer","results":rows}
            publish("operations/"+verification,json.dumps(safe,ensure_ascii=False,indent=2)+"\n")
    except (KeyError,TypeError,OSError,ValueError): blocked.append("operations/"+verification)
    for n in PREP: copy(win,"docs/"+n,"preparation/"+n)
    copy(project,"research/public-sources-20261210/sources.tsv","preparation/public-candidate-sources.tsv")
    for n in ("audit.py","test_audit.py","README.md","ADR.md"):
        copy(win,".scratch/windows-audit/"+n,"windows-audit/"+n,code=n.endswith(".py"))
    summary=checked(project,"records/README.md")
    if summary.is_file():
        v=read_text(summary)
        if MANUAL not in v: publish("README.md",v.rstrip()+"\n\n"+MANUAL+"\n")
    try:
        status=json.loads(read_text(checked(ops,DAY+"/STATUS.json")))
        dest=f"operations/{DAY}/progress-summary.json"
        target=checked(project,"records/"+dest)
        prev=json.loads(read_text(target)) if target.is_file() else {}
        public={k:clean(v) if isinstance(v,str) else None for k,v in {"operational_milestone":status.get("milestone"),"submission":status.get("submission")}.items()}
        if changed or any(prev.get(k)!=v for k,v in public.items()):
            public.update(snapshot_kst=dt.datetime.now(KST).isoformat(timespec="seconds"),
                          operational_observations=count_lines(checked(ops,DAY+"/logs/checks.jsonl")),
                          resource_observations=count_lines(checked(ops,DAY+"/RESOURCE_USAGE.jsonl")),
                          note="Counts only. The user personally submits the official form.")
            publish(dest,json.dumps(public,ensure_ascii=False,indent=2)+"\n")
    except (OSError,ValueError): blocked.append("operations/progress-summary")
    try:
        source=".scratch/windows-audit/"
        v=json.loads(read_text(checked(win,source+"scope-verification.json")))
        live=json.loads(read_text(checked(win,source+"state/latest.json")))
        dest="windows-audit/evidence.json"; path=checked(project,"records/"+dest)
        prev=json.loads(read_text(path)) if path.is_file() else {}
        vals={"tests_passed":int(v["windows_tests_passed"]),"old_baseline_preserved":bool(v["original_baseline_preserved"]),
              "old_events_preserved":bool(v["pre_upgrade_event_bytes_preserved"]),"documents_observed":int(live["observed_files"]),
              "acknowledgements":{r:clean(live["roles"][r]["status"]) for r in ("orchestrator","coder","coder2","submission")},
              "technical_execution":clean(live["technical_execution"]),"submission":clean(live["submission"])}
        if any(prev.get(k)!=val for k,val in vals.items()):
            vals["snapshot_kst"]=live.get("observed_at")
            publish(dest,json.dumps(vals,ensure_ascii=False,indent=2)+"\n")
    except (KeyError,OSError,ValueError):blocked.append("windows-audit/evidence")
    return changed,blocked

def run(watch):
    sync_state=PROJECT/".scratch"/"records-sync"
    sync_state.mkdir(parents=True,exist_ok=True)
    with (sync_state/"process.lock").open("a+b") as lock:
        try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError: print("records watcher is active"); return 5
        previous=None
        while True:
            now=dt.datetime.now(KST)
            try:
                changes,blocked=synchronize(PROJECT,OPERATIONS,WINDOWS)
                state={"blocked_inputs":blocked,"latest_updated_count":len(changes),"publication":"delegated_to_git_publisher"}
            except (OSError,ValueError,KeyError):
                changes=[];blocked=["source unavailable"];state={"blocked_inputs":blocked,"latest_updated_count":0}
            if changes or previous!=blocked:
                state.update(observed_at=now.isoformat(timespec="seconds"),pid=os.getpid(),files=changes)
                replace_file(sync_state/"status.json",(json.dumps(state,ensure_ascii=False,indent=2)+"\n").encode(),0o600)
                print(state["observed_at"],"updated",len(changes),"held",len(blocked),flush=True)
            previous=blocked
            if not watch or now>=DEADLINE: return 3 if blocked else 0
            time.sleep(min(25,max(0,(DEADLINE-dt.datetime.now(KST)).total_seconds())))

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--watch",action="store_true")
    sys.exit(run(p.parse_args().watch))
