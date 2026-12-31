import os
import pty
import subprocess
import sys
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from conftest import engine, make_media
from youtuber_bot.approval import ApprovalRequired, require_approval
from youtuber_bot.runs import RunError, render_dir, write_render
from youtuber_bot.schemas import ApprovalRecord
from youtuber_bot.store import Store, StoreError


def approval(manifest_hash, approver="Ana"):
    now = datetime.now(timezone.utc)
    return ApprovalRecord(manifest_hash=manifest_hash, approver=approver, approved_at=now)


@pytest.fixture
def render(store, manifest):
    store.add_render(manifest)
    return manifest.content_hash()


@pytest.fixture
def approve(tmp_path, runs):
    """Run the real command. Answer in a terminal, or send the answer through a pipe."""

    def run(manifest_hash, answer, terminal=True, approver="Ana"):
        command = [sys.executable, "-m", "youtuber_bot.cli", "approve", manifest_hash]
        command += ["--approver", approver]
        command += ["--db", str(tmp_path / "test.db"), "--runs", str(runs)]
        if not terminal:
            result = subprocess.run(command, input=answer, capture_output=True, text=True)
            return result.returncode, result.stdout + result.stderr
        main, child = pty.openpty()
        process = subprocess.Popen(command, stdin=child, stdout=child, stderr=child)
        os.close(child)
        os.write(main, answer.encode())
        text = b""
        try:
            while data := os.read(main, 65536):
                text += data
        except OSError:  # Linux reports the end of a terminal as an error.
            pass
        os.close(main)
        return process.wait(timeout=30), text.decode()

    return run


def test_gate_needs_an_approval(store, runs, manifest, render):
    with pytest.raises(ApprovalRequired):
        require_approval(store, runs, render)
    store.add_approval(approval(render))
    assert require_approval(store, runs, render) == manifest
    with pytest.raises(StoreError, match="does not exist"):
        require_approval(store, runs, "0" * 64)


def test_changed_render_needs_a_new_approval(tmp_path, store, runs, manifest, render, media):
    store.add_approval(approval(render))
    changes = [
        write_render(runs, manifest.concept, make_media(tmp_path / "b", "second"), [engine()]),
        write_render(runs, manifest.concept, media, [engine(version="2")]),
    ]
    for changed in changes:
        store.add_render(changed)
        with pytest.raises(ApprovalRequired):
            require_approval(store, runs, changed.content_hash())
        store.add_approval(approval(changed.content_hash()))
        assert require_approval(store, runs, changed.content_hash()) == changed
    assert require_approval(store, runs, render) == manifest


@pytest.mark.parametrize("name", ["video.mp4", "concept.json", "manifest.json"])
def test_gate_verifies_the_files_again(store, runs, manifest, render, name):
    store.add_approval(approval(render))
    (render_dir(runs, manifest) / name).write_text("changed")
    with pytest.raises(RunError, match=f"changed: {name}"):
        require_approval(store, runs, render)


def test_approval_needs_a_render_and_a_name(store):
    with pytest.raises(Exception, match="FOREIGN KEY"):
        store.add_approval(approval("0" * 64))
    for name in ("", "  ", "a\x1b[2K"):
        with pytest.raises(ValidationError):
            approval("0" * 64, name)


def test_mismatched_approval_row_is_an_error(store, runs, render):
    other = approval("0" * 64).canonical_json()
    store._db.execute(
        "INSERT INTO approvals (manifest_hash, record_json) VALUES (?, ?)", (render, other)
    )
    with pytest.raises(StoreError, match="does not agree"):
        require_approval(store, runs, render)


def test_person_approves_in_a_terminal(store, runs, manifest, render, approve):
    before = datetime.now(timezone.utc)
    code, text = approve(render, "y\n")
    assert code == 0, text
    concept = manifest.concept
    for shown in (render, concept.topic, concept.channel, "video.mp4", "test engine", str(runs)):
        assert shown in text
    [record] = store.approvals(render)
    assert record.approver == "Ana"
    assert before <= record.approved_at <= datetime.now(timezone.utc)
    assert require_approval(store, runs, render) == manifest


@pytest.mark.parametrize("answer", ["n\n", "\n", "\x04"])
def test_no_answer_is_not_an_approval(store, render, approve, answer):
    code, _ = approve(render, answer)
    assert code == 1
    assert store.approvals(render) == []


def test_input_that_is_not_interactive_is_refused(store, render, approve):
    code, text = approve(render, "y\n", terminal=False)
    assert code == 1 and "interactive terminal" in text
    assert store.approvals(render) == []


def test_changed_files_are_not_approved(store, runs, manifest, render, approve):
    (render_dir(runs, manifest) / "video.mp4").write_text("changed")
    code, text = approve(render, "y\n")
    assert code == 1 and "changed: video.mp4" in text and "approve this render" not in text
    assert store.approvals(render) == []
