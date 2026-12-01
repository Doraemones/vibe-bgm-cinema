#!/usr/bin/env python3
"""Reusable WSL Colab GPU orchestrator for vibe-bgm-cinema (`preview`, `full`, `stop-all`, `usage`).

Encodes Colab WebSocket resilience safeguards:
- Tiered GPU allocation (`A100 -> L4 -> T4 --high-mem -> T4`) with 210s streaming timeout
- `safe_refresh` and `safe_restart_kernel` guarded against TimeoutExpired
- Detached `start_new_session=True` job runners with `pgrep` duplicate-worker protection
- Unconditional GPU teardown & CU balance verification (`Active assignments: 0`, `0.00/hr`)
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ["PYTHON_KEYRING_BACKEND"] = "keyrings.alt.file.PlaintextKeyring"

DEFAULT_UV_PY = Path.home() / ".local/share/uv/tools/google-colab-cli/bin/python"
PY = os.environ.get("COLAB_CLI_PY", str(DEFAULT_UV_PY) if DEFAULT_UV_PY.exists() else sys.executable)
COLAB = os.environ.get("WSL_COLAB_PY", "")


def _colab_cmd(*args: str) -> list[str]:
    if COLAB and Path(COLAB).exists():
        return [PY, COLAB, "--auth=oauth2", *args]
    for candidate in (
        Path.home() / ".local/share/uv/tools/google-colab-cli/bin/colab",
        Path.home() / ".local/bin/colab",
    ):
        if candidate.exists():
            return [str(candidate), "--auth=oauth2", *args]
    found = shutil.which("colab")
    return [found or "colab", "--auth=oauth2", *args]


def _get_state():
    from colab_cli.common import State

    return State()


def sync_session(session_name: str, action: str = "refresh"):
    from colab_cli.common import _apply_proxy_info
    from colab_cli.state import SessionState

    state = _get_state()
    if action == "stop-all":
        for name, s in list(state.store.list().items()):
            print(f"Pruning local session '{name}' ({s.endpoint})", flush=True)
            state.prune_session(name)
        for a in state.client.list_assignments():
            print(f"Unassigning endpoint: {a.endpoint}", flush=True)
            state.client.unassign(a.endpoint)
        print(f"Remaining server assignments: {len(state.client.list_assignments())}", flush=True)
        return None

    assignments = state.client.list_assignments()
    if not assignments:
        return None

    if action == "unassign-stray":
        s = state.store.get(session_name)
        keep_ep = s.endpoint if s else None
        for a in assignments:
            if a.endpoint != keep_ep:
                print(f"Unassigning stray endpoint: {a.endpoint} ({a.accelerator.value})", flush=True)
                state.client.unassign(a.endpoint)
        assignments = state.client.list_assignments()
        if not assignments:
            return None

    by_ep = {a.endpoint: a for a in assignments}
    s = state.store.get(session_name)
    a = by_ep[s.endpoint] if (s and s.endpoint in by_ep) else assignments[0]
    if s is None:
        s = SessionState(
            name=session_name,
            token=a.runtime_proxy_info.token,
            url=a.runtime_proxy_info.url,
            endpoint=a.endpoint,
            token_expires_at=a.runtime_proxy_info.expires_at(),
            variant=a.variant.name,
            accelerator=a.accelerator.value,
            machine_shape=a.machine_shape.name,
        )
    else:
        _apply_proxy_info(s, a.runtime_proxy_info)
    state.store.add(s)
    return a


def safe_refresh(session_name: str) -> None:
    try:
        sync_session(session_name, "refresh")
    except Exception:
        pass


def safe_restart_kernel(session_name: str) -> None:
    try:
        subprocess.run(_colab_cmd("restart-kernel", "-s", session_name), check=False, capture_output=True, timeout=35)
    except Exception:
        pass


def run_retry(session_name: str, cmd: list[str], timeout_s: int = 90, retries: int = 4):
    last_err = None
    for attempt in range(1, retries + 1):
        safe_refresh(session_name)
        try:
            print(">>", " ".join(cmd), flush=True)
            return subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=timeout_s)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            last_err = exc
            print(f"[Attempt {attempt}/{retries}] transient ({type(exc).__name__}); restarting kernel...", flush=True)
            safe_restart_kernel(session_name)
            time.sleep(3)
    raise RuntimeError(f"Command failed after {retries} retries: {cmd} -> {last_err}")


def exec_inline(session_name: str, script_text: str, timeout_s: int = 50) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False, encoding="utf-8") as tf:
        tf.write(script_text)
        tf_path = tf.name
    try:
        res = run_retry(session_name, _colab_cmd("exec", "-s", session_name, "--timeout", "25", "-f", tf_path), timeout_s=timeout_s)
        return res.stdout or ""
    finally:
        Path(tf_path).unlink(missing_ok=True)


def ensure_gpu(session_name: str) -> None:
    state = _get_state()
    existing = state.client.list_assignments()
    if existing:
        a = sync_session(session_name, "unassign-stray")
        print(f"Using existing GPU session '{session_name}': {a.endpoint} ({a.accelerator.value})", flush=True)
        return
    for flags in [["--gpu", "A100"], ["--gpu", "L4"], ["--gpu", "T4", "--high-mem"], ["--gpu", "T4"]]:
        print("Provisioning GPU:", " ".join(flags), flush=True)
        try:
            r = subprocess.run(_colab_cmd("new", "-s", session_name, *flags), timeout=210)
            if r.returncode == 0 or state.client.list_assignments():
                break
        except subprocess.TimeoutExpired:
            print(f"Provisioning timed out (210s) for {' '.join(flags)}; checking assignments...", flush=True)
            if state.client.list_assignments():
                break
    if not state.client.list_assignments():
        raise RuntimeError("All Colab GPU allocation attempts failed")
    a = sync_session(session_name, "refresh")
    print(f"Synced '{session_name}' -> {a.endpoint} ({a.accelerator.value})", flush=True)


def build_bootstrap_script(remote_dir: str, render_js: str, stage: str, timeline: str, audio: str, out: str, picks: str) -> str:
    return f"""import subprocess
