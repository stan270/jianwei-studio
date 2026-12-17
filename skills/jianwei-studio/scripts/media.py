"""Local-only FFmpeg helpers. Video assembly, timed previews and technical checks for short films."""

import json
import math
import re
import shutil
import struct
import subprocess
import unicodedata
from fractions import Fraction
from pathlib import Path

from episode import (
    Issue,
    content_id,
    fresh,
    load,
    need,
    plain,
    sha,
    srt,
    tsvtime,
    write_once,
)


def program(name):
    path = shutil.which(name)
    need(path, f"Cannot find {name}. Check PATH. Topic selection, planning and comparison require only Python.")
    return path


def run(args, cwd=None, binary=False):
    p = subprocess.run(
        [program(args[0]), *map(str, args[1:])],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )
    msg = p.stderr.decode("utf8", "replace")
    if p.returncode:
        raise Issue(f"{args[0]} exited with status {p.returncode}.\n{msg[-1450:]}")
    return (p.stdout if binary else p.stdout.decode("utf8", "replace")), msg


def ff(*args, cwd=None, level="error", binary=False):
    return run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-nostats", "-n", "-loglevel", level, "-xerror", *args],
        cwd,
        binary,
    )


def local(p):
    p = Path(p).resolve()
    need(p.is_file(), f"File does not exist at {p}")
    return p


def inp(p):
    return ["-protocol_whitelist", "file", "-i", local(p)]


def doctor():
    import sys

    info = {"Python": sys.version.split()[0]}
    for cmd in ("ffmpeg", "ffprobe"):
        info[cmd] = run([cmd, "-version"])[0].splitlines()[0]
    filters = ff("-filters")[0]
    enc = ff("-encoders")[0]
    for label, category, items, raw in [
        ("滤镜", "filters", "ass scale setparams blackdetect freezedetect loudnorm showinfo", filters),
        ("编码器", "encoders", "libx264 aac", enc),
    ]:
        missing = [n for n in items.split() if not re.search(r"\s" + n + r"\s", raw)]
        need(not missing, f"Missing {category} ({' '.join(missing)})")
        info[label] = items
    info["提示"] = "Subtitle export also requires an installed font with Chinese glyphs. Blender is only needed for 3D production."
    return info


def probe(path):
    fields = (
        "stream=codec_type,codec_name,width,height,avg_frame_rate,r_frame_rate,nb_frames,duration,"
        "time_base,sample_rate,channels,pix_fmt,color_space,color_range,color_primaries,color_transfer,start_time,duration_ts:"
        "format=format_name,duration"
    )
    data = json.loads(
        run(["ffprobe", "-v", "error", "-show_entries", fields, "-of", "json", *inp(path)])[0]
    )
    return data


def stream(metadata, kind):
    return next((s for s in metadata["streams"] if s["codec_type"] == kind), {})


def faststart(path):
    size = path.stat().st_size
    with path.open("rb") as f:
        while f.tell() + 8 <= size:
            pos = f.tell()
            n, t = struct.unpack(">I4s", f.read(8))
            if n == 1:
                if f.tell() + 8 > size:
                    return False
                n = struct.unpack(">Q", f.read(8))[0]
            if n < 8 or pos + n > size:
                return False
            if t in (b"moov", b"mdat"):
                return t == b"moov"
            f.seek(pos + n)
    return False


def rate(s, key="avg_frame_rate"):
    try:
        return Fraction(s.get(key, "0/1"))
    except (ValueError, ZeroDivisionError, TypeError):
        return Fraction(0)


