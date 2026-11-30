"""OpenGL stimulus renderer (moderngl).

Pass 1: scene triangles (arena mm) -> multisampled camera-space canvas (what the
        camera *should* see). Resolved to a texture.
Pass 2: full-screen pass on the projector: each projector pixel looks up its camera
        coordinate in the calibration map texture (``proj_to_cam``) and samples the
        canvas. Optional arena mask, per-channel gain and the flat-field (uniformity)
        correction: output drive = R^-1( g(q) * R(in) ) with the measured response
        table R and linear-light gain g, then an ordered dither to 8 bits (CPU reference:
        ``calibration.uniformity.FlatField``; ``test_flatfield_shader_matches_cpu``).
Pass 3 (optional): canvas -> small RGB thumbnail for stimulus.mp4 (camera space, so
        it overlays directly on camera.mp4 like legacy).

The renderer never touches pixels on the CPU except the small thumbnail readback.
"""

from __future__ import annotations

import os
from typing import Optional, Tuple

import moderngl
import numpy as np

from ..calibration.model import Calibration

SCENE_VS = """
#version 330
uniform vec2 center_px;
uniform float px_per_mm;
uniform vec2 canvas_px;
in vec2 in_mm;
in vec4 in_color;
out vec4 v_color;
void main() {
    // center_px already includes the +0.5 that turns OpenCV pixel-centre coordinates (pixel i
    // centred at i) into GL edge coordinates (pixel i spans [i, i+1)); see WARP_FS.
    vec2 px = in_mm * px_per_mm + center_px;        // canvas coords (x right, y down)
    vec2 ndc = px / canvas_px * 2.0 - 1.0;          // texture row 0 == camera row 0
    gl_Position = vec4(ndc, 0.0, 1.0);
    v_color = in_color;
}
"""

SCENE_FS = """
#version 330
in vec4 v_color;
out vec4 f_color;
void main() { f_color = v_color; }
"""

QUAD_VS = """
#version 330
in vec2 in_pos;
out vec2 v_uv;
void main() { v_uv = in_pos * 0.5 + 0.5; gl_Position = vec4(in_pos, 0.0, 1.0); }
"""

WARP_FS = """
#version 330
uniform sampler2D canvas;
uniform sampler2D p2c;          // RG32F, row 0 = projector top row
uniform vec2 cam_px;            // full-res camera size the map refers to
uniform int proj_h;
uniform vec3 gain;
uniform int use_mask;
uniform vec2 mask_center_px;
uniform float mask_radius_px;
uniform vec3 outside_color;
uniform int use_flat;                    // 0 off, 1 power law (old calibrations), 2 response table
uniform sampler2D flatfield_tex;         // RGB32F gain, row 0 = top (2: linear light; 1: level^gamma)
uniform vec3 flat_gamma;
uniform sampler2D resp_tex;              // R32F (resp_n x 3): response table, one row per channel
uniform int resp_n;
uniform int use_dither;
out vec4 f_color;

float resp(int ch, float x) {            // piecewise-linear R(x)
    float f = clamp(x, 0.0, 1.0) * float(resp_n - 1);
    int i = min(int(floor(f)), resp_n - 2);
    float a = texelFetch(resp_tex, ivec2(i, ch), 0).r;
    float b = texelFetch(resp_tex, ivec2(i + 1, ch), 0).r;
    return mix(a, b, f - float(i));
}

float resp_inv(int ch, float y) {        // exact inverse of resp() (table strictly increasing)
    y = clamp(y, 0.0, 1.0);
    int lo = 0;
    int hi = resp_n - 1;
    if (y >= texelFetch(resp_tex, ivec2(hi, ch), 0).r) return 1.0;
    for (int k = 0; k < 16 && hi - lo > 1; k++) {
        int mid = (lo + hi) / 2;
        if (texelFetch(resp_tex, ivec2(mid, ch), 0).r <= y) lo = mid; else hi = mid;
    }
    float a = texelFetch(resp_tex, ivec2(lo, ch), 0).r;
    float b = texelFetch(resp_tex, ivec2(hi, ch), 0).r;
    return (float(lo) + (y - a) / max(b - a, 1e-12)) / float(resp_n - 1);
}

const float BAYER4[16] = float[16](0.0, 8.0, 2.0, 10.0, 12.0, 4.0, 14.0, 6.0, 3.0, 11.0, 1.0, 9.0, 15.0, 7.0, 13.0, 5.0);

void main() {
    ivec2 q = ivec2(int(gl_FragCoord.x), proj_h - 1 - int(gl_FragCoord.y));
    vec2 cam = texelFetch(p2c, q, 0).xy;
    if (cam.x < 0.0 || cam.y < 0.0) { f_color = vec4(outside_color, 1.0); return; }
    if (use_mask == 1 && distance(cam, mask_center_px) > mask_radius_px) {
        f_color = vec4(outside_color, 1.0); return;
    }
    // cam is an OpenCV camera coordinate (pixel centre = integer); the scene was drawn at
    // canvas edge coordinate (cam + 0.5) * canvas_scale, so sample exactly there.
    vec2 uv = (cam + 0.5) / cam_px;
    vec3 c = clamp(texture(canvas, uv).rgb * gain, 0.0, 1.0);
    if (use_flat == 1) {
        vec3 g = texelFetch(flatfield_tex, q, 0).rgb;
        c = pow(pow(c, flat_gamma) * g, 1.0 / flat_gamma);
    } else if (use_flat == 2) {
        vec3 g = texelFetch(flatfield_tex, q, 0).rgb;
        c = vec3(resp_inv(0, g.r * resp(0, c.r)), resp_inv(1, g.g * resp(1, c.g)), resp_inv(2, g.b * resp(2, c.b)));
        if (use_dither == 1) {           // 8-bit output: dither the fraction instead of rounding it away
            float t = (BAYER4[(q.y & 3) * 4 + (q.x & 3)] + 0.5) / 16.0;
            c = floor(c * 255.0 + t) / 255.0;
        }
    }
    f_color = vec4(c, 1.0);
}
"""

