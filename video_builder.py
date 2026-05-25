"""
video_builder.py
=================
Assembles the final video (moviepy v2 compatible):

1. Generate / load voiceover audio  →  get total duration
2. Loop / trim background Roblox footage to that duration
3. For each image cue in the script:
     - overlay the still image or video clip at the correct timestamp
     - apply camera-flash blink on entry
     - apply fade-out on exit (if flagged)
4. Mix in SFX at their timestamps (derived from word-position in plain text)
5. Combine everything and write output MP4

Dependencies: moviepy>=2.0, Pillow, pyttsx3 (fallback TTS), numpy
"""

from __future__ import annotations
import os
import re
import tempfile
from dataclasses import dataclass, field

import numpy as np
from PIL import Image as PILImage, ImageDraw, ImageFont

from moviepy import (
    VideoFileClip,
    AudioFileClip,
    ImageClip,
    CompositeVideoClip,
    CompositeAudioClip,
    concatenate_videoclips,
    vfx,
    afx,
)


# ---------------------------------------------------------------------------
# Subtitle style configuration
# ---------------------------------------------------------------------------

@dataclass
class SubtitleStyle:
    """Customise the look of burnt-in subtitles."""
    font_color:       str   = "#FFFFFF"   # hex or colour name
    font_size:        int   = 48          # px (scaled to resolution)
    outline_color:    str   = "#000000"   # dark outline / stroke
    outline_width:    int   = 3           # px stroke width
    bg_color:         str   = "#000000"   # shadow / background box colour
    bg_opacity:       float = 0.45        # 0 = transparent, 1 = solid
    bg_padding:       int   = 10          # px padding around text box
    vertical_pos:     float = 0.20        # fraction from top (0.20 = 20%)
    words_per_chunk:  int   = 5           # words shown per subtitle card


