# Illumination uniformity

<span class="lvl lvl-tech">TECHNICAL</span>

!!! user "In plain words: drive level, and why uniform light matters"
    An experiment never says "this many photons"; it says a **drive level** per colour (0–1). Because the
    projector sits off to one side, the same drive level lights one side of the arena more. The **flat-field
    correction** dims the brighter parts so a drive level gives the **same light everywhere**, at **every** level.

**Drive level.** A number from 0 to 1 (or 0–100 %) per colour, the value sent to the projector.

- 1.0 is the projector's full output for that colour.
- 0.5 is "half the input signal", which is *not* half the light: projectors are strongly non-linear, and on
  this rig 50 % drive gives only about 24 % of the full light.

**Why uniform light matters.** The projector sits off to one side, so the same drive level lights one side of
the arena more than the other (a few percent). For the strip, surround, gradient and grating experiments that
would mean a fly on the left sees a different stimulus from a fly on the right.

**What the correction does.** It measures this unevenness and dims the brighter parts, so that a given drive
level gives the **same light everywhere** in the arena, at **every** level (not just at full brightness). It
only ever dims: the whole arena ends up as bright as its dimmest part (about 91–93 % of the peak with the
active calibration).

!!! tech "Under the hood — at a glance"
    - **Source:** `src/flyclopszero/calibration/uniformity.py`, `src/flyclopszero/projection/gl_renderer.py`, `scripts/convert_flatfield.py`
    - **API reference:** [calibration](../reference/api/calibration.md), [projection](../reference/api/projection.md)
    - **Config sections:** `display:` (`flatfield`, `dither`, `gain`), `rig:` — see [Configuration keys](../reference/configuration.md)
    - The sections below give the algorithms, parameters, failure modes and measured numbers.

