"""Unit tests use the fictional storyboard. Media tests generate their own three-second fixture."""

import math
import os
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import episode as ep
import media

SAMPLE = ROOT / "examples" / "rope"


class ProductionTest(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory(prefix="jianwei-")
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.d = ep.read(SAMPLE / "episode.json")

    def test_example_timeline(self):
        out = ep.compile_plan(SAMPLE, self.base / "plan", strict=True)
        plan = ep.read(out / "timeline.json")
        self.assertEqual(len(plan["shots"]), 9)
        self.assertEqual(len(plan["lines"]), 11)
        self.assertEqual(plan["shots"][-1]["end"], 720)
        self.assertEqual(plan["shots"][-1]["end_sample"], 1440000)
        self.assertEqual([s["id"] for s in plan["shots"] if 3 in s["voice_lines"]], ["S02", "S03"])
        self.assertTrue(media.validate_srt(out / "逐帧字幕.srt", self.d))
        self.d["lines"][0]["text"] = "Other text"
        self.assertFalse(media.validate_srt(out / "逐帧字幕.srt", self.d))

    def test_outline_preserves_length(self):
        # Run the same geometric example printed in the guide, including both endpoints.
        for frame in range(96):
            t = frame / 95
            u = t * t * (3 - 2 * t)
            r, a = 40 * u / (2 * math.pi), 10 * (1 - u)
            self.assertAlmostEqual(4 * a + 2 * math.pi * r, 40)
        self.assertAlmostEqual(round(100 * (4 / math.pi - 1), 1), 27.3)

    def test_new_episodes(self):
        for fps, seconds, frames in ((24, "30", 720), (25, "2.6", 65), (30, "10.05", 302)):
            project = ep.scaffold(self.base / str(fps), "草稿", seconds, fps)
            self.assertEqual(ep.load(project)[2][-1]["end"], frames)
            self.assertTrue((project / "制作记录.md").exists())
            with self.assertRaises(ep.Issue):
                ep.load(project, strict=True)
            with self.assertRaises(ep.Issue):
                ep.scaffold(project, "禁止覆盖", 10, 24)

    def test_invalid_rates_and_lengths(self):
        for s, fps in [("NaN", 24), ("-2", 24), ("20", 29), ("2", 0), ("0.01", 25)]:
            with self.assertRaises(ep.Issue):
                ep.scaffold(self.base / "invalid", "示例", s, fps)
        self.assertFalse((self.base / "invalid").exists())

    def test_invalid_shot_ids(self):
        for key in ["../file", "s02", "A/B", "A:B", "aux"]:
            self.d["shots"][0]["id"] = key
            with self.assertRaises(ep.Issue):
                ep.validate(self.d)

    def test_time_and_reference_errors(self):
        for group, field, value in [
            ("lines", "end", 66),
            ("events", "frame", 720),
            ("shots", "frames", 2),
            ("shots", "facts", ["Unknown"]),
        ]:
            d = ep.read(SAMPLE / "episode.json")
            d[group][0][field] = value
            with self.assertRaises(ep.Issue):
                ep.validate(d)

    def test_revise_and_diff(self):
        next_dir = ep.revise(SAMPLE, self.base / "v2", "demo-02", "只改摄影")
        self.assertEqual(ep.changes(SAMPLE, next_dir)["涉及镜头"], [])
        changed = ep.read(next_dir / "episode.json")
        changed["shots"][4]["camera"] = "固定侧视机位"
        ep.write_once(self.base / "edit" / "episode.json", ep.plain(changed))
        report = ep.changes(SAMPLE, self.base / "edit")
        self.assertEqual(report["涉及镜头"], [["S05", ["拍法或内容"]]])
        self.assertEqual(report["相邻接缝"], ["S04", "S06"])

    def test_retiming_and_line_changes(self):
        self.d["lines"][2]["text"] = "现在围个正方形。"
        self.d["events"][0]["text"] = "轻响"
        ep.write_once(self.base / "edit" / "episode.json", ep.plain(self.d))
        shots = dict(ep.changes(SAMPLE, self.base / "edit")["涉及镜头"])
        self.assertEqual(shots, {"S01": ["卡点"], "S02": ["对白"], "S03": ["对白"]})

    def test_subtitle_times(self):
        self.assertEqual(ep.frame_text(123, 24), "00:00:05,125")
        self.assertEqual(ep.frame_text(720, 24), "00:00:30,000")
        self.assertIn(r"\N", media.wrap("这一句很长，需要断行后再看看是否合适。"))
        self.assertNotIn("{", media.wrap(r"测试{\b1}"))

    @unittest.skipUnless(os.getenv("JIANWEI_TEST_MEDIA") == "1", "Set JIANWEI_TEST_MEDIA=1 for FFmpeg")
    def test_local_media(self):
        d = self.d
        d["format"].update(width=360, height=640, fps=25, frames=75)
        d["shots"] = d["shots"][:2]
        d["shots"][0]["frames"], d["shots"][1]["frames"] = 29, 46
        d["lines"] = [
            {"start": 4, "end": 35, "speaker": "A", "text": "Line one"},
            {"start": 41, "end": 71, "speaker": "A", "text": "Line two"},
        ]
        d["events"] = [{"frame": 29, "type": "sound", "text": "cut"}]
        d["listen"] = [{"name": "short", "start": 5, "end": 36}]
        root = ep.create_episode(self.base / "movie", d)
        images, audio = root / "画面", root / "mix.wav"
        media.ff(
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=360x640:rate=25:duration=3",
            "-start_number",
            "0",
            images / "%06d.png",
        )
        media.ff("-f", "lavfi", "-i", "sine=f=500:sample_rate=48000:duration=3", "-ac", "2", audio)
        with self.assertRaises(ep.Issue):
            media.wav_track(audio, {**d["format"], "frames": 74}, True)
        media.extract(root, images, root / "cards")
        font = os.getenv("JIANWEI_TEST_FONT", "Microsoft YaHei")
        board = media.preview(root, root / "board", root / "cards", audio, False, font)
        self.assertEqual(media.decoded(board, 25)["frames"], 75)
        result = media.export(root, images, audio, root / "delivery", font)
        for version in ["master", "phone", "clean"]:
            qc = ep.read(result / "验收" / version / "检查.json")
            self.assertFalse(qc["failed"])
            self.assertEqual(qc["decode"]["frames"], 75)
            self.assertIsNotNone(qc["levels"][0]["input_i"])
        part = media.proof(root, result / "手机预览.mp4", root / "part", "S02", None, 0)
        self.assertEqual(media.decoded(part, 25)["frames"], 46)
        with self.assertRaises(ep.Issue):
            media.qc(
                root,
                result / "手机预览.mp4",
                root / "bad-sub",
                ep.compile_plan(SAMPLE, root / "other") / "逐帧字幕.srt",
            )


if __name__ == "__main__":
    unittest.main()
