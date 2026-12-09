"""Two rough edges around the output folder: `python main.py doctor` used to create it as a side
effect of checking it, and tools/ugc_make.py ignored VIDGEN_OUTPUT_DIR (the editor and main.py
read it). Neither fix touches how a video is rendered."""
from __future__ import annotations

from pathlib import Path

import pytest

from conftest import load_tool


@pytest.fixture
def config(outdir):
    import common
    return common.load_config()                    # the outdir fixture keeps config.local.yaml out


def row(rows, item: str) -> tuple[str, str]:
    return next((status, detail) for status, name, detail in rows if name == item)


def test_doctor_checks_the_output_folder_without_making_it(config, tmp_path):
    import doctor
    target = tmp_path / "not" / "there" / "yet"
    before = sorted(p.name for p in tmp_path.iterdir())
    rows = doctor.doctor_checks({**config, "output_dir": str(target)}, {})
    status, detail = row(rows, "output dir writable")
    assert status == "PASS" and str(target) in detail and "not there yet" in detail
    assert not (tmp_path / "not").exists()                              # a check makes nothing
    assert sorted(p.name for p in tmp_path.iterdir()) == before         # and leaves nothing behind where it tried


def test_doctor_still_passes_a_folder_that_exists_and_fails_one_that_cannot_be(config, tmp_path):
    import doctor
    there = tmp_path / "videos"
    there.mkdir()
    assert row(doctor.doctor_checks({**config, "output_dir": str(there)}, {}), "output dir writable") == ("PASS", str(there))
    assert list(there.iterdir()) == []
    (tmp_path / "a-file").write_text("not a folder", encoding="utf-8")
    status, detail = row(doctor.doctor_checks({**config, "output_dir": str(tmp_path / "a-file" / "runs")}, {}),
                         "output dir writable")
    assert status == "FAIL" and "a-file" in detail


@pytest.fixture
def ugc_make(monkeypatch, outdir):
    """tools/ugc_make.py with ugc.make replaced: it remembers where the video would have gone."""
    import common
    import ugc
    mod = load_tool("ugc_make")
    went: list[Path] = []

    def make(spec, render=True, log=print):
        went.append(common.runs_dir())
        return {"id": "20261209-130000-x", "made": False, "folder": str(ugc.root() / "20261209-130000-x"), "music": {}}
    monkeypatch.setattr(ugc, "make", make)
    mod.went = went
    return mod


def test_ugc_make_follows_vidgen_output_dir(ugc_make, monkeypatch, tmp_path, outdir, capsys):
    import ugc
    elsewhere = tmp_path / "videos"
    monkeypatch.setenv("VIDGEN_OUTPUT_DIR", str(elsewhere))
    assert ugc_make.main(["--template", "mei-wall-of-text", "--no-render"]) == 0
    assert ugc_make.went == [elsewhere] and ugc.root() == elsewhere / "_ugc"
    assert "created (not made)" in capsys.readouterr().out


def test_ugc_make_is_unchanged_without_the_variable(ugc_make, outdir, capsys):
    assert ugc_make.main(["--template", "mei-wall-of-text", "--no-render"]) == 0
    assert ugc_make.went == [outdir]


def test_a_relative_output_dir_is_under_vidgens_folder_as_for_main_py(monkeypatch, outdir):
    import common
    monkeypatch.setenv("VIDGEN_OUTPUT_DIR", "somewhere/else")
    assert common.use_env_output_dir() == common.ROOT / "somewhere" / "else" == common.peek_runs_dir()
    monkeypatch.setenv("VIDGEN_OUTPUT_DIR", "  ")
    assert common.use_env_output_dir() == common.ROOT / "somewhere" / "else"      # blank: left as it is


def test_the_worker_follows_vidgen_output_dir_for_its_lock_and_job_list(monkeypatch, outdir, tmp_path, capsys):
    worker = load_tool("growth_os_worker")
    monkeypatch.setattr(worker, "load_env", lambda: None)
    elsewhere = tmp_path / "videos"
    monkeypatch.setenv("VIDGEN_OUTPUT_DIR", str(elsewhere))
    assert worker.main(["--version"]) == 0
    assert worker._ledger_path() == elsewhere / "_growth_os" / "worker_jobs.json"
    assert not elsewhere.exists()                                       # named, not made