DEFAULT_SUBTITLE_STYLE = SubtitleStyle()


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def build_video(
    parsed_script: dict,
    assets,               # AssetManager
    vo_path: str | None,
    output_path: str,
    resolution: tuple[int, int],
    log_fn,
    progress_fn,
    subtitle_style: SubtitleStyle | None = None,
    vo_speed: float = 1.0,
):
    """Main build pipeline.

    vo_speed: playback speed multiplier for the voiceover.
              1.0 = normal, 1.25 = 25% faster, 0.8 = 20% slower.
              Uses ffmpeg atempo, chained for values outside 0.5-2.0.
    """

    W, H = resolution
    style = subtitle_style or DEFAULT_SUBTITLE_STYLE
    log_fn(f"▶ Resolution: {W}×{H}")

    # ------------------------------------------------------------------
    # STEP 1 — voiceover
    # ------------------------------------------------------------------
    progress_fn(5)
    log_fn("🎤 Preparing voiceover…")

    if vo_path and os.path.exists(vo_path):
        log_fn(f"   Using provided file: {os.path.basename(vo_path)}")
        vo_audio = AudioFileClip(vo_path)
    else:
        log_fn("   No voiceover file — generating with pyttsx3 (robot voice)")
        vo_path = _generate_tts(parsed_script["plain_text"], log_fn)
        vo_audio = AudioFileClip(vo_path)

    # Apply speed change if requested
    vo_speed = round(max(0.5, min(3.0, vo_speed)), 3)
    sped_path = vo_path   # keep a reference for subtitle sync
    if abs(vo_speed - 1.0) > 0.01:
        log_fn(f"   Adjusting voiceover speed ×{vo_speed}…")
        sped_path = _speed_audio(vo_path, vo_speed, log_fn)
        vo_audio  = AudioFileClip(sped_path)

    total_dur = vo_audio.duration
    log_fn(f"   Voiceover duration: {total_dur:.2f}s")
    progress_fn(15)

    # ------------------------------------------------------------------
    # STEP 2 — background video
    # ------------------------------------------------------------------
    log_fn("🎮 Preparing background footage…")
    bg_path = assets.bg_video
    if not bg_path or not os.path.exists(bg_path):
        raise RuntimeError("Background video not found. Please assign it in Tab 2.")

    bg_raw = VideoFileClip(bg_path, audio=False)

    # Loop if shorter than VO, then trim to exact duration
    if bg_raw.duration < total_dur:
        loops = int(total_dur / bg_raw.duration) + 1
        bg_clip = concatenate_videoclips([bg_raw] * loops)
        log_fn(f"   Looped background ×{loops}")
    else:
        bg_clip = bg_raw

    bg_clip = bg_clip.subclipped(0, total_dur)
    bg_clip = _resize_fill(bg_clip, W, H)
    log_fn(f"   Background trimmed to {total_dur:.2f}s")
    progress_fn(30)

    # ------------------------------------------------------------------
    # STEP 3 — compute timestamps for each cue
    # ------------------------------------------------------------------
    log_fn("🕐 Computing cue timestamps from script…")
    cue_timings = _compute_cue_timings(parsed_script, total_dur, log_fn)

    # ------------------------------------------------------------------
    # STEP 4 — build overlay clips per cue
    # ------------------------------------------------------------------
    log_fn("🖼  Building scene overlays…")
    overlays: list = []

    for i, (cue, t_start, t_end) in enumerate(cue_timings):
        cue_id   = cue["id"]
        asset    = assets.get_cue(cue_id)
        if not asset or not asset.get("file"):
            log_fn(f"   ⚠ {cue_id}: no file assigned — skipping")
            continue

        file     = asset["file"]
        ftype    = asset["file_type"]
        duration = max(t_end - t_start, 0.5)
        fade_out = cue.get("fade_out", False)

        log_fn(f"   {cue_id}: {os.path.basename(file)}  [{t_start:.2f}s – {t_end:.2f}s]")

        try:
            if ftype == "image":
                clip = _make_image_overlay(file, W, H, duration, fade_out,
                                           subtitle_vpos=style.vertical_pos)
            else:
                clip = _make_video_overlay(file, W, H, duration, fade_out,
                                           subtitle_vpos=style.vertical_pos)

            clip = _apply_flash(clip)
            overlays.append(clip.with_start(t_start))
        except Exception as ex:
            log_fn(f"   ⚠ Failed to load {cue_id}: {ex}")

        progress_fn(30 + int(30 * i / max(len(cue_timings), 1)))

    # ------------------------------------------------------------------
    # STEP 5 — composite all layers
    # ------------------------------------------------------------------
    log_fn("🎞  Compositing layers…")
    all_clips = [bg_clip] + overlays
    composite = CompositeVideoClip(all_clips, size=(W, H))
    composite = composite.with_duration(total_dur)
    progress_fn(65)

    # ------------------------------------------------------------------
    # STEP 6 — SFX audio
    # ------------------------------------------------------------------
    log_fn("🔊 Mixing sound effects…")
    audio_clips = [vo_audio]

    sfx_timings = _compute_sfx_timings(parsed_script, total_dur)
    for ev in sfx_timings:
        sfx_file = assets.get_sfx(ev["name"])
        if not sfx_file or not os.path.exists(sfx_file):
            log_fn(f"   ⚠ SFX '{ev['name']}' not assigned — skipping")
            continue
        try:
            sfx_clip = AudioFileClip(sfx_file).with_start(ev["t"])
            max_dur = total_dur - ev["t"]
            if sfx_clip.duration > max_dur:
                sfx_clip = sfx_clip.subclipped(0, max_dur)
            audio_clips.append(sfx_clip)
            log_fn(f"   ✅ {ev['name']} @ {ev['t']:.2f}s")
        except Exception as ex:
            log_fn(f"   ⚠ Failed SFX '{ev['name']}': {ex}")

    if len(audio_clips) > 1:
        mixed_audio = CompositeAudioClip(audio_clips)
    else:
        mixed_audio = vo_audio

    composite = composite.with_audio(mixed_audio)
    progress_fn(75)

    # ------------------------------------------------------------------
    # STEP 7 — subtitles
    # ------------------------------------------------------------------
    log_fn("💬 Rendering subtitles…")
    # Resolve the actual (possibly speed-adjusted) vo path for Whisper
    _vo_path_for_subs = sped_path if (abs(vo_speed - 1.0) > 0.01) else vo_path
    subtitle_clips = _build_subtitle_clips(
        parsed_script, total_dur, W, H, style, log_fn,
        vo_path=_vo_path_for_subs,
    )
    if subtitle_clips:
        composite = CompositeVideoClip([composite] + subtitle_clips, size=(W, H))
        composite = composite.with_duration(total_dur)
        composite = composite.with_audio(mixed_audio)
    progress_fn(85)

    # ------------------------------------------------------------------
    # STEP 8 — write output
    # ------------------------------------------------------------------
    log_fn(f"💾 Writing video → {output_path}")
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    composite.write_videofile(
        output_path,
        fps=30,
        codec="libx264",
        audio_codec="aac",
        temp_audiofile=os.path.join(tempfile.gettempdir(), "shorts_tmp_audio.m4a"),
        remove_temp=True,
        logger=None,
        threads=4,
    )
    progress_fn(100)
    log_fn("🎬 Done!")


