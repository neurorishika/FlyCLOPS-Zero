# Recorder stage

!!! user "In plain words"
    Two recorder programs write the run's videos: **`camera.mp4`** (every camera picture at full resolution) and
    **`stimulus.mp4`** (a small copy of every projected picture, as the camera would see it).

- They use the graphics card's video encoder, so recording costs almost no CPU.
- They never slow down the live experiment: if a recorder ever fell too far behind, it would skip frames and
  **count** them, never silently.
- Each video frame is listed in `data.h5` with its camera frame number and timestamps, so video and data
  always line up.

!!! tech "Under the hood — at a glance"
    - **Source:** `processes/recorder_process.py`
    - **API reference:** [processes](../reference/api/processes.md)
    - **Config sections:** `camera:`, `recording:`, `display:` — see [Configuration keys](../reference/configuration.md)
    - The sections below give the algorithms, parameters, failure modes and measured numbers.

Source: `processes/recorder_process.py` (`run`, `main_camera`, `main_stimulus`). API:
[processes](../reference/api/processes.md).

## Responsibilities

In short: take every frame in order, check it is intact, encode it, and record which frame went where.

- Consume **every** frame of one shared-memory ring, in order (`SequentialReader`).
- Copy each frame out, verify it was not overwritten during the copy, and pipe it to ffmpeg.
- Log one `video_<name>` row per written frame.
- On stop: drain the backlog, close ffmpeg's input, wait for it to finish, log `recording_done`.

## Camera vs stimulus recorder

The two recorders run the same code; they differ only in what they record and at what quality.

| | `recorder_camera` | `recorder_stimulus` |
|---|---|---|
| ring | `camera` (2048² grey, 128 slots) | `stimulus` (512² RGB, 120 slots) |
| producer | camera stage, ~108 fps | renderer, one per flip (59.81 Hz) |
| ffmpeg input | `-pix_fmt gray` | `-pix_fmt rgb24` |
| output | `camera.mp4` | `stimulus.mp4` (camera space; overlays on `camera.mp4`) |
| table | `video_camera` | `video_stimulus` (`frame_id` = `render_idx`) |
| config | `recording.camera.*` | `recording.stimulus.*` |
| `config.yaml` quality | `qp: 20` | `qp: 23` |
| shutdown join | 300 s | 120 s |

Both are disabled by `--no-record`, or individually by `recording.<name>.enabled: false` (then the stage is not
started; without the stimulus recorder, the stimulus ring is not created either).

## ffmpeg command

The videos are encoded by ffmpeg on the graphics card. This shows the exact command and the settings that change it.

ffmpeg is started **on the first frame** (`start_ffmpeg`), so the container frame rate can use the device-reported
rate: `recording.<name>.fps` if set, else (camera) the `fps` from `logs/camera_info.json` (Basler
`ResultingFrameRate`), else the supervisor's `_measured_fps` (camera: `camera.fps` or `camera.nominal_fps`; stimulus:
`display.refresh_hz`), else 100. The container rate is only nominal: true per-frame timing is in `data.h5`.

Built by `_ffmpeg_cmd` (example for the camera, defaults):

```bash
ffmpeg -hide_banner -loglevel warning -y \
  -f rawvideo -pix_fmt gray -s 2048x2048 -framerate 108.200000 -i pipe:0 \
  -c:v h264_nvenc -preset p4 -rc constqp -qp 20 \
  -g 108 -movflags +frag_keyframe+empty_moov+default_base_moof \
  -pix_fmt yuv420p camera.mp4
```

- `codec` (`h264_nvenc`): any `*_nvenc` codec uses `-preset <preset>` (`p4`) `-rc constqp -qp <qp>` (constant
  quantiser: constant quality, no rate control lag). `lossless: true` replaces that with `-tune lossless`.
- Any other codec (e.g. `libx264` on a machine without NVENC) uses `-preset <preset>` (default `veryfast`)
  `-crf <crf>` (default 18).
- `scale` (1): > 1 downsizes before encoding (`cv2.resize`, `INTER_AREA`, even dimensions), e.g. `scale: 2` records 1024².
- `out_pix_fmt` (`yuv420p`).
- ffmpeg's stderr goes to `logs/ffmpeg_<name>.log`; the full command is in `logs/recorder_<name>.log`.

### Fragmented mp4

The video is saved in small self-contained pieces, so a crash or power cut leaves a playable file up to the last second or so instead of an unreadable one.

With `fragmented: true` (default) the file is written as a fragmented mp4 (`frag_keyframe+empty_moov+default_base_moof`)
with a keyframe, and so a fragment, every `gop` frames (default ≈ 1 s). If ffmpeg or the machine dies, everything up
to the last fragment stays playable. A plain mp4 written without its final `moov` atom is unreadable. A cleanly closed
fragmented file reads like a plain mp4: OpenCV frame count and seeking are exact.

## The torn-frame check

A frame is written to the video only after checking it was not overwritten while being copied, so the video never contains half-updated pictures. Frames that fail are counted as lost.

```python
view, meta = reader.next_view()     # zero-copy view of the next frame in order
np.copyto(buf, view)                # copy out of the ring
if not reader.commit(meta):         # seqlock re-check: was the slot rewritten meanwhile?
    torn += 1; continue             # not written; counted in lost
proc.stdin.write(buf)
```