def decoded(path, fps, with_audio=True, detect=True):
    # Check the actual frame timestamps. An average rate can hide a duplicate or gap.
    vf = "showinfo=checksum=0"
    if detect:
        vf = "blackdetect=d=0.08:pic_th=0.98:pix_th=0.05,freezedetect=n=-55dB:d=0.35," + vf
    audio = ["-map", "0:a:0"] if with_audio else ["-an"]
    _, log = ff(
        *inp(path),
        "-map",
        "0:v:0",
        *audio,
        "-vf",
        vf,
        "-fps_mode",
        "passthrough",
        "-f",
        "null",
        "-",
        level="info",
    )
    t = re.search(r"config in time_base:\s*(\d+/\d+)", log)
    need(t, "No video time base found. Check FFmpeg showinfo output.")
    tb = Fraction(t.group(1))
    stamps = [(int(n), int(pts)) for n, pts in re.findall(r"\bn:\s*(\d+)\s+pts:\s*(-?\d+)", log)]
    need(stamps, "Cannot read frame timestamps")
    wrong = [i for i, (n, p) in enumerate(stamps) if i != n or abs(p * tb - Fraction(i, fps)) > tb / 2]
    flags = [
        line.split("]", 1)[-1].strip()
        for line in log.splitlines()
        if re.search(r"black_start:|freeze_(?:start|duration|end):", line)
    ]
    return {
        "frames": len(stamps),
        "bad_pts": len(wrong),
        "first_bad_pts": wrong[:12],
        "time_base": str(tb),
        "review": flags,
    }


def loudness(path, start, end, fps):
    step = 48000 // fps
    chain = (
        f"aresample=48000,atrim=start_sample={start * step}:end_sample={end * step},asetpts=PTS-STARTPTS,"
        "loudnorm=I=-16:TP=-2:LRA=8:print_format=json"
    )
    _, log = ff(*inp(path), "-map", "0:a:0", "-vn", "-af", chain, "-f", "null", "-", level="info")
    m = re.search(r'\{[^{}]*"input_i"[^{}]*\}', log)
    if not m:
        raise Issue("No loudness measurements found. Check FFmpeg loudnorm.")
    raw = json.loads(m.group(0))

    def value(k):
        v = float(raw[k])
        return v if math.isfinite(v) else None

    return {"start": start, "end": end, "input_i": value("input_i"), "input_tp": value("input_tp")}


def validate_srt(path, doc):
    def norm(x):
        return x.replace("\r\n", "\n").strip("\r\n")

    return norm(local(path).read_text("utf-8-sig")) == norm(srt(doc))


# Keep the JSON check identifiers stable while displaying English labels.
CHECK_NAMES = {
    "画幅": "Picture dimensions",
    "解码总帧": "Decoded frame count",
    "逐帧时码": "Frame timestamps",
    "成片编码": "Video encoding",
    "BT.709 标记": "BT.709 tags",
    "音轨": "Audio track",
    "片长": "Film duration",
    "声音起点与片长": "Audio start and duration",
    "MP4 头部前置": "MP4 fast start",
    "外部 SRT 与制作单逐条一致": "External SRT matches the plan line by line",
    "有声片具有可测信号": "Measurable signal for a film with sound",
}


