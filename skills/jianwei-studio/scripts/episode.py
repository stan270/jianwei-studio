"""Shared time base. An end frame is always exclusive. Standard library only."""

import csv
import hashlib
import io
import json
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
TEMPLATE = SKILL / "assets" / "episode.json"


class Issue(ValueError):
    pass


def need(ok, message):
    if not ok:
        raise Issue(message)


def one(obj, key, where, required=True):
    val = obj.get(key, "")
    need(isinstance(val, str), f"{where}.{key} must be text")
    if required:
        need(val.strip(), f"{where}.{key} is missing content")
    return val.strip()


def read(p):
    p = Path(p)
    try:
        data = json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise Issue(f"Cannot read {p}. {exc}") from exc
    need(isinstance(data, dict), f"The top level of {p} must be an object")
    return data


def plain(data):
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def sha(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def content_id(data):
    raw = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf8")
    return hashlib.sha256(raw).hexdigest()[:12]


def write_once(path, data):
    path = Path(path)
    blob = data.encode("utf8") if isinstance(data, str) else data
    if path.exists():
        need(path.is_file() and path.read_bytes() == blob, f"{path} contains different data. Use a new output directory.")
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(blob)


def fresh(out):
    out = Path(out).resolve()
    need(not out.exists(), f"{out} already exists. Keep the existing files and specify an unused directory.")
    out.mkdir(parents=True, exist_ok=False)
    return out


def frame_text(n, fps):
    ms = (n * 1000 + fps // 2) // fps
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02},{ms % 1000:03}"


def seconds(n, fps):
    return f"{n / fps:.3f}".rstrip("0").rstrip(".")


def clock(n, fps):
    return f"{n // (fps * 3600):02}:{n // (fps * 60) % 60:02}:{n // fps % 60:02}:{n % fps:02}"


def integer(n):
    return type(n) is int


def table(items, headers):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in items:
        clean = []
        for x in row:
            if isinstance(x, str) and x.lstrip().startswith(("=", "+", "-", "@")):
                x = "'" + x
            clean.append(x)
        writer.writerow(clean)
    return buffer.getvalue().encode("utf-8-sig")


def overlaps(a, b, line):
    return a < line["end"] and b > line["start"]


def tsvtime(s, e, fps):
    return f"{seconds(s, fps)}–{seconds(e, fps)}"


def unique(group, label):
    ids = set()
    for item in group:
        key = one(item, "id", label)
        need(
            re.fullmatch(r"[A-Za-z][a-zA-Z0-9_-]{0,47}", key) and key == item["id"],
            f"Each {label} id must start with an English letter and contain only English letters, digits, hyphens or underscores. Received {key!r}",
        )
        need(
            not re.fullmatch(r"(?:con|prn|aux|nul|com\d|lpt\d)", key, re.IGNORECASE),
            f"Cannot use Windows reserved name {key}",
        )
        need(key.casefold() not in ids, f"Duplicate {label} id {key}")
        ids.add(key.casefold())


def validate(data, strict=False):
    need(integer(data.get("schema")) and data["schema"] == 1, "Only schema 1 is supported")
    for k in ("title", "version"):
        one(data, k, "episode")
    for k in ("format", "story", "voice", "continuity"):
        need(isinstance(data.get(k), dict), f"{k} must be an object")
    spec = data["format"]
    for k in ("width", "height", "fps", "frames", "audio_rate"):
        need(integer(spec.get(k)) and spec[k] > 0, f"format.{k} must be a positive integer")
    fps, frames = spec["fps"], spec["frames"]
    need(
        1 <= fps <= 120 and spec["audio_rate"] == 48000 and 48000 % fps == 0,
        "Use whole frames and 48 kHz audio with an integer number of samples per frame. Options include 24, 25, 30, 48, 50 and 60 fps.",
    )
    need(not (spec["width"] % 2 or spec["height"] % 2), "H.264 yuv420p requires even width and height.")
    for k in ("shots", "facts", "lines", "events", "listen"):
        need(
            isinstance(data.get(k), list) and all(isinstance(x, dict) for x in data[k]),
            f"{k} must be an array of objects",
        )
    need(data["shots"], "Add at least one shot.")
    unique(data["shots"], "shots")
    unique(data["facts"], "facts")
    warnings = []
    pending = []

    def filled(o, k, where):
        if not one(o, k, where, False):
            pending.append(f"{where}.{k}")

    for k in ("audience", "question", "guess", "test", "answer", "limit", "return"):
        filled(data["story"], k, "story")
    for k in ("subject", "space", "scale", "light", "palette", "sound"):
        filled(data["continuity"], k, "continuity")
    for k in ("profile", "source", "scope"):
        filled(data["voice"], k, "voice")
    for fact in data["facts"]:
        for k in ("claim", "basis", "limit"):
            filled(fact, k, fact["id"])
    if not data["facts"]:
        pending.append("facts (claims, evidence and limits)")
    ids = {x["id"] for x in data["facts"]}
    cursor = 0
    shots = []
    for sh in data["shots"]:
        key = sh["id"]
        need(integer(sh.get("frames")) and sh["frames"] > 0, f"{key} requires a positive integer for frames")
        for k in ("name", "beat"):
            one(sh, k, key)
        for k in ("goal", "action", "camera", "hold", "cut", "sound"):
            filled(sh, k, key)
        start = cursor
        cursor += sh["frames"]
        for field, v in (("start", start), ("end", cursor)):
            need(sh.get(field, v) == v, f"{key}.{field} must match the cumulative frame count of {v}. You only need to supply frames.")
        refs = sh.get("facts", [])
        need(
            isinstance(refs, list) and all(isinstance(x, str) and x in ids for x in refs),
            f"{key} references unknown fact IDs {refs}",
        )
        screen = one(sh, "screen", key, False)
        if re.search(r"\d|[½⅛¼⅓]", screen) and not refs:
            pending.append(key + " has numbers without fact IDs")
        shots.append(dict(sh, start=start, end=cursor))
    need(cursor == frames, f"Shots total {cursor} frames but format.frames specifies {frames}. These counts must match.")

    def interval(o, label):
        a, b = o.get("start"), o.get("end")
        need(
            integer(a) and integer(b) and 0 <= a < b <= frames,
            f"Invalid interval [{a},{b}) for {label} in a film of {frames} frames",
        )

    end = 0
    if not data["lines"] and data["voice"].get("mode") != "silent":
        pending.append("lines (dialogue timeline)")
    for i, line in enumerate(data["lines"], 1):
        key = f"lines[{i}]"
        interval(line, key)
        need(line["start"] >= end, f"{key} overlaps the previous subtitle or is out of order")
        end = line["end"]
        text = one(line, "text", key)
        one(line, "speaker", key)
        need(
            "\n" not in text and "\r" not in text and "-->" not in text, f"{key} contains a line break or subtitle timing separator"
        )
        # A review flag, never a proxy for voice, layout, or comprehension.
        chars = len(re.sub(r"[，。！？、；,.！\s]", "", text))
        if chars * fps / (line["end"] - line["start"]) > 8.5:
            warnings.append(f"Line {i} is dense. Listen to the recording of “{text}”")
        if len(text) > 15:
            warnings.append(f"Line {i} is long. Check “{text}” on a phone screen")
        if re.search(r"\d|[½⅛¼⅓]", text) and not any(
            s.get("facts") and overlaps(s["start"], s["end"], line) for s in shots
        ):
            pending.append(f"Numbers in line {i} lack a linked fact")
    for i, event in enumerate(data["events"], 1):
        need(integer(event.get("frame")) and 0 <= event["frame"] < frames, f"Event {i} is out of bounds")
        for k in ("type", "text"):
            one(event, k, f"Event {i}")
    for i, part in enumerate(data["listen"], 1):
        interval(part, f"Listening segment {i}")
        one(part, "name", f"Listening segment {i}")
    if not data["listen"]:
        warnings.append("No listening segments selected for narration, subtle actions and the climax.")
    if strict and pending:
        raise Issue("The episode plan is incomplete.\n" + "\n".join(pending))
    return shots, pending, warnings


def load(folder, strict=False):
    root = Path(folder).resolve()
    doc = read(root / "episode.json")
    shots, pending, warnings = validate(doc, strict)
    return root, doc, shots, pending, warnings


def srt(doc):
    fps = doc["format"]["fps"]
    return "".join(
        f"{i}\n{frame_text(c['start'], fps)} --> {frame_text(c['end'], fps)}\n{c['text']}\n\n"
        for i, c in enumerate(doc["lines"], 1)
    )


def scaffold(out, title, seconds_, fps, brief=None):
    data = read(TEMPLATE)
    b = read(brief) if brief else {}
    need(
        b.get("scope") != "只改指定片段",
        "This is a revision brief. Use revise and specify the base directory to preserve the previous timeline.",
    )
    data["title"] = title or b.get("title", "")
    if not data["title"]:
        raise Issue("Supply --title or a --brief JSON file containing title.")
    data["story"]["question"] = b.get("question", data["title"])
    for key in ("audience", "guess", "test", "answer", "limit", "return"):
        if key in b:
            data["story"][key] = b[key]
    if b.get("voice"):
        data["voice"]["profile"] = b["voice"]
    if b.get("keep"):
        data["continuity"]["subject"] = b["keep"]
    for origin, target in (
        ("scope", "requested_stage"),
        ("notes", "request_notes"),
        ("prior", "prior_version"),
        ("change", "change_request"),
    ):
        if b.get(origin):
            data[target] = one(b, origin, "brief")
    fps = fps if fps is not None else b.get("fps", 24)
    need(integer(fps) and fps > 0, "Frame rate must be a positive integer")
    try:
        dur = Decimal(str(seconds_ if seconds_ is not None else b.get("seconds", 40)))
        need(dur.is_finite() and 0 < dur <= 86400, "Duration must be positive and cannot exceed one day")
        frames = int((dur * fps).to_integral_value(rounding=ROUND_HALF_UP))
    except ArithmeticError as err:
        raise Issue("Duration must be numeric") from err
    weights = [s["frames"] for s in data["shots"]]
    need(frames >= len(weights), "Allocate at least nine frames for the nine preset beats.")
    data["format"].update(fps=fps, frames=frames)
    base = sum(weights)
    lengths = [max(1, frames * v // base) for v in weights]
    while sum(lengths) < frames:
        index = max(range(len(lengths)), key=lambda i: frames * weights[i] - base * lengths[i])
        lengths[index] += 1
    while sum(lengths) > frames:
        index = max(
            (i for i, n in enumerate(lengths) if n > 1),
            key=lambda i: base * lengths[i] - frames * weights[i],
        )
        lengths[index] -= 1
    for shot, n in zip(data["shots"], lengths):
        shot["frames"] = n
    return create_episode(out, data)


def create_episode(out, data):
    validate(data)
    template = (SKILL / "assets" / "制作记录.md").read_text(encoding="utf8")
    spec = data["format"]
    fps = spec["fps"]
    duration = f"{spec['frames']} frames · {seconds(spec['frames'], fps)} seconds · {fps} fps"
    fields = {
        "TITLE": data["title"],
        "SCOPE": data.get("requested_stage", "Current task scope"),
        "VERSION": data["version"],
        "FORMAT": duration,
    }
    memo = re.sub(r"\{\{([A-Z]+)\}\}", lambda match: fields[match[1]], template)
    for key, label in (
        ("prior_version", "Previous version"),
        ("change_request", "Requested change"),
        ("request_notes", "Additional requirements"),
    ):
        if data.get(key):
            memo += f"\n**{label}**  {data[key]}\n"
    root = fresh(out)
    write_once(root / "episode.json", plain(data))
    write_once(root / "制作记录.md", memo)
    for folder in ("样帧", "音轨", "画面", "依据", "交付"):
        (root / folder).mkdir()
    return root


def revise(folder, out, version, request, brief=None):
    base, d, _, _, _ = load(folder)
    if brief:
        b = read(brief)
        need(b.get("scope") == "只改指定片段", "Select a revision brief.")
        request = one(b, "change", "brief")
    else:
        b = {}
    need(version.strip() and version != d["version"], "Use a new version number different from the base version.")
    need(request.strip(), "Briefly describe the change.")
    d["prior_version"] = f"{base.name} / {d['version']} / {content_id(d)}"
    d.pop("request_notes", None)
    memo = [
        label + "  " + one(b, k, "brief")
        for k, label in (
            ("title", "Task"),
            ("prior", "Specified base"),
            ("guess", "First impression"),
            ("test", "Action"),
            ("audience", "Audience"),
            ("keep", "Preserve"),
            ("voice", "Sound"),
            ("notes", "Additional notes"),
        )
        if b.get(k)
    ]
    if memo:
        d["request_notes"] = "\n".join(memo)
    d["version"] = version
    d["change_request"] = request
    d["requested_stage"] = "Revise within the requested scope"
    return create_episode(out, d)


def compile_plan(folder, out=None, strict=False):
    root, d, shots, pending, review = load(folder, strict)
    spec = d["format"]
    fps = spec["fps"]
    total = spec["frames"]
    key = content_id(d)
    dest = Path(out).resolve() if out else root / "制片单" / key
    lines = d["lines"]
    events = sorted(d["events"], key=lambda x: x["frame"])
    rows = []
    schedule = []
    for sh in shots:
        a, b = sh["start"], sh["end"]
        ix = [i for i, c in enumerate(lines, 1) if overlaps(a, b, c)]
        script = " / ".join(f"{lines[i - 1]['speaker']}「{lines[i - 1]['text']}」" for i in ix)
        loc = [ev for ev in events if a <= ev["frame"] < b]
        fx = " / ".join(f"F{e['frame']} {e['text']}" for e in loc)
        schedule.append(
            dict(
                sh,
                voice_lines=ix,
                events=loc,
                start_sample=a * 48000 // fps,
                end_sample=b * 48000 // fps,
            )
        )
        rows.append(
            [
                sh["id"],
                sh["beat"],
                sh["name"],
                a,
                b,
                clock(a, fps),
                clock(b, fps),
                seconds(b - a, fps),
                *[sh.get(k, "") for k in ("goal", "action", "camera", "hold", "cut", "screen")],
                script,
                sh.get("sound", ""),
                fx,
                " ".join(sh.get("facts", [])),
            ]
        )
    # Keep the original CSV column names for existing production workflows.
    heads = [
        "镜号",
        "节拍",
        "镜名",
        "入帧",
        "出帧不含",
        "入点",
        "出点不含",
        "秒",
        "观众看懂什么",
        "主体动作",
        "景别与运镜",
        "保持不变",
        "接法",
        "屏幕读数",
        "交叠台词",
        "声音安排",
        "帧事件",
        "事实编号",
    ]
    write_once(dest / "分镜表.csv", table(rows, heads))
    write_once(
        dest / "事实表.csv",
        table(
            [[i["id"], i.get("claim", ""), i.get("basis", ""), i.get("limit", "")] for i in d["facts"]],
            ["编号", "主张或设定", "来源或复算过程", "适用范围与例外"],
        ),
    )
    write_once(
        dest / "声音点位.csv",
        table(
            [
                [e["frame"], clock(e["frame"], fps), e["frame"] * 48000 // fps, e["type"], e["text"]]
                for e in events
            ],
            ["帧", "时码", "起始采样点", "类别", "动作与声音"],
        ),
    )
    payload = {
        "episode": key,
        "title": d["title"],
        "version": d["version"],
        "format": spec,
        "shots": schedule,
        "lines": lines,
        "listen": d["listen"],
        "facts": d["facts"],
        "missing": pending,
        "review": review,
    }
    write_once(dest / "timeline.json", plain(payload))
    if lines:
        write_once(dest / "逐帧字幕.srt", srt(d).encode("utf-8-sig"))
        voc = [
            "# " + d["title"],
            "",
            d["voice"].get("profile", ""),
            "",
            "Read each line once. Lines spanning multiple shots appear more than once in the shot list.",
            "",
        ]
        voc.extend(
            f"- {tsvtime(c['start'], c['end'], fps)} s  {c['speaker']}「{c['text']}」" for c in lines
        )
        write_once(dest / "录音稿.md", "\n".join(voc) + "\n")

    def markdown(s):
        return str(s).replace("|", "\\|").replace("\n", " / ")

    doc = [
        f"# {d['title']} · {d['version']}",
        "",
        f"{len(shots)} shots · {total} frames · {seconds(total, fps)} seconds · {fps} fps · {spec['width']} × {spec['height']} · {len(lines)} lines of dialogue",
        "",
        "Regenerate after editing the source plan. Intervals include the first frame and exclude the end frame. Read lines spanning cuts only once.",
        "",
    ]
    if lines:
        doc += ["[Recording script by line](录音稿.md) · [Subtitles](逐帧字幕.srt)", ""]
    doc += [
        "[Shot list](分镜表.csv) · [Facts](事实表.csv) · [Sound cues](声音点位.csv) · [Structured timeline](timeline.json)",
        "",
        "## Episode question",
        "",
    ]
    for k, name in [
        ("question", "Question"),
        ("guess", "Intuition"),
        ("test", "Experiment"),
        ("answer", "Conclusion"),
        ("limit", "Limits"),
        ("return", "Callback"),
    ]:
        doc.append(f"- **{name}**  {d['story'].get(k) or 'To fill in'}")
    doc += [
        "",
        "## Shooting schedule",
        "",
        "| Time in seconds | Shot | Action and result | Camera movement | Key visual and sound cues |",
        "|---|---|---|---|---|",
    ]
    for r in rows:
        doc.append(
            "| "
            + " | ".join(
                markdown(x)
                for x in [
                    tsvtime(r[3], r[4], fps),
                    r[0] + " " + r[2],
                    r[9] or r[8],
                    r[10] or "Undecided",
                    r[16] or r[15],
                ]
            )
            + " |"
        )
    doc += [
        "",
        "## Review",
        "",
        f"{len(pending)} items missing. Complete fields establish structure alone. Check facts, sound and continuity separately.",
        "",
    ]
    doc += ["- " + w for w in pending + review]
    doc += [
        "",
        "- [ ] Watch muted and identify which condition changed",
        "- [ ] Listen without watching and restate the question, evidence and conclusion",
        "- [ ] Check the riskiest action and sound with neighboring shots",
        "- [ ] Record measurements for the full film and key segments and verify where to access the deliverables",
        "",
    ]
    write_once(dest / "执行单.md", "\n".join(doc))
    print(
        f"{dest} · {len(shots)} shots, {total} frames, {len(lines)} lines of dialogue, {len(pending)} missing items, {len(review)} review flags."
    )
    return dest


def changes(old, new):
    _, a, A, _, _ = load(old)
    _, b, B, _, _ = load(new)
    old_shots = {s["id"]: s for s in A}
    new_shots = {s["id"]: s for s in B}
    changed_facts = {
        x["id"] for x in a["facts"] + b["facts"] if x not in a["facts"] or x not in b["facts"]
    }
    # The JSON report uses stable Chinese keys and reason codes.
    changes = []
    neighbours = set()
    for i, s in enumerate(B):
        k = s["id"]
        source = old_shots.get(k)
        reasons = []
        if not source:
            reasons.append("新镜")
        else:
            if (s["start"], s["end"]) != (source["start"], source["end"]):
                reasons.append("时间")
            if any(
                s.get(f) != source.get(f)
                for f in (
                    "beat",
                    "name",
                    "camera",
                    "action",
                    "cut",
                    "hold",
                    "screen",
                    "sound",
                    "frames",
                    "facts",
                    "goal",
                )
            ):
                reasons.append("拍法或内容")
            for layer in ("lines", "events"):

                def select(d, shot, layer=layer):
                    return [
                        x
                        for x in d[layer]
                        if (
                            overlaps(shot["start"], shot["end"], x)
                            if layer == "lines"
                            else shot["start"] <= x["frame"] < shot["end"]
                        )
                    ]

                if select(a, source) != select(b, s):
                    reasons.append("对白" if layer == "lines" else "卡点")
        if changed_facts.intersection(s.get("facts", [])):
            reasons.append("依据")
        if reasons:
            changes.append([k, reasons])
            neighbours.update(B[j]["id"] for j in (i - 1, i + 1) if 0 <= j < len(B))
    removed = sorted(set(old_shots) - set(new_shots))
    for i, s in enumerate(A):
        if s["id"] in removed:
            neighbours.update(
                A[j]["id"] for j in (i - 1, i + 1) if 0 <= j < len(A) and A[j]["id"] in new_shots
            )
    return {
        "基准": content_id(a),
        "当前": content_id(b),
        "全局改动": [k for k in ("story", "format", "continuity", "voice") if a.get(k) != b.get(k)],
        "涉及镜头": changes,
        "移除镜头": removed,
        "相邻接缝": sorted(neighbours - {k for k, v in changes}),
        "说明": "Changes are based on the episode plan. Identical fields cannot establish that source footage, audio or final pixels match.",
    }