# ---------------------------------------------------------------------------
# TTS fallback
# ---------------------------------------------------------------------------

def _generate_tts(text: str, log_fn) -> str:
    try:
        import pyttsx3
    except ModuleNotFoundError:
        raise RuntimeError(
            "pyttsx3 not installed and no voiceover file provided.\n"
            "Run:  pip install pyttsx3\n"
            "Or provide a voiceover MP3 in Tab 3."
        )
    out = os.path.join(tempfile.gettempdir(), "shorts_vo.wav")
    engine = pyttsx3.init()
    engine.setProperty("rate", 185)
    engine.save_to_file(text, out)
    engine.runAndWait()
    log_fn(f"   TTS saved to {out}")
    return out


# ---------------------------------------------------------------------------
# Resize helpers
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Audio speed helper
# ---------------------------------------------------------------------------

def _speed_audio(src_path: str, speed: float, log_fn) -> str:
    """Return path to a new audio file with playback speed adjusted.

    Uses ffmpeg atempo filter (range 0.5–2.0 per stage; chains stages
    automatically so any speed in 0.5–3.0 is supported).
    Writes to a temp WAV so moviepy can read it without re-encoding.
    Falls back to a moviepy-native speed change if ffmpeg is unavailable.
    """
    import subprocess, shutil

    # Build atempo filter chain
    # atempo only accepts 0.5–2.0 per stage; chain stages for extremes.
    stages: list[str] = []
    committed = 1.0
    remaining = speed
    while remaining > 2.0:
        stages.append("atempo=2.0")
        committed *= 2.0
        remaining /= 2.0
    while remaining < 0.5:
        stages.append("atempo=0.5")
        committed *= 0.5
        remaining /= 0.5
    final = speed / committed
    final = max(0.5, min(2.0, final))
    stages.append(f"atempo={final:.6f}")
    af = ",".join(stages)
    log_fn(f"   atempo filter chain: {af}")

    out_path = os.path.join(tempfile.gettempdir(),
                            f"shorts_vo_speed{speed:.3f}.wav")

    if shutil.which("ffmpeg"):
        cmd = [
            "ffmpeg", "-y",
            "-i", src_path,
            "-filter:a", af,
            "-ar", "44100",
            "-ac", "2",          # force stereo — avoids mono edge-cases
            out_path,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode == 0:
            log_fn(f"   Speed-adjusted audio saved: {os.path.basename(out_path)}")
            return out_path
        # ffmpeg found but failed — log stderr and fall through to moviepy
        log_fn(f"   ⚠ ffmpeg atempo failed (rc={result.returncode}), "
               f"falling back to moviepy speed change.")
        log_fn(f"   ffmpeg stderr: {result.stderr[-400:] if result.stderr else '(empty)'}")
    else:
        log_fn("   ⚠ ffmpeg not found on PATH — falling back to moviepy speed change.")
        log_fn("     Install ffmpeg for best results: https://ffmpeg.org/download.html")

    # ---- moviepy fallback (pitch will shift slightly, but it works) ----
    try:
        audio = AudioFileClip(src_path)
        # MultiplySpeed isn't always available; use with_fps trick instead
        new_fps = audio.fps * speed
        sped = audio.with_fps(new_fps)
        sped.write_audiofile(out_path, fps=44100, logger=None)
        audio.close()
        log_fn(f"   Fallback speed-adjusted audio saved: {os.path.basename(out_path)}")
        return out_path
    except Exception as ex:
        raise RuntimeError(
            f"Could not speed-adjust audio (both ffmpeg and moviepy fallback failed).\n"
            f"Fallback error: {ex}\n"
            f"Install ffmpeg to fix this: https://ffmpeg.org/download.html"
        ) from ex


def _resize_fill(clip, W: int, H: int):
    """Scale clip to fill W×H, cropping sides/top as needed."""
    cw, ch = clip.size
    scale = max(W / cw, H / ch)
    new_w = int(cw * scale)
    new_h = int(ch * scale)
    clip = clip.with_effects([vfx.Resize((new_w, new_h))])
    x_off = (new_w - W) // 2
    y_off = (new_h - H) // 2
    clip = clip.with_effects([vfx.Crop(x1=x_off, y1=y_off, x2=x_off + W, y2=y_off + H)])
    return clip


# ---------------------------------------------------------------------------
# Overlay builders
# ---------------------------------------------------------------------------

IMAGE_FADE_OUT_DUR     = 0.8   # fade starts this many seconds before the cue ends
IMAGE_SCALE            = 0.90  # fill width then shrink to 90% so edges aren't touched


def _apply_alpha_fades(clip, fade_in_dur: float, fade_out_dur: float, do_fade_out: bool):
    """Fade in/out via an alpha mask (clip fades to transparent, not to black).

    Works for both ImageClip and VideoFileClip overlays because the mask is
    composited on top of whatever background is underneath.
    """
    from moviepy import VideoClip as _VC

    total = clip.duration

    def make_frame(t):
        # mask frame: float array shape (H, W), values 0.0–1.0
        if t < fade_in_dur:
            alpha = t / max(fade_in_dur, 1e-6)
        elif do_fade_out and t > total - fade_out_dur:
            alpha = (total - t) / max(fade_out_dur, 1e-6)
        else:
            alpha = 1.0
        alpha = max(0.0, min(1.0, alpha))
        return np.ones((clip.size[1], clip.size[0])) * alpha

    mask = _VC(make_frame, duration=total, is_mask=True)
    return clip.with_mask(mask)


def _make_image_overlay(path: str, W: int, H: int,
                         duration: float, fade_out: bool,
                         subtitle_vpos: float = 0.20):
    """Still image → full-width (×0.9) clip centred horizontally,
    positioned 10% below the subtitle row.  Fades to transparent (not black)."""
    img = PILImage.open(path).convert("RGBA")

    target_w = int(W * IMAGE_SCALE)
    aspect = img.height / img.width
    target_h = int(target_w * aspect)
    if target_h > H:
        target_h = H
        target_w = int(H / aspect)

    img = img.resize((target_w, target_h), PILImage.LANCZOS)
    img = _round_corners(img, radius=24)

    arr = np.array(img)           # shape (H, W, 4) — keep full RGBA
    clip_duration = max(duration, 0.5)

    y_top  = int(H * (subtitle_vpos + 0.10))
    x_left = (W - target_w) // 2

    clip = (
        ImageClip(arr, duration=clip_duration)
        .with_position((x_left, y_top))
    )

    fade_out_dur = min(IMAGE_FADE_OUT_DUR, clip_duration * 0.4)
    clip = _apply_alpha_fades(clip, fade_in_dur=0.08,
                               fade_out_dur=fade_out_dur, do_fade_out=fade_out)
    return clip


def _make_video_overlay(path: str, W: int, H: int,
                          duration: float, fade_out: bool,
                          subtitle_vpos: float = 0.20):
    """Short video clip → full-width (×0.9) overlay positioned 10% below
    the subtitle row, centred horizontally.  Fades to transparent (not black)."""
    clip_duration = max(duration, 0.5)

    vc = VideoFileClip(path, audio=False)
    if vc.duration < clip_duration:
        loops = int(clip_duration / vc.duration) + 1
        vc = concatenate_videoclips([vc] * loops)
    vc = vc.subclipped(0, clip_duration)

    target_w = int(W * IMAGE_SCALE)
    aspect = vc.size[1] / vc.size[0]
    target_h = int(target_w * aspect)
    if target_h > H:
        target_h = H
        target_w = int(H / aspect)

    vc = vc.with_effects([vfx.Resize((target_w, target_h))])

    y_top  = int(H * (subtitle_vpos + 0.10))
    x_left = (W - target_w) // 2
    vc = vc.with_position((x_left, y_top))

    fade_out_dur = min(IMAGE_FADE_OUT_DUR, clip_duration * 0.4)
    vc = _apply_alpha_fades(vc, fade_in_dur=0.08,
                             fade_out_dur=fade_out_dur, do_fade_out=fade_out)
    return vc


def _apply_flash(clip):
    """Add a brief white-blink at the start (camera flash effect)."""
    flash_dur = 0.08

    def fl(get_frame, t):
        frame = get_frame(t)
        if t < flash_dur:
            intensity = 1.0 - (t / flash_dur)
            white = np.ones_like(frame) * 255
            return (white * intensity + frame * (1 - intensity)).astype("uint8")
        return frame

    return clip.transform(fl)


def _round_corners(img: PILImage.Image, radius: int = 24) -> PILImage.Image:
    """Apply rounded corners mask to a PIL RGBA image."""
    mask = PILImage.new("L", img.size, 0)
    draw = ImageDraw.Draw(mask)
    draw.rounded_rectangle([0, 0, img.width, img.height], radius=radius, fill=255)
    img.putalpha(mask)
    return img


# ---------------------------------------------------------------------------
# Subtitle renderer
# ---------------------------------------------------------------------------

def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i:i+2], 16) for i in (0, 2, 4))


