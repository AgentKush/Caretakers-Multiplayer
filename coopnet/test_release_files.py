"""What a release is made of besides the program: the addresses in it, the release
text and the installer script (read as text, Inno Setup is only on the build machine)."""
import importlib.util
import pathlib
import re

import report

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = "Bemno/Caretakers-Multiplayer"


def _read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def _notes(monkeypatch, repo=None):
    monkeypatch.delenv("VT_API_KEY", raising=False)
    if repo:
        monkeypatch.setenv("GITHUB_REPOSITORY", repo)
    else:
        monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    spec = importlib.util.spec_from_file_location("release_notes", ROOT / ".github" / "release_notes.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_every_address_is_this_repos():
    """The updater, the AppImage and the verify command of a fork's build offered and
    checked the fork's files."""
    assert f'const REPO: &str = "{REPO}";' in _read("installer-linux/src/core.rs")
    assert f"AppPublisherURL=https://github.com/{REPO}\n" in _read("installer/caretakerz.iss")
    assert f"https://github.com/{REPO})" in report.AGENT
    readme = _read("README.md")
    assert f"https://github.com/{REPO}/releases/latest" in readme
    assert re.findall(r"--repo (\S+)", readme) == [REPO]


def _write_notes(tmp_path, m, monkeypatch, names):
    (tmp_path / "dist").mkdir(exist_ok=True)
    (tmp_path / "dist" / "SHA256SUMS.txt").write_text("".join(f"{'0' * 64}  {n}\n" for n in names))
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n\n## 1.2.3\n\n- Something\n\n## 1.2.2\n\n- Old\n", encoding="utf-8")
    monkeypatch.setattr(m, "ROOT", tmp_path)
    m.main("1.2.3", tmp_path / "notes.md")
    return (tmp_path / "notes.md").read_text(encoding="utf-8")


def test_release_notes_name_the_repo_that_built_them(tmp_path, monkeypatch):
    names = ["Caretakers-Multiplayer-Setup-1.2.3.exe", "Caretakers-Multiplayer-Setup-1.2.3.AppImage"]
    text = _write_notes(tmp_path, _notes(monkeypatch), monkeypatch, names)
    assert f"--repo {REPO}\n" in text and f"/{REPO}/actions/runs/" in text
    assert "All players need the same version" in text and "**Linux**" in text
    assert "- Something" in text and "- Old" not in text
    # The nightly repo runs the same file and builds no AppImage.
    text = _write_notes(tmp_path, _notes(monkeypatch, REPO + "-nightly"), monkeypatch, names[:1])
    assert f"--repo {REPO}-nightly\n" in text and "**Linux**" not in text


def test_the_silent_update_waits_for_the_game_and_for_steam():
    iss = _read("installer/caretakerz.iss")
    run = [l for l in iss.split("[Run]")[1].split("[Code]")[0].splitlines() if l.startswith("Filename:")]
    assert len(run) == 1 and "steam://rungameid/1783560" in run[0]
    # Not at once: Steam still counts the game as running and answers "game already running".
    assert re.search(r"ping -n [89] 127\.0\.0\.1 >nul & start", run[0])
    wait = iss.split("procedure WaitForGame;")[1].split("\nend;")[0]
    assert "while StillRunning and (I < 120) do" in wait and "Sleep(500)" in wait and "I := I + 1" in wait
    query = iss.split("function StillRunning")[1].split("\nend;")[0]
    for exe in ("VoyageSteam-Win64-Shipping.exe", "Voyage.exe", "coopnet.exe"):
        assert f"Name = ''{exe}''" in query
    setup = iss.split("function InitializeSetup")[1].split("\nend;")[0]
    assert setup.index("if RestartGame then WaitForGame;") < setup.index("if RestartGame or WizardSilent then Exit;")
