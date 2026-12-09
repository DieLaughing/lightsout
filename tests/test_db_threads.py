"""Request threads read while the refresh loop writes. Every reader must get whole rows, never an error or a half-read one."""
import sqlite3
import threading
import time

import pytest

from lightsout.db import Store
from lightsout.models import StandingRow, Standings


def _hammer(write, read, seconds: float = 2.0, readers: int = 4) -> list[str]:
    stop, errors = threading.Event(), []

    def loop(fn):
        while not stop.is_set():
            try:
                fn()
            except Exception as e:  # noqa: BLE001 - any failure is the bug
                errors.append(repr(e))

    threads = [threading.Thread(target=loop, args=(write,))] + [threading.Thread(target=loop, args=(read,))
                                                                 for _ in range(readers)]
    for t in threads:
        t.start()
    time.sleep(seconds)
    stop.set()
    for t in threads:
        t.join()
    return errors


def test_standings_read_while_the_refresh_saves(tmp_path):
    store = Store(tmp_path / "t.db")
    st = Standings(drivers=[StandingRow(i, f"Driver {i}", "Team", 100 - i) for i in range(1, 30)], season_label="2026")
    store.save_standings("f1", st)
    store.save_round("f1", 2026, "Abu Dhabi", "2026-12-06", {"race": [["Driver 1", 1]]})

    def read():
        assert len(store.standings("f1")["drivers"]) == 29
        assert store.rounds("f1", 2026)[0]["event"] == "Abu Dhabi"
        store.users()

    def write():
        store.save_standings("f1", st)
        store.save_round("f1", 2026, "Abu Dhabi", "2026-12-06", {"race": [["Driver 1", 1]]})
        store.record_run("f1", True)

    assert _hammer(write, read) == []


def test_tx_commits_once_and_a_failed_one_undoes_only_itself(tmp_path):
    store = Store(tmp_path / "t.db")
    other = sqlite3.connect(tmp_path / "t.db")   # another reader sees only committed data
    with store.tx():
        store.save_cached("a", {"n": 1})          # a save inside a tx joins it
        store.save_cached("b", {"n": 2})
        assert other.execute("SELECT COUNT(*) FROM profile").fetchone()[0] == 0
    assert other.execute("SELECT COUNT(*) FROM profile").fetchone()[0] == 2
    with pytest.raises(ValueError):
        with store.tx() as conn:
            conn.execute("DELETE FROM profile")
            raise ValueError("refused")
    assert store.cached("a")[0] == {"n": 1} and store.cached("b")[0] == {"n": 2}


def test_read_connections_cannot_write(tmp_path):
    with pytest.raises(sqlite3.OperationalError):
        Store(tmp_path / "t.db").read().execute("DELETE FROM profile")


def test_a_save_during_a_memo_build_marks_that_copy_old(tmp_path):
    store = Store(tmp_path / "t.db")

    def build_while_a_save_lands():
        store.version += 1   # what save() does when it commits mid-build
        return "built from the old data"

    assert store._memoised("k", None, build_while_a_save_lands) == "built from the old data"
    assert store._memoised("k", None, lambda: "fresh") == "fresh"   # not served from the stale copy
