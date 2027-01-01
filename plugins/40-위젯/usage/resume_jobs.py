# -*- coding: utf-8 -*-
"""한도에 걸려 끊긴 안티그래비티·코덱스 작업을 찾고, 예약한 것만 채워진 뒤 알리거나 한 번 잇는다.

  python resume_jobs.py tick            목록 새로 만들기 + 때가 된 예약 하나 시작
  python resume_jobs.py reserve <번호>   예약        cancel / hide <번호>
  python resume_jobs.py run <번호>       (안에서만 씀) 실제로 이어 하기

안티그래비티 앱의 대화는 읽기만 한다 — 채워지면 알려 주고, 잇는 것은 사람이 앱에서 한다.
명령으로 맡긴 일(agy · codex)은 예약한 것만 스스로 잇는다.
상태는 %LOCALAPPDATA%\\SchoolAIUsage\\resume 에만 둔다(대화 내용은 제목만). 밖으로 보내지 않는다.
"""
import contextlib, datetime as dt, glob, json, msvcrt, os, re, shutil, sqlite3, subprocess, sys, time
from pathlib import Path

HERE = Path(os.environ["LOCALAPPDATA"])/"SchoolAIUsage"/"resume"
HERE.mkdir(parents=True, exist_ok=True)
HOME = Path(os.environ["USERPROFILE"])
STATE, VIEW, LOG, OUT = HERE/"state.json", HERE/"view.json", HERE/"log.txt", HERE/"결과"
AGY, AGY_DIR = HOME/".gemini/bin/agy.exe", HOME/".gemini/antigravity-cli"
APP_DIR = HOME/".gemini/antigravity"
CODEX_HOME = HOME/".codex"
DAYS, MARGIN, MAX_TRIES = 3, 120, 3          # 며칠 안 작업까지 · 채워진 뒤 여유(초) · 다시 시도 횟수
RUN_LIMIT = 3*3600                            # 한 작업은 3시간까지
ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}\Z")
NOWIN = subprocess.CREATE_NO_WINDOW
PROMPT = """사용량 한도 때문에 중간에 끊겼던 작업이다. 내 마지막 요청을 끊긴 곳부터 이어서 끝까지 해라.
- 이미 끝낸 일(올린 글, 고친 파일)은 먼저 확인하고 되풀이하지 마라.
- 지금은 사람이 보고 있지 않다. 묻지 말고 원래 요청 범위 안에서만 해라. 원래 요청에 없던 커밋·푸시·삭제·메시지 보내기는 하지 마라.
- 나이스·에듀파인 저장·상신·결재, 구매·결제, 카카오톡·메일 보내기는 원래 요청에 있었더라도 하지 말고 «남은 일» 에 적어라.
- 크롬 조작처럼 지금 쓸 수 없는 것이 필요하면, 할 수 있는 데까지만 하고 무엇이 남았는지 적어라.
- 마지막 답에 «한 일 / 남은 일» 을 한국어로 짧게 적어라.
"""

def log(text):
    try:
        if LOG.exists() and LOG.stat().st_size > 200_000: LOG.write_text("", "utf-8")
        with LOG.open("a", encoding="utf-8") as f: f.write(f"{dt.datetime.now():%m-%d %H:%M:%S} {text}\n")
    except OSError: pass

@contextlib.contextmanager
def locked():
    with open(HERE/"state.lock", "a+") as f:
        for _ in range(100):
            try: f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1); break
            except OSError: time.sleep(0.1)
        else: raise RuntimeError("잠금 대기 초과")
        try: yield
        finally: f.seek(0); msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)

def load():
    try: return json.loads(STATE.read_text("utf-8"))
    except (OSError, ValueError): return {}

def save(path, value):
    tmp = path.with_suffix(".tmp"); tmp.write_text(json.dumps(value, ensure_ascii=False, indent=1), "utf-8")
    for _ in range(20):
        try: os.replace(tmp, path); return
        except PermissionError: time.sleep(0.05)
    raise PermissionError(path)

def epoch(iso):                               # 파이썬 3.10 은 Z 와 일곱 자리 소수를 못 읽는다
    return dt.datetime.fromisoformat(re.sub(r"\.\d+", "", iso).replace("Z", "+00:00")).timestamp()

def short(text, n=60):
    text = re.sub(r"\s+", " ", re.sub(r"^/plan\s+", "", text or "")).strip()
    return text if len(text) <= n else text[:n]+"…"

# ── 코덱스 ────────────────────────────────────────────
def tail_events(path, size):
    with open(path, "rb") as f:
        total = f.seek(0, 2); f.seek(max(0, total-size)); data = f.read()
    lines = data.split(b"\n")
    if total > size: lines = lines[1:]
    for line in lines:
        try: yield json.loads(line)
        except ValueError: continue

