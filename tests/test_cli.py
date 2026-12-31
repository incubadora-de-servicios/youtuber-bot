import json
import os
import socket
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import pytest
from typer.testing import CliRunner

from conftest import AMBIENT, CONFIG, engine, make_media
from youtuber_bot.cli import app
from youtuber_bot.publisher import LivePublishingUnavailable, get_publisher
from youtuber_bot.schemas import ApprovalRecord
from youtuber_bot.store import Store


@pytest.fixture
def run(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    monkeypatch.setenv("YOUTUBER_BOT_DB", str(tmp_path / "bot.db"))
    monkeypatch.setenv("YOUTUBER_BOT_RUNS", str(tmp_path / "runs"))
    yield lambda *args: CliRunner().invoke(app, [str(arg) for arg in args])
    assert list(work.iterdir()) == []  # No command uses the working directory.


def output(result):
    assert result.exit_code == 0, result.output
    return result.output.strip()


@pytest.fixture
def concept_id(run):
    output(run("init"))
    return output(run("create", "--config", CONFIG, "--seed", 7))


@pytest.fixture
def render(run, concept_id, media):
    return output(run("add-render", concept_id, media))


def open_store():
    return Store(Path(os.environ["YOUTUBER_BOT_DB"]))


def publications(manifest_hash):
    with open_store() as store:
        return store.publications(manifest_hash)


def test_full_dry_run_uses_no_network(run, render, monkeypatch):
    def no_network(*_, **__):
        raise AssertionError("network use")

    monkeypatch.setattr(socket, "socket", no_network)
    monkeypatch.setattr(socket, "getaddrinfo", no_network)
    output(run("verify", render))
    output(run("publish", render))
    assert [r.platform for r in publications(render)] == ["youtube", "x"]
    assert {r.mode for r in publications(render)} == {"dry-run"}


def test_each_niche_publishes_to_its_own_channel(run, render, media):
    ambient = output(run("create", "--config", AMBIENT, "--seed", 7))
    other = output(run("add-render", ambient, media))
    output(run("publish", render))
    output(run("publish", other))
    channels = [{r.channel for r in publications(value)} for value in (render, other)]
    assert channels == [
        {"placeholder-explanatory-home-electricity"},
        {"placeholder-ambient-medieval-fantasy"},
    ]


def test_commands_can_run_again(run, concept_id, render, media):
    output(run("init"))
    assert output(run("create", "--config", CONFIG, "--seed", 7)) == concept_id
    assert output(run("add-render", concept_id, media)) == render


def test_show_lists_all_renders(run, concept_id, render, tmp_path):
    engines = tmp_path / "engines.json"
    engines.write_text(json.dumps([engine().model_dump(mode="json")]))
    media = make_media(tmp_path / "second", "second")
    second = output(run("add-render", concept_id, media, "--engines", engines))
    data = json.loads(output(run("show", concept_id)))
    assert data["concept"]["concept_id"] == concept_id
    assert [r["manifest_hash"] for r in data["renders"]] == [render, second]
    with open_store() as store:
        assert store.get_render(second).engines == (engine(),)
    engines.write_text('[{"role": "speech"}]')
    assert run("add-render", concept_id, media, "--engines", engines).exit_code == 1


def test_live_mode_fails(run, render):
    with pytest.raises(LivePublishingUnavailable):
        get_publisher("live")
    result = run("publish", render, "--mode", "live")
    assert result.exit_code == 1
    assert "live publishing is not available" in result.output
    assert publications(render) == []


def test_dry_run_shows_the_approval_state(run, render):
    assert "approval: none" in output(run("publish", render))
    with open_store() as store:
        now = datetime.now(timezone.utc)
        store.add_approval(ApprovalRecord(manifest_hash=render, approver="Ana", approved_at=now))
    assert "approval: Ana, " in output(run("publish", render))


def test_changed_render_is_not_published(run, concept_id, render, tmp_path):
    (tmp_path / "runs" / concept_id / render / "video.mp4").write_text("changed")
    assert run("verify", render).exit_code == 1
    assert run("publish", render).exit_code == 1
    assert publications(render) == []


def test_errors_are_clear(run, tmp_path, media):
    missing_db = run("create", "--config", CONFIG, "--seed", 7)
    assert missing_db.exit_code == 1 and "init" in missing_db.output
    assert not (tmp_path / "bot.db").exists()
    run("init")
    assert "does not exist" in run("show", UUID(int=1)).output
    assert "does not exist" in run("verify", "0" * 64).output
    assert "does not exist" in run("add-render", UUID(int=1), media).output
    (tmp_path / "bad.yaml").write_text("niche: [")
    assert run("create", "--config", tmp_path / "bad.yaml", "--seed", 7).exit_code == 1


def test_path_options_replace_the_environment(run, tmp_path):
    other = ("--db", tmp_path / "other" / "a.db", "--runs", tmp_path / "other" / "runs")
    assert run("init", *other).exit_code == 0
    assert (tmp_path / "other" / "a.db").is_file() and (tmp_path / "other" / "runs").is_dir()
    assert not (tmp_path / "bot.db").exists() and not (tmp_path / "runs").exists()


@pytest.mark.parametrize("variable", ["YOUTUBER_BOT_DB", "YOUTUBER_BOT_RUNS"])
@pytest.mark.parametrize("value", [None, "", "relative/path", "~/path"])
def test_storage_paths_must_be_given_and_absolute(run, monkeypatch, tmp_path, variable, value):
    if value is None:
        monkeypatch.delenv(variable)
    else:
        monkeypatch.setenv(variable, value)
    assert run("init").exit_code == 2
    assert not (tmp_path / "bot.db").exists()