Source: `src/flyclopszero/calibration/uniformity.py`, engine wrappers in `procedure.py`
(`measure_uniformity`, `verify_uniformity`, `refine_uniformity`, `glare_capture`, `check_uniformity`),
shader in `src/flyclopszero/projection/gl_renderer.py`. Operator steps:
[wizard step 9](../user-guide/calibration-wizard.md#step-9-illumination-uniformity) and
`scripts/calibrate.py --uniformity`.

## Model

The correction assumes two things: the unevenness has the same shape at every brightness, and each colour's light rises with drive level along one measured curve. Under those assumptions one stored dimming map makes every drive level uniform.

Per channel \(c \in \{\mathrm{red}, \mathrm{green}, \mathrm{blue}\}\), the light at projector pixel \(q\)
for drive level \(d \in [0, 1]\) is assumed **separable**:

\[
L_c(q, d) = s_c(q)\, R_c(d), \qquad R_c(0) = 0,\; R_c(1) = 1,\; \operatorname{median}_{\text{arena}} s_c = 1
\]

- \(s_c(q)\): the spatial pattern (off-axis fall-off), measured at full drive;
- \(R_c(d)\): **one** response curve per channel, **measured**, not fitted. The real projector is not a
  power law: red gains only +9.5 % of light from 90 → 100 % drive (2026-11-28 measurement).

<figure markdown="span">
  ![Measured response curves](../assets/figures/uniformity_response.png){ loading=lazy width="900" }
  <figcaption>The stored <code>flatfield_response</code> of the active calibration (real rig, 2026-11-30), with the 19 measured sweep levels (dots). Left: the curves are S-shaped and flatten near full drive, far from <i>d</i><sup>2.2</sup>. Right: log-log; below the lowest level the table continues as a power law.</figcaption>
</figure>

The correction is a **linear-light gain** \(g_c(q) \in (0, 1]\):

\[
g_c(q) = \frac{t_c}{s_c(q)}
\]

where \(t_c\) is the target percentile (2 %) of \(s_c\) in the arena (glare excluded).

The renderer then outputs, per pixel and channel,

\[
d_{\mathrm{out}} = R_c^{-1}\big(g_c(q)\, R_c(d_{\mathrm{in}})\big)
\quad\Rightarrow\quad
L_c(q, d_{\mathrm{out}}) = s_c(q)\, g_c(q)\, R_c(d_{\mathrm{in}}) = t_c\, R_c(d_{\mathrm{in}})
\]

i.e. the same light everywhere for every input level, as long as the model holds. Attenuation only
(clip to ≤ 1): the arena is brought down to its dim edge, never boosted.

<figure markdown="span">
  ![Brightness pattern and gain map](../assets/figures/uniformity_gain_map.png){ loading=lazy width="800" }
  <figcaption>Real rig, 2026-11-30, projector space. Top: <code>uniformity_profile</code> (as measured, glare included). Bottom: <code>flatfield_gain</code>; minimum gains red 0.860, green 0.870, blue 0.891 (those of the update <code>20261130-113202-ff</code>; the active <code>20261130-115414-ff</code> has 0.910, 0.919, 0.934).</figcaption>
</figure>

## Measurement

!!! user "In plain words"
    The wizard shows full-screen red, then green, then blue at 19 brightness levels and photographs each
    with the camera, subtracting a black picture taken with the same exposure. Dim levels get long
    exposures so they are measured accurately.

`uniformity.measure(rig, p2c, cam_center, cam_radius, mm_per_cam_px, levels=SWEEP_LEVELS, n_frames, smooth_mm=3.0, target_percentile=2.0, hdr=..., glare_mask=...)`:

**Conditions.** Projector filter **none** (as in experiments: the polariser would change the very pattern
being corrected), camera on the polariser, IR backlight off (`projector_mode()`).

**Region.** `arena_mask_projector(p2c, c, r)`: projector pixels whose camera position is inside
0.95 × the analysis radius. `CalibrationEngine._uniformity_circle()` chooses that radius so the mask ends
**1.5 mm inside the coating edge**, where stimuli are shown.

**Levels.** `SWEEP_LEVELS = (0.04, 0.06, 0.08, 0.1, 0.13, 0.16, 0.2, 0.25, 0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0)`:
down to where the camera still measures, dense at the top where the gains land (drive 0.8–1) and the
response bends.

**`FieldCapture` with an exposure sweep** (`hdr` from `CalibrationEngine._hdr`: `frame_us`, `base_us` =
the calibration exposure, `n_max` = 32, `sat_level` = 225, camera circle):

1. probe the field at the base exposure (2 frames); if the arena's p99.9 is ≥ 250, probe at base/2, /4, /8
   (error `camera saturated on … even at 1/8 of the base exposure; fix glare / polariser angle`);
2. from the signal per µs above the dark level, pick the **longest whole-projector-frame exposure**
   \(nT_f\), \(1 \le n \le 32\), that keeps p99.9 ≤ 225; frames averaged = max(3, ⌈n_frames · min(1, 8/n)⌉)
   (same total integration, so 32-frame exposures don't take minutes);
3. brighter than one frame can take (projector filter removed): a sub-frame exposure \(T_f/2^k\) and
   4 × n_frames averaged (free-running camera, the flicker phase averages out; logged once);
4. a **dark frame at the same exposure** (cached per exposure) is subtracted; one step shorter if the
   capture saturates unexpectedly;
5. results are scaled to grey levels **per base exposure** (\(\times\, T_{\mathrm{base}}/T\)), so fields at
   different exposures are comparable. `res.exposures` records what was used (logged as
   `uniformity exposures (projector frames): red 4% 32, …, red 100% 5, …` on the real rig).

Whole frames matter for the same reason as in [geometry captures](calibration.md#two-exposures), and
here also because dithered and temporally modulated grey levels only average correctly over complete
refreshes. `RealRig.capture` only uses frames exposed entirely after the last image/exposure change
(before that fix an in-flight 0.5 s exposure leaked into the next field).

**Processing.** Each field is remapped into projector pixels (`to_projector`, through `proj_to_cam`) and
low-passed with a mask-normalised Gaussian (`smooth_masked`, σ = `smooth_mm` × px/mm; the wizard's
minimum is 2 mm, default 3 mm, so surface specks are not "corrected"). The full-drive field is first
smoothed only lightly (0.5 mm) so glare can be removed **before** the final smoothing.

### Response table

How much light each drive level actually gives, per colour, measured rather than assumed. The correction needs it to dim correctly at mid drive levels, where most experiments run.

Per channel, the arena median (glare excluded, 4×-downsampled) at each level.

- **Which levels count:** only those whose signal **accumulated over the exposure actually used** is ≥ 3 grey
  levels (`min_signal`) and where the light rises with drive. `levels_ok` is reported (`response down to 4%` on
  the real rig).
- **The table:** `response_table(levels_ok, medians)` → 256 entries (`RESPONSE_N`, one per 8-bit code):
    - log-log interpolation between measured levels (exact for a local power law, no chord error);
    - below the lowest reliable level, a power law with the slope of the lowest two levels (clipped to 1–4);
    - monotone, plus a tiny ramp so it is strictly increasing (well-defined inverse);
    - normalised to \(R(1)=1\).
- `gamma` (a power-law fit above 25 %) is kept for display only.

### Specular glare

A bright reflection of the projector lens that only the camera sees, not the flies. It is detected and left out, so the correction does not dim a part of the arena that is not really brighter.

The projector lens reflects off the arena into the camera: a compact spot seen **only by the camera**
(bottom-centre of projector space on this rig, strongest in green/blue). Correcting it would dim real
light that flies see. `reject_glare(profile, mask, px_per_mm, thresh=1.03, broad_mm=12, grow_mm=4)`:

1. for each channel, ratio of the lightly smoothed profile to its 12 mm trend; the max over channels;
2. pixels above **1.03** (3 % above the trend), opened, kept as glare only if the component is
   **compact**: area between (2 mm)² and (15 mm)² (bigger = real fall-off, smaller = specks);
3. grown by 4 mm and replaced by a **degree-4 2-D polynomial surface** fitted to the rest of the arena
   (`_surface_fill`; local smoothing would return 0 deep inside a big hole), blended in with a soft
   Gaussian edge, so no seam or ring remains;
4. only then the final smoothing.

Optional **two-angle glare map** (`glare_capture("A")`, rotate the camera polariser ~20–30°,
`glare_capture("B")`): diffuse light scales uniformly with the polariser angle, specular glare does not.
`glare_from_polariser_pair` marks pixels whose A/B ratio departs from its arena median by more than 3 %
(1 mm smoothing, opened). If present it replaces the automatic detection (`report["glare_two_angle_pct"]`).
The glare mask is saved (`uniformity_glare_mask`) and excluded from every statistic, including `--verify`.
Real rig 2026-11-30: 1.5 % of the arena.

### Separability check

Checks the model's main assumption: that the unevenness has the same shape at every brightness. If it fails for a colour, one correction cannot make that colour fully even at every level (blue on this rig).

The model assumes the *pattern* does not change with level.

- **Test:** for every reliable level ≥ 10 % (except 100 %) the normalised pattern is compared with the full-drive
  one; the worst std of the ratio must be ≤ `TOL_SEPARABLE` (1 %).
- **On failure:** red `pattern changes with level (N%)` in the GUI and the log warning `the brightness pattern
  changes with the drive level: one response table cannot flatten every level; … (projector picture modes such
  as dynamic contrast / BrilliantColor off?)`.
- **Real rig 2026-11-30:** red and green separable (≤ 0.26 %), **blue not** (1.08 % at 60 %), which is the likely
  cause of the blue 75 % failure in that day's verification.

### Gain

The per-pixel dimming factor (1 = untouched). Everything is dimmed down to about the dimmest 2 % of the arena, so the correction never asks the projector for more light than it has.

`target = percentile(profile_clean[m_ok], target_percentile)` per channel (`target percentile` field,
default 2), `gain = clip(target / profile_clean, 0, 1)` inside the mask, extended smoothly outside it
(`extend_outside`; the region outside the arena is irrelevant but must not create seams).
`metrics_before[c]` = `stats()` of the uncorrected profile: `cv` (std/mean), `min_over_max`
(p1/p99), `p1`, `p99`.

## Storage

The correction is stored inside the calibration file, so a run always uses the correction that belongs to its calibration. With *Include correction in calibration* unticked, none is stored.

| Item | Where | Notes |
|---|---|---|
| gain \(g\) | dataset `flatfield_gain`, (h, w, 3) float32 | linear light, row 0 = top |
| table \(R\) | dataset `flatfield_response`, (3, 256) float32 | \(R(i/255)\) per channel |
| mode | `Calibration.flatfield_mode` | `"lut"` when both exist |
| profile, glare | `uniformity_profile`, `uniformity_glare_mask` | diagnostics; glare reused by `--verify` |
| metrics | attrs `uniformity_before`, `_after`, `_response`, `_levels`, `_method`, `_verification`, `_per_level`, `_gradient`, `_separability` (`_refine` for `--uniformity` copies) | Python-literal strings |
| old model | dataset `flatfield` (per-pixel drive^γ at full drive) + attr `flatfield_gamma` | `"powerlaw"`, files before 2026-11-30 |

*Include correction in calibration* unticked → no flat-field datasets are written (`use_flatfield`).
`scripts/convert_flatfield.py` converts a power-law file (stored as a new `converted` calibration, parent = the source): per pixel, the old `ff` holds \(v^\gamma\) where
\(v\) is the drive bringing that pixel to the target at full drive, so the equivalent gain at every level
is \(R(v)/R(1)\) with \(R\) built from the file's own `uniformity_response` (`FlatField.from_powerlaw`).
Exact at full drive, model-based below 25 % (the old sweeps started there). The old data is kept as
`flatfield_powerlaw_old` / `flatfield_powerlaw_old_gamma`.

## Rendering

The projector stage applies the correction to every frame on the graphics card, so experiments draw plain drive levels and never deal with it. `display.flatfield: false` switches it off.

The warp shader (`gl_renderer.py`, `use_flat == 2`):

```glsl
vec3 g = texelFetch(flatfield_tex, q, 0).rgb;
c = vec3(resp_inv(0, g.r * resp(0, c.r)), resp_inv(1, g.g * resp(1, c.g)), resp_inv(2, g.b * resp(2, c.b)));
if (use_dither == 1) {           // 8-bit output: dither the fraction instead of rounding it away
    float t = (BAYER4[(q.y & 3) * 4 + (q.x & 3)] + 0.5) / 16.0;
    c = floor(c * 255.0 + t) / 255.0;
}
```

`resp` is a piecewise-linear lookup in a 256 × 3 float texture; `resp_inv` a binary search in it. The
**4 × 4 ordered dither** (`BAYER4`) matters because gains of 0.86–1.0 change the 8-bit output by only a
few codes at low drive: rounding would create visible steps (banding) and a level-dependent error.
The input `c` already includes `display.gain`. Config: `display.flatfield` (default `true`; `false`
disables the correction), `display.dither` (default `true`). With a `"powerlaw"` file the shader computes
\((c^\gamma g)^{1/\gamma}\) without dither and `renderer_process` logs a warning that it is uniform at
full drive only. See [Renderer stage](renderer.md) and [Configuration keys](../reference/configuration.md).

**CPU reference.** `uniformity.FlatField(gain, response, mode, dither)`: `drive(img)` = the corrected
drive before quantisation, `image(img)` = the exact uint8 projector image (dither threshold
`(BAYER4[y&3, x&3] + 0.5)/16`). Verification and `--verify` generate their fields with it, and
`tests/test_core.py::test_flatfield_shader_matches_cpu` renders all 256 codes through the GL shader and
compares (≤ 1 code everywhere, > 99.9 % exact).

## Verification

!!! user "In plain words"
    After building the correction, the wizard shows **corrected** fields, exactly as an experiment would,
    and measures how even they really are, at five brightness levels and on two brightness ramps.

`uniformity.verify(...)` (wizard *Verify correction*, `--verify` page 5 via `check_uniformity`):

- **Levels** `VERIFY_LEVELS = (1.0, 0.75, 0.5, 0.25, 0.1)` per channel: corrected field
  (`field_image(…, flat)`), smoothed like the measurement, `stats` over the arena minus glare, plus `rel`
  (median light relative to 100 %) and `rel_expected` (\(R(d)\) from the table). Agreement of these two
  confirms the response table (real rig, red 50 %: 0.2415 measured vs 0.2445 table).
- **Gradients**: linear drive ramps 10 → 100 % across the arena in x and in y
  (`gradient_drive`), what the gradient/strip experiments show. The intended light is \(R(\text{drive})\),
  smoothed identically. Per band of equal drive (18 bands from 0.1 to 1.0), CV of measured / intended,
  each band normalised by its own median (so an additive offset cancels); the bands from
  `GRADIENT_MIN_DRIVE` (0.5) up are pooled into `cv`; `cv_by_drive` reports four ranges
  (`0.1-0.25`, `0.25-0.5`, `0.5-0.75`, `0.75-1`). `cv` = max of `cv_x`, `cv_y`.
- **Stray light**: least squares measured = \(a \cdot\) intended + \(b\); `stray` = \(b/a\), as a fraction
  of full-drive light. Projector flare, scatter in the arena and camera flare add roughly a constant
  wherever a pattern is bright *somewhere*: the dim end of a gradient receives light from the bright end.
  A flat-field cannot remove it and a uniform field hides it, so it is **reported, not corrected**. Real
  rig 2026-11-30: red 2.58 %, green 2.38 %, blue 2.83 %. It lowers the contrast of dark parts of a pattern,
  and below ~50 % drive it dominates a gradient's unevenness, which is why gradients are judged only from
  50 % drive.

`assess(res)` → `res.verdict`:

| Criterion | Constant | Value |
|---|---|---|
| CV at levels ≥ 25 % | `TOL_CV` | ≤ 1 % |
| CV at 10 % | `TOL_CV_DIM` | ≤ 2 % |
| Gradient CV (bands ≥ 50 %) | `TOL_GRADIENT_CV` | ≤ 1.5 % |
| Gradient CV, **blue** (temporary) | `TOL_GRADIENT_CV_CHANNEL["blue"]` (`tol_gradient()`) | ≤ 2 % |

The blue exception (operator, 2026-11-30) exists because blue's brightness pattern changes with drive level on this projector (~1 % at 60 %), so one gain map leaves its gradient at ~1.6 %. Remove it once the follow-ups in `docs/agent/open-items.md` are done (projector picture modes off, or a drive-dependent correction).

Message format: `PASS | corrected CV red: 100% 0.14%, …, gradient 0.16% | green: …` or
`FAIL: blue 75% CV 1.21% > 1% | …` (a gradient failure reads `red gradient CV …% > 1.5%`; blue's limit
prints as `> 2%`).

### Closed-loop refinement

An optional extra step in the wizard: it measures the unevenness left after correction and adjusts the dimming map, up to three rounds, keeping the best one.

`refine_uniformity(iterations=3)` (button *Refine correction*): while not passing, `refine_gain(res)`
divides the gain by what is left. Because \(g\) is linear light, no response slope is needed: per channel
the residual pattern is the geometric mean, over verified levels ≥ 25 %, of each corrected field
normalised to its median (glare filled with `_soft_fill`); the gain is divided by residual^0.8 (damped),
renormalised to max 1 (attenuation only) and extended outside the mask; then `verify` again. The best
round (lowest worst CV ≥ 25 %) is kept, so a level-dependent pattern cannot make it end worse
(`refine uniformity: kept the best round …`); `report["uniformity_refine"]` lists the rounds.

## Simulator

The simulated rig used by the tests imitates the real projector's problems (its response curve, glare, stray light, a level-dependent pattern), so the correction can be tested without hardware.

`SimulatedRig` (`rig.py`) makes these failure modes testable:

- `response_model = "rig"` (default): the real projector's measured response shape (`RIG_LEVELS`,
  `RIG_LIGHT`, 2026-11-28); `"power"`: \(d^\gamma\) with \(\gamma\) = (2.2, 2.0, 2.4);
- `top_knee` / `knee_slope`: a response flattening above a knee;
- `nonsep > 0`: fall-off exponent depends on drive (a non-separable pattern →
  `test_uniformity_flags_a_level_dependent_pattern`);
- `stray`: a fraction of the mean projected light added everywhere;
- integer camera grey levels (8-bit noise), per-channel camera sensitivity (0.55, 1.0, 0.35), glare
  \(\propto \sin^2(\text{polariser angle})\).

With the old power-law correction the simulator gave CV 0.1 % at 100 % but 11–13 % at ≤ 75 % (twice the
uncorrected 5–6 %), which is how the problem was found
(`test_old_powerlaw_flatfield_is_caught_and_converted`). `test_uniformity_correct_at_every_drive_level`
checks the table model passes at every level.

## Results on the real rig (2026-11-30)

With the active calibration, the corrected arena varies by about 0.3–0.55 % (CV) at every tested level and colour. Blue brightness ramps are the one known weak spot.

Active calibration `20261130-115414-ff`:

| | red | green | blue |
|---|---|---|---|
| uncorrected CV, min/max | 2.4 %, 0.91 | 1.9 %, 0.92 | 1.6 %, 0.93 |
| response measured down to | 4 % | 4 % | 4 % |
| separable (worst) | yes (0.26 % at 20 %) | yes (0.14 % at 13 %) | **no** (1.06–1.08 % at 60 %) |
| corrected CV at 100/75/50/25/10 % | 0.34/0.54/0.53/0.32/0.53 % | 0.29/0.27/0.33/0.38/0.48 % | 0.32/0.36/0.52/0.41/0.45 % |
| gradient CV | 0.96 % | 0.94 % | **1.62 %** (limit 1.5 %; 2 % for blue for now) |
| stray light | 2.58 % | 2.38 % | 2.83 % |
| minimum gain | 0.910 | 0.919 | 0.934 |

The earlier update `20261130-113202-ff` (`--verify` 11:36: blue 75 % CV **1.21 %**, gradients
1.40/1.36/**1.72 %**; minimum gains 0.860/0.870/0.891) failed. `--verify` of the active entry: 14:00 FAIL
(blue gradient 1.63 % > 1.5 %), 14:42 PASS (blue limit 2 %).
Earlier (2026-11-28 wizard): CV before → after red 3.06 → 0.29 %, green 1.90 → 0.26 %, blue 1.43 → 0.25 %.
Open items: blue's gradient is over 1.5 % (non-separable blue pattern; check projector picture
modes), and a **photometer** spot-check has not been done.

## Caveats

What the measurement cannot see. The correction is judged through the camera, not by a light meter where the fly stands, so small differences can remain.

- **Camera vignetting is included in the measurement.** The camera measures light scattered towards it,
  through its own lens; any fall-off of the camera lens is "corrected" into the projector too. `measure`
  and `FieldCapture` accept a `camera_flat` image to divide it out, but none is measured at present.
  A photometer check across the arena is the ground truth.
- The coating is not perfectly diffuse: the camera's viewing angle differs from the fly's.
- Only the region up to 1.5 mm inside the coating edge is analysed.
- Stray light is not corrected (above).
- The model needs a separable pattern; if `separability` fails, no single table is right at every level.

## See also

- [Calibration wizard, step 9](../user-guide/calibration-wizard.md#step-9-illumination-uniformity) · [Verifying a calibration](../user-guide/verify-calibration.md)
- [Calibration internals](calibration.md) (maps, exposures, file format)
- [Renderer stage](renderer.md) (shader, `display.flatfield`, `display.dither`)
- [Configuration keys](../reference/configuration.md)
- [Strip family](../experiments/strip.md) (experiments that rely on mid drive levels)
- API: [calibration](../reference/api/calibration.md)
