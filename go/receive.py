"""Receive the MAXx 3.2.0 kit. Supply the invitation on stdin, not on the command line."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

BASE = "https://zyh051128-beep.github.io/math-modeling-championship-max-invite/go/"
MIRROR = "https://raw.githubusercontent.com/zyh051128-beep/math-modeling-championship-max-invite/gh-pages/go/"
KIT_SHA = "80bf1fbb7ae599c89b8127eff0a860c0a6e67dd81264da89a49b7ce2f86a8cee"
ZIP_SHA = "418971ef85c39175652cbf8e66b78541d8b72f122611a1d10307332100c021ab"
def digest(blob):
    return hashlib.sha256(blob).hexdigest()

def retrieve(name, limit):
    last = None
    for base in (BASE, MIRROR):
        try:
            request = urllib.request.Request(base + name, headers={"Accept-Encoding":"identity","User-Agent":"MAXx-Recipient/3.2"})
            with urllib.request.urlopen(request,timeout=60) as response:
                body = response.read(limit+1)
            if len(body) > limit:
                raise ValueError("Unexpected download size")
            return body
        except (OSError,ValueError) as error:
            last=error
    raise RuntimeError("Both download addresses failed. Request MAXx-3.2.0-Setup.zip from the sender.") from last

def unseal(blob,key,work):
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError:
        pass
    else:
        return AESGCM(key).decrypt(blob[:12],blob[12:],None)
    if shutil.which("node"):
        js = ("const b=require('node:fs').readFileSync(0),d=require('node:crypto').createDecipheriv("
              "'aes-256-gcm',b.subarray(0,32),b.subarray(32,44));d.setAuthTag(b.subarray(-16));"
              "process.stdout.write(Buffer.concat([d.update(b.subarray(44,-16)),d.final()]));")
        return subprocess.run([shutil.which("node"),"-e",js],input=key+blob,check=True,stdout=subprocess.PIPE).stdout
    import venv
    env=work/"crypto"
    venv.EnvBuilder(with_pip=True).create(env)
    py=env/("Scripts/python.exe" if os.name=="nt" else "bin/python")
    subprocess.run([str(py),"-I","-m","pip","--isolated","--disable-pip-version-check","install",
                    "--index-url","https://pypi.org/simple","--only-binary=:all:","cryptography"],check=True)
    code="from cryptography.hazmat.primitives.ciphers.aead import AESGCM;import sys;b=sys.stdin.buffer.read();sys.stdout.buffer.write(AESGCM(b[:32]).decrypt(b[32:44],b[44:],None))"
    return subprocess.run([str(py),"-I","-c",code],input=key+blob,stdout=subprocess.PIPE,check=True).stdout

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--files-only",action="store_true")
    parser.add_argument("--download",type=Path, help="Save the full setup ZIP for later use or offline transfer.")
    parser.add_argument("--runtime-root",type=Path)
    args=parser.parse_args()
    if sys.version_info<(3,11):
        sys.exit("Use Python 3.11+ (recommended: 3.12), or open the link in your browser and run the included launcher.")
    text=sys.stdin.read() if not sys.stdin.isatty() else input("Full invitation or invitation code: ")
    match=re.search(r"[?&]i=([0-9a-f]{32})(?![0-9a-z])",text,re.I) or re.fullmatch(r"\s*([0-9a-f]{32})\s*",text,re.I)
    if not match:
        sys.exit("Missing invitation. Copy the full link or paste the 32-character invitation code.")
    token=match[1].lower()
    meta=json.loads(retrieve("release.json",32768))
    transfer=retrieve("transfer.zip",16*1024*1024)
    if digest(transfer)!=meta["transfer_sha256"]:
        sys.exit("Incomplete transfer. Retry, or use the sender's setup ZIP.")
    with tempfile.TemporaryDirectory(prefix="maxx-invite-") as tmp:
        work=Path(tmp)
        with zipfile.ZipFile(io.BytesIO(transfer)) as container:
            entry=container.getinfo("kit.gcm")
            if entry.compress_type != zipfile.ZIP_STORED or entry.file_size>16*1024*1024:
                sys.exit("Invalid transfer format")
            sealed=container.read(entry)
        clear=unseal(sealed,hashlib.sha256(("MAXx-3.2.0-invite/"+token).encode("ascii")).digest(),work)
        if digest(clear)!=KIT_SHA:
            sys.exit("Wrong kit version or checksum")
        if args.download:
            with args.download.open("xb") as out:
                out.write(clear)
            print("SETUP_ZIP_VERIFIED",KIT_SHA,flush=True)
            return 0
        with zipfile.ZipFile(io.BytesIO(clear)) as kit:
            for name in ("install.py","MAXx-3.2.0.zip"):
                (work/name).write_bytes(kit.read("MAXx-3.2.0-Setup/"+name))
        if digest((work/"MAXx-3.2.0.zip").read_bytes())!=ZIP_SHA:
            sys.exit("Plugin ZIP checksum mismatch")
        cmd=[sys.executable,"-I","-B",str(work/"install.py"),"--zip",str(work/"MAXx-3.2.0.zip")]
        if args.files_only: cmd.append("--files-only")
        if args.runtime_root: cmd.extend(("--runtime-root",str(args.runtime_root)))
        return subprocess.run(cmd).returncode

if __name__=="__main__":
    raise SystemExit(main())