Each frame is copied out of the ring and its slot re-checked **before** it goes to ffmpeg. A frame overwritten
during the copy is not written and is counted (`lost`, and `torn` in the `recording_done` event). Before this,
the view itself was piped to ffmpeg, and a producer lapping the slot mid-write could put torn pixels into the video.
The `video_<name>.torn` column is therefore always `False` (kept for compatibility).

A recorder that falls more than `n_slots − 2` frames behind (128 frames ≈ 1.2 s of camera) skips ahead and counts the
skipped frames in `lost` (see [Frames & messages](frames-and-messages.md#sequentialreader-recording-path)). In
practice, NVENC keeps up with every frame (`lost 0` in every real-rig measurement).

## Draining after stop

When a run stops, the recorders finish writing every frame still waiting before closing the files. With long recordings this can take a while; let it finish.

The recorder loop exits when `stop` is set **and** its backlog is empty **and** either the producer closed its
stream (`close_stream`, the normal case) or the producer has written nothing for `DRAIN_IDLE_S = 3` s (the producer
was killed or stalled and will never close the stream). Pending frames are read immediately, so the backlog always
drains first. Before this rule, a recorder whose camera had died waited for the supervisor's 300 s join, and after
a dead supervisor it ran forever with its ffmpeg (fault matrix, `camera:stop`).

In `finally`: close ffmpeg's stdin, then wait up to 120 s for it to finish, **beating the heartbeat every 0.5 s**
(flushing is not a stall, so the supervisor gives it its full join timeout); if it has not finished, it is killed.
Then:

```text
events: recorder_camera  recording_done  written=852 lost=0 (of which torn=0) rc=0
```

If ffmpeg dies during the run (`BrokenPipeError`), the recorder logs `ffmpeg exited unexpectedly (see
ffmpeg_<name>.log)` and sets `stop`, which ends the run.

## Log rows

Each written video frame gets a row in `data.h5` saying which camera frame it is. Always use this table to match video to data.

`video_camera` / `video_stimulus`, one per written frame:

| column | meaning |
|---|---|
| `video_index` | frame number in the mp4 (0-based) |
| `ring_index` | global ring index |
| `frame_id` | camera `frame_id` (camera) / `render_idx` (stimulus) |
| `t_cam_ns` | camera exposure time (camera) / camera time of the frame the shown scene was computed from (stimulus) |
| `t_host_ns` | frame available on host (camera) / `t_flip_ns` (stimulus) |
| `torn` | always `False` |

To find the video frame for a data row, join on `frame_id`; never compute it from a nominal frame rate.

```python
import h5py, numpy as np
with h5py.File("data.h5") as f:
    vc = f["video_camera"][()]
idx = dict(zip(vc["frame_id"], vc["video_index"]))      # frame_id -> frame in camera.mp4
```

`summary.json` reports `camera_video_frames`, `stimulus_video_frames` and `camera_video_missing_ids` (gaps in
`frame_id` within the camera video, which includes upstream gaps).

## Configuration keys

Quality and format settings for each video (`recording:` in `config.yaml`). The defaults suit this rig.

`recording.camera.*` and `recording.stimulus.*` (same set):

| key | default | meaning |
|---|---|---|
| `enabled` | true | run this recorder |
| `codec` | `h264_nvenc` | ffmpeg video codec |
| `preset` | `p4` (NVENC) / `veryfast` (others) | encoder preset |
| `qp` | 18 in code; `config.yaml`: camera 20, stimulus 23 | NVENC constant QP |
| `crf` | 18 | non-NVENC quality |
| `lossless` | false | NVENC lossless |
| `scale` | 1 | downscale factor |
| `fps` | (device rate) | container frame rate override |
| `out_pix_fmt` | `yuv420p` | output pixel format |
| `fragmented` | true | fragmented mp4 |
| `gop` | ≈ fps | keyframe interval (frames) |

## Failure modes

What can go wrong with the videos, where you would see it, and why.

| symptom | where | cause |
|---|---|---|
| run fails, `ffmpeg exited unexpectedly` | `logs/recorder_<name>.log`, `logs/ffmpeg_<name>.log` | NVENC unavailable (driver, another process using all sessions), disk full |
| `lost > 0` in `recording_done` | `events`, summary | encoder or disk too slow; check disk space and load |
| shutdown takes minutes | terminal | ffmpeg flushing a long recording; normal, wait |
| `producer wrote nothing for 3 s after stop …` | `logs/recorder_<name>.log` | the camera or renderer died; the run is already failed |
| `ffmpeg did not finish in 120 s; killing` | log | ffmpeg hung; the fragmented file is still readable up to the last fragment |

!!! safety "Data safety"
    Check free disk space before long runs (the run console's *Data folder* selector shows it). A full disk makes
    ffmpeg fail and the run end as failed; the fragmented mp4 and `data.h5` stay readable up to that point.

## Measured numbers

Recording on the real rig has lost no frames in any measurement so far.

| metric | value |
|---|---|
| camera.mp4 | every frame at full resolution, 0 lost (real rig, 2026-11-27; 10-min soak 64,914 frames, 0 lost) |
| all 28 legacy-equivalent experiments (`--fit-duration 30`) | 0 frames lost |

## See also

- [Frames & messages](frames-and-messages.md), [Camera](camera.md), [Renderer](renderer.md)
- [Supervisor › ordered shutdown](supervisor.md#ordered-shutdown-finish)
- [Logger › tables](logger.md#datah5-tables), [Data files](../reference/data-files.md)
- [Your data files](../user-guide/data-outputs.md)