def codex_last(path):
    """마지막 턴이 한도로 끝났으면 {ended, due, model, effort}, 아니면 None"""
    for size in (1 << 20, 1 << 24):
        end, reset, ctx, seen = None, 0, {}, False
        for o in tail_events(path, size):
            p = o.get("payload") or {}; kind = p.get("type")
            if o.get("type") == "turn_context": ctx = p
            elif kind == "task_started": end, seen = None, True
            elif kind in ("task_complete", "turn_aborted"):
                seen = True
                err = p.get("error") or {}
                hit = kind == "task_complete" and err.get("codex_error_info") == "usage_limit_exceeded"
                end = epoch(o["timestamp"]) if hit else None
            elif kind == "token_count":
                r = p.get("rate_limits") or {}
                if r.get("limit_id") == "codex":
                    win = [w for w in (r.get("primary"), r.get("secondary")) if w and w.get("resets_at")]
                    full = [w["resets_at"] for w in win if (w.get("used_percent") or 0) >= 99.5]
                    reset = max(full) if full else (win[0]["resets_at"] if win else reset)
        if seen and (end is None or ctx): break
    if not seen or end is None: return None
    return {"ended": end, "due": reset, "model": ctx.get("model"), "effort": ctx.get("effort")}

def codex_scan():
    names = {}
    with contextlib.suppress(OSError):
        for line in (CODEX_HOME/"session_index.jsonl").open(encoding="utf-8"):
            with contextlib.suppress(ValueError, KeyError):
                o = json.loads(line); names[o["id"]] = o["thread_name"]
    for path in glob.glob(str(CODEX_HOME/"sessions/*/*/*/rollout-*.jsonl")):
        try:
            if time.time()-os.path.getmtime(path) > DAYS*86400: continue
            with open(path, encoding="utf-8") as f: meta = json.loads(f.readline())["payload"]
            if not isinstance(meta.get("source"), str): continue      # 안에서 부른 보조 작업은 뺀다
            last = codex_last(path)
            if not last or not ID.match(meta["id"]): continue
            yield dict(last, id=meta["id"], tool="codex", cwd=meta.get("cwd"), title=short(names.get(meta["id"]) or "이름 없는 작업"),
                       auto=True)
        except (OSError, ValueError, KeyError) as e: log(f"코덱스 기록 건너뜀 {type(e).__name__}")

# ── 안티(agy) ─────────────────────────────────────────
def agy_scan():
    found = {}
    for path in sorted(glob.glob(str(AGY_DIR/"log/cli-*.log"))):
        try:
            if time.time()-os.path.getmtime(path) > DAYS*86400: continue
            text = open(path, encoding="utf-8", errors="replace").read()
            conv = re.search(r"Print mode: conversation=([0-9a-f-]{36})", text)
            if not conv or not ID.match(conv[1]): continue
            hit = re.search(r"^E\d{4} (\d\d:\d\d:\d\d).*?Print mode: run ended with error.*?quota reached.*?Resets in (?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", text, re.M)
            if not hit: found.pop(conv[1], None); continue            # 뒤에 다시 이어져 잘 끝났다
            ended = os.path.getmtime(path)
            left = sum(int(hit[i] or 0)*m for i, m in ((2, 3600), (3, 60), (4, 1)))
            model = re.search(r'Print mode: starting \(.*?model="([^"]*)"', text)
            mode = re.search(r"applying agent mode ([a-z-]+)", text)
            cwd = re.search(r"Initializing CLI store manager for workspace (.+)", text)
            found[conv[1]] = dict(id=conv[1], tool="agy", ended=ended, due=ended+left, auto=True, title="안티 작업",
                                  model=model and model[1], mode=mode[1] if mode else "plan", cwd=cwd and cwd[1].strip())
        except OSError: continue
    if found:
        with contextlib.suppress(sqlite3.Error):
            db = sqlite3.connect(f"file:{(AGY_DIR/'conversation_summaries.db').as_posix()}?mode=ro", uri=True, timeout=2)
            for key, title, preview in db.execute("select conversation_id,title,preview from conversation_summaries"):
                if key in found: found[key]["title"] = short(title or preview) or "안티 작업"
            db.close()
    return found.values()

# ── 안티그래비티 앱 (읽기만) ──────────────────────────
RESET = re.compile(rb"quota reached.{0,200}?Resets in (?:(\d+)h)?(?:(\d+)m)?(?:(\d+)s)?", re.S)

def step_time(meta, upto):
    """단계 정보 맨 앞의 시각(초). 못 읽으면 None"""
    for m in re.finditer(rb"\x08([\x80-\xff]{4}[\x01-\x0f])", (meta or b"")[:64]):
        value = sum((b & 127) << 7*i for i, b in enumerate(m[1]))
        if upto-7*86400 < value <= upto+120: return value
    return None