def qc(folder, path, out=None, sub=None):
    root, d, _shots, pending, warnings = load(folder)
    path = local(path)
    spec = d["format"]
    fps = spec["fps"]
    n = spec["frames"]
    duration = n / fps
    meta = probe(path)
    v = stream(meta, "video")
    a = stream(meta, "audio")
    need(v, "No video stream found")
    digest = sha(path)
    print(f"Decoding the entire film {path.name}", flush=True)
    vis = decoded(path, fps, bool(a))
    front = faststart(path)
    checks = {
        "画幅": (v["width"], v["height"]) == (spec["width"], spec["height"]),
        "解码总帧": vis["frames"] == n,
        "逐帧时码": vis["bad_pts"] == 0 and rate(v) == fps,
        "成片编码": v.get("codec_name") == "h264" and v.get("pix_fmt") == "yuv420p",
        "BT.709 标记": all(
            v.get(k) == "bt709" for k in ("color_primaries", "color_transfer", "color_space")
        ),
        "音轨": a.get("codec_name") == "aac"
        and a.get("channels") == 2
        and a.get("sample_rate") == "48000",
        "片长": abs(float(v.get("duration", -1)) - duration) <= 0.5 / fps,
        "声音起点与片长": (
            abs(float(a.get("start_time", -1))) < 0.5 / fps
            and abs(float(a.get("duration", -1)) - duration) <= 1 / fps
        ),
        "MP4 头部前置": front,
    }
    if sub:
        checks["外部 SRT 与制作单逐条一致"] = validate_srt(sub, d)
    levels = []
    if a:
        for part in [{"name": "Full film", "start": 0, "end": n}, *d["listen"]]:
            levels.append(dict(name=part["name"], **loudness(path, part["start"], part["end"], fps)))
        if levels[0]["input_tp"] is None and d["voice"].get("mode") != "silent":
            checks["有声片具有可测信号"] = False
    bad = [k for k, vv in checks.items() if not vv]
    flags = list(vis["review"])
    if not sub and d["lines"]:
        flags.append("No external subtitles specified. Check timing and text separately.")
    for item in levels:
        if item["input_i"] is None:
            flags.append(item["name"] + " has no measurable integrated loudness. Check for silence or a segment that is too short.")
        if item["input_tp"] is not None and item["input_tp"] >= 0:
            flags.append(item["name"] + " reaches or exceeds 0 dBTP true peak. Check for clipping.")

    def show(n):
        return f"{n:.2f}" if n is not None else "No reading"

    key = content_id(d)
    report = {
        "file": path.name,
        "bytes": path.stat().st_size,
        "sha256": digest,
        "episode": key,
        "format": spec,
        "streams": meta,
        "decode": vis,
        "checks": checks,
        "failed": bad,
        "levels": levels,
        "review": flags,
        "plan_missing": pending,
        "plan_review": warnings,
        "subtitles": Path(sub).name if sub else None,
        "ffmpeg": run(["ffmpeg", "-version"])[0].splitlines()[0],
    }
    report["subtitles_sha256"] = sha(sub) if sub else None
    dest = Path(out).resolve() if out else root / "验收" / f"{key}-{digest[:8]}-{content_id(report)[:6]}"
    desc = [
        "# " + d["title"] + " · File checks",
        "",
        f"{path.name} · {path.stat().st_size / 1e6:.2f} MB · Episode {key}",
        "",
        f"Decoded {vis['frames']} frames of {n} planned. {v['width']} × {v['height']}, {v['avg_frame_rate']} fps. "
        + (f"{len(bad)} checks failed." if bad else "All format and timing checks performed passed."),
        "",
        "These checks cover only files and timing. Review visual meaning, vocal performance, phone readability and platform results separately.",
        "",
        "## File",
        "",
        *[f"- {'Pass' if ok else 'Fail'}  {CHECK_NAMES[k]}" for k, ok in checks.items()],
        "",
        "## Measurements from this file’s mix",
        "",
        "| Segment | Seconds | Integrated loudness (LUFS) | True peak (dBTP) |",
        "|---|---|---:|---:|",
    ]
    for x in levels:
        desc.append(
            f"| {x['name']} | {tsvtime(x['start'], x['end'], fps)} | {show(x['input_i'])} | {show(x['input_tp'])} |"
        )
    desc += [
        "",
        "Intervals use 48 kHz sample boundaries. Loudness was measured on the unmodified input. Use short readings only to locate and compare issues.",
        "",
        "## Manual review",
        "",
    ]
    desc += [f"- {x}" for x in (flags or ["No black frames, freezes or measurement warnings detected. You must still review the edit and sound."])]
    desc += [
        f"- The episode plan also has {len(pending)} missing items and {len(warnings)} warnings.",
        "- [ ] Watch muted and identify the changed condition, action and result",
        "- [ ] Listen without watching and distinguish every number, unit and breath pause",
        "- [ ] Watch with neighboring shots to check cuts, subtitle obstruction, the climax and trailing sounds",
        "- [ ] Check brightness, text size, audio and platform overlays on the target device",
        "",
        "[Raw data](检查.json)",
        "",
        "SHA-256　" + digest,
        "",
    ]
    write_once(dest / "检查.json", plain(report))
    write_once(dest / "检查.md", "\n".join(desc))
    print(
        f"{dest} · {len(checks) - len(bad)}/{len(checks)} technical checks passed, {len(flags)} review flags.",
        flush=True,
    )
    if bad:
        raise Issue("Failed delivery checks for " + ", ".join(CHECK_NAMES[k] for k in bad) + ". See 检查.md for details.")
    return report