def _get_whisper_word_timestamps(vo_path: str, log_fn) -> list[dict] | None:
    """
    Use openai-whisper to extract per-word timestamps from the voiceover.
    Returns a list of {"word": str, "start": float, "end": float} dicts,
    or None if whisper is not installed / fails.

    Install with:  pip install openai-whisper
    """
    try:
        import whisper  # type: ignore
    except ImportError:
        log_fn("   ℹ openai-whisper not installed — using uniform word timing.")
        log_fn("     For accurate sync run:  pip install openai-whisper")
        return None

    try:
        log_fn("   🔍 Running Whisper (base model) for word timestamps…")
        model = whisper.load_model("base")
        result = model.transcribe(vo_path, word_timestamps=True, language="en")
        words = []
        for seg in result.get("segments", []):
            for w in seg.get("words", []):
                words.append({
                    "word":  w["word"].strip(),
                    "start": float(w["start"]),
                    "end":   float(w["end"]),
                })
        log_fn(f"   ✅ Whisper: {len(words)} word timestamps extracted")
        return words if words else None
    except Exception as ex:
        log_fn(f"   ⚠ Whisper transcription failed: {ex} — falling back to uniform timing")
        return None


def _wrap_text(text: str, font, max_px: int) -> list[str]:
    """
    Break *text* into lines that each fit within *max_px* pixels.
    Tries to split on spaces; falls back to character-level splitting for
    very long words.
    """
    words = text.split()
    lines: list[str] = []
    current = ""

    dummy = PILImage.new("RGBA", (1, 1))
    draw  = ImageDraw.Draw(dummy)

    def text_width(s: str) -> int:
        bb = draw.textbbox((0, 0), s, font=font)
        return bb[2] - bb[0]

    for word in words:
        candidate = (current + " " + word).strip()
        if text_width(candidate) <= max_px:
            current = candidate
        else:
            if current:
                lines.append(current)
            # If the single word is still too wide, force-break it
            if text_width(word) > max_px:
                sub = ""
                for ch in word:
                    if text_width(sub + ch) <= max_px:
                        sub += ch
                    else:
                        if sub:
                            lines.append(sub)
                        sub = ch
                current = sub
            else:
                current = word

    if current:
        lines.append(current)

    return lines or [text]