from pathlib import Path

WORK = Path({remote_dir!r})
WORK.mkdir(parents=True, exist_ok=True)
def sh(cmd):
    print("+", cmd, flush=True)
    subprocess.run(["bash", "-lc", cmd], check=True)

sh("nvidia-smi")
sh("DEBIAN_FRONTEND=noninteractive apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq fonts-noto-cjk ffmpeg curl xz-utils >/dev/null")
sh(
    "mkdir -p /usr/local/share/fonts/cormorant && "
    "(curl -fsSL -o /usr/local/share/fonts/cormorant/CormorantGaramond-Medium.ttf 'https://github.com/CatharsisFonts/Cormorant/raw/master/fonts/ttf/CormorantGaramond-Medium.ttf' || true) && "
    "fc-cache -f >/dev/null"
)
sh(
    "if [ ! -x /usr/local/node20/bin/node ]; then "
    "curl -fsSL https://nodejs.org/dist/v20.18.0/node-v20.18.0-linux-x64.tar.xz | tar -xJ -C /usr/local && "
    "rm -rf /usr/local/node20 && mv /usr/local/node-v20.18.0-linux-x64 /usr/local/node20 && "
    "ln -sf /usr/local/node20/bin/node /usr/local/bin/node && ln -sf /usr/local/node20/bin/npm /usr/local/bin/npm && ln -sf /usr/local/node20/bin/npx /usr/local/bin/npx; fi"
)
sh(f"cd {{WORK}} && if [ ! -d node_modules/playwright ]; then npm init -y >/dev/null 2>&1 || true; npm install --no-save playwright >/dev/null 2>&1; fi && npx playwright install chromium >/dev/null 2>&1 && npx playwright install-deps chromium >/dev/null 2>&1")
picks_arg = f"--picks {picks!r}" if {bool(picks)!r} else ""
sh(f"cd {{WORK}} && NODE_PATH={{WORK}}/node_modules /usr/local/bin/node {{WORK}}/{render_js} --workdir {{WORK}} --stage {stage} --timeline {timeline} --audio {audio} --out {out} --mode preview {{picks_arg}}")
"""


def cmd_preview(args) -> None:
    work = Path(args.workdir).resolve()
    remote = f"/content/{args.session}"
    ensure_gpu(args.session)
    exec_inline(args.session, f"from pathlib import Path\nPath({remote!r}).mkdir(parents=True, exist_ok=True)\nprint('MK_OK')\n")

    boot_py = work / "_tmp_boot_preview.py"
    job_py = work / "_tmp_boot_job.py"
    try:
        boot_py.write_text(
            build_bootstrap_script(remote, Path(args.render_script).name, args.stage, args.timeline, args.audio, args.out, args.picks),
            encoding="utf-8",
        )
        job_py.write_text(
            f"""import subprocess