def app_last(path, modified):
    """대화가 한도 오류로 끝났으면 (멈춘 시각, 채워지는 시각)"""
    with contextlib.closing(sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=2)) as db:
        rows = db.execute("select step_type,step_payload,metadata from steps order by idx desc limit 6").fetchall()
    if not rows or rows[0][0] != 17: return None                       # 17 = 오류로 멈춤. 아니면 이어졌거나 끝난 대화
    for kind, payload, meta in rows:
        hit = kind == 17 and RESET.search(payload or b"")
        if hit:
            ended = step_time(meta, modified) or modified
            return ended, ended+sum(int(hit[i] or 0)*m for i, m in ((1, 3600), (2, 60), (3, 1)))
    return None

def app_scan():
    base = APP_DIR/"conversation_summaries.db"
    if not base.exists(): return
    since = dt.datetime.fromtimestamp(time.time()-DAYS*86400, dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    try:
        with contextlib.closing(sqlite3.connect(f"file:{base.as_posix()}?mode=ro", uri=True, timeout=2)) as db:
            rows = db.execute("select conversation_id,title,preview,last_modified_time from conversation_summaries "
                              "where source='' and parent_conversation_id='' and last_modified_time>? order by last_modified_time desc limit 40", (since,)).fetchall()
    except sqlite3.Error as e: log(f"앱 목록 못 읽음 {type(e).__name__}"); return
    for key, title, preview, modified in rows:
        try:
            path = APP_DIR/"conversations"/f"{key}.db"
            hit = ID.match(key) and path.exists() and app_last(path, epoch(modified))
            if hit: yield dict(id=key, tool="app", ended=hit[0], due=hit[1], auto=False, title=short(title or preview) or "안티그래비티 대화")
        except (sqlite3.Error, OSError, ValueError) as e: log(f"앱 대화 건너뜀 {type(e).__name__}")

def agy_wait(model):
    """지금 로그인된 계정에 남은 양이 있으면 0, 없으면 채워지는 시각"""
    r = subprocess.run([str(AGY), "usage", "--json"], capture_output=True, timeout=60, creationflags=NOWIN)
    groups = json.loads(r.stdout)["command"]["data"]["groups"]
    prefix = "3p-" if (model or "").startswith(("claude", "gpt")) else "gemini-"
    waits = [epoch(b["reset_time"]) for g in groups for b in g["buckets"]
             if b["id"].startswith(prefix) and b.get("remaining_fraction", 0) < 0.05 and b.get("reset_time")]
    return max(waits, default=0)

# ── 예약과 실행 ───────────────────────────────────────
def scan():
    tasks = {t["id"]: t for t in [*codex_scan(), *agy_scan(), *app_scan()]}
    known = max((t["due"] for t in tasks.values() if t["tool"] == "codex"), default=0)
    for t in tasks.values():                                          # 채워지는 시각이 안 적힌 것은 같은 계정의 다른 기록을 따른다
        if not t["due"]: t["due"] = known if known > t["ended"] else t["ended"]+5*3600
    return tasks

def alive(pid):
    r = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}", "/NH"], capture_output=True, creationflags=NOWIN)
    return b"python" in r.stdout.lower()

def publish(state):
    rows = [dict({k: v for k, v in t.items() if k != "cwd"}, id=k) for k, t in state.items() if t["status"] != "hidden"]
    save(VIEW, {"at": time.time(), "tasks": sorted(rows, key=lambda t: -t["ended"])})

def refresh(state):
    now, tasks = time.time(), scan()
    for key, t in tasks.items():
        old = state.get(key)
        if old and old["status"] == "running": continue
        if not old or abs(old["ended"]-t["ended"]) > 5:               # 처음 봤거나, 새로 또 끊겼다
            keep = old if old and old["status"] == "reserved" else None
            state[key] = dict(t, status="found", tries=0)
            if keep: log(f"{key[:8]} 그사이 직접 이어 했다가 다시 끊김 → 예약 풀림")
        else: old.update(title=t["title"])
    for key, t in list(state.items()):
        if t["status"] == "running" and not alive(t.get("pid", 0)):
            t.update(status="failed", note="중간에 꺼짐", finished=now)
        elif t["status"] in ("found", "reserved", "ready", "hidden") and key not in tasks: del state[key]   # 직접 이어서 하셨거나 오래됨
        elif t["status"] in ("done", "failed") and now-t.get("finished", now) > DAYS*86400: del state[key]
    return state

