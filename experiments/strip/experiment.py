"""Strip-family paradigms (legacy strip / surround / gradient / grating scripts), config driven.

``conditions`` maps a condition name to its stimulus:

    kind        blank | strip | gradient | grating | surround
    axis        vertical (band |x| < w/2, legacy default) | horizontal
    width       strip width (mm); also defines "in strip" for surround and logging
    ramp_start, ramp_end   gradient: full colour for |d| < ramp_start, linear to background
                           at ramp_end. Or give gradient_width (legacy 5-mode definition:
                           start = w/2 - gw/2, end = w/2 + gw/2) and optional multiplier.
    bar_width, gap_width, speed, direction (outward|inward)   grating
    surround_radius        surround disk radius (mm)
    color, background      RGB

Order: ``order: fixed`` (``sequence`` list), ``shuffled``, or ``balanced`` (least-used
order across previous *completed* sessions; ``order_scheme: permutations|williams``).
``pre`` / ``post`` segments (e.g. a fixed burn-in) wrap the ordered conditions.
"""

import os

import numpy as np

from flyclopszero.experiments.base import Experiment, Schedule
from flyclopszero.experiments.ordering import log_order, select_balanced_order
from flyclopszero.stimulus import geometry as geo
from flyclopszero.stimulus.paradigms import StripSpec, draw_grating, draw_strip, grating_bars
from flyclopszero.stimulus.scene import Scene

KINDS = {"blank": 0, "strip": 1, "surround": 2, "gradient": 3, "grating": 4}


def ramp_bounds(c):
    if "ramp_start" in c:
        return float(c["ramp_start"]), float(c["ramp_end"])
    w, gw, m = float(c["width"]), float(c.get("gradient_width", c["width"])), float(c.get("multiplier", 1.0))
    return max(w / 2 - gw / 2, 0.0) * m, (w / 2 + gw / 2) * m


class StripExperiment(Experiment):
    def setup(self):
        c = self.cfg
        defaults = c.get("defaults", {})
        self.conditions = {}
        for name, spec in c["conditions"].items():
            d = {"axis": "vertical", "width": 20.0, "color": [1, 0, 0], "background": [0, 0, 0], "surround_radius": 5.0,
                 "bar_width": 5.0, "gap_width": 5.0, "speed": 15.0, "direction": "outward"}
            d.update(defaults)
            d.update(spec or {})
            self.conditions[name] = d
        names = list(c.get("sequence", self.conditions.keys()))
        mode = c.get("order", "fixed")
        self.order_info = {"order": names, "scheme": mode}
        if mode == "shuffled":
            names = [names[i] for i in self.ctx.rng.permutation(len(names))]
            self.order_info["order"] = names
        elif mode == "balanced":
            data_dir = self.ctx.full_config.get("data_dir", "data")
            self.history = os.path.join(data_dir, "order_history", f"{c.get('order_key', 'strip')}.csv")
            self.order_info = select_balanced_order(names, self.history, self.ctx.rng, c.get("order_scheme", "permutations"), c.get("legacy_history"))
            names = self.order_info["order"]
        self.ctx.log_event("segment_order", **self.order_info)
        dur = c["segment_duration_s"]
        durs = c.get("segment_durations_s", {})
        segs = [(n, durs.get(n, dur), {"condition": n}) for n in names]
        pre = [(p["name"], p["duration_s"], {"condition": p.get("condition", p["name"])}) for p in c.get("pre", [])]
        post = [(p["name"], p["duration_s"], {"condition": p.get("condition", p["name"])}) for p in c.get("post", [])]
        for p in c.get("pre", []) + c.get("post", []):
            self.conditions.setdefault(p.get("condition", p["name"]), {"kind": "blank", "background": [0, 0, 0], "width": 20.0, "axis": "vertical"})
        self.schedule = Schedule(pre + segs + post)
        self._finished_ok = False
        self._fly = {}
        self._cur = None
        self._bars = []

    def update(self, t, flies):
        seg = self.schedule.at(t)
        cname = seg.params["condition"]
        c = self.conditions[cname]
        if cname != self._cur:
            self._cur = cname
            self.ctx.log_event("segment", index=seg.index, name=seg.name, condition=c)
        kind = c.get("kind", "blank")
        E = self.R + 1.0
        strip = StripSpec(width=float(c.get("width", 20.0)), axis=c.get("axis", "vertical"))
        s = Scene().disk((0, 0), self.R, c["background"])
        if kind == "strip":
            draw_strip(s, strip, c["color"], E)
        elif kind == "gradient":
            r0, r1 = ramp_bounds(c)
            g = StripSpec(width=2 * r0, axis=strip.axis)
            if r0 > 0:
                draw_strip(s, g, c["color"], E)
            for sign in (1, -1):
                if strip.axis == "vertical":
                    x0 = r0 if sign > 0 else -r1
                    a, b = (c["color"], c["background"]) if sign > 0 else (c["background"], c["color"])
                    s.gradient_rect((x0, -E), r1 - r0, 2 * E, a, b, axis="x")
                else:
                    y0 = r0 if sign > 0 else -r1
                    a, b = (c["color"], c["background"]) if sign > 0 else (c["background"], c["color"])
                    s.gradient_rect((-E, y0), 2 * E, r1 - r0, a, b, axis="y")
        elif kind == "grating":
            self._bars = grating_bars(seg.t, float(c["bar_width"]), float(c["gap_width"]), float(c["speed"]), E, c.get("direction", "outward"))
            draw_grating(s, self._bars, strip.axis, c["color"], E)
        for f in flies:
            st = self._fly.setdefault(f.id, {})
            if not f.valid:
                st.update(dist=np.inf, on_strip=False, color=tuple(c["background"]))
                continue
            d = geo.strip_distance(f.pos, strip.axis)
            on = d < strip.width / 2
            col = tuple(c["background"])
            if kind == "strip" and on:
                col = tuple(c["color"])
            elif kind == "surround" and on:
                col = tuple(c["color"])
                s.disk((f.x, f.y), float(c["surround_radius"]), c["color"])
            elif kind == "gradient":
                r0, r1 = ramp_bounds(c)
                a = 0.0 if d < r0 else (min(1.0, (d - r0) / (r1 - r0)) if r1 > r0 else 1.0)
                col = tuple(c["color"][j] * (1 - a) + c["background"][j] * a for j in range(3))
            elif kind == "grating":
                if any(d0 <= d < d1 for d0, d1 in self._bars):
                    col = tuple(c["color"])
            st.update(dist=d, on_strip=on, color=col)
        if self.is_finished(t):
            self._finished_ok = True
        return s

    def frame_record(self, t):
        rec = super().frame_record(t)
        c = self.conditions[self._cur] if self._cur else {}
        rec.update(condition=self._cur or "", stimulus_mode=KINDS.get(c.get("kind", "blank"), -1))
        return rec

    def fly_record(self, fly):
        st = self._fly.get(fly.id, {})
        col = st.get("color", (0.0, 0.0, 0.0))
        return {
            "distance_from_centerline": float(st.get("dist", np.inf)),
            "on_strip": bool(st.get("on_strip", False)),
            "red_at_position": float(col[0]),
            "green_at_position": float(col[1]),
            "blue_at_position": float(col[2]),
        }

    def teardown(self):
        if self.cfg.get("order") == "balanced":
            log_order(self.history, self.order_info["order"], self.ctx.session_dir, self.cfg.get("order_key", "strip"), self.order_info["scheme"], completed=self._finished_ok)
