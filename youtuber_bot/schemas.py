"""Strict and immutable data contracts."""

from __future__ import annotations

import hashlib
import json
from pathlib import PurePosixPath
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, Field, model_validator

SCHEMA_VERSION = 1
MANIFEST_FILE = "manifest.json"
MAX_SEED = 2**63 - 1  # Largest integer that SQLite can store.

Format = Literal["ambient", "explanatory", "mixed"]
Tone = Literal["serious", "neutral", "satirical"]
Platform = Literal["youtube", "x"]
# The system name of a channel. It is not the id that a platform gives.
Channel = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=100)]
Language = Annotated[str, Field(pattern=r"^[a-z]{2}(-[A-Z]{2})?$")]
Seed = Annotated[int, Field(ge=0, le=MAX_SEED)]
Duration = Annotated[int, Field(ge=1, le=12 * 3600)]
Humor = Annotated[float, Field(ge=0, le=1)]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


def _unique(values: tuple) -> tuple:
    if len(set(values)) != len(values):
        raise ValueError("values must be unique")
    return values


def _printable(value: str) -> str:
    """Reject control characters, because a person reads this text in a terminal."""
    if not value.isprintable() or value != value.strip():
        raise ValueError("text must be printable, with no space at the start or the end")
    return value


def _safe_path(value: str) -> str:
    _printable(value)
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or "\\" in value or str(path) != value or value == ".":
        raise ValueError("path must be a normalized relative path")
    return value


Name = Annotated[str, Field(min_length=1, max_length=200), AfterValidator(_printable)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, allow_inf_nan=False)

    def canonical_json(self) -> str:
        """Return the one JSON form that is used for hashes and storage."""
        return json.dumps(
            self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )

    def content_hash(self) -> str:
        return hashlib.sha256(self.canonical_json().encode()).hexdigest()


class FormatOption(Contract):
    format: Format
    durations_sec: Annotated[tuple[Duration, ...], Field(min_length=1), AfterValidator(_unique)]


class NicheConfig(Contract):
    niche: Name
    channel: Channel
    language: Language
    topics: Annotated[tuple[Name, ...], Field(min_length=1), AfterValidator(_unique)]
    formats: Annotated[tuple[FormatOption, ...], Field(min_length=1)]
    tones: Annotated[tuple[Tone, ...], Field(min_length=1), AfterValidator(_unique)]
    humor_levels: Annotated[tuple[Humor, ...], Field(min_length=1), AfterValidator(_unique)]
    music_profile_ids: Annotated[tuple[Name, ...], AfterValidator(_unique)] = ()
    visual_profile_ids: Annotated[tuple[Name, ...], Field(min_length=1), AfterValidator(_unique)]
    publish_targets: Annotated[tuple[Platform, ...], Field(min_length=1), AfterValidator(_unique)]

    @model_validator(mode="after")
    def _check_formats(self) -> NicheConfig:
        names = [option.format for option in self.formats]
        _unique(tuple(names))
        if set(names) - {"explanatory"} and not self.music_profile_ids:
            raise ValueError("ambient and mixed formats need music_profile_ids")
        return self


class ConceptParams(Contract):
    """All values that define an experiment, without its id."""

    niche: Name
    channel: Channel
    language: Language
    format: Format
    topic: Name
    duration_sec: Duration
    tone: Tone
    humor_level: Humor
    music_profile_id: Name | None
    visual_profile_id: Name
    publish_targets: Annotated[tuple[Platform, ...], Field(min_length=1), AfterValidator(_unique)]
    seed: Seed


class Concept(ConceptParams):
    concept_id: UUID


class FileEntry(Contract):
    path: Annotated[str, Field(min_length=1), AfterValidator(_safe_path)]
    sha256: Sha256
    size: Annotated[int, Field(ge=0)]


class EngineParameter(Contract):
    name: Name
    value: bool | int | float | str | None


def _sort_parameters(values: tuple[EngineParameter, ...]) -> tuple[EngineParameter, ...]:
    _unique(tuple(value.name for value in values))
    return tuple(sorted(values, key=lambda value: value.name))


class EngineRecord(Contract):
    """The engine that made a part of a render.

    This record says how to make the part again. It does not promise equal bytes,
    because a GPU model can give different output on different hardware. The file
    hashes in the manifest are the record of the output.
    """

    role: Literal["speech", "music", "illustration"]
    name: Name
    version: Name
    # SHA-256 of the model file. For many files: of the sorted list of their hashes.
    # Use null only for an engine that has no model.
    model_hash: Sha256 | None
    parameters: Annotated[tuple[EngineParameter, ...], AfterValidator(_sort_parameters)]
    seed: Seed


def _sort_engines(values: tuple[EngineRecord, ...]) -> tuple[EngineRecord, ...]:
    return tuple(sorted(values, key=EngineRecord.canonical_json))


def _sort_files(values: tuple[FileEntry, ...]) -> tuple[FileEntry, ...]:
    paths = _unique(tuple(value.path for value in values))
    if MANIFEST_FILE in paths:
        raise ValueError("a manifest cannot contain itself")
    return tuple(sorted(values, key=lambda value: value.path))


class Manifest(Contract):
    """One render of a concept. The content hash is the id of the render."""

    schema_version: Literal[1] = SCHEMA_VERSION
    concept: Concept
    engines: Annotated[tuple[EngineRecord, ...], AfterValidator(_sort_engines)] = ()
    files: Annotated[tuple[FileEntry, ...], Field(min_length=1), AfterValidator(_sort_files)]


class ApprovalRecord(Contract):
    """A person approved one exact render. The system does not prove who the person is."""

    manifest_hash: Sha256
    approver: Name
    approved_at: AwareDatetime


class PublishRecord(Contract):
    manifest_hash: Sha256
    platform: Platform
    channel: Channel
    mode: Literal["dry-run"]
    title: Name
    created_at: AwareDatetime


class MetricRecord(Contract):
    manifest_hash: Sha256
    platform: Platform
    window_hours: Annotated[int, Field(ge=1)]
    impressions: Annotated[int, Field(ge=0)]
    ctr: Annotated[float, Field(ge=0, le=1)]
    # A replay can make mean retention larger than 1.
    retention: Annotated[float, Field(ge=0)]
    watch_time_sec: Annotated[float, Field(ge=0)]
    collected_at: AwareDatetime
