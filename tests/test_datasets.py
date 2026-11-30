"""Datasets (one experiment each, explicit genotype x manipulation groups), run metadata, per-dataset
counterbalancing, the setup/review panels, the --metadata runner and the run console."""

import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)

from flyclopszero.datasets import schema as S  # noqa: E402
from flyclopszero.datasets.autofill import cohorts, suggest_pre  # noqa: E402
from flyclopszero.datasets.store import DataRoot, counts_for_balancing, load_meta, new_meta, run_state, save_meta  # noqa: E402

EXP = {"id": "strip/gradient_motion", "loop": "open", "assay": "strip", "summary": "", "balanced": True, "legacy": [], "duration_s": 1260.0}


def _pre(**kw):
    p = {"dataset": "ds", "experiment": EXP["id"], "loop": "open", "date": "20261127", "time": "10:00:00", "run_number": 1,
         "rig_id": "fcz1", "experimenter": "RU1", "sex": "male", "num_males": 3, "num_females": 0,
         "genotype_male": "OrcoCsChr", "dob_male": "20261122", "species_male": "Drosophila melanogaster", "assay_type": "strip",
         "manipulation_male": "none", "starvation_h": 2}
    p.update(kw)
    return S.normalise_pre(p)


def _add_run(ds, pre, status="completed", decision="include", order=None):
    ds.add_group(S.group_label(pre))
    d = os.path.join(ds.group_dir(S.group_label(pre)), pre["run_tag"])
    os.makedirs(d)
    m = new_meta(ds.name, pre["experiment"], pre)
    m["run"] = {"status": status}
    m["post"] = {"decision": decision} if decision else {}
    if order:
        m["balance"] = {"order": {"order": order}}
    save_meta(d, m)
    return d


def test_run_tag_and_normalise():
    p = _pre()
    assert p["run_tag"] == "20261127_RU1_bh_ol_r01_fcz1_3m_0f"
    assert p["age_male"] == 5 and p["genotype_female"] == "" and p["n_targets"] == 3
    m = _pre(sex="mixed", num_males=2, num_females=3, loop="mixed")
    assert m["genotype_female"] == "OrcoCsChr" and m["dob_female"] == "20261122"  # females default to the males' cohort
    assert m["run_tag"].endswith("_bh_mixed_r01_fcz1_2m_3f")
    d = _pre(sex="mixed", num_males=2, num_females=3, females_differ=True, genotype_female="CS", dob_female="20261120")
    assert S.group_label(d) == "M:OrcoCsChr | F:CS" and d["age_female"] == 7
    assert S.group_folder(S.group_label(d)) == "M-OrcoCsChr_F-CS" and S.group_folder("w1118; UAS-x/+") == "w1118-UAS-x-+" and S.group_folder("Orco_Gal4") == "Orco_Gal4"
    f = _pre(sex="female", num_males=0, num_females=4, genotype_female="CS", dob_female="20261121", genotype_male="X")
    assert f["genotype_male"] == "" and f["num_males"] == 0 and f["run_tag"].endswith("_0m_4f")
    assert S.validate_pre(p) == []
    assert any("starvation" in e for e in S.validate_pre(_pre(starvation_h=""))) and S.validate_pre(_pre(starvation_h=0)) == []
    # group = genotype x manipulation
    assert S.group_label(_pre(manipulation_male="ATR")) == "OrcoCsChr [ATR]" and S.group_label(_pre(manipulation_male="none")) == "OrcoCsChr"
    assert S.group_folder("OrcoCsChr [ATR]") == "OrcoCsChr__ATR"
    assert S.group_label(_pre(sex="mixed", num_males=1, num_females=1, females_differ=True, genotype_female="OrcoCsChr", dob_female="20261122",
                              manipulation_female="ATR")) == "M:OrcoCsChr | F:OrcoCsChr [ATR]"
    assert S.balance_cell(_pre(manipulation_male="ATR"), "x") != S.balance_cell(_pre(), "x")
    # age entered -> DOB derived
    assert S.dob_from_age(5, "20261127") == "20261122" and S.dob_from_age(0, "20260301") == "20260301"
    assert any("genotype" in e for e in S.validate_pre(_pre(genotype_male="")))
    assert any("after the experiment" in e for e in S.validate_pre(_pre(dob_male="20261201")))
    assert any("mixed" in e for e in S.validate_pre(_pre(sex="mixed", num_males=3, num_females=0)))


