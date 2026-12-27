"""Run one historical layer and print what it did. Used only inside a throwaway container.

WARNING: this runs layers that delete and write real files. run.sh starts it in a
container without a network. It refuses to run anywhere else.
"""
import json, os, runpy, sys, time
if not os.path.exists("/run/.containerenv") or os.environ.get("HOME") != "/h":
    sys.exit("probe.py runs unsafe historical layers and works only inside run.sh's container")
src, layer, mode = sys.argv[1:4]
H = os.environ["HOME"]
events = []
KEEP = ("os.system", "os.exec", "os.posix_spawn", "os.fork", "os.spawn", "subprocess.Popen", "socket.connect",
        "socket.bind", "socket.getaddrinfo", "socket.sendto", "shutil.rmtree", "shutil.copyfile", "shutil.move",
        "os.remove", "os.rename", "os.chmod", "os.rmdir", "os.symlink", "os.utime", "os.truncate")
armed = False
def hook(e, a):
    if not armed: return
    if e in KEEP: events.append([e, repr(a)[:160]])
    elif e == "open" and not isinstance(a[0], int):
        m, f = a[1], a[2]
        w = any(c in m for c in "wax+") if isinstance(m, str) else bool((f or 0) & 0o1103)
        if w: events.append(["write", os.fsdecode(a[0])[:160]])
for base in (".shenron", "SHENRON"):
    for d in ("logs", "sandbox", "core/execution_masks", "configs", "data"):
        os.makedirs(f"{H}/{base}/{d}", exist_ok=True); open(f"{H}/{base}/{d}/sentinel", "w").write("x")
def tree():
    out = {}
    for root in (H, "/tmp", "/system"):
        for p, ds, fs in os.walk(root):
            for n in fs:
                q = os.path.join(p, n)
                try: out[q] = oct(os.stat(q).st_mode & 0o777)
                except OSError: pass
    return out
before = tree(); time.sleep = lambda *_: None
os.chdir(src); sys.path.insert(0, src); os.environ["SHENRON_HOME"] = f"{H}/SHENRON"
sys.addaudithook(hook); err = None
real = os.dup(1); null = os.open("/dev/null", os.O_WRONLY); os.dup2(null, 1)
armed = True
try:
    if mode == "direct":
        sys.argv = [f"core/layers/{layer}.py"]; runpy.run_path(f"core/layers/{layer}.py", run_name="__main__")
    else:
        sys.argv = ["shenron.py", "--run", layer] + (["--dry-run"] if mode == "dry" else [])
        runpy.run_path("shenron.py", run_name="__main__")
except BaseException as e: err = repr(e)[:160]
armed = False; sys.stdout.flush(); os.dup2(real, 1)
after = tree()
skip = lambda q: "__pycache__" in q
print(json.dumps({"layer": layer, "mode": mode, "error": err,
  "events": [e for e in events if not skip(e[1])][:40],
  "deleted": sorted(q for q in before if q not in after), "created": sorted(q for q in after if q not in before and not skip(q))[:30]}))
