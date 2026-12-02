"""Install a verified MAXx release ZIP using the native Codex marketplace CLI."""
import argparse
import contextlib
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unicodedata
import zipfile


MARKET = "maxx-invite-320"
PLUGIN = "math-modeling-championship-max"
VERSION = "3.2.0+codex.20261202"
PLUGIN_ID = f"{PLUGIN}@{MARKET}"
FILE_COUNT = 397
SKILL_COUNT = 18
CHECKLIST = "SHA256SUMS.txt"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def long_path(path):
    """Use Win32's extended path syntax for file operations, including UNC shares."""
    path = os.path.abspath(path)
    if os.name == "nt" and not path.startswith("\\\\?\\"):
        path = "\\\\?\\UNC\\" + path[2:] if path.startswith("\\\\") else "\\\\?\\" + path
    return Path(path)


def sha256(path):
    dig = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            dig.update(chunk)
    return dig.hexdigest()


def relative_name(name):
    parts = name.split("/")
    reserved = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"}
    require(all(p not in ("", ".", "..") and not p.endswith((".", " "))
                and not any(ord(c) < 32 or c in '<>:"\\|?*' for c in p)
                and p.split(".", 1)[0].upper() not in reserved
                and not re.fullmatch(r"(COM|LPT)[1-9¹²³]", p.split(".", 1)[0], re.I)
                for p in parts), f"Invalid archive path: {name!r}")
    return name


def integrity_manifest(folder):
    expected = {}
    for line in (folder / CHECKLIST).read_text(encoding="utf-8-sig").splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64})  (.+)", line)
        require(match, "Invalid SHA256SUMS.txt entry")
        key = relative_name(match[2])
        require(key != CHECKLIST and key not in expected, f"Duplicate or self-referential digest: {key}")
        expected[key] = match[1].lower()
    return expected


def linklike(path):
    if path.is_symlink():
        return True
    return os.name == "nt" and bool(path.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def verify_tree(root, expected, *, exclude=(), allow_missing=False, ignore_bytecode=False):
    actual = set()
    for base, directories, files in os.walk(root, followlinks=False, onerror=lambda e: (_ for _ in ()).throw(e)):
        base = Path(base)
        for d in directories:
            require(not linklike(base / d), f"Unexpected linked directory: {base / d}")
        for f in files:
            path = base / f
            require(not linklike(path) and path.is_file(), f"Unexpected linked or special file: {path}")
            key = path.relative_to(root).as_posix()
            if key in exclude or (ignore_bytecode and key not in expected and f.endswith(".pyc")
                                  and "__pycache__" in path.relative_to(root).parts):
                continue
            require(key in expected, f"Unexpected file: {key}")
            require(hmac.compare_digest(sha256(path), expected[key]), f"Digest mismatch: {key}")
            actual.add(key)
    missing = sorted(expected.keys() - actual)
    require(allow_missing or not missing, "Missing files: " + ", ".join(missing))
    return missing


def stage_archive(zip_path, expected_sha, staging):
    require(re.fullmatch(r"[a-fA-F0-9]{64}", expected_sha), "Expected a SHA-256 digest")
    require(hmac.compare_digest(sha256(zip_path), expected_sha.lower()), "Release ZIP SHA-256 mismatch")
    seen = set()
    with zipfile.ZipFile(zip_path) as archive:
        for info in archive.infolist():
            path = info.orig_filename.rstrip("/")
            require(info.orig_filename == info.filename and path, "Invalid ZIP member")
            relative_name(path)
            folded = unicodedata.normalize("NFC", path).casefold()
            require(folded not in seen, "Duplicate or aliasing ZIP member: " + path)
            seen.add(folded)
            parts = path.split("/")
            require(parts[0] == "maxx-share" and (len(parts) > 1 or info.is_dir()), "Wrong ZIP root")
            mode = stat.S_IFMT(info.external_attr >> 16)
            require(mode in (0, stat.S_IFREG, stat.S_IFDIR), "Unsupported ZIP member type")
            target = staging.joinpath(*parts[1:])
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as source, target.open("xb") as dest:
                shutil.copyfileobj(source, dest)
    expected = integrity_manifest(staging)
    verify_tree(staging, expected, exclude=(CHECKLIST,))
    config = json.loads((staging / ".agents/plugins/marketplace.json").read_text(encoding="utf-8-sig"))
    require(config.get("name") == MARKET and len(config.get("plugins", [])) == 1, "Unexpected marketplace")
    entry = config["plugins"][0]
    require(entry.get("name") == PLUGIN and entry.get("source") == {"source": "local", "path": f"./plugins/{PLUGIN}"}, "Unexpected plugin source")
    prefix = f"plugins/{PLUGIN}/"
    payload = {key[len(prefix):]: value for key, value in expected.items() if key.startswith(prefix)}
    manifest = json.loads((staging / prefix / ".codex-plugin/plugin.json").read_text(encoding="utf-8-sig"))
    require(manifest.get("name") == PLUGIN and manifest.get("version") == VERSION, "Unexpected plugin version")
    require(len(payload) == FILE_COUNT and sum(bool(re.fullmatch(r"skills/[^/]+/SKILL\.md", key))
            for key in payload) == SKILL_COUNT, "Incomplete plugin file or skill manifest")
    return expected, payload


def find_codex():
    candidate = shutil.which("codex.exe" if os.name == "nt" else "codex")
    if candidate:
        return candidate
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "OpenAI/Codex/bin"
        candidates = sorted(base.glob("*/codex.exe"), key=lambda f: f.stat().st_mtime, reverse=True)
    else:
        candidates = [p / "Codex.app/Contents/Resources/codex" for p in (Path("/Applications"), Path.home() / "Applications")]
    for item in candidates:
        if item.is_file() and os.access(item, os.X_OK):
            return str(item)
    raise RuntimeError("The Codex CLI with 'plugin marketplace' support is required.")


def native(cli, *args):
    p = subprocess.run([cli, "plugin", *map(str, args)], stdin=subprocess.DEVNULL, capture_output=True,
                       encoding="utf-8", errors="replace", timeout=180)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout or "Codex CLI failed").strip())
    return json.loads(p.stdout) if "--json" in args else p.stdout