def test_dataset_store_and_balancing(tmp_path):
    root = DataRoot(str(tmp_path))
    ds = root.create("ds", EXP["id"], "test dataset", {"experimenter": "RU1"})
    other = root.create("other", EXP["id"])
    assert ds.experiment == EXP["id"] and ds.groups == []
    with pytest.raises(ValueError):
        root.create("_bad", EXP["id"])
    with pytest.raises(ValueError):
        root.create("noexp", "")
    with pytest.raises(FileExistsError):
        root.create("ds", EXP["id"])
    a = ["burn_in", "gradient", "grating"]
    b = ["gradient", "burn_in", "grating"]
    d1 = _add_run(ds, _pre(run_number=1), order=a)
    _add_run(ds, _pre(run_number=2), order=b, decision="reject")  # rejected: frees its slot
    _add_run(ds, _pre(run_number=3), order=b, status="stopped")  # incomplete: not counted
    _add_run(ds, _pre(run_number=4, genotype_male="CS"), order=b)  # other genotype: other cell
    _add_run(ds, _pre(run_number=5, sex="female", num_males=0, num_females=3, genotype_female="OrcoCsChr", dob_female="20261122"), order=b)
    _add_run(ds, _pre(run_number=6), order=b, decision=None)  # awaiting review: not counted
    _add_run(other, _pre(dataset="other", run_number=7), order=b)  # other dataset: separate history
    assert d1 == os.path.join(ds.path, "OrcoCsChr", "20261127_RU1_bh_ol_r01_fcz1_3m_0f")  # dataset/genotype/run
    assert ds.groups == ["OrcoCsChr", "CS"]
    cell = S.balance_cell(_pre(), EXP["id"])
    assert ds.order_history(cell) == [a]
    assert other.order_history(cell) == [b]
    assert ds.cell_counts(cell) == {"included": 1, "rejected": 1, "incomplete": 1, "awaiting_review": 1}
    assert [run_state(m) for m in ds.runs()].count("awaiting_review") == 1
    assert root.next_run_number("20261127", "fcz1") == 8  # per rig per day, across datasets
    assert root.next_run_number("20261128", "fcz1") == 1
    assert "CS" in root.vocabulary("genotype") and root.vocabulary("genotype")[0] == "OrcoCsChr"
    idx = open(ds.write_index()).read().splitlines()
    assert idx[0].startswith(",".join(S.TEMPLATE_COLUMNS[:5])) and len(idx) == 7 and "OrcoCsChr/20261127_RU1" in idx[1]
    ds.set_archived(True)
    assert [d.name for d in root.datasets()] == ["other"]
    assert {d.name for d in root.datasets(include_archived=True)} == {"ds", "other"}


def test_counts_for_balancing():
    assert counts_for_balancing({"run": {"status": "completed"}, "post": {"decision": "include"}})
    assert not counts_for_balancing({"run": {"status": "completed"}, "post": {"decision": "reject"}})
    assert not counts_for_balancing({"run": {"status": "truncated"}, "post": {"decision": "include"}})
    assert not counts_for_balancing({"run": {"status": "completed"}, "post": {}})


def test_autofill(tmp_path):
    root = DataRoot(str(tmp_path))
    ds = root.create("ds", EXP["id"], defaults={"experimenter": "RU9", "room": "B2"})
    s = suggest_pre(root, ds, EXP, "fcz1", 150.0, 5, {"species": "Drosophila melanogaster"}, date="20261127")
    assert s["sex"] == "male" and s["num_males"] == 5 and s["genotype_male"] == "" and s["experimenter"] == "RU9"
    assert s["strain_male"] == "" and s["species_male"] == "Drosophila melanogaster" and s["room"] == "B2" and s["arena"] == 150.0
    assert s["temperature"] == "" and s["run_number"] == 1
    _add_run(ds, _pre(run_number=1, temperature=24.5, humidity=55, sex="mixed", num_males=2, num_females=2, room="B2"))
    s = suggest_pre(root, ds, EXP, "fcz1", 150.0, 5, date="20261127")
    assert s["sex"] == "mixed" and (s["num_males"], s["num_females"]) == (2, 2) and s["genotype_male"] == "OrcoCsChr"
    assert s["temperature"] == 24.5 and s["humidity"] == 55 and s["run_number"] == 2  # same day: carried over
    s = suggest_pre(root, ds, EXP, "fcz1", 150.0, 5, date="20261128")
    assert s["temperature"] == "" and s["run_number"] == 1  # next day: not carried over
    _add_run(ds, _pre(run_number=2, genotype_male="CS", dob_male="20261120"))
    assert [c["genotype_male"] for c in cohorts(ds.runs())] == ["CS", "OrcoCsChr"]


