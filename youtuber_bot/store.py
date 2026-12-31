"""Append-only SQLite storage."""

from __future__ import annotations

import sqlite3
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import TypeVar
from uuid import UUID

from .schemas import SCHEMA_VERSION, ApprovalRecord, Concept, Manifest, MetricRecord, PublishRecord

Record = TypeVar("Record", ApprovalRecord, PublishRecord, MetricRecord)

_TABLES = """
CREATE TABLE concepts (
    concept_id TEXT PRIMARY KEY NOT NULL,
    concept_hash TEXT NOT NULL,
    concept_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE renders (
    manifest_hash TEXT PRIMARY KEY NOT NULL,
    concept_id TEXT NOT NULL REFERENCES concepts(concept_id),
    manifest_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE TABLE approvals (
    id INTEGER PRIMARY KEY,
    manifest_hash TEXT NOT NULL REFERENCES renders(manifest_hash),
    record_json TEXT NOT NULL
);
CREATE TABLE publications (
    id INTEGER PRIMARY KEY,
    manifest_hash TEXT NOT NULL REFERENCES renders(manifest_hash),
    record_json TEXT NOT NULL
);
CREATE TABLE metrics (
    id INTEGER PRIMARY KEY,
    manifest_hash TEXT NOT NULL REFERENCES renders(manifest_hash),
    record_json TEXT NOT NULL
);
"""

# The insert trigger is necessary because INSERT OR REPLACE does not start
# delete triggers with the default SQLite settings.
_TRIGGERS = "".join(
    f"""
CREATE TRIGGER {table}_no_update BEFORE UPDATE ON {table}
BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END;
CREATE TRIGGER {table}_no_delete BEFORE DELETE ON {table}
BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END;
CREATE TRIGGER {table}_no_replace BEFORE INSERT ON {table}
WHEN EXISTS (SELECT 1 FROM {table} WHERE {key} = NEW.{key})
BEGIN SELECT RAISE(ABORT, '{table} is append-only'); END;
"""
    for table, key in (
        ("concepts", "concept_id"),
        ("renders", "manifest_hash"),
        ("approvals", "id"),
        ("publications", "id"),
        ("metrics", "id"),
    )
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class StoreError(RuntimeError):
    pass


class ConceptConflict(StoreError):
    """The id exists with different content."""


class Store:
    def __init__(self, path: Path, *, create: bool = False) -> None:
        if not create and not path.is_file():
            raise StoreError(f"{path} does not exist. Run the init command first.")
        if create:
            path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        try:
            self._db.execute("PRAGMA foreign_keys = ON")
            version = self._db.execute("PRAGMA user_version").fetchone()[0]
            tables = self._db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]
            if create and version == 0 and tables == 0:
                self._db.executescript(
                    f"BEGIN;{_TABLES}{_TRIGGERS}PRAGMA user_version = {SCHEMA_VERSION};COMMIT;"
                )
            elif version != SCHEMA_VERSION:
                raise StoreError(f"database schema is {version}, expected {SCHEMA_VERSION}")
        except BaseException:
            self._db.close()
            raise

    def __enter__(self) -> Store:
        return self

    def __exit__(self, *_: object) -> None:
        self._db.close()

    def add_concept(self, concept: Concept) -> bool:
        """Add a concept. Return False if the same concept exists."""
        if self._row("concepts", "concept_id", str(concept.concept_id)):
            if self.get_concept(concept.concept_id) != concept:
                raise ConceptConflict(f"concept {concept.concept_id} has different content")
            return False
        values = (str(concept.concept_id), concept.content_hash(), concept.canonical_json())
        with self._db:
            self._db.execute("INSERT INTO concepts VALUES (?, ?, ?, ?)", (*values, _now()))
        return True

    def get_concept(self, concept_id: UUID) -> Concept:
        row = self._row("concepts", "concept_id", str(concept_id))
        if row is None:
            raise StoreError(f"concept {concept_id} does not exist")
        concept = Concept.model_validate_json(row[2])
        if concept.content_hash() != row[1] or concept.concept_id != concept_id:
            raise StoreError(f"concept {concept_id} does not agree with its hash")
        return concept

    def add_render(self, manifest: Manifest) -> bool:
        """Add a render of a stored concept. Return False if the same render exists."""
        concept, manifest_hash = manifest.concept, manifest.content_hash()
        if self.get_concept(concept.concept_id) != concept:
            raise ConceptConflict(f"concept {concept.concept_id} has different content")
        if self._row("renders", "manifest_hash", manifest_hash):
            return False
        values = (manifest_hash, str(concept.concept_id), manifest.canonical_json())
        with self._db:
            self._db.execute("INSERT INTO renders VALUES (?, ?, ?, ?)", (*values, _now()))
        return True

    def get_render(self, manifest_hash: str) -> Manifest:
        row = self._row("renders", "manifest_hash", manifest_hash)
        if row is None:
            raise StoreError(f"render {manifest_hash} does not exist")
        manifest = Manifest.model_validate_json(row[2])
        if manifest.content_hash() != manifest_hash:
            raise StoreError(f"render {manifest_hash} does not agree with its hash")
        return manifest

    def renders(self, concept_id: UUID) -> list[str]:
        """Return the manifest hash of each render, the oldest first."""
        rows = self._db.execute(
            "SELECT manifest_hash FROM renders WHERE concept_id = ? ORDER BY rowid",
            (str(concept_id),),
        )
        return [row[0] for row in rows]

    def add_approval(self, record: ApprovalRecord) -> None:
        self._add("approvals", [record])

    def approvals(self, manifest_hash: str) -> list[ApprovalRecord]:
        return self._records("approvals", ApprovalRecord, manifest_hash)

    def add_publications(self, records: list[PublishRecord]) -> None:
        self._add("publications", records)

    def publications(self, manifest_hash: str) -> list[PublishRecord]:
        return self._records("publications", PublishRecord, manifest_hash)

    def add_metric(self, record: MetricRecord) -> None:
        self._add("metrics", [record])

    def metrics(self, manifest_hash: str) -> list[MetricRecord]:
        return self._records("metrics", MetricRecord, manifest_hash)

    def _row(self, table: str, key: str, value: str) -> tuple | None:
        return self._db.execute(f"SELECT * FROM {table} WHERE {key} = ?", (value,)).fetchone()

    def _add(self, table: str, records: Sequence[Record]) -> None:
        with self._db:
            self._db.executemany(
                f"INSERT INTO {table} (manifest_hash, record_json) VALUES (?, ?)",
                [(record.manifest_hash, record.canonical_json()) for record in records],
            )

    def _records(self, table: str, kind: type[Record], manifest_hash: str) -> list[Record]:
        rows = self._db.execute(
            f"SELECT record_json FROM {table} WHERE manifest_hash = ? ORDER BY id", (manifest_hash,)
        )
        records = [kind.model_validate_json(row[0]) for row in rows]
        if any(record.manifest_hash != manifest_hash for record in records):
            raise StoreError(f"a record in {table} does not agree with its manifest hash")
        return records
