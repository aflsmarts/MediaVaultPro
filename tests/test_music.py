"""Offline tests: python -m unittest discover tests  (needs ffmpeg on PATH)."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from mutagen.id3 import ID3, TIT2, TPE1, COMM

from musicremaster.config import load_settings
from musicremaster.identify import parse_shazam
from musicremaster.tagger import parse_filename, plan_tags
from musicremaster.tags import clean_text, fix_mojibake, read_tags, write_tags
from musicremaster.util import audio_hash, safe_name

S = load_settings("tamil")


def make_mp3(path: Path, freq=440, secs=6, br="128k", ar=48000):
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={secs}",
                    "-ar", str(ar), "-b:a", br, str(path)], check=True)


class TextTests(unittest.TestCase):
    def test_mojibake_tamil_arabic(self):
        for s in ["வாத்தி கம்மிங்", "طلع البدر علينا", "Café"]:
            self.assertEqual(fix_mojibake(s.encode("utf-8").decode("latin-1")), s)
            self.assertEqual(fix_mojibake(s), s)

    def test_junk_removed(self):
        self.assertEqual(clean_text("Master [Masstamilan.com]", S["all_junk"]), "Master")
        self.assertEqual(clean_text("Anirudh - www.StarMusiQ.com", S["all_junk"]), "Anirudh")
        self.assertEqual(clean_text("A.R. Rahman", S["all_junk"]), "A.R. Rahman")

    def test_filename_parse(self):
        d = parse_filename('01 - Anirudh - Vaathi Coming (From "Master") [Masstamilan.com]', S["all_junk"])
        self.assertEqual((d["track"], d["artist"], d["title"], d["album"]), ("1", "Anirudh", "Vaathi Coming", "Master"))
        d = parse_filename("Tala al Badru | Nasheeds | Maher Zain", S["all_junk"])
        self.assertEqual((d["title"], d["album"], d["artist"]), ("Tala al Badru", "Nasheeds", "Maher Zain"))

    def test_safe_name(self):
        self.assertEqual(safe_name('CON'), "_CON")
        self.assertEqual(safe_name('a:b?c*'), "a b c")
        self.assertEqual(safe_name("வாத்தி", ascii_only=True), "vaatti")

    def test_parse_shazam(self):
        r = parse_shazam({"track": {"title": "T", "subtitle": "A", "sections": [
            {"metadata": [{"title": "Album", "text": "Al"}, {"title": "Released", "text": "2019"}]}]}})
        self.assertEqual((r["status"], r["title"], r["artist"], r["album"], r["year"]), ("matched", "T", "A", "Al", "2019"))
        self.assertEqual(parse_shazam({"matches": []})["status"], "no_match")


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg required")
class FileTests(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.dir)

    def test_write_universal_tags(self):
        p = self.dir / "x.mp3"
        make_mp3(p)
        write_tags(p, {"title": "வாத்தி கம்மிங்", "artist": "Anirudh", "year": "2021", "track": "3",
                       "genre": "Tamil Film"}, None)
        t = ID3(p)
        self.assertEqual(t.version[:2], (2, 3))
        self.assertEqual(str(t["TIT2"]), "வாத்தி கம்மிங்")
        tail = p.read_bytes()[-128:]
        self.assertEqual(tail[:3], b"TAG")
        self.assertTrue(tail[3:33].startswith(b"vaatti"))
        self.assertEqual(tail[126], 3)
        write_tags(p, {"title": "again"}, None)  # no stacked v1 tags
        self.assertNotEqual(p.read_bytes()[-256:-253], b"TAG")

    def test_duplicate_hash_ignores_tags(self):
        a, b = self.dir / "a.mp3", self.dir / "b.mp3"
        make_mp3(a)
        shutil.copy(a, b)
        write_tags(b, {"title": "Different"}, None)
        self.assertEqual(audio_hash(a), audio_hash(b))

    def test_plan_tags_cleans(self):
        p = self.dir / "Anirudh - Song [Masstamilan.com].mp3"
        make_mp3(p)
        t = ID3()
        t.add(TPE1(encoding=3, text=["Anirudh - www.StarMusiQ.com"]))
        t.add(COMM(encoding=3, lang="eng", desc="", text=["Downloaded from Masstamilan.com"]))
        t.save(p)
        _, new = plan_tags(p, S, None, False)
        self.assertEqual((new["artist"], new["title"], new["comment"], new["genre"]),
                         ("Anirudh", "Song", "", "Tamil Film"))


if __name__ == "__main__":
    unittest.main()