def image_source(path, spec):
    path = Path(path).resolve()
    w, h, n, fps = (spec[k] for k in ("width", "height", "frames", "fps"))
    if path.is_dir():
        files = {f.name for f in path.glob("*.png")}
        expected = {f"{i:06d}.png" for i in range(n)}
        diff = sorted(expected ^ files)
        need(not diff, "Number the picture sequence consecutively from 000000.png. Example discrepancies include " + ", ".join(diff[:4]))
        v = stream(probe(path / "000000.png"), "video")
        need(v and (v["width"], v["height"]) == (w, h), "First frame dimensions differ from the episode plan.")
        # Reject isolated wrong resolutions and missing PNG headers before encoding.
        for name in sorted(expected):
            with (path / name).open("rb") as p:
                sig = p.read(24)
            need(
                sig[:8] == b"\x89PNG\r\n\x1a\n"
                and len(sig) == 24
                and struct.unpack(">II", sig[16:]) == (w, h),
                f"{name} is not a PNG of the required dimensions",
            )
        return [
            "-protocol_whitelist",
            "file",
            "-framerate",
            str(fps),
            "-start_number",
            "0",
            "-i",
            path / "%06d.png",
        ]
    v = stream(probe(path), "video")
    need(v and (v["width"], v["height"]) == (w, h), f"Picture dimensions must be {w} × {h}")
    need(rate(v) == fps, "Picture frame rate differs from the episode plan.")
    if "nb_frames" in v:
        need(int(v["nb_frames"]) == n, "Picture frame count differs from the episode plan.")
    need(v.get("color_space") in (None, "bt709", "gbr", "rgb"), "Convert the picture to the target BT.709 color space first.")
    need(v.get("color_transfer") not in ("smpte2084", "arib-std-b67"), "Map HDR to SDR during color grading.")
    check = decoded(path, fps, False, False)
    need(check["frames"] == n and not check["bad_pts"], "Picture timestamps or frame count do not match. Align before export.")
    return inp(path)


