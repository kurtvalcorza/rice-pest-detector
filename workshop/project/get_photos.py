"""Fetch the project's 21 trap photos and one published model, without the 1 GB dataset download.

    uv run --no-project --python 3.12 python get_photos.py ../../../agents-practice/count-pests

Writes photos/, truth.csv and model.onnx into that folder, and copies the brief, the record, the scoring
script and the inference contract there unless you already have them. Every download is checked against a known
SHA-256, and a file that is already there and correct is not fetched again. Standard library only.
"""

import argparse
import csv
import hashlib
import io
import shutil
import sys
import urllib.request
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from http.client import HTTPException
from pathlib import Path

HERE = Path(__file__).resolve().parent
COPIES = [HERE / "BRIEF.md", HERE / "PROJECT-RECORD.md", HERE / "score.py", HERE.parents[1] / "docs" / "inference-contract.md"]
ARCHIVE = "https://zenodo.org/api/records/20066074/files/datasets.zip/content"
ARCHIVE_BYTES = 1_005_857_218
MODEL = "https://www.kaggle.com/api/v1/models/kurtvalcorza/rice-pest-detector/onnx/rf-detr-m/3/download/model.onnx"
MODEL_SHA256 = "07161f11d2bfc390510627ddff72a8436045b1f79cccd00682f19359fe5c660f"
# What a lost connection or a damaged or changed archive can raise.
PROBLEMS = (OSError, HTTPException, zipfile.BadZipFile, zlib.error, EOFError, KeyError)


class RemoteFile(io.RawIOBase):
    """A file on a web server, read in pieces, so that one photo does not cost the whole archive."""

    def __init__(self, url: str, size: int):
        self.url, self.size, self.at = url, size, 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, offset, whence=io.SEEK_SET):
        self.at = {io.SEEK_SET: 0, io.SEEK_CUR: self.at, io.SEEK_END: self.size}[whence] + offset
        return self.at

    def readinto(self, buffer):
        if self.at >= self.size:
            return 0
        last = min(self.at + len(buffer), self.size) - 1
        request = urllib.request.Request(self.url, headers={"Range": f"bytes={self.at}-{last}"})
        with urllib.request.urlopen(request, timeout=60) as reply:
            if reply.status != 206:
                raise OSError("the server did not send part of the file")
            data = reply.read()
        if not 0 < len(data) <= len(buffer):
            raise OSError("the server sent the wrong part of the file")
        buffer[: len(data)] = data
        self.at += len(data)
        return len(data)


def sha256(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def is_ready(path: Path, expected: str) -> bool:
    return path.is_file() and sha256(path) == expected


def save(path: Path, chunks, expected: str) -> None:
    """Write to a temporary name first, so a broken download never looks finished."""
    part = path.with_name(path.name + ".part")
    try:
        with part.open("wb") as handle:
            for chunk in chunks:
                handle.write(chunk)
        if sha256(part) != expected:
            raise OSError(f"{path.name} does not match its SHA-256; run this again")
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)


def get_photos(folder: Path, rows: list[dict]) -> None:
    missing = [r for r in rows if not is_ready(folder / r["file"], r["sha256"])]
    if not missing:
        return
    print(f"Photos: fetching {len(missing)} of {len(rows)} ...", flush=True)
    remote = io.BufferedReader(RemoteFile(ARCHIVE, ARCHIVE_BYTES), 1 << 20)
    with zipfile.ZipFile(remote) as archive:
        for row in missing:
            save(folder / row["file"], [archive.read(row["archive_member"])], row["sha256"])


def get_model(path: Path) -> None:
    if is_ready(path, MODEL_SHA256):
        return
    print("Model: fetching RF-DETR-M, 122 MB ...", flush=True)
    with urllib.request.urlopen(MODEL, timeout=60) as reply:
        save(path, iter(lambda: reply.read(1 << 20), b""), MODEL_SHA256)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder", type=Path, help="your project folder; made if it does not exist")
    folder = parser.parse_args().folder
    photos = folder / "photos"
    photos.mkdir(parents=True, exist_ok=True)
    with (HERE / "photos.csv").open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    failed = False
    with ThreadPoolExecutor() as pool:
        jobs = {pool.submit(get_photos, photos, rows): "photos", pool.submit(get_model, folder / "model.onnx"): "model"}
        for job in as_completed(jobs):  # if one fails, say so at once and let the other finish
            try:
                job.result()
            except PROBLEMS as error:
                failed = True
                print(f"Could not get the {jobs[job]}: {error}. Run this again; finished files are kept.", file=sys.stderr)
    if failed:
        return 1
    with (folder / "truth.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["file", "rbb", "wsb"])
        writer.writerows([r["file"], r["rbb"], r["wsb"]] for r in rows)
    for source in COPIES:
        if not (folder / source.name).exists():
            shutil.copy(source, folder)
    print(f"Ready in {folder}: {len(rows)} photos, truth.csv and model.onnx, all checked.")
    print("Photos: Delena et al., Zenodo, doi.org/10.5281/zenodo.20066074, CC BY 4.0.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
