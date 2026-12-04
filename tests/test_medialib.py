"""Unit tests: python -m unittest discover -s tests"""
import os
import tempfile
import time
import unittest
from pathlib import Path

from medialib import classify, hashing, organizer, quality
from medialib.config import load_config

CFG = load_config()


def rec(path, **kw):
    r = {"path": path, "size": 1, "mtime": 0, "ext": Path(path).suffix.lower()}
    r.update(kw)
    return r


class CategoryTests(unittest.TestCase):
    def cat(self, path, **kw):
        return classify.categorize(rec(path, **kw), CFG)[0]

    def test_categories(self):
        cases = {
            r"D:\Downloads\Inception.2010.1080p.BluRay.x264.mkv": "Movies",
            r"D:\Downloads\Dark.S01E03.720p.WEB.mkv": "TV Shows",
            r"D:\Anime\[SubsPlease] Frieren - 12 (1080p).mkv": "TV Shows",
            r"D:\Shows\Friends\Season 3\episode 4.avi": "TV Shows",
            r"D:\Phone\DCIM\VID_20230714_181500.mp4": "Personal Projects",
            r"D:\Work\Premiere\wedding_final_v3.mp4": "Personal Projects",
            r"D:\GoPro\GX010123.MP4": "Personal Projects",
            r"E:\NVR\ch01_20231105143000.mp4": "CCTV",
            r"E:\Backup\cam1_20231105.dav": "CCTV",
            r"E:\Stuff\clip.mp4": "Unsorted",
        }
        for path, want in cases.items():
            with self.subTest(path=path):
                self.assertEqual(self.cat(path.replace("\\", os.sep)), want)

    def test_long_file_without_clues_is_movie(self):
        self.assertEqual(self.cat(os.sep.join(["x", "Movies", "something.mkv"]),
                                  duration=7000), "Movies")

    def test_titles(self):
        self.assertEqual(classify.movie_title("The.Matrix.1999.1080p.BluRay"), ("The Matrix", "1999"))
        self.assertEqual(classify.movie_title("2001.A.Space.Odyssey.1968.mkv"[:-4]),
                         ("2001 A Space Odyssey", "1968"))
        self.assertEqual(classify.tv_info("Dark.S02E05.720p"), ("Dark", 2))
        self.assertEqual(classify.tv_info("[SubsPlease] Frieren - 12 (1080p)")[0], "Frieren")

    def test_animation_keywords(self):
        label, _, _ = classify.detect_animation(rec(os.sep.join(["D:", "Anime", "x.mkv"])), CFG)
        self.assertEqual(label, "Animation")
        label, _, _ = classify.detect_animation(rec(os.sep.join(["D:", "Films", "Heat.1995.mkv"])), CFG)
        self.assertEqual(label, "Live-Action")

    def test_visual_score_flat_vs_noisy(self):
        import random
        from medialib import probe
        n = probe.FRAME_W * probe.FRAME_H
        third = n // 3
        flat = bytes([30, 90, 200] * third + [250, 220, 0] * third + [200, 30, 40] * (n - 2 * third))
        rnd = random.Random(1)
        noisy = bytes(min(255, max(0, 120 + rnd.randint(-60, 60))) for _ in range(n * 3))
        self.assertGreater(classify.visual_animation_score([flat]), 0.6)
        self.assertLess(classify.visual_animation_score([noisy]), 0.4)