def tick():
    with locked():
        state = refresh(load()); start = None
        for t in state.values():                                      # 앱 대화는 때가 되면 알리기만 한다
            if t["status"] == "reserved" and not t.get("auto") and time.time() >= t["due"]+MARGIN: t["status"] = "ready"
        if not any(t["status"] == "running" for t in state.values()):
            ready = sorted((t["due"], k) for k, t in state.items() if t["status"] == "reserved" and t.get("auto") and time.time() >= t["due"]+MARGIN)
            if ready:
                start = ready[0][1]
                child = subprocess.Popen([sys.executable, "-X", "utf8", __file__, "run", start], cwd=HERE, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=NOWIN | subprocess.CREATE_NEW_PROCESS_GROUP)
                state[start].update(status="running", pid=child.pid, started=time.time())
        save(STATE, state); publish(state)

def command(t, result):
    if t["tool"] == "codex":
        exe = shutil.which("codex.cmd") or shutil.which("codex.exe") or HOME/"AppData/Roaming/npm/codex.cmd"
        cmd = [str(exe), "exec", "resume", "-c", "sandbox_mode=workspace-write", "-c", "approval_policy=never",
               "--skip-git-repo-check", "-o", str(result)]
        if re.fullmatch(r"[\w.\-]+", t.get("model") or ""): cmd += ["-m", t["model"]]
        if re.fullmatch(r"[a-z]+", t.get("effort") or ""): cmd += ["-c", "model_reasoning_effort="+t["effort"]]
        return cmd+[t["id"], "-"]
    mode = t.get("mode") if t.get("mode") in ("plan", "accept-edits") else "accept-edits" if t.get("mode") == "auto" else "plan"
    return [str(AGY), "--conversation", t["id"], "--mode", mode, "--print-timeout", "170m"]+(["--model", t["model"]] if t.get("model") else [])

def finish(key, **change):
    with locked():
        state = load()
        if key in state: state[key].update(change); save(STATE, state); publish(state)
    log(f"{key[:8]} {change.get('status')} {change.get('note', '')}")

def run(key):
    t = load()[key]
    if not t.get("auto"): return
    try:
        if t["tool"] == "agy":
            wait = agy_wait(t.get("model"))
            if wait: return finish(key, status="reserved", due=wait, note="아직 덜 채워짐", pid=0)
        if not t.get("cwd") or not os.path.isdir(t["cwd"]): return finish(key, status="failed", note="작업 폴더가 없어짐", finished=time.time())
        OUT.mkdir(exist_ok=True); stamp = time.time()
        result = OUT/f"{dt.datetime.now():%m%d_%H%M}_{key[-6:]}.txt"
        log(f"{key[:8]} {t['tool']} 시작")
        r = subprocess.run(command(t, result), input=PROMPT.encode("utf-8"), cwd=t["cwd"], capture_output=True, timeout=RUN_LIMIT, creationflags=NOWIN)
        if t["tool"] == "agy" and r.stdout.strip(): result.write_bytes(r.stdout)
        again = scan().get(key)
        if again and again["ended"] >= stamp-5:                       # 이어 하다가 또 한도에 걸림
            tries = t.get("tries", 0)+1; late = tries >= MAX_TRIES
            return finish(key, status="failed" if late else "reserved", ended=again["ended"], due=max(again["due"], time.time()+600), tries=tries,
                          note=f"{tries}번 이었지만 또 한도에 걸림" if late else "이어 하다 또 한도에 걸려 다음에 채워지면 계속", finished=time.time())
        ok = r.returncode == 0 and result.exists() and result.stat().st_size > 0
        if not ok: log(f"{key[:8]} 끝 코드 {r.returncode} "+short(r.stderr.decode("utf-8", "replace")[-300:], 300))
        finish(key, status="done" if ok else "failed", note="" if ok else "이어 하지 못함", result=str(result) if result.exists() else "", finished=time.time())
    except subprocess.TimeoutExpired: finish(key, status="failed", note="3시간이 넘어 멈춤", finished=time.time())
    except Exception as e: finish(key, status="failed", note=f"오류 {type(e).__name__}", finished=time.time())

def change(action, key):
    with locked():
        state = load(); t = state.get(key)
        if t and t["status"] != "running":
            if action == "reserve": t.update(status="reserved", tries=0, note="")
            elif action == "cancel" and t["status"] == "reserved": t.update(status="found", note="")
            elif action == "hide": t["status"] = "hidden"
            save(STATE, state); publish(state); log(f"{key[:8]} {action}")

if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if action == "tick": tick()
    elif action in ("reserve", "cancel", "hide", "run") and len(sys.argv) > 2 and ID.match(sys.argv[2]):
        run(sys.argv[2]) if action == "run" else change(action, sys.argv[2])
    else: print(__doc__)
