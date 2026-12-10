"""Resumable, checksum-verified downloads, and reuse of files you already have."""
import hashlib
import os
import shutil
import urllib.request
import zipfile

CHUNK = 1024 * 1024
UNUSED_ENGINE_FILES = ("sd-server.exe", "start-server.bat", "start-server.sh")


class Cancelled(Exception):
    pass


def _check(cancel):
    if cancel.is_set():
        raise Cancelled


def sha256_of(path, cancel, progress=lambda done, total: None):
    digest, done, total = hashlib.sha256(), 0, path.stat().st_size
    with open(path, "rb") as handle:
        while chunk := handle.read(8 * CHUNK):
            _check(cancel)
            digest.update(chunk)
            done += len(chunk)
            progress(done, total)
    return digest.hexdigest()


def fetch(url, target, size, sha256, cancel, progress):
    """Download url to target. progress(stage, done, total) is called as it goes."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if have > size:
        part.unlink()
        have = 0
    if have < size:
        headers = {"User-Agent": "local-image-generator"}
        if have:
            headers["Range"] = f"bytes={have}-"
        request = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(request, timeout=60) as response:
            if have and response.status != 206:  # server ignored the range: start over
                have = 0
            with open(part, "ab" if have else "wb") as handle:
                while chunk := response.read(CHUNK):
                    _check(cancel)
                    handle.write(chunk)
                    have += len(chunk)
                    progress("Downloading", have, size)
    if part.stat().st_size != size:
        raise OSError(f"{target.name}: download incomplete, run setup again to resume.")
    if sha256_of(part, cancel, lambda d, t: progress("Verifying", d, t)) != sha256:
        part.unlink()
        raise OSError(f"{target.name}: checksum mismatch. The file was deleted; try again.")
    part.replace(target)


def reuse(folder, wanted, cancel, progress):
    """Bring in files found under folder instead of downloading them.

    wanted is a list of ModelFile. A file is accepted only if its checksum matches.
    It is hard-linked (no extra disk space) where possible, otherwise copied.
    Returns the names brought in.
    """
    missing = {f.name: f for f in wanted if not f.present}
    brought = []
    for directory, _, names in os.walk(folder):
        for name in names:
            item = missing.get(name)
            if not item:
                continue
            source = type(item.path)(directory) / name
            if source.stat().st_size != item.size:
                continue
            progress(f"Checking {name}", 0, item.size)
            if sha256_of(source, cancel,
                         lambda d, t: progress(f"Checking {name}", d, t)) != item.sha256:
                continue
            item.path.parent.mkdir(parents=True, exist_ok=True)
            item.path.unlink(missing_ok=True)
            try:
                os.link(source, item.path)
            except OSError:  # different drive or file system
                progress(f"Copying {name}", 0, item.size)
                shutil.copy2(source, item.path)
            brought.append(name)
            del missing[name]
    return brought


def unpack_engine(zips, destination):
    destination.mkdir(parents=True, exist_ok=True)
    for path in zips:
        with zipfile.ZipFile(path) as archive:
            for member in archive.namelist():
                if member not in UNUSED_ENGINE_FILES:
                    archive.extract(member, destination)
        path.unlink()
