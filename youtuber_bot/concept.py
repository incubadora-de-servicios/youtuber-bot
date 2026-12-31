"""Make a concept from a niche configuration and one root seed."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import TypeVar
from uuid import UUID, uuid5

import yaml

from .schemas import MAX_SEED, Concept, ConceptParams, NicheConfig

T = TypeVar("T")
CONCEPT_NAMESPACE = UUID("5b0c7f0e-6a51-4c0b-9a55-0d3f7c1e2a10")


def load_config(path: Path) -> NicheConfig:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return NicheConfig.model_validate_json(json.dumps(data))


def derive_seed(root: int, name: str) -> int:
    """Return a stable seed for one named part of the system."""
    digest = hashlib.sha256(f"{root}:{name}".encode()).digest()
    return int.from_bytes(digest[:8], "big") & MAX_SEED


def concept_id_for(params: ConceptParams) -> UUID:
    return uuid5(CONCEPT_NAMESPACE, params.canonical_json())


def create_concept(config: NicheConfig, seed: int) -> Concept:
    def pick(name: str, options: Sequence[T]) -> T:
        return options[derive_seed(seed, name) % len(options)]

    option = pick("format", config.formats)
    params = ConceptParams(
        niche=config.niche,
        channel=config.channel,
        language=config.language,
        format=option.format,
        topic=pick("topic", config.topics),
        duration_sec=pick("duration", option.durations_sec),
        tone=pick("tone", config.tones),
        humor_level=pick("humor", config.humor_levels),
        music_profile_id=(
            None if option.format == "explanatory" else pick("music", config.music_profile_ids)
        ),
        visual_profile_id=pick("visual", config.visual_profile_ids),
        publish_targets=config.publish_targets,
        seed=seed,
    )
    return Concept(**params.model_dump(), concept_id=concept_id_for(params))