def test_prepare_run_enforces_dataset(tmp_path):
    from flyclopszero.run.session import prepare_run

    root = DataRoot(str(tmp_path))
    ds = root.create("ds", EXP["id"])
    pre = _pre()
    with pytest.raises(ValueError, match="not part of dataset"):  # genotype must be added explicitly
        prepare_run(EXP["id"], {"camera": "synthetic"}, root, pre=pre, say=lambda *_: None)
    with pytest.raises(ValueError, match="is for"):  # the dataset's experiment only
        prepare_run("trail/closed_loop_trail/blueback", {"camera": "synthetic"}, root, pre=pre, say=lambda *_: None)
    ds.add_group("OrcoCsChr")
    run = prepare_run(EXP["id"], {"camera": "synthetic"}, root, pre=pre, say=lambda *_: None)
    assert os.path.dirname(run.session_dir) == os.path.join(ds.path, "OrcoCsChr")
    m = load_meta(run.session_dir)
    assert m["run"]["status"] == "running" and len(m["code_hash"]) == 12 and run.cfg["experiment"]["n_targets"] == 3
    assert os.path.isfile(os.path.join(run.session_dir, "experiment_source", "strip", "conditions.py"))
    # the session holds its own copy of the calibration, and every stage loads that copy
    from flyclopszero.calibration.store import sha1_of

    copy = os.path.join(run.session_dir, "calibration.h5")
    assert run.cfg["rig"]["calibration"] == copy and sha1_of(copy) == run.cfg["_calibration_sha1"]
    assert run.cfg["rig"]["calibration_original"] != copy


@pytest.fixture
def qt():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from flyclopszero.datasets import form as F

    return F, F.app()