def _render_subtitle_image(
    lines: list[str],
    font,
    W: int, H: int,
    style: SubtitleStyle,
) -> PILImage.Image:
    """Render wrapped subtitle lines onto a transparent RGBA canvas."""
    pad = style.bg_padding
    ow  = style.outline_width
    text_rgb    = _hex_to_rgb(style.font_color)
    outline_rgb = _hex_to_rgb(style.outline_color)

    # Measure each line
    dummy = PILImage.new("RGBA", (1, 1))
    draw  = ImageDraw.Draw(dummy)

    line_metrics = []
    for ln in lines:
        bb = draw.textbbox((0, 0), ln, font=font)
        line_metrics.append((bb[2] - bb[0], bb[3] - bb[1]))

    line_h   = max(h for _, h in line_metrics) if line_metrics else 0
    line_gap = max(4, int(line_h * 0.15))
    total_h  = line_h * len(lines) + line_gap * (len(lines) - 1)
    max_lw   = max(w for w, _ in line_metrics) if line_metrics else 0

    canvas_w = min(max_lw + pad * 2 + ow * 2, int(W * 0.9))
    canvas_h = total_h + pad * 2 + ow * 2

    img  = PILImage.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    y_cursor = pad + ow
    for ln, (lw, lh) in zip(lines, line_metrics):
        tx = (canvas_w - lw) // 2
        ty = y_cursor

        # Stroke / outline
        for dx in range(-ow, ow + 1):
            for dy in range(-ow, ow + 1):
                if dx == 0 and dy == 0:
                    continue
                draw.text((tx + dx, ty + dy), ln, font=font,
                          fill=(*outline_rgb, 255))

        # Main text
        draw.text((tx, ty), ln, font=font, fill=(*text_rgb, 255))
        y_cursor += lh + line_gap

    return img