def wav_track(path, spec, mix=False):
    path = local(path)
    a = stream(probe(path), "audio")
    need(
        path.suffix.lower() == ".wav" and a.get("codec_name", "").startswith("pcm_"),
        "Supply a PCM WAV starting at zero.",
    )
    need(
        a.get("sample_rate") == "48000" and a.get("channels") in ((2,) if mix else (1, 2)),
        "Use a 48 kHz stereo final mix. Storyboard previews also accept mono.",
    )
    count = int(a["duration_ts"]) * rate(a, "time_base") * 48000
    target = spec["frames"] * (48000 // spec["fps"])
    need(count == target, f"Audio contains {count} samples and requires {target}. Align it first. No automatic trimming or padding is applied.")
    return inp(path)


def at(n, fps):
    cs = n * 100 // fps
    return f"{cs // 360000}:{cs // 6000 % 60:02}:{cs // 100 % 60:02}.{cs % 100:02}"


def width(text):
    return sum(1 if unicodedata.east_asian_width(c) in "FW" else 0.55 for c in text)


def wrap(text, limit=15):
    # Avoid interpreting any received caption as an ASS command.
    text = text.translate(str.maketrans({"\\": "＼", "{": "｛", "}": "｝"}))
    if width(text) <= limit:
        return text
    splits = []
    for i in range(1, len(text)):
        left, right = text[:i], text[i:]
        if max(width(left), width(right)) > limit:
            continue
        if right[0] in "。？！…，、；,.”）」》：！" or left[-1] in "“（「《":
            continue
        if left[-1].isascii() and right[0].isascii() and left[-1].isalnum() and right[0].isalnum():
            continue
        cost = abs(width(left) - width(right)) - (5 if left[-1] in "，。！？、" else 0)
        splits.append((cost, left, right))
    need(splits, "This line is too long or has no suitable break. Split it into two lines using the recording before export.\n" + text)
    _, a, b = min(splits)
    return a.rstrip() + r"\N" + b.lstrip()


def ass(doc, shots, label, font):
    spec = doc["format"]
    w, h, fps = (spec[k] for k in ("width", "height", "fps"))
    need(fps <= 100, "ASS uses hundredths of a second. This exporter supports subtitles up to 100 fps.")
    need(font and not any(x in font for x in "\r\n,{}\\"), "Supply a valid font name.")
    size = max(8, round(min(w * 0.058, h * 0.063)))
    thin = max(1, round(size * 0.055, 1))
    y = round(h * 0.145)
    mx = round(w * 0.045)
    body = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
ScaledBorderAndShadow: yes
WrapStyle: 2
YCbCr Matrix: TV.709

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Voice,{font},{size},&H00F6FAFF,&H000000FF,&H00130C09,&H69000000,-1,0,0,0,100,100,0,0,1,{thin},{thin / 2},2,{mx},{mx},{y},1
Style: Board,{font},{max(8, round(size * 0.68))},&H006CC2FF,&H000000FF,&H60000000,&H69000000,-1,0,0,0,100,100,0,0,3,2,0,7,{mx},{mx},{round(h * 0.065)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    for c in doc["lines"]:
        body += (
            f"Dialogue: 0,{at(c['start'], fps)},{at(c['end'], fps)},Voice,,0,0,0,,{wrap(c['text'])}\n"
        )
    if label:
        for sh in shots:
            s = wrap(label + " · " + sh["id"], 21)
            body += f"Dialogue: 1,{at(sh['start'], fps)},{at(sh['end'], fps)},Board,,0,0,0,,{s}\n"
    return body.encode("utf-8-sig")


def encode(target, crf, phone=False):
    return [
        "-c:v",
        "libx264",
        "-preset",
        "veryfast" if phone else "fast",
        "-crf",
        str(crf),
        *(["-maxrate", "5M", "-bufsize", "10M"] if phone else []),
        "-pix_fmt",
        "yuv420p",
        "-colorspace",
        "bt709",
        "-color_trc",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_range",
        "tv",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-ac",
        "2",
        "-map_metadata",
        "-1",
        "-map_chapters",
        "-1",
        "-movflags",
        "+faststart",
        target,
    ]


FILTER = (
    "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,"
    "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709,setsar=1"
)


def extract(folder, path, out):
    _, d, shots, _, _ = load(folder)
    spec = d["format"]
    source = image_source(path, spec)
    dest = fresh(out)
    points = [(s["start"] + s["end"] - 1) // 2 for s in shots]
    expr = "+".join(f"eq(n\\,{k})" for k in points)
    ff(
        *source,
        "-map",
        "0:v:0",
        "-an",
        "-vf",
        f"select={expr}",
        "-q:v",
        "2",
        "-fps_mode",
        "passthrough",
        "-start_number",
        "0",
        dest / "%06d.jpg",
    )
    for i, s in enumerate(shots):
        (dest / f"{i:06d}.jpg").rename(dest / (s["id"] + ".jpg"))
    write_once(dest / "取帧记录.json", plain(dict(zip((s["id"] for s in shots), points))))
    print(f"{dest} · Extracted one frame near the midpoint of each shot.")


def preview(folder, out, stills, audio, silent, font):
    root, d, shots, pending, _ = load(folder)
    source = Path(stills).resolve() if stills else root / "样帧"
    spec = d["format"]
    fps = spec["fps"]
    n = spec["frames"]
    w = spec["width"]
    h = spec["height"]
    ratio = min(1, 540 / w, 960 / h)
    w = max(2, 2 * round(w * ratio / 2))
    h = max(2, 2 * round(h * ratio / 2))
    images = []
    for s in shots:
        candidates = [
            source / (s["id"] + ext)
            for ext in (".png", ".jpg", ".jpeg")
            if (source / (s["id"] + ext)).is_file()
        ]
        need(len(candidates) == 1, f"{source} must contain exactly one PNG or JPG named for shot {s['id']}.")
        images.append(candidates[0])
    need(bool(silent) ^ bool(audio), "Supply --audio or explicitly select --silent.")
    aud = (
        wav_track(audio, spec)
        if audio
        else ["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo,atrim=end_sample={n * (48000 // fps)}"]
    )
    script = ass(d, shots, "Silent preview" if silent else "Storyboard preview", font)
    dest = fresh(out)
    (dest / "stills").mkdir()
    write_once(dest / "guide.ass", script)
    board = ["ffconcat version 1.0"]
    for i, (sh, img) in enumerate(zip(shots, images)):
        normalized = f"stills/p{i:04d}.png"
        fit = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,format=rgb24,setsar=1"
        ff(*inp(img), "-vf", fit, "-frames:v", "1", "-update", "1", dest / normalized)
        board.extend(
            [f"file {normalized}", f"option framerate {fps}", f"duration {sh['frames'] / fps:.9f}"]
        )
    board.extend([f"file {normalized}", f"option framerate {fps}"])
    write_once(dest / "board.ffconcat", "\n".join(board) + "\n")
    video = dest / "分镜预演.mp4"
    ff(
        "-protocol_whitelist",
        "file",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        "board.ffconcat",
        *aud,
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-vf",
        f"fps={fps},trim=end_frame={n},{FILTER},ass=guide.ass",
        *encode(video, 20, True),
        cwd=dest,
    )
    result = decoded(video, fps, True, False)
    need(result["frames"] == n and not result["bad_pts"], "Preview frame count or timestamps do not match.")
    write_once(
        dest / "预演记录.json",
        plain(
            {
                "id": content_id(d),
                "frames": n,
                "silent": silent,
                "missing": pending,
                "images": [p.name for p in images],
                "audio": Path(audio).name if audio else None,
            }
        ),
    )
    print(f"{video} · {n} frames. A still preview checks only pacing, dialogue and cuts.")
    return video


def proof(folder, path, out, first, last, handles):
    _, d, shots, _, _ = load(folder)
    spec = d["format"]
    fps = spec["fps"]
    ids = [s["id"] for s in shots]
    need(first in ids and (last or first) in ids, "The specified shot is absent from the episode plan.")
    a = ids.index(first)
    b = ids.index(last or first)
    need(0 <= a <= b and handles >= 0, "The first shot cannot follow the last. Extra shot counts must be nonnegative.")
    left = max(0, a - handles)
    right = min(len(ids) - 1, b + handles)
    lo = shots[left]["start"]
    hi = shots[right]["end"]
    step = 48000 // fps
    src = local(path)
    m = probe(src)
    v = stream(m, "video")
    track = stream(m, "audio")
    need(v and track and rate(v) == fps, "A proof with sound requires the full film at the same frame rate with audio.")
    need(
        abs(float(track.get("start_time", 0))) < 0.5 / fps
        and abs(float(track.get("duration", -1)) - spec["frames"] / fps) <= 1 / fps,
        "Full film audio start or duration does not match.",
    )
    check = decoded(src, fps, False, False)
    need(check["frames"] == spec["frames"] and not check["bad_pts"], "Align the full film with the episode plan first.")
    dest = fresh(out)
    target = dest / "带接缝试片.mp4"
    ff(
        *inp(src),
        "-map",
        "0:v:0",
        "-map",
        "0:a:0",
        "-vf",
        f"trim=start_frame={lo}:end_frame={hi},setpts=PTS-STARTPTS,{FILTER}",
        "-af",
        f"aresample=48000,atrim=start_sample={lo * step}:end_sample={hi * step},asetpts=PTS-STARTPTS",
        *encode(target, 17),
    )
    result = decoded(target, fps, True, False)
    need(result["frames"] == hi - lo and not result["bad_pts"], "Incorrect proof frame count or timestamps.")
    info = {
        "episode": content_id(d),
        "source": src.name,
        "origin_frame": lo,
        "end_exclusive": hi,
        "frames": hi - lo,
        "requested": [first, last or first],
        "focus": [shots[a]["start"] - lo, shots[b]["end"] - lo],
        "shots": ids[left : right + 1],
        "fps": fps,
    }
    write_once(dest / "试片范围.json", plain(info))
    print(f"{target} · Source [{lo}, {hi}), {len(info['shots'])} shots, {hi - lo} frames.")
    return target


def export(folder, picture, mix, out, font, stems=None):
    root, d, shots, _, warnings = load(folder, True)
    spec = d["format"]
    caption = ass(d, shots, None, font) if d["lines"] else None
    sound = wav_track(mix, spec, True)
    for p in stems or []:
        wav_track(p, spec)
    source = image_source(picture, spec)
    if warnings:
        print("The episode plan has review flags. See 执行单.md for details.", flush=True)
    dest = fresh(out)
    write_once(dest / "episode.json", plain(d))
    encodes = [
        ("clean", "无对白字幕.mp4", 16),
        ("master", "高清成片.mp4", 16),
        ("phone", "手机预览.mp4", 21),
    ]
    sub = None
    if caption:
        sub = dest / "逐帧字幕.srt"
        write_once(sub, srt(d).encode("utf-8-sig"))
        write_once(dest / "captions.ass", caption)
        graph = f"[0:v:0]{FILTER},split[clean][base];[base]ass=captions.ass,split[master][phone]"
    else:
        graph = f"[0:v:0]{FILTER},split[master][phone]"
        encodes = encodes[1:]
    outputs = []
    for code, target, crf in encodes:
        outputs += [
            "-map",
            "[" + code + "]",
            "-map",
            "1:a:0",
            *encode(dest / target, crf, code == "phone"),
        ]
    print(f"Encoding {len(encodes)} videos. Audio from the input picture is excluded from the final mix.", flush=True)
    _, log = ff(*source, *sound, "-filter_complex", graph, *outputs, cwd=dest, level="info")
    fonts = [line.split("]", 1)[-1].strip() for line in log.splitlines() if "fontselect:" in line]
    write_once(dest / "字体记录.txt", "\n".join(dict.fromkeys(fonts)) + "\n")
    missing = [
        line
        for line in log.splitlines()
        if "failed to find any fallback" in line.lower() or "no usable font" in line.lower()
    ]
    need(not missing, "Missing fonts. Check the font log and subtitles. Choose a Chinese font and export again to a new path.")
    if stems:
        for p, label in zip(stems, ("旁白", "配乐", "音效"), strict=True):
            dst = dest / "分轨" / (label + ".wav")
            dst.parent.mkdir(exist_ok=True)
            with local(p).open("rb") as src, dst.open("xb") as f:
                shutil.copyfileobj(src, f)
            need(sha(p) == sha(dst), "Stem copy differs from the original.")
    issues = []
    for code, target, _ in encodes:
        try:
            qc(root, dest / target, dest / "验收" / code, sub)
        except Issue as err:
            issues.append(f"{target}　{err}")
    if issues:
        raise Issue("\n".join(issues))
    products = []
    for f in sorted(dest.rglob("*")):
        if f.is_file():
            products.append(f"{sha(f)}  {f.relative_to(dest).as_posix()}")
    write_once(dest / "SHA256.txt", "\n".join(products) + "\n")
    print(f"{dest} · Checks complete. Still review actual glyphs, obstruction, sound and picture.")
    return dest