def test_panels_offscreen(tmp_path, qt, monkeypatch):
    F, _ = qt
    asked = []
    monkeypatch.setattr(F, "confirm_terms", lambda parent, terms, vocab: asked.append(terms) or True)  # modal in real use
    root = DataRoot(str(tmp_path))
    exps = [EXP, {"id": "trail/closed_loop_trail/blueback", "loop": "closed", "assay": "trail", "summary": "", "balanced": False, "legacy": [], "duration_s": 960.0}]
    p = F.SetupPanel(root, exps, "fcz1", 150.0, lambda e: 5, {})
    assert not p.start.isEnabled() and "dataset" in p.problems.text()
    root.create("ds", EXP["id"], defaults={"experimenter": "RU1"})
    p.reload("ds")
    f = p.fields
    assert f.sex.value() == "male" and f.n_single.value() == 5 and not f.details.isVisibleTo(p)
    assert not p.start.isEnabled() and all(k in p.problems.text() for k in ("genotype", "date of birth", "starvation"))
    assert f.manip.value() == "none" and not f.details.isVisibleTo(p)  # manipulation is a main input, default none
    f.genotype.set_value("OrcoCsChr")
    f.age.setValue(4)  # age in days; the DOB is derived and shown
    assert f.dob_lbl.text().startswith("DOB ") and not p.start.isEnabled()
    f.starvation.setText("0")
    assert p.start.isEnabled() and "new group for this dataset: OrcoCsChr" in p.cell.text()
    f.manip.set_value("ATR")
    assert "new group for this dataset: OrcoCsChr [ATR]" in p.cell.text() and "OrcoCsChr__ATR" not in p.cell.text()
    f.manip.set_value("none")
    got = []
    p.start_requested.connect(got.append)
    p.dataset().add_group("OrcoCsChr")  # (the GenotypeDialog path is interactive)
    p._start()
    pre = got[0]
    assert [t for t in asked[0] if t[0] != "genotype"] == [("experimenter", "RU1")], "first use of a value is confirmed (genotype handled by GenotypeDialog)"
    assert pre["dataset"] == "ds" and pre["experiment"] == EXP["id"] and pre["num_males"] == 5 and pre["loop"] == "open"
    assert pre["age_male"] == 4 and S.age_days(pre["dob_male"], pre["date"]) == 4 and pre["starvation_h"] == 0.0 and pre["manipulation_male"] == "none"
    p.grab().save(str(tmp_path / "setup.png"))
    # Simulate: the dataset's experiment with the flies in the form
    sims = []
    p.simulate_requested.connect(sims.append)
    assert p.simulate.isEnabled()
    p.simulate.click()
    assert sims[0]["experiment"] == EXP["id"] and sims[0]["n_flies"] == 5 and sims[0]["order_history"] == []
    # data folder: switching re-reads datasets from the new folder; unwritable folders are refused
    other = tmp_path / "elsewhere"
    other.mkdir()
    DataRoot(str(other)).create("far", EXP["id"])
    moved = []
    p.root_changed.connect(moved.append)
    p._set_data_dir(str(other))
    assert moved == [str(other)] and p.dataset_name() == "far" and p.data_dir.itemData(0) == str(other)
    p._set_data_dir(str(tmp_path))
    assert p.dataset_name() == "ds"
    # second run: prefilled from the first; mixed + differing females via toggles
    d = _add_run(root.dataset("ds"), S.normalise_pre({**pre, "run_number": 1}), status="stopped", decision=None)
    p.reload("ds")
    assert f.genotype.value() == "OrcoCsChr" and f.age.value() == 4 and f.starvation.text() == "0" and p.start.isEnabled() and f.new_terms() == []
    f.sex.set_value("mixed")
    f.n_m.setValue(2)
    f.n_f.setValue(3)
    f.differ.setChecked(True)
    f.genotype_f.set_value("CS")
    f.age_f.setValue(4)
    pre2 = f.collect()
    assert S.group_label(pre2) == "M:OrcoCsChr | F:CS" and pre2["run_tag"].endswith("_2m_3f")
    assert "awaiting review" in p.ds_info.text()
    # review of the stopped run: reject preselected; needs the tick; genotype is locked
    meta = load_meta(d)
    meta["_session_dir"] = d
    r = F.ReviewPanel(root, 150.0, {})
    r.load(meta)
    assert r.decision.value() == "reject" and not r.save.isEnabled() and "tick" in r.problems.text()
    r.verified.setChecked(True)
    r.fields.notes.setText("fly 3 stuck to the lid")
    assert r.save.isEnabled()
    r.fields.genotype.set_value("CS")
    assert not r.save.isEnabled() and "cannot change in review" in r.problems.text()
    r.fields.genotype.set_value("OrcoCsChr")
    r.fields.manip.set_value("ATR")
    assert not r.save.isEnabled() and "cannot change in review" in r.problems.text()
    r.fields.manip.set_value("none")
    pre_r, post_r = r.collect()
    assert post_r["decision"] == "reject" and post_r["rejection_category"] == "run did not complete"
    assert post_r["corrections"]["notes"][1] == "fly 3 stuck to the lid" and pre_r["run_tag"] == meta["pre"]["run_tag"]
    r.grab().save(str(tmp_path / "review.png"))
    F.apply_review(d, pre_r, post_r)
    assert run_state(load_meta(d)) == "rejected"


def _run(args, timeout=240):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    return subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "run_experiment.py"), *args], capture_output=True, text=True, timeout=timeout, env=env)


def test_metadata_run_into_dataset(tmp_path):
    """Synthetic run with --metadata: genotype must be confirmed; session filed under the genotype."""
    root = DataRoot(str(tmp_path))
    root.create("ds", EXP["id"])
    mf = tmp_path / "pre.json"
    mf.write_text(json.dumps({"dataset": "ds", "experimenter": "RU1", "sex": "female", "num_females": 2,
                              "genotype_female": "OrcoCsChr", "dob_female": "20261101", "starvation_h": 0}))
    common = ["--metadata", str(mf), "--data-dir", str(tmp_path), "--camera", "synthetic", "--headless", "--fit-duration", "3", "--no-record"]
    r = _run(common)
    assert r.returncode != 0 and "--add-group" in (r.stdout + r.stderr)
    r = _run(common + ["--add-group"])
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    ds = root.dataset("ds")
    (m,) = ds.runs()
    assert m["_session_dir"] == os.path.join(ds.path, "OrcoCsChr", m["pre"]["run_tag"]) and m["pre"]["run_tag"].endswith("_bh_ol_r01_fcz1_0m_2f")
    assert m["run"]["status"] == "completed", m["run"]
    assert sorted(m["balance"]["order"]["order"]) == ["burn_in", "gradient", "grating"] and m["balance"]["n_history"] == 0
    assert m["post"]["decision"] == "include" and m["post"]["reviewed_by"] == "auto"
    assert json.load(open(os.path.join(m["_session_dir"], "session.json")))["config"]["experiment"]["n_targets"] == 2


