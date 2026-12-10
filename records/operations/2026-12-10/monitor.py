"""Local read-only source audit. See HANDOFF.md for operation."""
import fcntl
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
from datetime import datetime
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
SOURCE = Path.home() / "autorag-hackathon"
KST = ZoneInfo("Asia/Seoul")
DEADLINE = datetime(2026, 12, 10, 17, 40, tzinfo=KST)
STAGES = {
    "14:45": "Core Development", "15:30": "Integration",
    "16:10": "QA & Documentation", "16:40": "Scope Lock",
    "17:00": "Feature Freeze", "17:10": "Demo Recording",
    "17:25": "Submission Gate", "17:30": "Submission target / buffer",
}


def stamp(epoch):
    return datetime.fromtimestamp(epoch, KST).isoformat(timespec="seconds")


def git(*args):
    try:
        result = subprocess.run(
            ["git", "-C", SOURCE, *args], capture_output=True, text=True,
            timeout=5, env={**os.environ, "GIT_OPTIONAL_LOCKS": "0"},
        )
        return result.stdout.strip() if result.returncode == 0 else "UNKNOWN"
    except (OSError, subprocess.TimeoutExpired):
        return "UNKNOWN"


def record(filename, entry):
    with (ROOT / filename).open("a", encoding="utf8") as handle:
        handle.write(json.dumps(entry, ensure_ascii=False) + "\n")


def stop_reason(now, receipt):
    if receipt:
        return "verified_submission"
    if now >= DEADLINE.timestamp():
        return "working_deadline"
    return None


def main():
    with (ROOT / "logs/monitor.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        deadline = DEADLINE.timestamp()
        next_tick = time.time()
        trigger = ROOT / "logs/check.now"
        receipt = ROOT / "logs/submission.verified"
        reason = "startup"
        previous_stage = None
        while True:
            now = time.time()
            clock = stamp(now)[11:16]
            stage = "Scope confirmation and operations setup"
            for start, label in STAGES.items():
                if clock >= start:
                    stage = label
            stop = stop_reason(now, receipt.is_file())
            requested = trigger.exists()
            if not (stop or requested or now >= next_tick or stage != previous_stage):
                time.sleep(max(0, min(1, next_tick - now, deadline - now)))
                continue
            if requested:
                trigger.unlink(missing_ok=True)
                reason = "handoff"
            elif previous_stage is not None and stage != previous_stage:
                reason = "milestone"
            if now >= next_tick:
                next_tick += 300 * (int((now - next_tick) // 300) + 1)
            tracked = git("status", "--porcelain", "--untracked-files=normal")
            memory = Path("/proc/meminfo").read_text().splitlines()
            resource = {
                "time": stamp(now), "cpu_load_1m": os.getloadavg()[0],
                "ram_available_kib": int(next(line.split()[1] for line in memory
                                             if line.startswith("MemAvailable:"))),
                "disk_free_bytes": shutil.disk_usage(ROOT).free,
                "gpu": "UNKNOWN", "qwen_usage_cost": "UNKNOWN",
                "codex_account_usage": "UNKNOWN",
            }
            record("RESOURCE_USAGE.jsonl", resource)
            upcoming = [DEADLINE.replace(hour=int(t[:2]), minute=int(t[3:])).timestamp()
                        for t in STAGES if t > clock]
            state = {
                "project": "RiskGraph", "time": stamp(now),
                "remaining_seconds": max(0, int(deadline - now)),
                "working_deadline": DEADLINE.isoformat(), "milestone": stage,
                "trigger": reason, "monitor_pid": os.getpid(), "stop_reason": stop,
                "next_periodic_check": None if stop else stamp(min(next_tick, deadline)),
                "next_planned_check": None if stop else stamp(min(next_tick, deadline, *upcoming)),
                "source": {"branch": git("symbolic-ref", "--short", "HEAD"),
                           "head": git("rev-parse", "--short", "HEAD"),
                           "worktree_entries": "UNKNOWN" if tracked == "UNKNOWN"
                           else len(tracked.splitlines())},
                "critical_path": "Core E2E → live API proof → README and video → gate → receipt",
                "submission": "VERIFIED" if stop == "verified_submission" else "HOLD",
                "evidence_registers": ["SUBMISSION_CHECKLIST.md", "SCORING_RUBRIC.yaml",
                                       "RELEASE_GATE.md", "HANDOFF.md"],
                "next_action": "Check handoff and verify release evidence",
            }
            record("logs/checks.jsonl", state)
            temporary = ROOT / "logs/status.tmp"
            temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n")
            temporary.replace(ROOT / "STATUS.json")
            if stop:
                return
            previous_stage, reason = stage, "periodic"


if __name__ == "__main__":
    assert stop_reason(DEADLINE.timestamp() - 1, False) is None
    assert stop_reason(DEADLINE.timestamp(), False) == "working_deadline"
    assert stop_reason(DEADLINE.timestamp() - 1, True) == "verified_submission"
    main()