class QualityTests(unittest.TestCase):
    def test_issues(self):
        r = rec("New.Movie.2024.HDCAM.x264.mp4", height=360, width=640, bitrate_kbps=400)
        issues = quality.quality_issues(r, CFG)
        self.assertEqual(len(issues), 3)
        self.assertEqual(quality.quality_issues(
            rec("Heat.1995.1080p.mkv", height=1080, width=1920, bitrate_kbps=8000), CFG), [])

    def test_short_tags_need_year(self):
        self.assertEqual(quality.quality_issues(rec("Its TS Story.mkv"), CFG), [])
        self.assertTrue(quality.quality_issues(rec("Film.2023.TS.mkv"), CFG))

    def test_ratings(self):
        with tempfile.TemporaryDirectory() as d:
            csvp = Path(d) / "r.csv"
            csvp.write_text("title,year,rating\nBad Film,2019,3.2\n", encoding="utf-8")
            v = Path(d) / "Good.Film.2020.mkv"
            v.write_bytes(b"x")
            v.with_suffix(".nfo").write_text("<movie><rating>8.1</rating></movie>")
            look = quality.RatingLookup(str(csvp))
            self.assertEqual(look.lookup(rec(str(Path(d) / "Bad.Film.2019.720p.mkv"))), (3.2, "csv"))
            self.assertEqual(look.lookup(rec(str(v))), (8.1, "nfo"))


class HashTests(unittest.TestCase):
    def test_multiblock_duplicates(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = load_config()
            cfg["hash"].update(min_size_mb=0, block_size_mb=0.0625, blocks=4)
            data = os.urandom(1024 * 1024)
            paths = []
            for name, payload in [("a.mkv", data), ("a - Copy.mkv", data),
                                  ("b.mkv", data[:-1] + b"\x00" if data[-1] else data[:-1] + b"\x01"),
                                  ("c.mkv", os.urandom(1000))]:
                p = Path(d) / name
                p.write_bytes(payload)
                paths.append(p)
            recs = [{"path": str(p), "size": p.stat().st_size, "mtime": int(p.stat().st_mtime)}
                    for p in paths]
            for verify in ("sample", "full"):
                cfg["hash"]["verify"] = verify
                for r in recs:
                    r.pop("dup_of", None)
                groups = hashing.find_duplicates(recs, cfg, Path(d) / f"cache{verify}.json",
                                                 progress=lambda *_: None)
                self.assertEqual(len(groups), 1)
                self.assertTrue(groups[0]["keeper"].endswith("a.mkv"))
                self.assertTrue(groups[0]["copies"][0].endswith("a - Copy.mkv"))

    def test_offsets_cover_start_and_end(self):
        offs = hashing.block_offsets(100_000, 5, 1000)
        self.assertEqual(offs[0], 0)
        self.assertEqual(offs[-1], 99_000)


class OrganizerTests(unittest.TestCase):
    def test_safe_names(self):
        self.assertEqual(organizer.safe('What? A "Movie": Part 1.'), "What A Movie Part 1")
        self.assertEqual(organizer.safe("CON"), "_CON")

    def test_plan_apply_undo_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "in"
            src.mkdir()
            movie = src / "Heat.1995.1080p.BluRay.mkv"
            movie.write_bytes(b"m")
            (src / "Heat.1995.1080p.BluRay.en.srt").write_text("sub")
            cam = src / "ch02_20240102120000.mp4"
            cam.write_bytes(b"c")
            recs = [
                rec(str(movie), category="Movies", animation="Live-Action", mtime=time.time()),
                rec(str(cam), category="CCTV", animation="Live-Action", mtime=time.time()),
            ]
            dest = Path(d) / "lib"
            plan = organizer.build_plan(recs, CFG, str(dest))
            dsts = {Path(s["dst"]).relative_to(dest).as_posix() for s in plan}
            self.assertIn("Movies/Live-Action/Heat (1995)/Heat.1995.1080p.BluRay.mkv", dsts)
            self.assertIn("Movies/Live-Action/Heat (1995)/Heat.1995.1080p.BluRay.en.srt", dsts)
            self.assertIn("CCTV/2024-01-02/ch02_20240102120000.mp4", dsts)
            self.assertTrue(movie.exists())  # planning never moves anything

            log = Path(d) / "undo.jsonl"
            res = organizer.apply_plan(plan, log, progress=lambda *_: None)
            self.assertEqual(res["moved"], 3)
            self.assertFalse(movie.exists())
            organizer.undo(log, progress=lambda *_: None)
            self.assertTrue(movie.exists() and cam.exists())
            self.assertFalse((dest / "Movies").exists())


if __name__ == "__main__":
    unittest.main()