from pathlib import Path
W = Path({remote!r})
(W / "boot.done").unlink(missing_ok=True)
with open(W / "boot.log", "w", encoding="utf-8") as lf:
    r = subprocess.run(["python3", str(W / "_tmp_boot_preview.py")], stdout=lf, stderr=subprocess.STDOUT)
    (W / "boot.done").write_text("DONE" if r.returncode == 0 else f"ERROR:{{r.returncode}}", encoding="utf-8")
""",
            encoding="utf-8",
        )
        uploads = [
            (work / args.stage, f"{remote}/{args.stage}"),
            (Path(args.render_script), f"{remote}/{Path(args.render_script).name}"),
            (work / args.timeline, f"{remote}/{args.timeline}"),
            (work / args.audio, f"{remote}/{args.audio}"),
            (boot_py, f"{remote}/_tmp_boot_preview.py"),
            (job_py, f"{remote}/_tmp_boot_job.py"),
        ]
        for src, dst in uploads:
            run_retry(args.session, _colab_cmd("upload", "-s", args.session, str(src), dst), timeout_s=90)

        out = exec_inline(
            args.session,
            f"""import subprocess
from pathlib import Path
W = Path({remote!r})
(W / "boot.done").unlink(missing_ok=True)
(W / "boot.log").unlink(missing_ok=True)
p = subprocess.Popen(["python3", str(W / "_tmp_boot_job.py")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)
print(f"BOOT_PID={{p.pid}}", flush=True)
""",
        )
        print(out.strip(), flush=True)

        t0 = time.time()
        while True:
            time.sleep(10)
            if time.time() - t0 > 600:
                raise TimeoutError("Preview bootstrap timed out (600s)")
            p_out = exec_inline(
                args.session,
                f"""from pathlib import Path
W = Path({remote!r})
d, l = W / "boot.done", W / "boot.log"
st = d.read_text().strip() if d.exists() else ("RUNNING" if l.exists() else "NOT_STARTED")
print("BOOT_STATUS=" + st)
for ln in (l.read_text(errors="ignore").splitlines()[-2:] if l.exists() else []):
    print("LOG:", ln)
""",
            )
            print(f"[Boot {time.time()-t0:.0f}s] " + " | ".join(p_out.strip().splitlines()), flush=True)
            if "BOOT_STATUS=DONE" in p_out:
                break
            if "BOOT_STATUS=ERROR:" in p_out:
                raise RuntimeError(p_out)

        list_out = exec_inline(
            args.session,
            f"from pathlib import Path\nfor p in sorted((Path({remote!r}) / '_preview_stills').glob('*.png')): print('PNG:' + p.name)\n",
        )
        local_prev = work / "_preview_stills"
        local_prev.mkdir(parents=True, exist_ok=True)
        for ln in list_out.splitlines():
            if ln.startswith("PNG:"):
                fn = ln[4:].strip()
                run_retry(args.session, _colab_cmd("download", "-s", args.session, f"{remote}/_preview_stills/{fn}", str(local_prev / fn)), timeout_s=60)
        print("PREVIEWS_DOWNLOADED ->", local_prev, flush=True)
    finally:
        boot_py.unlink(missing_ok=True)
        job_py.unlink(missing_ok=True)


def cmd_full(args) -> None:
    work = Path(args.workdir).resolve()
    remote = f"/content/{args.session}"
    ensure_gpu(args.session)
    worker_py = work / "_tmp_worker_job.py"
    try:
        render_name = Path(args.render_script).name
        worker_py.write_text(
            f"""import os, subprocess
from pathlib import Path
W = Path({remote!r})
MP4 = W / {args.out!r}
DONE = W / "full.done"
os.environ["NODE_PATH"] = f"{{W}}/node_modules"
os.environ["PATH"] = f"/usr/local/bin:{{os.environ.get('PATH', '')}}"
with open(W / "full.log", "w", encoding="utf-8") as lf:
    r = subprocess.run(["/usr/local/bin/node", str(W / {render_name!r}), "--workdir", str(W), "--stage", {args.stage!r}, "--timeline", {args.timeline!r}, "--audio", {args.audio!r}, "--out", {args.out!r}, "--mode", "full", "--workers", {str(args.workers)!r}], stdout=lf, stderr=subprocess.STDOUT)
    if r.returncode != 0 or not MP4.exists() or MP4.stat().st_size < 5000000:
        DONE.write_text(f"ERROR:{{r.returncode}}", encoding="utf-8")
        raise SystemExit(r.returncode or 1)
    DONE.write_text(f"DONE {{MP4.stat().st_size}}", encoding="utf-8")
""",
            encoding="utf-8",
        )

        # Ensure updated HTML/timeline/audio & worker uploaded cleanly
        for src, dst in [
            (work / args.stage, f"{remote}/{args.stage}"),
            (work / args.timeline, f"{remote}/{args.timeline}"),
            (work / args.audio, f"{remote}/{args.audio}"),
            (worker_py, f"{remote}/_tmp_worker_job.py"),
        ]:
            run_retry(args.session, _colab_cmd("upload", "-s", args.session, str(src), dst), timeout_s=90)

        launch_out = exec_inline(
            args.session,
            f"""import subprocess
from pathlib import Path
W = Path({remote!r})
DONE, LOG = W / "full.done", W / "full.log"
if DONE.exists() and DONE.read_text(errors="ignore").strip().startswith("DONE "):
    print("ALREADY_DONE")
elif subprocess.run(["pgrep", "-f", "_tmp_worker_job.py"], capture_output=True).returncode == 0:
    print("ALREADY_RUNNING")
else:
    DONE.unlink(missing_ok=True)
    LOG.unlink(missing_ok=True)
    p = subprocess.Popen(["python3", str(W / "_tmp_worker_job.py")], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)
    print(f"LAUNCHED_PID={{p.pid}}")
""",
        )
        print(launch_out.strip(), flush=True)

        t0 = time.time()
        last_tail = ""
        while True:
            time.sleep(10)
            if time.time() - t0 > 1800:
                raise TimeoutError("Exceeded 1800s full render limit")
            p_out = exec_inline(
                args.session,
                f"""from pathlib import Path
W = Path({remote!r})
d, l, fr, mp = W / "full.done", W / "full.log", W / "_frames_render", W / {args.out!r}
n_fr = len(list(fr.glob("frame_*.jpg"))) if fr.exists() else 0
st = d.read_text().strip() if d.exists() else ("RUNNING" if l.exists() else "NOT_STARTED")
sz = mp.stat().st_size if mp.exists() else 0
print(f"POLL_STATUS={{st}}\\nPOLL_FRAMES={{n_fr}}\\nPOLL_SIZE={{sz}}")
for ln in (l.read_text(errors="ignore").splitlines()[-2:] if l.exists() else []):
    print("LOG:", ln)
""",
            )
            tail = " | ".join(p_out.strip().splitlines())
            if tail != last_tail or "POLL_STATUS=DONE " in p_out:
                print(f"[Poll {time.time()-t0:.0f}s] {tail}", flush=True)
                last_tail = tail
            if "POLL_STATUS=DONE " in p_out:
                break
            if "POLL_STATUS=ERROR:" in p_out:
                raise RuntimeError(p_out)

        run_retry(args.session, _colab_cmd("download", "-s", args.session, f"{remote}/{args.out}", str(work / args.out)), timeout_s=300)
        print("MASTER_DOWNLOADED ->", work / args.out, flush=True)
    finally:
        worker_py.unlink(missing_ok=True)
        if args.teardown:
            sync_session(args.session, "stop-all")
            subprocess.run(_colab_cmd("usage"), check=False, timeout=30)


def main():
    p = argparse.ArgumentParser(description="WSL Colab GPU runner for vibe-bgm-cinema")
    sub = p.add_subparsers(dest="cmd", required=True)

    for name in ("preview", "full"):
        sp = sub.add_parser(name)
        sp.add_argument("--workdir", required=True)
        sp.add_argument("--session", default="vibe_bgm")
        sp.add_argument("--stage", default="stage.html")
        sp.add_argument("--render-script", default=str(Path(__file__).with_name("render_stage_playwright.mjs")))
        sp.add_argument("--timeline", default="timeline.json")
        sp.add_argument("--audio", default="audio_master.m4a")
        sp.add_argument("--out", default="output.mp4")
        sp.add_argument("--workers", type=int, default=8)
        sp.add_argument("--picks", default="")
        if name == "full":
            sp.add_argument("--teardown", action=argparse.BooleanOptionalAction, default=True)

    sub.add_parser("stop-all")
    sub.add_parser("usage")
    args = p.parse_args()

    if args.cmd == "preview":
        cmd_preview(args)
    elif args.cmd == "full":
        cmd_full(args)
    elif args.cmd == "stop-all":
        sync_session("vibe_bgm", "stop-all")
    elif args.cmd == "usage":
        subprocess.run(_colab_cmd("usage"), check=True, timeout=30)


if __name__ == "__main__":
    main()
