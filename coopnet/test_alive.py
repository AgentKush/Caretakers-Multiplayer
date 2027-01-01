"""game_gone: the game is watched through the handle coopnet holds, not a
tasklist subprocess every 3 s (it held the loop up 75-130 ms)."""
import argparse
import os
import subprocess
import sys
import threading
import time

import pytest

import coopnet

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows process handles")


def _child():
    return subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])


def _no_tasklist():
    raise AssertionError("tasklist with a handle at hand")


def test_handle_tells_when_the_game_ends(monkeypatch):
    monkeypatch.setattr(coopnet, "game_running", _no_tasklist)
    p = _child()
    try:
        game = coopnet.open_game(p.pid)
        assert game
        args = argparse.Namespace(gamepid=None, watchgame=True)
        assert coopnet.game_gone(args, game) is False
        p.kill()
        p.wait(10)
        assert coopnet.game_gone(args, game) is True
        assert coopnet.game_exit_code(game) == p.returncode & 0xFFFFFFFF
    finally:
        p.kill()


def test_handle_without_synchronize_reads_the_exit_code(monkeypatch):
    import ctypes
    monkeypatch.setattr(coopnet, "game_running", _no_tasklist)
    p = _child()
    try:
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        game = k.OpenProcess(0x1000, False, p.pid)     # no SYNCHRONIZE: the wait fails
        assert game
        args = argparse.Namespace(gamepid=None, watchgame=True)
        assert coopnet.game_gone(args, game) is False
        p.kill()
        p.wait(10)
        assert coopnet.game_gone(args, game) is True
    finally:
        p.kill()


def test_without_a_handle_tasklist_decides(monkeypatch):
    args = argparse.Namespace(gamepid=None, watchgame=True)
    monkeypatch.setattr(coopnet, "game_running", lambda: True)
    assert coopnet.game_gone(args, None) is False
    monkeypatch.setattr(coopnet, "game_running", lambda: False)
    assert coopnet.game_gone(args, None) is True
    # A handle that cannot tell (both calls fail) falls back the same way.
    assert coopnet.game_gone(args, 0x7FFFFFF0) is True
    monkeypatch.setattr(coopnet, "game_running", lambda: True)
    assert coopnet.game_gone(args, 0x7FFFFFF0) is False


def test_gamepid_path_is_unchanged(monkeypatch):
    monkeypatch.setattr(coopnet, "game_running", _no_tasklist)
    p = _child()
    try:
        args = argparse.Namespace(gamepid=p.pid, watchgame=False)
        assert coopnet.game_gone(args, None) is False
        p.kill()
        p.wait(10)
        assert coopnet.game_gone(args, None) is True
    finally:
        p.kill()


def test_the_game_of_the_shared_memory_is_watched_not_the_first_found(monkeypatch):
    """Two games on one PC: tasklist found the other one (2026-12-19)."""
    other, own = _child(), _child()
    try:
        monkeypatch.setattr(coopnet, "game_running", _no_tasklist)
        args = argparse.Namespace(gamepid=None, watchgame=True)
        game = coopnet.open_game(other.pid)
        assert coopnet.own_game(args, game, None, "CoopSync.x") == (game, None)
        game, watched = coopnet.own_game(args, game, None, f"CoopSync.{own.pid}.main")
        assert watched == own.pid
        assert coopnet.own_game(args, game, watched, f"CoopSync.{own.pid}.main") == (game, watched)
        assert coopnet.game_gone(args, game) is False
        own.kill()
        own.wait()
        assert coopnet.game_gone(args, game) is True
        # A memory left by a game that is gone changes nothing.
        assert coopnet.own_game(args, 5, None, "CoopSync.999999996.main") == (5, None)
        assert coopnet.own_game(argparse.Namespace(gamepid=1, watchgame=False), 5, None, f"CoopSync.{other.pid}.m") == (5, None)
    finally:
        for p in (other, own):
            p.kill()
            p.wait()


