import sqlite3
from datetime import datetime, timezone

import pytest

from conftest import engine, make_media
from youtuber_bot.publisher import DryRunPublisher
from youtuber_bot.runs import RunError, render_dir, verify_render, write_render
from youtuber_bot.schemas import ApprovalRecord, MetricRecord
from youtuber_bot.store import ConceptConflict, Store, StoreError

TABLES = {
    "concepts": "concept_id",
    "renders": "manifest_hash",
    "approvals": "id",
    "publications": "id",
    "metrics": "id",
}


def metric(manifest):
    return MetricRecord(
        manifest_hash=manifest.content_hash(),
        platform="x",
        window_hours=24,
        impressions=100,
        ctr=0.1,
        retention=0.5,
        watch_time_sec=20.0,
        collected_at=datetime.now(timezone.utc),
    )


def fill(store, manifest):
    store.add_concept(manifest.concept)
    store.add_render(manifest)
    now, manifest_hash = datetime.now(timezone.utc), manifest.content_hash()
    store.add_approval(
        ApprovalRecord(manifest_hash=manifest_hash, approver="Ana", approved_at=now)
    )
    store.add_publications(DryRunPublisher().publish(manifest))
    store.add_metric(metric(manifest))


def files_in(path):
    return sorted(p.relative_to(path).as_posix() for p in path.rglob("*") if p.is_file())


def test_records_survive_reopen(tmp_path, manifest):
    path, manifest_hash = tmp_path / "a.db", manifest.content_hash()
    records = DryRunPublisher().publish(manifest)
    with Store(path, create=True) as store:
        assert store.add_concept(manifest.concept) is True
        assert store.add_concept(manifest.concept) is False
        assert store.add_render(manifest) is True
        assert store.add_render(manifest) is False
        store.add_publications(records)
        store.add_metric(metric(manifest))
    with Store(path) as store:
        assert store.get_concept(manifest.concept.concept_id) == manifest.concept
        assert store.get_render(manifest_hash) == manifest
        assert store.publications(manifest_hash) == records
        assert len(store.metrics(manifest_hash)) == 1


def test_one_concept_has_many_renders(tmp_path, runs, store, manifest, media):
    renders = [
        manifest,
        write_render(runs, manifest.concept, make_media(tmp_path / "b", "second"), [engine()]),
        write_render(runs, manifest.concept, media, [engine(seed=6)]),
    ]
    for render in renders:
        assert store.add_render(render) is True
    hashes = [render.content_hash() for render in renders]
    assert len(set(hashes)) == 3
    assert store.renders(manifest.concept.concept_id) == hashes
    concept_dir = runs / str(manifest.concept.concept_id)
    assert sorted(p.name for p in concept_dir.iterdir()) == sorted(hashes)
    for render in renders:
        assert store.get_render(render.content_hash()) == render
        assert verify_render(runs, render) == []
    # A problem in one render has no effect on the others.
    (render_dir(runs, renders[0]) / "video.mp4").write_text("changed")
    assert [bool(verify_render(runs, render)) for render in renders] == [True, False, False]


def test_same_id_with_different_concept_fails(store, manifest):
    other = manifest.concept.model_copy(update={"topic": "other"})
    with pytest.raises(ConceptConflict):
        store.add_concept(other)
    with pytest.raises(ConceptConflict):
        store.add_render(manifest.model_copy(update={"concept": other}))
    assert store.get_concept(manifest.concept.concept_id) == manifest.concept
    assert store.renders(manifest.concept.concept_id) == []


@pytest.mark.parametrize("table", TABLES)
@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE {0} SET {1} = {1}",
        "DELETE FROM {0}",
        "INSERT OR REPLACE INTO {0} SELECT * FROM {0}",
    ],
)
def test_database_rejects_changes(tmp_path, manifest, table, statement):
    path = tmp_path / "a.db"
    with Store(path, create=True) as store:
        fill(store, manifest)
    # A separate connection shows that the database applies the rule.
    db = sqlite3.connect(path)
    before = db.execute(f"SELECT * FROM {table}").fetchall()
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute(statement.format(table, TABLES[table]))
    assert before and db.execute(f"SELECT * FROM {table}").fetchall() == before
    db.close()


def test_records_need_a_render_and_a_render_needs_a_concept(tmp_path, store, manifest):
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        store.add_metric(metric(manifest))
    with Store(tmp_path / "empty.db", create=True) as empty:
        with pytest.raises(StoreError, match="does not exist"):
            empty.add_render(manifest)


def test_unknown_schema_version_fails(tmp_path):
    path = tmp_path / "a.db"
    db = sqlite3.connect(path)
    db.execute("PRAGMA user_version = 99")
    db.close()
    for create in (True, False):
        with pytest.raises(StoreError, match="99"):
            Store(path, create=create)


def test_verify_finds_file_problems(runs, manifest):
    path = render_dir(runs, manifest)
    assert files_in(path) == ["audio/voice.wav", "concept.json", "manifest.json", "video.mp4"]
    assert verify_render(runs, manifest) == []
    for name in files_in(path):
        original = (path / name).read_bytes()
        # The size stays the same, so only the hash can show the change.
        (path / name).write_bytes(bytes([original[0] ^ 1]) + original[1:])
        assert verify_render(runs, manifest) == [f"changed: {name}"]
        (path / name).unlink()
        assert verify_render(runs, manifest) == [f"missing: {name}"]
        (path / name).write_bytes(original)
    (path / "extra").touch()
    (path / "link").symlink_to(path / "audio")
    assert verify_render(runs, manifest) == ["unexpected: extra", "unexpected: link"]


def test_write_render_keeps_the_files_that_exist(runs, manifest, media):
    assert write_render(runs, manifest.concept, media, [engine()]) == manifest
    path = render_dir(runs, manifest) / "video.mp4"
    path.write_text("changed")
    with pytest.raises(RunError, match="changed: video.mp4"):
        write_render(runs, manifest.concept, media, [engine()])
    assert path.read_text() == "changed"
    assert len(list(path.parent.parent.iterdir())) == 1


def test_failed_write_leaves_no_partial_render(runs, concept, media, monkeypatch):
    def fail(*_):
        raise OSError("disk error")

    monkeypatch.setattr("youtuber_bot.runs.os.fsync", fail)
    with pytest.raises(OSError, match="disk error"):
        write_render(runs, concept, media)
    assert list((runs / str(concept.concept_id)).iterdir()) == []


def test_bad_sources_are_rejected(tmp_path, runs, concept, media):
    empty = tmp_path / "empty"
    empty.mkdir()
    for source in (empty, tmp_path / "missing"):
        with pytest.raises(RunError):
            write_render(runs, concept, source)
    (media / "manifest.json").touch()
    with pytest.raises(RunError, match="manifest.json"):
        write_render(runs, concept, media)
    (media / "manifest.json").unlink()
    (media / "link").symlink_to(media / "video.mp4")
    with pytest.raises(RunError, match="regular file"):
        write_render(runs, concept, media)
    assert list(runs.iterdir()) == []


def test_missing_runs_directory_is_an_error(tmp_path, concept, media):
    with pytest.raises(RunError, match="storage"):
        write_render(tmp_path / "missing", concept, media)
    assert not (tmp_path / "missing").exists()
