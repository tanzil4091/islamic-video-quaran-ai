"""Daily reel autopilot: make and post up to N new reels a day to the Facebook Page.

    python daily_post.py               # post what is left of today's quota, then exit
    python daily_post.py --dry-run     # show what it would make, post nothing
    python daily_post.py --extra 30    # post 30 extra reels right now, on top of the usual
                                       # 10 at 6 PM (the extras do not use up today's quota)

Run by the LaunchAgent com.tanzilansari.dailyreels (see install_daily.sh) at login, every
30 minutes, and at 5:45 PM / 6:00 PM. Posting starts at START_HOUR (6 PM); at 5:45 PM it
shows a reminder to keep the laptop open. Each run:
  * counts the reels already posted today (all topics) and stops at PER_DAY;
  * takes the next not-yet-posted ayahs from the topic queue below, in order;
  * renders, posts (5 min apart) and records each one, so a run that is cut short by
    sleep or shutdown simply continues next time without duplicates;
  * holds a lock so two runs never overlap.
"""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

ROOT = Path(__file__).parent
sys.path.insert(0, str(ROOT))
os.environ["PATH"] = f"{ROOT / '.venv' / 'bin'}:{os.environ.get('PATH', '/usr/bin:/bin')}"

PER_DAY = 10
GAP_MINUTES = 5
START_HOUR = 18                                 # posting window opens at 6:00 PM
REMIND_AT = (17, 45)                            # reminder to keep the laptop open
TOPIC_QUEUE = ["topics/patience.json"]          # worked through in order; add new topics here
LOG = ROOT / "logs" / "daily.log"


def log(msg: str) -> None:
    LOG.parent.mkdir(exist_ok=True)
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
    print(line, flush=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def notify(msg: str) -> None:
    subprocess.run(["osascript", "-e", f'display notification "{msg}" with title "Tanzil Ansari reels"'
                    ' sound name "Glass"'], capture_output=True)


def once_today(name: str) -> bool:
    """True the first time it is called today for this name (marker file in logs/)."""
    mark = ROOT / "logs" / f".{name}-{date.today().isoformat()}"
    if mark.exists():
        return False
    for old in (ROOT / "logs").glob(f".{name}-*"):
        old.unlink()
    mark.touch()
    return True


def posted_today() -> int:
    today = date.today().isoformat()
    n = 0
    for f in (ROOT / "output").glob("*/posted.json"):
        data = json.loads(f.read_text(encoding="utf-8"))
        recs = [data] if "facebook" in data else data.values()
        n += sum(1 for r in recs if isinstance(r, dict)
                 and str(r.get("facebook", {}).get("at", "")).startswith(today))
    return n


def extra_file():
    return ROOT / "logs" / f"extra-{date.today().isoformat()}.txt"


def extra_today() -> int:
    f = extra_file()
    return int(f.read_text().strip() or 0) if f.exists() else 0


def online() -> bool:
    import requests
    try:
        requests.get("https://graph.facebook.com", timeout=10)
        return True
    except requests.RequestException:
        return False


def next_topic():
    """First topic in the queue that still has ayahs not yet posted -> (path, refs left, total)."""
    import make_surah_reel as m
    done = m.posted_refs()
    for rel in TOPIC_QUEUE:
        path = ROOT / rel
        specs = m.topic_specs(path, None)
        left = [s["ref_key"] for s in specs if not any(r in done for r in s["refs"])]
        if left:
            return path, left, len(specs)
    return None, [], 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--extra", type=int, default=0, help="post this many extra reels now, outside the schedule")
    a = ap.parse_args()

    LOG.parent.mkdir(exist_ok=True)
    lock = open(ROOT / "logs" / "daily.lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        return 0                                     # another run is still working

    if a.extra > 0 and not a.dry_run:
        extra_file().write_text(str(extra_today() + a.extra))
        log(f"extra run requested: {a.extra} reel(s) now, on top of today's {PER_DAY}")
    quota = PER_DAY + extra_today()
    need = quota - posted_today()
    if a.extra > 0:
        need = min(need, a.extra)
    if need <= 0:
        return 0                                     # today's quota is done; stay quiet
    now = time.localtime()
    if now.tm_hour < START_HOUR and not a.dry_run and a.extra <= 0:
        if (now.tm_hour, now.tm_min) >= REMIND_AT and once_today("reminded"):
            notify("Reels start posting at 6:00 PM. Please keep your laptop open and online for about 1 hour.")
            log("reminder shown: keep the laptop open from 6:00 PM")
        return 0                                     # not yet 6 PM
    path, left, total = next_topic()
    if not path:
        log("every topic in the queue is finished; add a new topic to TOPIC_QUEUE")
        notify("All topics are posted. Add the next topic.")
        return 0
    batch = left[:need]
    log(f"{need} reel(s) left today; {path.name}: {len(left)} ayahs left, making {', '.join(batch)}")
    if a.dry_run:
        return 0
    if not online():
        log("offline; will try again on the next run")
        return 0

    if once_today("started"):
        notify(f"Posting {need} reel(s) now, about 5 min apart. Keep the laptop open until done.")
    # caffeinate keeps the Mac from idle-sleeping mid-upload (closing the lid still sleeps it)
    cmd = ["/usr/bin/caffeinate", "-im", sys.executable, "-u", str(ROOT / "make_surah_reel.py"), "--topic", str(path),
           "--only", *batch, "--part-total", str(total), "--post", "--gap-minutes", str(GAP_MINUTES)]
    with LOG.open("a", encoding="utf-8") as f:
        code = subprocess.run(cmd, cwd=ROOT, stdout=f, stderr=subprocess.STDOUT).returncode
    total_today = posted_today()
    log(f"run finished (exit {code}); posted today: {total_today}/{quota}")
    if a.extra > 0:
        notify(f"Extra reels done ({total_today} posted today). The usual {PER_DAY} still post at 6 PM.")
    elif total_today >= quota:
        notify(f"Today's {PER_DAY} reels are posted.")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