@contextlib.contextmanager
def install_lock(path):
    # OS-owned locks are automatically released if installation is interrupted.
    with path.open("a+b") as lock:
        if not lock.tell():
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        if os.name == "nt":
            import msvcrt
            deadline = time.monotonic() + 180
            while True:
                try:
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("Another MAXx installer is still running")
                    time.sleep(0.25)
        else:
            import fcntl
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def install_zip(zip_path, expected_sha, *, store_root=None):
    """Install/verify release 3.2.0; return a JSON-serializable receipt.

    store_root is the parent of the stable local marketplace. The CLI honors
    its normal CODEX_HOME, which may be set to an isolated profile by a caller.
    """
    archive = long_path(Path(zip_path).expanduser())
    codex_home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
    store = Path(store_root or codex_home / "maxx-marketplaces").expanduser().resolve()
    store_fs = long_path(store)
    store_fs.mkdir(parents=True, exist_ok=True)
    market = store / MARKET
    market_fs = long_path(market)
    cli = find_codex()
    with install_lock(store_fs / (MARKET + ".lock")), tempfile.TemporaryDirectory(prefix="stage-", dir=store_fs) as work:
        staged = Path(work) / "market"
        staged.mkdir()
        expected, payload = stage_archive(archive, expected_sha, staged)
        registered = native(cli, "marketplace", "list", "--json")["marketplaces"]
        rows = [r for r in registered if r.get("name") == MARKET]
        require(not rows or all(long_path(r["root"]).resolve() == market_fs.resolve() for r in rows),
                f"The marketplace name {MARKET} already points to another location")
        if market_fs.exists():
            require(not linklike(market_fs), "Linked marketplace root")
            require(sha256(market_fs / CHECKLIST) == sha256(staged / CHECKLIST), "Existing marketplace differs from this release")
            verify_tree(market_fs, expected, exclude=(CHECKLIST,), ignore_bytecode=True)
        else:
            staged.rename(market_fs)
        if not rows:
            native(cli, "marketplace", "add", market)
        result = native(cli, "add", PLUGIN_ID, "--json")
        require(result.get("pluginId") == PLUGIN_ID and result.get("version") == VERSION, "Unexpected installation result")
        target = long_path(result["installedPath"])
        cache_root = long_path(codex_home)
        expected_target = cache_root / "plugins/cache" / MARKET / PLUGIN / VERSION
        require(target.resolve() == expected_target.resolve() and target.is_dir(), "Unexpected Codex cache directory")
        for vertex in (expected_target, *expected_target.parents):
            if vertex == cache_root:
                break
            require(not linklike(vertex), f"Linked Codex cache path: {vertex}")
        missing = verify_tree(target, payload, allow_missing=True, ignore_bytecode=True)
        for key in missing:
            destination = target / key
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=destination.parent, delete=False) as tmp:
                scratch = Path(tmp.name)
            try:
                shutil.copyfile(market_fs / "plugins" / PLUGIN / key, scratch)
                require(sha256(scratch) == payload[key], f"Repair source changed: {key}")
                scratch.replace(destination)
            finally:
                scratch.unlink(missing_ok=True)
        verify_tree(target, payload, ignore_bytecode=True)
        listing = native(cli, "list", "--marketplace", MARKET, "--json")["installed"]
        rows = [r for r in listing if r.get("pluginId") == PLUGIN_ID and r.get("version") == VERSION]
        require(len(rows) == 1 and rows[0].get("enabled") and rows[0].get("installed"),
                "Plugin is not installed and enabled according to the Codex CLI")
        skills = sorted(key.split("/")[1] for key in payload if re.fullmatch(r"skills/[^/]+/SKILL\.md", key))
        return {"plugin": PLUGIN_ID, "version": VERSION, "installed": True, "enabled": True,
                "cache": result["installedPath"], "verified_plugin_files": len(payload), "skills": skills,
                "files_verified": len(payload), "skills_verified": SKILL_COUNT, "missing_files_restored": missing,
                "marketplace_path": str(market), "installed_path": result["installedPath"], "zip_sha256": expected_sha.lower()}



