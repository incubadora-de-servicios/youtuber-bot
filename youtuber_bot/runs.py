"""Files for each render in runs/<concept_id>/<manifest_hash>/."""

from __future__ import annotations

import hashlib
import io
import os
import shutil
from collections.abc import Sequence
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from .schemas import MANIFEST_FILE, Concept, EngineRecord, FileEntry, Manifest

CONCEPT_FILE = "concept.json"
CHUNK = 1024 * 1024  # A video can be larger than the memory.


class RunError(RuntimeError):
    """The files of a render are not correct."""


def render_dir(runs_dir: Path, manifest: Manifest) -> Path:
    return runs_dir / str(manifest.concept.concept_id) / manifest.content_hash()


def _copy(source: BinaryIO, target: Path, name: str) -> FileEntry:
    """Write a new file and return its entry. The hash is of the bytes that were written."""
    path = target / name
    path.parent.mkdir(parents=True, exist_ok=True)
    digest, size = hashlib.sha256(), 0
    with path.open("xb") as stream:
        while chunk := source.read(CHUNK):
            stream.write(chunk)
            digest.update(chunk)
            size += len(chunk)
        stream.flush()
        os.fsync(stream.fileno())
    return FileEntry(path=name, sha256=digest.hexdigest(), size=size)


def _sync_dir(path: Path) -> None:
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _source_files(source: Path) -> list[str]:
    if not source.is_dir():
        raise RunError(f"{source} is not a directory")
    names = []
    for path in sorted(source.rglob("*")):
        name = path.relative_to(source).as_posix()
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise RunError(f"{name!r} is not a regular file")
        if path.is_file():
            names.append(name)
    if not names:
        raise RunError(f"{source} has no files")
    if reserved := {CONCEPT_FILE, MANIFEST_FILE}.intersection(names):
        raise RunError(f"the system writes these files: {', '.join(sorted(reserved))}")
    return names


def write_render(
    runs_dir: Path, concept: Concept, source: Path, engines: Sequence[EngineRecord] = ()
) -> Manifest:
    """Copy the files of one render. The render directory appears only when it is complete."""
    names = _source_files(source)
    if not runs_dir.is_dir():
        raise RunError(f"{runs_dir} does not exist. Is the storage connected?")
    concept_dir = runs_dir / str(concept.concept_id)
    concept_dir.mkdir(exist_ok=True)
    staging = concept_dir / f".tmp-{uuid4().hex}"
    staging.mkdir()
    try:
        entries = [_copy(io.BytesIO(concept.canonical_json().encode()), staging, CONCEPT_FILE)]
        for name in names:
            with (source / name).open("rb") as stream:
                entries.append(_copy(stream, staging, name))
        manifest = Manifest(concept=concept, engines=tuple(engines), files=tuple(entries))
        _copy(io.BytesIO(manifest.canonical_json().encode()), staging, MANIFEST_FILE)
        target = render_dir(runs_dir, manifest)
        if target.exists():
            check_render(runs_dir, manifest)
        else:
            for path in (staging, *(p for p in staging.rglob("*") if p.is_dir())):
                _sync_dir(path)
            staging.rename(target)
            _sync_dir(concept_dir)
            _sync_dir(runs_dir)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return manifest


def verify_render(runs_dir: Path, manifest: Manifest) -> list[str]:
    """Compare the files with the stored manifest. Return all problems."""
    root = render_dir(runs_dir, manifest)
    expected = {entry.path: (entry.sha256, entry.size) for entry in manifest.files}
    data = manifest.canonical_json().encode()
    expected[MANIFEST_FILE] = (hashlib.sha256(data).hexdigest(), len(data))

    problems = []
    for name, (digest, size) in sorted(expected.items()):
        path = root / name
        if path.is_symlink() or not path.is_file():
            problems.append(f"missing: {name}")
        elif path.stat().st_size != size or _file_hash(path) != digest:
            problems.append(f"changed: {name}")
    if root.is_dir():
        for path in sorted(root.rglob("*")):
            name = path.relative_to(root).as_posix()
            if (path.is_symlink() or not path.is_dir()) and name not in expected:
                problems.append(f"unexpected: {name}")
    return problems


def _file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(CHUNK):
            digest.update(chunk)
    return digest.hexdigest()


def check_render(runs_dir: Path, manifest: Manifest) -> None:
    if problems := verify_render(runs_dir, manifest):
        raise RunError("verification failed: " + "; ".join(problems))
