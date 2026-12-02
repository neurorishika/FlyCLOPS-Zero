#!/usr/bin/env python
"""Projector latency: time from a buffer flip (vblank) to light in the arena.

The camera (polarisers on camera and projector, IR backlight off) films a thin strip of the
arena at ~1.2 kHz with a short exposure while a full-screen window on the projector switches
between colours on a known schedule. Flips are timed like the renderer stage (vsync on the
projector output, ``glFinish`` after the swap); camera device timestamps are mapped onto the
host monotonic clock with repeated ``TimestampLatch`` syncs. Both clocks are therefore the same,
and flip -> light is measured directly, per transition.

Phases (each preceded by black):
  * ``white``, ``red``, ``green``, ``blue``, ``grey`` (drive 128): black <-> colour, each state
    held a random 2-5 refreshes, so flip times are not phase-locked to anything;
  * ``alternate``: black/white every refresh (does every rendered frame reach the arena,
    once, unmixed?).

Output: ``<rig.state_dir>/latency/<timestamp>/`` with ``flips.npz``, ``camera.npz``,
``results.json`` and plots.

    python scripts/projector_latency.py                 # run (~2 min) and analyse
    python scripts/projector_latency.py --analyze DIR   # re-analyse a run
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import os
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

COLORS = {
    "black": (0.0, 0.0, 0.0),
    "white": (1.0, 1.0, 1.0),
    "red": (1.0, 0.0, 0.0),
    "green": (0.0, 1.0, 0.0),
    "blue": (0.0, 0.0, 1.0),
    "grey": (128 / 255, 128 / 255, 128 / 255),
}
CNAMES = list(COLORS)


# --------------------------------------------------------------------------- schedule
def build_schedule(n_trans: int, seed: int, alt_s: float, hz: float):
    """Per-refresh list of (colour index, phase index)."""
    rng = np.random.default_rng(seed)
    phases = ["white", "red", "green", "blue", "grey", "alternate"]
    seq, ph = [], []
    for pi, name in enumerate(phases):
        seq += [0] * int(1.0 * hz)  # 1 s black between phases
        ph += [pi] * int(1.0 * hz)
        if name == "alternate":
            n = int(alt_s * hz)
            seq += [1 if i % 2 else 0 for i in range(n)]
            ph += [pi] * n
        else:
            ci = CNAMES.index(name)
            for k in range(n_trans):
                state = ci if k % 2 == 0 else 0
                hold = int(rng.integers(2, 6))
                seq += [state] * hold
                ph += [pi] * hold
    seq += [0] * int(1.0 * hz)
    ph += [len(phases) - 1] * int(1.0 * hz)
    return np.array(seq, np.int16), np.array(ph, np.int16), phases


# --------------------------------------------------------------------------- camera process
def camera_main(cam_cfg, cpus, ready, stop, out_path, err_q):
    try:
        if cpus:
            os.sched_setaffinity(0, set(cpus))
        sys.path.insert(0, os.path.join(ROOT, "src"))
        from flyclopszero.camera.basler import BaslerCamera

        cam = BaslerCamera(cam_cfg)
        cam.open()
        syncs = [cam.clock_sync(25)]
        n_max = 600_000
        t = np.zeros(n_max, np.int64)
        fid = np.zeros(n_max, np.int64)
        val = np.zeros(n_max, np.float32)
        n = 0
        last_sync = time.monotonic()
        ready.set()
        while not stop.is_set() and n < n_max:
            g = cam.grab(1.0)
            if g is None:
                continue
            t[n] = g.t_cam_ns
            fid[n] = g.frame_id
            val[n] = g.frame.mean()
            n += 1
            if time.monotonic() - last_sync > 5.0:
                syncs.append(cam.clock_sync(25))
                last_sync = time.monotonic()
        syncs.append(cam.clock_sync(25))
        info = {"fps": cam.fps, "dropped": cam.dropped, "model": cam.model}
        cam.close()
        np.savez(out_path, t_cam_ns=t[:n], frame_id=fid[:n], mean=val[:n],
                 sync_t_host_ns=np.array([s["t_host_ns"] for s in syncs]),
                 sync_offset_ns=np.array([s["offset_ns"] for s in syncs]),
                 sync_rtt_ns=np.array([s["rtt_ns"] for s in syncs]),
                 info=json.dumps(info))
    except Exception as e:  # report to the parent
        import traceback

        err_q.put(traceback.format_exc())
        ready.set()
        raise


# --------------------------------------------------------------------------- run
def run(args) -> str:
    sys.path.insert(0, os.path.join(ROOT, "src"))
    from flyclopszero.calibration.store import apply_to_config
    from flyclopszero.utils.config_loader import load_rig_config

    cfg = apply_to_config(load_rig_config(ROOT))
    ccfg = dict(cfg["camera"])
    dcfg = dict(cfg.get("display", {}))
    if args.fullscreen != "config":
        dcfg["fullscreen"] = args.fullscreen == "on"
    rt = cfg.get("realtime", {})
    hz = float(dcfg.get("refresh_hz", 59.81))

    # IR backlight must be off (it would add a constant floor and lower the contrast)
    ir = cfg.get("hardware", {}).get("ir_backlight", {})
    if ir.get("enabled") and not args.keep_backlight:
        from flyclopszero.io.power import KasaPlug

        try:
            plug = KasaPlug(ir["host"])
            if plug.state():
                print("IR backlight is on: switching it off")
                plug.set(False)
        except Exception as e:
            print(f"warning: could not check the IR backlight ({e})")

    roi_h = int(args.strip_height)
    cy = int(ccfg.get("offset_y", 0)) + int(ccfg.get("height", 2048)) // 2 + int(args.strip_offset)
    cam_cfg = dict(ccfg, height=roi_h, offset_y=cy - roi_h // 2, exposure_us=args.exposure_us,
                   gain=args.gain, fps=0, driver_buffers=512)

    ts = time.strftime("%Y%m%d-%H%M%S")
    out = os.path.join(cfg["rig"]["state_dir"], "latency", ts)
    os.makedirs(out, exist_ok=True)

    seq, phase_of, phases = build_schedule(args.transitions, args.seed, args.alternate_s, hz)

    ctx = mp.get_context("spawn")
    ready, stop, err_q = ctx.Event(), ctx.Event(), ctx.Queue()
    cam_cpus = (rt.get("cpu_affinity") or {}).get("camera")
    camp = ctx.Process(target=camera_main, args=(cam_cfg, cam_cpus, ready, stop, os.path.join(out, "camera.npz"), err_q))
    camp.start()

    # renderer-like window (same env, window mode, vsync and glFinish as processes/renderer_process.py)
    from flyclopszero.projection.gl_renderer import configure_nvidia_env

    configure_nvidia_env(dcfg.get("sync_display"))
    ren_cpus = (rt.get("cpu_affinity") or {}).get("renderer")
    if ren_cpus:
        os.sched_setaffinity(0, set(ren_cpus))
    prio = (rt.get("sched_fifo") or {}).get("renderer")
    os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
    if args.x_display:  # projector on its own X screen (no compositor there), e.g. ":0.1"
        os.environ["DISPLAY"] = args.x_display
    pos = [0, 0] if args.x_display else dcfg.get("position", [0, 0])
    os.environ["SDL_VIDEO_WINDOW_POS"] = f"{int(pos[0])},{int(pos[1])}"
    import moderngl
    import pygame

    pw, ph = 1280, 800
    pygame.display.init()
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, 3)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, 3)
    pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
    pygame.display.gl_set_attribute(pygame.GL_DOUBLEBUFFER, 1)
    flags = pygame.OPENGL | pygame.DOUBLEBUF | pygame.NOFRAME
    display_index = 0
    if dcfg.get("fullscreen", False):
        sizes = pygame.display.get_desktop_sizes()
        display_index = next((i for i, sz in enumerate(sizes) if tuple(sz) == (pw, ph)), 0)
        flags = pygame.OPENGL | pygame.DOUBLEBUF | pygame.FULLSCREEN
    pygame.display.set_mode((pw, ph), flags, vsync=1, display=display_index)
    pygame.display.set_caption("FlyCLOPS-Zero latency test")
    pygame.mouse.set_visible(False)
    gl = moderngl.create_context()
    print("GL:", gl.info["GL_RENDERER"])
    if prio:
        try:
            os.sched_setscheduler(0, os.SCHED_FIFO, os.sched_param(int(prio)))
        except Exception as e:
            print("SCHED_FIFO refused:", e)

    late_latch = (float(dcfg.get("late_latch_ms", 5.0)) if args.late_latch_ms is None else args.late_latch_ms) / 1000.0
    period = 1.0 / hz
    last = [time.monotonic()]

    def show(ci):
        # late latch like processes/renderer_process.py: render shortly before the predicted vblank
        if late_latch > 0:
            wake = last[0] + period - late_latch
            dt = wake - time.monotonic()
            if 0 < dt < period:
                if dt > 0.0015:
                    time.sleep(dt - 0.001)
                while time.monotonic() < wake:
                    pass
        gl.screen.use()
        gl.clear(*COLORS[CNAMES[ci]], 1.0)
        t0 = time.monotonic_ns()
        pygame.display.flip()
        gl.finish()
        t1 = time.monotonic_ns()
        last[0] = t1 / 1e9
        pygame.event.pump()
        return t0, t1

    # warm-up: black for 2 s while the camera starts
    t_end = time.monotonic() + 2.0
    while time.monotonic() < t_end or not ready.is_set():
        show(0)
        if time.monotonic() > t_end + 20:
            raise RuntimeError("camera did not start")
    if not err_q.empty():
        raise RuntimeError("camera process failed:\n" + err_q.get())

    import gc

    gc.collect()
    gc.disable()
    n = len(seq)
    t_submit = np.zeros(n, np.int64)
    t_flip = np.zeros(n, np.int64)
    print(f"running {n} refreshes ({n / hz:.0f} s)...")
    for i in range(n):
        t_submit[i], t_flip[i] = show(int(seq[i]))
    for _ in range(int(0.5 * hz)):
        show(0)
    gc.enable()
    stop.set()
    camp.join(30)
    pygame.quit()
    if not err_q.empty():
        raise RuntimeError("camera process failed:\n" + err_q.get())
    np.savez(os.path.join(out, "flips.npz"), color=seq, phase=phase_of, t_submit_ns=t_submit, t_flip_ns=t_flip,
             phases=np.array(phases), colors=np.array(CNAMES))
    meta = {"timestamp": ts, "refresh_hz": hz, "camera": {k: cam_cfg[k] for k in ("width", "height", "offset_x", "offset_y", "exposure_us", "gain")},
            "display": dict({k: dcfg.get(k) for k in ("fullscreen", "sync_display", "position")}, late_latch_ms=late_latch * 1e3,
                            x_display=args.x_display),
            "calibration_id": cfg["rig"].get("calibration_id"), "seed": args.seed}
    with open(os.path.join(out, "meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    print("data:", out)
    return out


# --------------------------------------------------------------------------- analysis
def _host_time(cam, exposure_us):
    """Exposure midpoint of each camera frame on the host monotonic clock (ns, float)."""
    ts, off = cam["sync_t_host_ns"].astype(np.float64), cam["sync_offset_ns"].astype(np.float64)
    tc = cam["t_cam_ns"].astype(np.float64)
    if len(ts) >= 2:  # linear drift model
        a, b = np.polyfit(ts - ts[0], off, 1)
        th0 = tc + off.mean()
        offs = a * (th0 - ts[0]) + b
    else:
        offs = off[0]
    return tc + offs + exposure_us * 500.0


def _runs(mask):
    """(start, end) index pairs of True runs."""
    d = np.diff(np.concatenate([[0], mask.astype(np.int8), [0]]))
    return np.flatnonzero(d == 1), np.flatnonzero(d == -1)


def _vblank_grid(t_flip, period_ns):
    """Fit a regular refresh grid to the flip times (glFinish returns jitter by ~1-2 ms; the
    display itself is locked to the true vblank). Returns grid times, refresh numbers, period."""
    k = np.round((t_flip - t_flip[0]) / period_ns).astype(np.int64)
    for _ in range(3):
        bb, aa = np.polyfit(k, t_flip, 1)
        k = np.round((t_flip - aa) / bb).astype(np.int64)
    bb, aa = np.polyfit(k, t_flip, 1)
    return aa + bb * k, k, bb


def _pulses(t, lit, merge_ns):
    """Light pulses as (start, end) ns: edges halfway between the last dark and first lit
    sample; dark gaps shorter than ``merge_ns`` (colour fields inside one frame) are merged."""
    s, e = _runs(lit)
    out = []
    for a, b in zip(s, e):
        t0 = 0.5 * (t[a - 1] + t[a]) if a > 0 else t[a]
        t1 = 0.5 * (t[b - 1] + t[b]) if b < len(t) else t[b - 1]
        if out and t0 - out[-1][1] < merge_ns:
            out[-1][1] = t1
        else:
            out.append([t0, t1])
    return np.array(out) if out else np.zeros((0, 2))


def _stats(a):
    a = np.asarray(a, float)
    if len(a) == 0:
        return None
    return {"n": int(len(a)), "p50": float(np.median(a)), "p5": float(np.percentile(a, 5)), "p95": float(np.percentile(a, 95)),
            "min": float(a.min()), "max": float(a.max()), "sd": float(a.std())}


PLOT_COLOR = {"white": "0.3", "red": "C3", "green": "C2", "blue": "C0", "grey": "C7"}


def analyze(out: str) -> dict:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    meta = json.load(open(os.path.join(out, "meta.json")))
    fl = np.load(os.path.join(out, "flips.npz"))
    cam = np.load(os.path.join(out, "camera.npz"))
    exp_us = meta["camera"]["exposure_us"]
    t = _host_time(cam, exp_us)
    v = cam["mean"].astype(np.float64)
    fid = cam["frame_id"]
    t_flip = fl["t_flip_ns"].astype(np.float64)
    t_sub = fl["t_submit_ns"].astype(np.float64)
    color, phase = fl["color"], fl["phase"]
    phases = list(fl["phases"])
    P = 1e9 / meta["refresh_hz"]
    vb, kk, P = _vblank_grid(t_flip, P)
    Pms = P / 1e6

    res = {"meta": meta}
    dt_cam = np.diff(t) / 1e6
    res["camera"] = {
        "frames": int(len(v)), "fps": float(1e3 / np.median(dt_cam)), "sample_gap_ms_max": float(dt_cam.max()),
        "frames_lost": int(np.sum(np.diff(fid) - 1)),
        "clock_sync_rtt_us_max": float(cam["sync_rtt_ns"].max() / 1e3),
        "clock_drift_ppm": float(np.polyfit(cam["sync_t_host_ns"] - cam["sync_t_host_ns"][0], cam["sync_offset_ns"], 1)[0] * 1e6)
        if len(cam["sync_t_host_ns"]) > 1 else None,
    }
    fi = np.diff(t_flip) / 1e6
    resid = (t_flip - vb) / 1e6
    res["display"] = {
        "refreshes": int(len(t_flip)), "fitted_period_ms": float(Pms), "fitted_rate_hz": float(1e3 / Pms),
        "missed_vblanks": int(np.sum(np.diff(kk) - 1)),
        "flip_interval_ms_min": float(fi.min()), "flip_interval_ms_max": float(fi.max()),
        "glfinish_minus_grid_ms": _stats(resid),
        "submit_to_flip_ms_p50": float(np.median((t_flip - t_sub) / 1e6)),
    }

    pre = (t > t_flip[0] - 0.9e9) & (t < t_flip[0] - 0.1e9)
    black = float(np.median(v[pre])) if pre.any() else float(np.percentile(v, 1))
    noise = float(np.std(v[pre])) if pre.any() else 0.5
    thr = black + max(8 * noise, 1.0)
    lit = v > thr
    pulses = _pulses(t, lit, 0.4 * P)
    res.update(black_level=black, black_noise_sd=noise, lit_threshold=thr, pulses=int(len(pulses)))

    def first_after(x, lo, hi):
        j = np.searchsorted(x, lo)
        return x[j] if j < len(x) and x[j] < hi else np.nan

    per = {}
    for pi, name in enumerate(phases):
        if name == "alternate":
            continue
        ci = CNAMES.index(name)
        idx = np.flatnonzero(phase == pi)
        tr = [i for i in idx[1:] if color[i] != color[i - 1]]
        on = np.array([i for i in tr if color[i] == ci])
        off = np.array([i for i in tr if color[i] == 0])
        st = np.array([first_after(pulses[:, 0], vb[i], vb[i] + 4 * P) for i in on])
        en = np.array([first_after(pulses[:, 1], vb[i], vb[i] + 4 * P) for i in off])
        per[name] = {
            "on_vblank_ms": _stats((st - vb[on])[np.isfinite(st)] / 1e6),
            "on_glfinish_ms": _stats((st - t_flip[on])[np.isfinite(st)] / 1e6),
            "on_submit_ms": _stats((st - t_sub[on])[np.isfinite(st)] / 1e6),
            "off_vblank_ms": _stats((en - vb[off])[np.isfinite(en)] / 1e6),
            "transitions": [int(len(on)), int(len(off))],
            "unmatched": int(np.sum(~np.isfinite(st)) + np.sum(~np.isfinite(en))),
            "level_p95": float(np.percentile(v[(phase[np.clip(np.searchsorted(t_flip, t) - 1, 0, len(phase) - 1)] == pi) & lit], 95))
            if np.any(lit) else None,
        }
        np.save(os.path.join(out, f"lat_on_{name}.npy"), (st - vb[on])[np.isfinite(st)] / 1e6)
    res["phases"] = per
    if per["white"]["on_vblank_ms"] is None:
        raise RuntimeError(f"no light seen in the white phase (projector dark?); data in {out}")
    L0 = per["white"]["on_vblank_ms"]["p50"] * 1e6
    res["latency_vblank_to_light_ms"] = L0 / 1e6

    # every refresh: is it lit exactly when frame n should be on screen (lag L0)?
    i_meas = np.flatnonzero((vb > t[0] + 0.1e9) & (vb + L0 + P < t[-1]))
    s_idx = np.searchsorted(t, vb[i_meas] + L0 + 2.5e6)
    e_idx = np.searchsorted(t, vb[i_meas] + L0 + P - 2.5e6)
    csum = np.concatenate([[0], np.cumsum(lit)])
    n_lit = csum[e_idx] - csum[s_idx]
    n_tot = e_idx - s_idx
    want = color[i_meas] != 0
    got = n_lit > 0
    mism = i_meas[want != got]
    alt_lags = {}
    for dl in (-1, 1):
        s2 = np.searchsorted(t, vb[i_meas] + L0 + dl * P + 2.5e6)
        e2 = np.searchsorted(t, vb[i_meas] + L0 + dl * P + P - 2.5e6)
        alt_lags[f"{dl:+d}_refresh"] = int(np.sum(want != ((csum[e2] - csum[s2]) > 0)))
    res["per_refresh_check"] = {
        "refreshes_checked": int(len(i_meas)), "mismatches_at_measured_lag": int(len(mism)),
        "mismatch_refreshes": [int(x) for x in mism[:50]], "mismatches_if_lag_were": alt_lags,
        "camera_samples_per_window_min": int(n_tot.min()),
    }
    by_phase = {}
    for pi, name in enumerate(phases):
        m = phase[i_meas] == pi
        by_phase[name] = [int(np.sum(m)), int(np.sum((want != got) & m))]
    res["per_refresh_check"]["by_phase_checked_mismatched"] = by_phase

    # alternate phase: one pulse per white refresh, of one refresh duration
    pi = phases.index("alternate")
    idx = np.flatnonzero((phase == pi) & (color == 1))
    st = np.array([first_after(pulses[:, 0], vb[i] + L0 - 0.5 * P, vb[i] + L0 + 0.5 * P) for i in idx])
    j = np.searchsorted(pulses[:, 0], st)
    ok = np.isfinite(st)
    dur = (pulses[np.clip(j[ok], 0, len(pulses) - 1), 1] - st[ok]) / 1e6
    res["alternate"] = {"white_refreshes": int(len(idx)), "pulses_found": int(ok.sum()),
                        "onset_vblank_ms": _stats((st[ok] - vb[idx][ok]) / 1e6), "pulse_duration_ms": _stats(dur)}

    # ---- plots
    fig, axes = plt.subplots(5, 1, figsize=(9, 11), sharex=True)
    for ax, name in zip(axes, ["white", "red", "green", "blue", "grey"]):
        pi = phases.index(name)
        ci = CNAMES.index(name)
        idx = np.flatnonzero(phase == pi)
        for i in idx[1:]:
            if color[i] == color[i - 1]:
                continue
            m = (t >= vb[i] - 10e6) & (t < vb[i] + 90e6)
            ax.plot((t[m] - vb[i]) / 1e6, v[m], ".", ms=1.2, alpha=0.3, color="C3" if color[i] == ci else "C0")
        ax.axvline(0, color="k", lw=0.8)
        ax.axvline(L0 / 1e6, color="C1", lw=0.8, ls="--")
        for k in range(1, 6):
            ax.axvline(k * Pms, color="0.75", lw=0.5)
        ax.set_ylabel(f"{name}\nstrip mean")
    axes[0].set_title("Arena brightness around each flip (red: black -> colour, blue: colour -> black)\n"
                      f"t = 0: vblank of the flip; dashed: measured latency {L0 / 1e6:.1f} ms; grey: refresh periods")
    axes[-1].set_xlabel("time after vblank (ms)")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "waveforms.png"), dpi=130)

    fig, axes = plt.subplots(5, 1, figsize=(9, 8), sharex=True)
    for ax, name in zip(axes, ["white", "red", "green", "blue", "grey"]):
        pi = phases.index(name)
        ci = CNAMES.index(name)
        steady = np.array([i for i in np.flatnonzero((phase == pi) & (color == ci)) if i >= 1 and color[i - 1] == ci])
        if not len(steady):
            continue
        fo = np.searchsorted(vb + L0, t) - 1
        okk = (fo >= 0) & np.isin(fo, steady)
        ax.plot((t[okk] - vb[fo[okk]] - L0) / 1e6, v[okk], ".", ms=1.2, alpha=0.3, color=PLOT_COLOR[name])
        ax.set_ylabel(name)
    axes[0].set_title("Light within one displayed frame (steady colour), folded on vblank + latency")
    axes[-1].set_xlabel("time since this frame's first light (ms)")
    fig.tight_layout()
    fig.savefig(os.path.join(out, "within_frame.png"), dpi=130)

    fig, ax = plt.subplots(1, 1, figsize=(8, 3.4))
    bins = np.arange(np.floor(L0 / 1e6) - 8, np.floor(L0 / 1e6) + 8, 0.25)
    for name in per:
        a = np.load(os.path.join(out, f"lat_on_{name}.npy"))
        if len(a):
            ax.hist(a, bins=bins, histtype="step", color=PLOT_COLOR[name], label=f"{name}: p50 {np.median(a):.1f}, sd {a.std():.2f} ms (n={len(a)})")
    ax.set_xlabel("vblank -> first light of the new frame (ms)")
    ax.set_ylabel("transitions")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(out, "latency_hist.png"), dpi=130)

    with open(os.path.join(out, "results.json"), "w") as f:
        json.dump(res, f, indent=1)
    return res


def analyze_session(sdir: str) -> dict:
    """End to end through the real pipeline: a ``diagnostics/latency_flash`` run with the camera
    seeing the projector. For each switch, the camera frame that caused it (experiment update)
    -> the first camera frame that shows the new light. The camera exposure covers most of the
    frame period, so the brightness of the partly lit frame places the light change inside
    its exposure (white light is near-continuous within a refresh)."""
    import cv2
    import h5py
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    sys.path.insert(0, os.path.join(ROOT, "src"))
    from flyclopszero.analysis.summary import _camera_clock

    sess = json.load(open(os.path.join(sdir, "session.json")))
    ccfg = (sess.get("config") or {}).get("camera", {})
    E = float(ccfg.get("exposure_us")) * 1e3
    with h5py.File(os.path.join(sdir, "data.h5"), "r") as f:
        ef = f["experiment_frames"][()]
        rd = f["render"][()]
        vc = f["video_camera"][()]
    sync = _camera_clock(sdir)
    if sync is None:
        raise RuntimeError("no camera clock sync (logs/camera_clock.json)")

    def host(tc):
        tc = np.asarray(tc, np.float64)
        return tc + np.interp(tc, sync["cam_ns"], sync["offset_ns"])

    # finished sessions are read-only: results go to <rig.state_dir>/latency/e2e_<session>/
    outd = os.path.join((sess.get("config") or {}).get("rig", {}).get("state_dir", "/mnt/sda1/FlyCLOPS-rig"), "latency",
                        "e2e_" + os.path.basename(os.path.abspath(sdir)))
    os.makedirs(outd, exist_ok=True)
    cache = os.path.join(outd, "camera_brightness.npy")
    if os.path.exists(cache):
        bright = np.load(cache)
    else:
        cap = cv2.VideoCapture(os.path.join(sdir, "camera.mp4"))
        vals = []
        while True:
            ok, fr = cap.read()
            if not ok:
                break
            h, w = fr.shape[:2]
            vals.append(float(fr[h // 2 - 256:h // 2 + 256, w // 2 - 256:w // 2 + 256, 1].mean()))
        bright = np.array(vals)
        np.save(cache, bright)
    n = min(len(bright), len(vc))
    vfid = vc["frame_id"][:n]
    vt0 = host(vc["t_cam_ns"][:n])  # exposure start, host clock
    b = bright[:n]
    lo, hi = np.percentile(b, 2), np.percentile(b, 98)

    ef = ef[np.argsort(ef["seq"])]
    sw = np.flatnonzero(np.diff(ef["lit"]) != 0) + 1
    rows = []
    for i in sw:
        r = ef[i]
        if not r["fresh"] or r["t_cam_ns"] <= 0:
            continue
        new = int(r["lit"])
        t_trig = host(r["t_cam_ns"])
        k = np.searchsorted(vfid, r["frame_id"])
        if k >= n or vfid[k] != r["frame_id"]:
            continue
        # first frame after the trigger that is >10 % into the new state
        frac = (b - lo) / max(hi - lo, 1e-6)
        fr_new = frac if new else 1 - frac
        j = k + 1
        while j < n and fr_new[j] < 0.1 and vt0[j] - t_trig < 300e6:
            j += 1
        if j >= n - 1 or vt0[j] - t_trig >= 300e6:
            continue
        if fr_new[j + 1] < 0.9 or fr_new[k] > 0.1:  # next frame fully switched; trigger frame not yet
            continue
        f_part = min(max(fr_new[j], 0.0), 1.0)
        t_change = vt0[j] + E * (1 - f_part)  # light switched this far into frame j's exposure
        rr = rd[rd["scene_seq"] >= r["seq"]]
        t_flip = float(rr["t_flip_ns"][0]) if len(rr) else np.nan
        t_sub = float(rr["t_submit_ns"][0]) if len(rr) else np.nan
        rows.append((t_trig, float(r["t_host_ns"]), float(r["t_logic_ns"]), t_sub, t_flip, t_change, f_part, new))
    a = np.array(rows)
    res = {"session": sdir, "exposure_us": E / 1e3, "switches_used": int(len(a)), "switches_total": int(len(sw)),
           "camera_levels": [float(lo), float(hi)]}
    names = {"exposure_start_to_host_ms": (0, 1), "host_to_logic_ms": (1, 2), "logic_to_submit_ms": (2, 3),
             "submit_to_flip_ms": (3, 4), "flip_to_light_ms": (4, 5),
             "exposure_start_to_light_ms": (0, 5)}
    for k, (i0, i1) in names.items():
        res[k] = _stats((a[:, i1] - a[:, i0]) / 1e6)
    res["exposure_mid_to_light_ms"] = _stats((a[:, 5] - a[:, 0] - E / 2) / 1e6)
    np.save(os.path.join(outd, "switches.npy"), a)
    with open(os.path.join(outd, "results.json"), "w") as f:
        json.dump(res, f, indent=1)
    fig, ax = plt.subplots(1, 1, figsize=(8, 3.4))
    e2e = (a[:, 5] - a[:, 0]) / 1e6
    ax.hist(e2e, bins=np.arange(np.floor(e2e.min()) - 2, np.ceil(e2e.max()) + 2, 0.5), color="0.4")
    ax.set_xlabel("camera exposure start of the triggering frame -> light change in the arena (ms)")
    ax.set_ylabel("switches")
    ax.set_title(f"End to end, real pipeline: p50 {np.median(e2e):.1f} ms, p5-p95 {np.percentile(e2e, 5):.1f}-{np.percentile(e2e, 95):.1f} (n={len(e2e)})")
    fig.tight_layout()
    fig.savefig(os.path.join(outd, "end_to_end_hist.png"), dpi=130)
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--analyze", metavar="DIR", help="only analyse an existing run folder")
    ap.add_argument("--session", metavar="DIR", help="analyse a diagnostics/latency_flash session (end to end, real pipeline)")
    ap.add_argument("--exposure-us", type=float, default=500.0)
    ap.add_argument("--gain", type=float, default=12.0, help="camera gain (dB)")
    ap.add_argument("--strip-height", type=int, default=32, help="camera ROI rows (fewer = faster)")
    ap.add_argument("--strip-offset", type=int, default=0, help="strip centre offset from the ROI centre (px)")
    ap.add_argument("--transitions", type=int, default=200, help="black<->colour transitions per colour")
    ap.add_argument("--alternate-s", type=float, default=10.0, help="seconds of every-refresh black/white")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--fullscreen", choices=["config", "on", "off"], default="config",
                    help="exclusive fullscreen on the projector (bypasses the compositor); default: display.fullscreen")
    ap.add_argument("--late-latch-ms", type=float, default=None,
                    help="render this long before the predicted vblank, like the renderer (default display.late_latch_ms; 0 = render right after the previous flip)")
    ap.add_argument("--x-display", default=None,
                    help="X display for the projector window, e.g. :0.1 when the projector has its own X screen")
    ap.add_argument("--keep-backlight", action="store_true", help="do not switch the IR backlight off")
    args = ap.parse_args()
    if args.session:
        r = analyze_session(args.session)
        print(json.dumps(r, indent=1))
        return
    out = args.analyze or run(args)
    res = analyze(out)
    show = {k: res[k] for k in ("camera", "display", "latency_vblank_to_light_ms", "per_refresh_check", "alternate")}
    print(json.dumps(show, indent=1))
    fmt = lambda s: "n/a" if s is None else f"p50 {s['p50']:.2f}  p5-p95 {s['p5']:.2f}-{s['p95']:.2f}  min-max {s['min']:.2f}-{s['max']:.2f}  sd {s['sd']:.2f}  (n={s['n']})"
    for name, r in res["phases"].items():
        print(f"{name:6s} vblank -> first light     {fmt(r['on_vblank_ms'])}")
        print(f"       glFinish -> first light   {fmt(r['on_glfinish_ms'])}")
        print(f"       submit -> first light     {fmt(r['on_submit_ms'])}")
        print(f"       vblank -> old frame dark  {fmt(r['off_vblank_ms'])}   unmatched {r['unmatched']}")
    print("plots and results.json in", out)


if __name__ == "__main__":
    main()