def test_run_console_autotest(tmp_path):
    """The console end to end on the synthetic camera: setup -> live run -> review -> next run."""
    r = _run(["strip/gradient_motion", "--autotest", str(tmp_path / "shots"), "--data-dir", str(tmp_path / "data"),
              "--camera", "synthetic", "--headless", "--fit-duration", "8", "--no-record"], timeout=300)
    assert r.returncode == 0, r.stdout[-3000:] + r.stderr[-3000:]
    assert sorted(os.listdir(tmp_path / "shots")) == ["1_setup.png", "2_running.png", "3_review.png", "4_next.png"]
    (m,) = DataRoot(str(tmp_path / "data")).dataset("autotest").runs()
    assert m["run"]["status"] == "completed" and m["post"]["decision"] == "include" and m["post"]["verified"]


def test_finished_session_is_locked(tmp_path):
    """After a run's post-processing its recorded files are read-only; metadata.json stays
    writable (review, corrections) and new files can still be added; unlock reverses it."""
    import stat

    from flyclopszero.datasets.store import lock_session, save_meta, session_locked, unlock_session

    s = tmp_path / "run"
    (s / "logs").mkdir(parents=True)
    for f in ("data.h5", "camera.mp4", "calibration.h5", "session.json", "logs/tracker.log"):
        (s / f).write_text("x")
    save_meta(str(s), {"run": {"status": "completed"}})
    assert lock_session(str(s)) == 5 and session_locked(str(s))
    assert not os.stat(s / "data.h5").st_mode & stat.S_IWUSR and not os.stat(s / "logs" / "tracker.log").st_mode & stat.S_IWUSR
    with pytest.raises(PermissionError):
        open(s / "data.h5", "w")
    save_meta(str(s), {"run": {"status": "completed"}, "post": {"decision": "include"}})  # review still works
    (s / "analysis.csv").write_text("new output")  # new files can be added
    assert unlock_session(str(s)) >= 5 and not session_locked(str(s))
    (s / "data.h5").write_text("y")


def test_prune_unassigned_test_runs(tmp_path):
    """Old, finished, unnamed test runs lose their bulky files; summaries, config and logs stay;
    named, recent and unfinished runs are untouched."""
    import time

    from flyclopszero.datasets.store import lock_session, prune_unassigned

    u = tmp_path / "_unassigned"

    def mk(name, exp="strip/gradient_motion", age_days=30, finished=True):
        d = u / name
        (d / "logs").mkdir(parents=True)
        (d / "session.json").write_text(json.dumps({"experiment": exp}))
        for f in ("data.h5", "camera.mp4", "stimulus.mp4", "calibration.h5", "logs/tracker.log", "experiment_result.json"):
            (d / f).write_text("x" * 100)
        if finished:
            (d / "summary.json").write_text("{}")
            t = time.time() - age_days * 86400
            os.utime(d / "summary.json", (t, t))
        lock_session(str(d))
        return d

    old = mk("20261001_120000_strip-gradient_motion")
    named = mk("20261001_120001_strip-gradient_motion_perf_ab")
    recent = mk("20261129_120000_strip-gradient_motion", age_days=1)
    running = mk("20261001_120002_strip-gradient_motion", finished=False)
    rep = prune_unassigned(str(u), 14, dry_run=True)
    assert [r["session"] for r in rep["pruned"]] == [old.name] and (old / "data.h5").exists()  # dry run: nothing removed
    rep = prune_unassigned(str(u), 14)
    assert rep["kept_named"] == 1 and rep["kept_recent"] == 1 and rep["skipped_unfinished"] == 1 and rep["freed_bytes"] == 400
    assert sorted(os.listdir(old)) == ["PRUNED.json", "experiment_result.json", "logs", "session.json", "summary.json"]
    for d in (named, recent, running):
        assert (d / "data.h5").exists() and (d / "camera.mp4").exists()
    assert prune_unassigned(str(u), 14)["pruned"] == []  # already pruned: left alone
    assert prune_unassigned(str(u), 0)["pruned"] == []  # 0 = never
