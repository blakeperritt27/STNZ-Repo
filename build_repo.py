#!/usr/bin/env python3
"""
STNZ ModZ repo builder. Pure Python stdlib (runs anywhere with python3).
Scans debs/ for .deb files and regenerates Packages, Packages.gz,
Packages.bz2 and Release. Run this every time you add/update a .deb.

    python3 build_repo.py
"""
import os, sys, io, gzip, bz2, hashlib, tarfile, lzma, datetime

ROOT = os.path.dirname(os.path.abspath(__file__))
DEBS = os.path.join(ROOT, "debs")

# ---- repo identity (edit these to taste) -------------------------------
RELEASE_META = {
    "Origin": "STNZ Tweaks",
    "Label": "STNZ Tweaks",
    "Suite": "stable",
    "Version": "1.0",
    "Codename": "stnz",
    "Architectures": "iphoneos-arm64",
    "Components": "main",
    "Description": "Custom tweaks by alt3r 3go",
}
# ------------------------------------------------------------------------

def read_ar_members(path):
    """Yield (name, bytes) for each member of a .deb (ar archive)."""
    with open(path, "rb") as f:
        if f.read(8) != b"!<arch>\n":
            raise ValueError("not an ar archive: " + path)
        while True:
            hdr = f.read(60)
            if len(hdr) < 60:
                break
            name = hdr[0:16].decode(errors="replace").strip()
            size = int(hdr[48:58].decode().strip())
            data = f.read(size)
            if size % 2 == 1:
                f.read(1)  # padding
            yield name.rstrip("/"), data

def extract_control(deb):
    for name, data in read_ar_members(deb):
        if name.startswith("control.tar"):
            if name.endswith(".gz"):
                tf = tarfile.open(fileobj=io.BytesIO(gzip.decompress(data)))
            elif name.endswith(".xz") or name.endswith(".lzma"):
                tf = tarfile.open(fileobj=io.BytesIO(lzma.decompress(data)))
            elif name.endswith(".bz2"):
                tf = tarfile.open(fileobj=io.BytesIO(bz2.decompress(data)))
            else:  # uncompressed
                tf = tarfile.open(fileobj=io.BytesIO(data))
            for m in tf.getmembers():
                if os.path.basename(m.name) == "control":
                    return tf.extractfile(m).read().decode("utf-8", "replace")
    raise ValueError("no control file in " + deb)

def parse_control(text):
    fields, key = {}, None
    for line in text.splitlines():
        if not line.strip():
            continue
        if line[0] in " \t" and key:
            fields[key] += "\n" + line.strip()
        elif ":" in line:
            key, val = line.split(":", 1)
            key = key.strip(); fields[key] = val.strip()
    return fields

# Field order Sileo/APT expect near the top of each stanza
ORDER = ["Package","Name","Version","Architecture","Maintainer","Author",
         "Section","Depends","Conflicts","Description","Depiction","Homepage","Icon"]

def stanza(fields, deb_path):
    b = open(deb_path, "rb").read()
    rel = "./debs/" + os.path.basename(deb_path)
    extra = {
        "Filename": rel,
        "Size": str(len(b)),
        "MD5sum": hashlib.md5(b).hexdigest(),
        "SHA1": hashlib.sha1(b).hexdigest(),
        "SHA256": hashlib.sha256(b).hexdigest(),
    }
    lines = []
    for k in ORDER:
        if k in fields:
            lines.append(f"{k}: {fields[k]}")
    for k, v in fields.items():
        if k not in ORDER:
            lines.append(f"{k}: {v}")
    for k in ("Filename","Size","MD5sum","SHA1","SHA256"):
        lines.append(f"{k}: {extra[k]}")
    return "\n".join(lines) + "\n"

def main():
    debs = sorted(f for f in os.listdir(DEBS) if f.endswith(".deb")) if os.path.isdir(DEBS) else []
    if not debs:
        print("No .deb files in debs/ — add one and run again.")
    stanzas = []
    for d in debs:
        p = os.path.join(DEBS, d)
        fields = parse_control(extract_control(p))
        stanzas.append(stanza(fields, p))
        print("indexed:", fields.get("Package"), fields.get("Version"))
    packages = "\n".join(stanzas)
    praw = packages.encode()
    open(os.path.join(ROOT, "Packages"), "wb").write(praw)
    gzip.open(os.path.join(ROOT, "Packages.gz"), "wb").write(praw)
    bz2.open(os.path.join(ROOT, "Packages.bz2"), "wb").write(praw)

    # Release with hashes over the Packages files
    rel = [f"{k}: {v}" for k, v in RELEASE_META.items()]
    files = ["Packages", "Packages.gz", "Packages.bz2"]
    md5, sha256 = ["MD5Sum:"], ["SHA256:"]
    for fn in files:
        data = open(os.path.join(ROOT, fn), "rb").read()
        md5.append(f" {hashlib.md5(data).hexdigest()} {len(data)} {fn}")
        sha256.append(f" {hashlib.sha256(data).hexdigest()} {len(data)} {fn}")
    release = "\n".join(rel + md5 + sha256) + "\n"
    open(os.path.join(ROOT, "Release"), "w").write(release)
    print("wrote Packages, Packages.gz, Packages.bz2, Release")

if __name__ == "__main__":
    main()