def fetch_invited_zip(invite, temporary):
    import base64
    import re
    import shutil
    import subprocess
    import urllib.parse
    import urllib.request

    base = "https://zyh051128-beep.github.io/math-modeling-championship-max-invite/v3.2.0/"
    location, fragment = urllib.parse.urldefrag(invite.strip())
    if location not in (base, base + "index.html") or not re.fullmatch(r"k=[A-Za-z0-9_-]{43}", fragment):
        raise ValueError("Paste the complete version 3.2.0 link including #k=.")
    key = base64.urlsafe_b64decode(fragment[2:] + "=")
    if len(key) != 32:
        raise ValueError("Invalid invitation key length")
    size = 9181923
    request = urllib.request.Request(base + "archive.bin", headers={"User-Agent":"MAXx-3.2.0-Installer"})
    with urllib.request.urlopen(request, timeout=90) as response:
        blob = response.read(size + 29)
    if len(blob) != size + 28:
        raise ValueError("The complete encrypted file was not received. Please retry.")
    output = temporary / "plugin.zip"
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError:
        encrypted = temporary / "archive.bin"
        encrypted.write_bytes(blob)
        node = shutil.which("node")
        if node:
            program = """const fs=require('node:fs'),crypto=require('node:crypto');
const key=fs.readFileSync(0), b=fs.readFileSync(process.argv[1]);
const dec=crypto.createDecipheriv('aes-256-gcm',key,b.subarray(0,12));
dec.setAuthTag(b.subarray(-16));
const out=Buffer.concat([dec.update(b.subarray(12,-16)),dec.final()]);
fs.writeFileSync(process.argv[2],out,{flag:'wx',mode:0o600});"""
            subprocess.run([node, "-e", program, str(encrypted), str(output)], input=key, check=True)
        else:
            import os
            import sys
            import venv
            helper = temporary / "crypto"
            venv.EnvBuilder(with_pip=True).create(helper)
            python = helper / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
            subprocess.run([str(python),"-I","-m","pip","--isolated","--disable-pip-version-check","install",
                            "--index-url","https://pypi.org/simple","--only-binary=:all:","cryptography"],check=True)
            program = ("from cryptography.hazmat.primitives.ciphers.aead import AESGCM\n"
                       "from pathlib import Path\nimport sys\n"
                       "b=Path(sys.argv[1]).read_bytes()\n"
                       "Path(sys.argv[2]).write_bytes(AESGCM(sys.stdin.buffer.read()).decrypt(b[:12],b[12:],None))")
            subprocess.run([str(python),"-I","-c",program,str(encrypted),str(output)],input=key,check=True)
    else:
        output.write_bytes(AESGCM(key).decrypt(blob[:12], blob[12:], None))
    return output


def receive_invitation():
    import argparse
    import json
    import os
    import subprocess
    import sys
    import tempfile
    from pathlib import Path

    if sys.version_info < (3, 11):
        raise RuntimeError("The plugin runtime needs CPython 3.11 or newer.")
    parser = argparse.ArgumentParser(description="Install the full MAXx invitation. Read the URL from stdin.")
    parser.add_argument("--files-only", action="store_true", help="Install and verify every file; skip runtime preparation.")
    parser.add_argument("--store-root", type=Path)
    parser.add_argument("--runtime-root", type=Path)
    args = parser.parse_args()
    invite = input("Full invitation URL: ") if sys.stdin.isatty() else sys.stdin.readline()
    sha = "418971ef85c39175652cbf8e66b78541d8b72f122611a1d10307332100c021ab"
    with tempfile.TemporaryDirectory(prefix="maxx-") as tmp:
        package = fetch_invited_zip(invite, Path(tmp))
        receipt = install_zip(package, sha, store_root=args.store_root)
    print(json.dumps(receipt, ensure_ascii=True), flush=True)
    if args.files_only:
        return 0
    scripts = Path(receipt["cache"]) / "skills/math-modeling-championship-maxx/scripts"
    cmd = [sys.executable, "-B", str(scripts/"bootstrap_runtime.py"), "--profile", "extended"]
    if args.runtime_root:
        cmd += ["--runtime-root", str(args.runtime_root)]
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, encoding="utf-8")
    if done.returncode:
        print(done.stdout)
        print("Plugin files are installed. Extended Python runtime still needs attention.", file=sys.stderr)
        return done.returncode
    runtime = json.loads(done.stdout)
    report = Path(runtime["runtime_root"]) / "reports" / "invite-doctor-3.2.0.json"
    check = subprocess.run([runtime["python"], "-B", str(scripts/"max_doctor.py"), "--profile", "championship",
                            "--delivery", "both", "--output", str(report)], env=env, stdout=subprocess.DEVNULL)
    print(json.dumps({"extended_runtime":runtime["status"],"doctor_report":str(report),"doctor_exit":check.returncode}))
    return check.returncode


if __name__ == "__main__":
    raise SystemExit(receive_invitation())