def _build_subtitle_clips(
    parsed: dict,
    total_dur: float,
    W: int,
    H: int,
    style: SubtitleStyle,
    log_fn,
    vo_path: str | None = None,
) -> list:
    """
    Render word-chunk subtitles as PIL ImageClips.

    Timing strategy (best → fallback):
      1. Whisper word-level timestamps (accurate to actual speech)
      2. Uniform seconds-per-word (old behaviour, kept as fallback)

    Text is wrapped to fit 90% of the frame width so it never overflows.
    The subtitle box is clamped vertically so it never extends below the frame.
    """
    plain = parsed["plain_text"]
    if not plain.strip():
        return []

    words = plain.split()
    if not words:
        return []

    font_size  = style.font_size
    chunk_size = max(1, style.words_per_chunk)

    # --- load font ---
    font = None
    for font_path in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ):
        try:
            font = ImageFont.truetype(font_path, font_size)
            break
        except Exception:
            pass
    if font is None:
        font = ImageFont.load_default()

    max_text_px = int(W * 0.9) - style.bg_padding * 2 - style.outline_width * 2

    # ------------------------------------------------------------------ timing
    # Try Whisper first
    whisper_words: list[dict] | None = None
    if vo_path and os.path.exists(vo_path):
        whisper_words = _get_whisper_word_timestamps(vo_path, log_fn)

    # Build (chunk_text, t_start, t_end) triples
    timed_chunks: list[tuple[str, float, float]] = []

    if whisper_words:
        # ------ Whisper path: group whisper words into chunks ------
        # Match whisper tokens to plain-text words by position.
        # Whisper sometimes adds punctuation / capitalisation — strip to compare.
        import unicodedata

        def _norm(s: str) -> str:
            s = s.lower()
            s = re.sub(r"[^\w\s]", "", s)
            return unicodedata.normalize("NFKD", s).strip()

        ww = whisper_words  # shorthand

        # Walk through our plain-text words and find matching whisper entries
        wi = 0  # whisper index
        matched: list[tuple[str, float, float]] = []   # (word, t_start, t_end)
        for plain_word in words:
            pn = _norm(plain_word)
            # Search ahead up to 4 positions for a fuzzy match
            best = None
            for offset in range(min(4, len(ww) - wi)):
                if _norm(ww[wi + offset]["word"]) == pn:
                    best = wi + offset
                    break
            if best is not None:
                wi = best
                matched.append((plain_word, ww[wi]["start"], ww[wi]["end"]))
                wi += 1
            elif matched:
                # Unmatched word: inherit end time of last matched word
                matched.append((plain_word, matched[-1][1], matched[-1][1] + 0.05))
            else:
                matched.append((plain_word, 0.0, 0.1))

        # Group into chunks of chunk_size words
        for i in range(0, len(matched), chunk_size):
            group = matched[i : i + chunk_size]
            text   = " ".join(w for w, _, _ in group)
            t_s    = group[0][1]
            t_e    = min(group[-1][2], total_dur)
            # Ensure minimum on-screen time
            if t_e - t_s < 0.1:
                t_e = min(t_s + 0.3, total_dur)
            timed_chunks.append((text, t_s, t_e))

    else:
        # ------ Fallback: uniform seconds-per-word ------
        total_words      = len(words)
        seconds_per_word = total_dur / max(total_words, 1)
        for i in range(0, total_words, chunk_size):
            chunk   = " ".join(words[i : i + chunk_size])
            t_start = i * seconds_per_word
            t_end   = min((i + chunk_size) * seconds_per_word, total_dur)
            timed_chunks.append((chunk, t_start, t_end))

    # ------------------------------------------------------------------ render
    pad   = style.bg_padding
    ow    = style.outline_width

    clips = []
    for chunk_text, t_start, t_end in timed_chunks:
        duration = max(t_end - t_start, 0.05)

        lines  = _wrap_text(chunk_text, font, max_text_px)
        img    = _render_subtitle_image(lines, font, W, H, style)
        canvas_h = img.height

        # ---- vertical position: clamp so box never leaves the frame ----
        y_pos = int(H * style.vertical_pos)
        y_pos = max(0, min(y_pos, H - canvas_h - pad))

        arr  = np.array(img)
        clip = (
            ImageClip(arr, is_mask=False, duration=duration)
            .with_position(("center", y_pos))
            .with_start(t_start)
        )
        clips.append(clip)

    log_fn(f"   Rendered {len(clips)} subtitle chunks "
           f"({'Whisper-timed' if whisper_words else 'uniform timing'})")
    return clips


