"""Command line interface."""

from __future__ import annotations

import json
import sqlite3
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Optional
from uuid import UUID

import typer
import yaml
from pydantic import TypeAdapter

from .concept import create_concept, load_config
from .publisher import get_publisher
from .runs import check_render, render_dir, write_render
from .schemas import MAX_SEED, ApprovalRecord, EngineRecord, Manifest
from .store import Store

app = typer.Typer(no_args_is_help=True, add_completion=False)
ENGINES = TypeAdapter(tuple[EngineRecord, ...])



def _absolute(path: Path) -> Path:
    if not path.is_absolute():
        raise typer.BadParameter("use an absolute path")
    return path


# There are no default paths. A default would depend on the working directory
# and could put the data on a disk that does not survive the instance.
Db = Annotated[
    Path,
    typer.Option(
        "--db", envvar="YOUTUBER_BOT_DB", callback=_absolute, help="Absolute path of the database."
    ),
]
Runs = Annotated[
    Path,
    typer.Option(
        "--runs", envvar="YOUTUBER_BOT_RUNS", callback=_absolute, help="Absolute path of the runs."
    ),
]


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except (typer.Exit, typer.Abort):
        raise
    except (RuntimeError, ValueError, OSError, TypeError, sqlite3.Error, yaml.YAMLError) as error:
        typer.echo(f"error: {error}", err=True)
        raise typer.Exit(1) from error


@app.command()
def init(db: Db, runs: Runs) -> None:
    """Create the database and the run directory."""
    with _errors():
        with Store(db, create=True):
            runs.mkdir(parents=True, exist_ok=True)
        typer.echo(f"ready: {db}")


@app.command()
def create(
    config: Annotated[Path, typer.Option("--config", help="Niche configuration.")],
    seed: Annotated[int, typer.Option("--seed", min=0, max=MAX_SEED)],
    db: Db,
) -> None:
    """Create a concept from a configuration and a seed. Print the concept id."""
    with _errors(), Store(db) as store:
        concept = create_concept(load_config(config), seed)
        store.add_concept(concept)
        typer.echo(concept.concept_id)


@app.command()
def add_render(
    concept_id: UUID,
    files: Annotated[Path, typer.Argument(help="Directory with the files of the render.")],
    db: Db,
    runs: Runs,
    engines: Annotated[
        Optional[Path], typer.Option("--engines", help="JSON list of engine records.")
    ] = None,
) -> None:
    """Copy files as a new render of a concept. Print the manifest hash."""
    with _errors(), Store(db) as store:
        records = () if engines is None else ENGINES.validate_json(engines.read_bytes())
        manifest = write_render(runs, store.get_concept(concept_id), files, records)
        store.add_render(manifest)
        typer.echo(manifest.content_hash())


@app.command()
def show(concept_id: UUID, db: Db) -> None:
    """Show a concept and its renders."""
    with _errors(), Store(db) as store:
        concept = store.get_concept(concept_id).model_dump(mode="json")
        renders = [
            {
                "manifest_hash": manifest_hash,
                "approvals": [a.model_dump(mode="json") for a in store.approvals(manifest_hash)],
            }
            for manifest_hash in store.renders(concept_id)
        ]
        data = {"concept": concept, "renders": renders}
        typer.echo(json.dumps(data, indent=2, ensure_ascii=False))


@app.command()
def verify(manifest_hash: str, db: Db, runs: Runs) -> None:
    """Find changed, missing, or unexpected files of a render."""
    with _errors(), Store(db) as store:
        check_render(runs, store.get_render(manifest_hash))
        typer.echo(f"ok: {manifest_hash}")


def _approval_state(store: Store, manifest_hash: str) -> str:
    approvals = store.approvals(manifest_hash)
    if not approvals:
        return "approval: none (live publishing needs an approval)"
    return "\n".join(
        f"approval: {a.approver}, {a.approved_at.isoformat(timespec='seconds')}" for a in approvals
    )


def _describe(manifest: Manifest, directory: Path) -> str:
    concept = manifest.concept
    lines = [
        f"render:   {manifest.content_hash()}",
        f"concept:  {concept.concept_id}",
        f"niche:    {concept.niche}",
        f"channel:  {concept.channel} ({', '.join(concept.publish_targets)})",
        f"title:    {concept.topic}",
        f"format:   {concept.format}, {concept.duration_sec} s, language {concept.language}",
        f"files in: {directory}",
        *(f"  {f.path} ({f.size} bytes, sha256 {f.sha256})" for f in manifest.files),
        "engines:" if manifest.engines else "engines:  none recorded",
        # ASCII JSON, because a parameter can contain terminal control characters.
        *(f"  {json.dumps(e.model_dump(mode='json'))}" for e in manifest.engines),
    ]
    return "\n".join(lines)


@app.command()
def approve(
    manifest_hash: str,
    approver: Annotated[str, typer.Option("--approver", help="Name of the person who approves.")],
    db: Db,
    runs: Runs,
) -> None:
    """Approve one exact render for live publishing. A person must confirm."""
    with _errors():
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            raise RuntimeError("a person must approve in an interactive terminal")
        with Store(db) as store:
            manifest = store.get_render(manifest_hash)
            check_render(runs, manifest)
            typer.echo(_describe(manifest, render_dir(runs, manifest)))
            typer.echo(_approval_state(store, manifest_hash))
            typer.confirm(f"Do you, {approver!r}, approve this render?", abort=True)
            now = datetime.now(timezone.utc)
            store.add_approval(
                ApprovalRecord(manifest_hash=manifest_hash, approver=approver, approved_at=now)
            )
        typer.echo(f"approved: {manifest_hash}")


@app.command()
def publish(
    manifest_hash: str,
    db: Db,
    runs: Runs,
    mode: Annotated[str, typer.Option("--mode", help="Only dry-run is available.")] = "dry-run",
) -> None:
    """Record a simulated publication of a render."""
    with _errors():
        publisher = get_publisher(mode)
        with Store(db) as store:
            manifest = store.get_render(manifest_hash)
            check_render(runs, manifest)
            records = publisher.publish(manifest)
            store.add_publications(records)
            # Standard output has only the records.
            typer.echo(_approval_state(store, manifest_hash), err=True)
        for record in records:
            typer.echo(record.model_dump_json())


if __name__ == "__main__":
    app()
