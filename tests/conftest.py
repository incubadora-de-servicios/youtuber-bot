from pathlib import Path

import pytest

from youtuber_bot.concept import create_concept, load_config
from youtuber_bot.runs import write_render
from youtuber_bot.schemas import EngineParameter, EngineRecord
from youtuber_bot.store import Store

CONFIGS = Path(__file__).parent.parent / "config"
AMBIENT = CONFIGS / "ambient_medieval_fantasy.yaml"
EXPLANATORY = CONFIGS / "explanatory_home_electricity.yaml"
CONFIG = EXPLANATORY


def engine(**changes):
    values = dict(
        role="speech",
        name="test engine",
        version="1.0",
        model_hash="a" * 64,
        parameters=(EngineParameter(name="speed", value=1.0),),
        seed=5,
    )
    return EngineRecord(**{**values, **changes})


def make_media(path, text="first"):
    """Make small files that take the place of real media."""
    (path / "audio").mkdir(parents=True)
    (path / "video.mp4").write_text(f"{text} video")
    (path / "audio" / "voice.wav").write_text("voice")
    return path


@pytest.fixture
def config():
    return load_config(CONFIG)


@pytest.fixture
def concept(config):
    return create_concept(config, 7)


@pytest.fixture
def runs(tmp_path):
    path = tmp_path / "runs"
    path.mkdir()
    return path


@pytest.fixture
def media(tmp_path):
    return make_media(tmp_path / "media")


@pytest.fixture
def manifest(runs, concept, media):
    return write_render(runs, concept, media, [engine()])


@pytest.fixture
def store(tmp_path, concept):
    with Store(tmp_path / "test.db", create=True) as value:
        value.add_concept(concept)
        yield value