# ---------------------------------------------------------------------------
# Timing calculators
# ---------------------------------------------------------------------------

# Hard ceiling: no single image cue can stay on screen longer than this.
# If the script has too few image tags, long cues get clamped and the next
# cue is pulled forward so there are never dead-air gaps.
MAX_CUE_DURATION = 5.0   # seconds  (raised from 2.5 — images were changing too fast)


def _compute_cue_timings(parsed: dict, total_dur: float, log_fn):
    plain     = parsed["plain_text"]
    plain_len = max(len(plain), 1)
    raw       = parsed["raw"]
    cues      = parsed["cues"]

    # --- first pass: compute natural start/end from character positions ---
    raw_timings = []
    for i, cue in enumerate(cues):
        raw_before   = raw[:cue["start_char"]]
        plain_before = re.sub(r'\[[^\]]*\]', '', raw_before)
        plain_before = re.sub(r'\s{2,}', ' ', plain_before).strip()
        t_start = (len(plain_before) / plain_len) * total_dur

        if i + 1 < len(cues):
            raw_before_next = raw[:cues[i + 1]["start_char"]]
            pb_next = re.sub(r'\[[^\]]*\]', '', raw_before_next)
            pb_next = re.sub(r'\s{2,}', ' ', pb_next).strip()
            t_end = (len(pb_next) / plain_len) * total_dur
        else:
            t_end = total_dur - 0.3

        t_start = max(0, min(t_start, total_dur - 0.5))
        t_end   = max(t_start + 0.5, min(t_end, total_dur))
        raw_timings.append([t_start, t_end])

    # --- second pass: enforce MAX_CUE_DURATION ---
    # When a cue is too long, clamp its end and push the surplus onto
    # the next cue's start so the next image appears sooner (no gap).
    for i in range(len(raw_timings)):
        t_start, t_end = raw_timings[i]
        if t_end - t_start > MAX_CUE_DURATION:
            clamped_end = t_start + MAX_CUE_DURATION
            raw_timings[i][1] = clamped_end
            # Pull the next cue's start forward to the clamped end
            if i + 1 < len(raw_timings):
                raw_timings[i + 1][0] = min(clamped_end, raw_timings[i + 1][1] - 0.3)
            log_fn(f"   ⏱ Cue {i} clamped: was {t_end - t_start:.1f}s → {MAX_CUE_DURATION}s")

    results = [(cue, ts, te) for cue, (ts, te) in zip(cues, raw_timings)]
    return results


def _compute_sfx_timings(parsed: dict, total_dur: float):
    plain     = parsed["plain_text"]
    plain_len = max(len(plain), 1)
    raw       = parsed["raw"]
    result    = []

    for ev in parsed["sfx_events"]:
        raw_before = raw[:ev["char_pos"]]
        pb = re.sub(r'\[[^\]]*\]', '', raw_before)
        pb = re.sub(r'\s{2,}', ' ', pb).strip()
        t = (len(pb) / plain_len) * total_dur
        t = max(0, min(t, total_dur - 0.1))
        result.append({"name": ev["name"], "t": t})

    return result