THUMB_FS = """
#version 330
uniform sampler2D canvas;
in vec2 v_uv;
out vec4 f_color;
void main() { f_color = vec4(texture(canvas, v_uv).rgb, 1.0); }
"""


def configure_nvidia_env(sync_display: Optional[str] = None) -> None:
    """Must run before the GL context exists. Minimises queued frames and pins vsync
    to the projector output when several monitors are attached."""
    os.environ.setdefault("__GL_SYNC_TO_VBLANK", "1")
    os.environ.setdefault("__GL_MaxFramesAllowed", "1")
    os.environ.setdefault("__GL_YIELD", "USLEEP")
    if sync_display:
        os.environ["__GL_SYNC_DISPLAY_DEVICE"] = sync_display
    os.environ.setdefault("SDL_VIDEO_X11_NET_WM_BYPASS_COMPOSITOR", "1")


class GLRenderer:
    """Draws scenes through the calibration onto the projector (passes: module docstring).

    The renderer stage calls :meth:`set_vertices` when a new scene arrives, then
    :meth:`render_canvas` and :meth:`render_projector` every display frame before the
    swap; :meth:`read_thumbnail` feeds ``stimulus.mp4``.

    :param ctx: moderngl context (window, or standalone for headless runs and tests).
    :param cal: calibration: px/mm, arena centre, ``proj_to_cam`` map, mask circle and
        flat-field.
    :param canvas_scale: resolution of the camera-space canvas relative to the camera image.
    :param msaa: canvas multisampling (capped at the GPU maximum; 0 = off).
    :param thumb_size: thumbnail (w, h), or None for no thumbnail.
    :param mask_arena: show ``outside_color`` outside the coating circle
        (``Calibration.mask_*``), enlarged by ``mask_margin_mm``.
    :param gain: per-channel factor on the canvas colour, before the flat-field.
    :param outside_color: projector colour outside the mask and the calibrated map.
    :param flatfield: apply the calibration's flat-field, if it has one.
    :param dither: ordered 4x4 dither to 8 bits (response-table flat-field only).
    """

    def __init__(
        self,
        ctx: moderngl.Context,
        cal: Calibration,
        canvas_scale: float = 1.0,
        msaa: int = 4,
        thumb_size: Optional[Tuple[int, int]] = (512, 512),
        mask_arena: bool = True,
        mask_margin_mm: float = 0.0,
        gain=(1.0, 1.0, 1.0),
        outside_color=(0.0, 0.0, 0.0),
        flatfield: bool = True,
        dither: bool = True,
    ):
        self.ctx = ctx
        self.cal = cal
        cw, ch = cal.camera_size
        self.canvas_scale = float(canvas_scale)
        self.canvas_size = (max(1, int(round(cw * canvas_scale))), max(1, int(round(ch * canvas_scale))))
        pw, ph = cal.projector_size
        self.proj_size = (pw, ph)

        samples = min(msaa, ctx.max_samples) if msaa else 0
        self.ms_color = ctx.renderbuffer(self.canvas_size, 4, samples=samples)
        self.ms_fbo = ctx.framebuffer(color_attachments=[self.ms_color])
        self.canvas_tex = ctx.texture(self.canvas_size, 4)
        self.canvas_tex.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.canvas_tex.repeat_x = self.canvas_tex.repeat_y = False
        self.canvas_fbo = ctx.framebuffer(color_attachments=[self.canvas_tex])

        self.scene_prog = ctx.program(vertex_shader=SCENE_VS, fragment_shader=SCENE_FS)
        self.scene_prog["center_px"].value = tuple((np.asarray(cal.arena_center_px) + 0.5) * canvas_scale)
        self.scene_prog["px_per_mm"].value = cal.px_per_mm * canvas_scale
        self.scene_prog["canvas_px"].value = self.canvas_size
        self._vbo_cap = 0
        self.vbo = None
        self.vao = None
        self.n_vertices = 0

        p2c = np.ascontiguousarray(cal.proj_to_cam.astype(np.float32))
        self.p2c_tex = ctx.texture((pw, ph), 2, data=p2c.tobytes(), dtype="f4")
        self.p2c_tex.filter = (moderngl.NEAREST, moderngl.NEAREST)

        quad = np.array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1], dtype="f4")
        self.quad_vbo = ctx.buffer(quad.tobytes())
        self.warp_prog = ctx.program(vertex_shader=QUAD_VS, fragment_shader=WARP_FS)
        self.warp_prog["canvas"].value = 0
        self.warp_prog["p2c"].value = 1
        self.warp_prog["cam_px"].value = (float(cw), float(ch))
        self.warp_prog["proj_h"].value = ph
        self.warp_prog["use_mask"].value = int(mask_arena)
        # clip to the calibrated (sprayed) surface, not the machined rim
        self.warp_prog["mask_center_px"].value = tuple(cal.mask_center_px)
        self.warp_prog["mask_radius_px"].value = cal.mask_radius_px + mask_margin_mm * cal.px_per_mm
        self.set_gain(gain)
        self.warp_prog["outside_color"].value = tuple(outside_color)
        self.warp_prog["flatfield_tex"].value = 2
        self.warp_prog["resp_tex"].value = 3
        self.flat_tex = self.resp_tex = None
        self.flat_mode = cal.flatfield_mode if flatfield else None  # "lut" | "powerlaw" | None
        self.warp_prog["flat_gamma"].value = (2.2, 2.2, 2.2)
        self.warp_prog["resp_n"].value = 2
        if self.flat_mode == "lut":
            ff = np.ascontiguousarray(cal.flatfield_gain.astype(np.float32))
            lut = np.ascontiguousarray(np.asarray(cal.flatfield_response, np.float32))
            self.resp_tex = ctx.texture((lut.shape[1], 3), 1, data=lut.tobytes(), dtype="f4")
            self.resp_tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
            self.warp_prog["resp_n"].value = int(lut.shape[1])
        elif self.flat_mode == "powerlaw":
            ff = np.ascontiguousarray(cal.flatfield.astype(np.float32))
            self.warp_prog["flat_gamma"].value = tuple(float(g) for g in cal.flatfield_gamma)
        if self.flat_mode is not None:
            self.flat_tex = ctx.texture((pw, ph), 3, data=ff.tobytes(), dtype="f4")
            self.flat_tex.filter = (moderngl.NEAREST, moderngl.NEAREST)
        self.warp_prog["use_flat"].value = {"powerlaw": 1, "lut": 2}.get(self.flat_mode, 0)
        self.warp_prog["use_dither"].value = int(bool(dither))
        self.warp_vao = ctx.vertex_array(self.warp_prog, [(self.quad_vbo, "2f", "in_pos")])

        self.thumb_size = thumb_size
        if thumb_size:
            self.thumb_tex = ctx.texture(thumb_size, 3)
            self.thumb_fbo = ctx.framebuffer(color_attachments=[self.thumb_tex])
            self.thumb_prog = ctx.program(vertex_shader=QUAD_VS, fragment_shader=THUMB_FS)
            self.thumb_prog["canvas"].value = 0
            self.thumb_vao = ctx.vertex_array(self.thumb_prog, [(self.quad_vbo, "2f", "in_pos")])
            self._thumb_buf = bytearray(thumb_size[0] * thumb_size[1] * 3)

        self.clear_color = (0.0, 0.0, 0.0)

    def set_gain(self, gain) -> None:
        """Set the per-channel output gain (three factors, applied before the flat-field)."""
        self.warp_prog["gain"].value = tuple(float(g) for g in gain)

    # ------------------------------------------------------------ scene
    def set_vertices(self, verts: np.ndarray) -> None:
        """Upload a (n, 6) float32 scene vertex array (:meth:`Scene.vertices`); it is drawn by
        every following :meth:`render_canvas` until replaced.
        """
        verts = np.ascontiguousarray(verts, dtype=np.float32)
        self.n_vertices = len(verts)
        if self.n_vertices == 0:
            return
        nbytes = verts.nbytes
        if nbytes > self._vbo_cap:
            cap = max(nbytes, 2 * self._vbo_cap, 1 << 16)
            if self.vbo is not None:
                self.vao.release()
                self.vbo.release()
            self.vbo = self.ctx.buffer(reserve=cap, dynamic=True)
            self._vbo_cap = cap
            self.vao = self.ctx.vertex_array(self.scene_prog, [(self.vbo, "2f 4f", "in_mm", "in_color")])
        self.vbo.write(verts.tobytes())

    def render_canvas(self) -> None:
        """Pass 1: clear the camera-space canvas to ``clear_color``, draw the current vertices
        (alpha-blended, multisampled) and resolve them into the canvas texture.
        """
        self.ms_fbo.use()
        self.ctx.viewport = (0, 0) + self.canvas_size
        self.ctx.disable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
        self.ctx.enable(moderngl.BLEND)
        self.ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        self.ms_fbo.clear(*self.clear_color, 1.0)
        if self.n_vertices:
            self.vao.render(moderngl.TRIANGLES, vertices=self.n_vertices)
        self.ctx.copy_framebuffer(self.canvas_fbo, self.ms_fbo)  # MSAA resolve
        self.ctx.disable(moderngl.BLEND)

    def render_projector(self, target: Optional[moderngl.Framebuffer] = None) -> None:
        """Pass 2: warp the canvas onto ``target`` (default: the window) through
        ``proj_to_cam``, with mask, gain, flat-field and dither. The caller swaps buffers.
        """
        fbo = target or self.ctx.screen
        fbo.use()
        self.ctx.viewport = (0, 0) + self.proj_size
        self.canvas_tex.use(0)
        self.p2c_tex.use(1)
        if self.flat_tex is not None:
            self.flat_tex.use(2)
        if self.resp_tex is not None:
            self.resp_tex.use(3)
        self.warp_vao.render(moderngl.TRIANGLES)

    def read_thumbnail(self) -> Optional[np.ndarray]:
        """(h, w, 3) uint8 camera-space thumbnail; row 0 = camera top row."""
        if not self.thumb_size:
            return None
        self.thumb_fbo.use()
        self.ctx.viewport = (0, 0) + self.thumb_size
        self.canvas_tex.use(0)
        self.thumb_vao.render(moderngl.TRIANGLES)
        self.thumb_fbo.read_into(self._thumb_buf, components=3)
        w, h = self.thumb_size
        return np.frombuffer(self._thumb_buf, dtype=np.uint8).reshape(h, w, 3)

    def read_canvas(self) -> np.ndarray:
        """Full camera-space canvas as (h, w, 3) uint8 (tests / debugging)."""
        data = self.canvas_fbo.read(components=3)
        w, h = self.canvas_size
        return np.frombuffer(data, dtype=np.uint8).reshape(h, w, 3)


def offscreen_projector(ctx: moderngl.Context, size: Tuple[int, int]) -> moderngl.Framebuffer:
    """Offscreen RGB framebuffer of ``size`` (w, h), a :meth:`GLRenderer.render_projector`
    target for headless runs and tests.
    """
    return ctx.framebuffer(color_attachments=[ctx.texture(size, 3)])


def read_fbo(fbo: moderngl.Framebuffer, size: Tuple[int, int]) -> np.ndarray:
    """Read an RGB framebuffer as an image with row 0 at the top."""
    w, h = size
    img = np.frombuffer(fbo.read(components=3), dtype=np.uint8).reshape(h, w, 3)
    return img[::-1]