def test_neither_watches_nothing(monkeypatch):
    monkeypatch.setattr(coopnet, "game_running", _no_tasklist)
    assert coopnet.game_gone(argparse.Namespace(gamepid=None, watchgame=False), None) is False


def test_the_sign_of_life_is_never_read_empty(tmp_path):
    """Opened with "w" it was empty for a moment: the mod took coopnet for dead and
    started another."""
    path = tmp_path / "coopnet.alive"
    path.write_text("1")                   # shorter, from an older version
    coopnet.write_pulse(path)
    stop, seen = threading.Event(), set()

    def read():
        while not stop.is_set():
            seen.add(len(path.read_bytes()))
    t = threading.Thread(target=read)
    t.start()
    try:
        end = time.monotonic() + 1
        while time.monotonic() < end:
            coopnet.write_pulse(path)
    finally:
        stop.set()
        t.join()
    assert seen == {10}
    assert abs(int(path.read_text()) - time.time()) < 5


def test_one_coopnet_per_io_folder(tmp_path):
    a, b = str(tmp_path / "main"), str(tmp_path / "p2")
    first = coopnet.claim_dir(a)
    assert first
    assert coopnet.claim_dir(a.upper() + os.sep) is None
    other = coopnet.claim_dir(b)           # split screen, the bench: a folder each
    assert other
    coopnet.release_dir(first)
    again = coopnet.claim_dir(a)
    assert again
    for h in (again, other):
        coopnet.release_dir(h)


def _args(tmp_path, **kw):
    return argparse.Namespace(**{"dir": str(tmp_path), "gamepid": None, "watchgame": True, **kw})


def test_a_second_coopnet_for_the_same_game_gives_up(tmp_path, monkeypatch):
    monkeypatch.setattr(coopnet, "game_running", lambda: True)
    held = coopnet.claim_dir(str(tmp_path))
    try:
        assert coopnet.wait_for_dir(_args(tmp_path), wait=0.5) is None
    finally:
        coopnet.release_dir(held)


def test_a_game_started_again_gets_its_coopnet_once_the_last_one_lets_go(tmp_path, monkeypatch):
    monkeypatch.setattr(coopnet, "game_running", lambda: True)
    held = coopnet.claim_dir(str(tmp_path))
    threading.Timer(0.6, coopnet.release_dir, (held,)).start()
    claim = coopnet.wait_for_dir(_args(tmp_path), wait=10)
    assert claim
    coopnet.release_dir(claim)


def test_a_waiting_coopnet_whose_game_has_ended_does_not_start(tmp_path, monkeypatch):
    """It would save the ended session a second time, without its exit code."""
    monkeypatch.setattr(coopnet, "game_running", lambda: False)
    held = coopnet.claim_dir(str(tmp_path))
    threading.Timer(0.6, coopnet.release_dir, (held,)).start()
    assert coopnet.wait_for_dir(_args(tmp_path), wait=10) is None
    free = coopnet.claim_dir(str(tmp_path))
    assert free
    coopnet.release_dir(free)


def test_coopnet_waits_for_the_folder_before_it_writes_there(tmp_path):
    io, saves = tmp_path / "io", tmp_path / "save"
    io.mkdir()
    game = _child()
    held = coopnet.claim_dir(str(io))
    p = subprocess.Popen([sys.executable, coopnet.__file__, "--udp", "--listen", "47177", "--dir", str(io),
                          "--savedir", str(saves), "--gamepid", str(game.pid)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(2)
        assert p.poll() is None and not (io / "coopnet.pid").exists()
        coopnet.release_dir(held)
        held = 0
        end = time.monotonic() + 15
        while not (io / "coopnet.alive").exists() and time.monotonic() < end:
            time.sleep(0.1)
        # Not compared with p.pid: in a venv that is the launcher of the real python.
        assert (io / "coopnet.pid").read_text().isdigit()
        assert len((io / "coopnet.alive").read_bytes()) == 10
        assert coopnet.claim_dir(str(io)) is None
        game.kill()
        assert p.wait(20) == 0
    finally:
        coopnet.release_dir(held)
        for c in (p, game):
            c.kill()
            c.wait()
