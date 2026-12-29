"""Regression tests for the tools. No dependencies:  python3 -m unittest discover tests"""
import json, os, subprocess, sys, tempfile, unittest

SKILLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "skills")

def run(tool, name, content, *args):
    """Run a tool the way a user does, on a file with this content, and return its --json output."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, name)
        with open(path, "w", encoding="utf-8") as fh: fh.write(content)
        p = subprocess.run([sys.executable, os.path.join(SKILLS, tool), path, *args, "--json"],
                           capture_output=True, text=True)
    if p.returncode: raise AssertionError(p.stdout + p.stderr)
    return json.loads(p.stdout)


class Retention(unittest.TestCase):
    def read(self, header, xs, *args):
        # 27 points gone by position 30, then a slow slide
        rows = [f"{x},{100 - 0.9 * x if x <= 30 else 73 - 0.3 * (x - 30):.2f}" for x in xs]
        return run("yt-retention/retention.py", "r.csv", "\n".join(header + rows), *args)

    def test_short_video_in_seconds(self):
        for header, args in (([], []), (["Position (seconds),Retention (%)"], []),
                             ([], ["--duration", "60"]), ([], ["--axis", "seconds"])):
            with self.subTest(header=header, args=args):
                out = self.read(header, range(61), *args)
                self.assertEqual(out["axis"], "seconds")
                self.assertEqual(out["hook_leak"], 27.0)

    def test_seconds_header_wins_near_100(self):
        self.assertEqual(self.read(["Seconds,Retention"], range(99))["hook_leak"], 27.0)

    def test_percent_exports_stay_percent(self):
        for header, args in (([], []), (["Video position (%),Retention (%)"], []),
                             ([], ["--duration", "600"])):
            with self.subTest(header=header, args=args):
                self.assertEqual(self.read(header, range(101), *args)["axis"], "percent")
        self.assertEqual(self.read([], range(101))["hook_leak"], 9.0)

    def test_long_video_in_seconds(self):
        self.assertEqual(self.read([], range(0, 200, 5))["hook_leak"], 27.0)


class Swipe(unittest.TestCase):
    VIEWS = [10000, 11000, 9000, 10000, 60000]

    def playlist(self, name, views=VIEWS):
        # yt-dlp --flat-playlist -J on a channel tab: views in view_count, channel only on the playlist
        return {"_type": "playlist", "id": "UC", "channel": name, "title": f"{name} - Videos", "entries": [
            {"_type": "url", "id": f"v{i}", "url": f"https://www.youtube.com/watch?v=v{i}",
             "title": f"Video {i}", "duration": 600, "channel": None, "view_count": v}
            for i, v in enumerate(views)]}

    def rank(self, text): return run("yt-viral/swipe.py", "c.json", text)

    def test_yt_dlp_channel(self):
        out = self.rank(json.dumps(self.playlist("A")))["outliers"]
        self.assertEqual([(r["channel"], r["title"], r["views"], r["multiple"], r["url"]) for r in out],
                         [("A", "Video 4", 60000, 6.0, "https://www.youtube.com/watch?v=v4")])

    def test_yt_dlp_several_channels(self):
        text = "\n".join(json.dumps(self.playlist(c)) for c in "AB")
        self.assertEqual({r["channel"] for r in self.rank(text)["outliers"]}, {"A", "B"})

    def test_yt_dlp_nested_tabs(self):
        tab = self.playlist("A"); tab["channel"] = None
        out = self.rank(json.dumps({"_type": "playlist", "channel": "A", "title": "A", "entries": [tab]}))
        self.assertEqual([r["channel"] for r in out["outliers"]], ["A"])

    def test_unknown_views_do_not_move_the_median(self):
        out = self.rank(json.dumps(self.playlist("A", self.VIEWS + [None] * 6)))
        self.assertEqual(out["outliers"][0]["multiple"], 6.0)
        self.assertEqual(out["skipped_no_views"], 6)

    def test_documented_list(self):
        rows = [{"channel": "A", "title": f"T{i}", "views": v, "url": "u"} for i, v in enumerate(self.VIEWS)]
        for doc in (rows, {"videos": rows}):
            self.assertEqual([r["multiple"] for r in self.rank(json.dumps(doc))["outliers"]], [6.0])


class DeadAir(unittest.TestCase):
    def repeats(self, *lines):
        cues = [{"start": i * 3, "end": i * 3 + 3, "text": t} for i, t in enumerate(lines)]
        out = run("yt-edit/deadair.py", "t.json", json.dumps({"segments": cues}))
        return [c["start"] for c in out["cuts"] if c["kind"] == "REPEAT"]

    def test_numbered_steps_are_not_retakes(self):
        for a, b in (("Step 1 is to open the settings", "Step 2 is to open the billing tab"),
                     ("Now we move on to step 1.", "Now we move on to step 2."),
                     ("Version 1.5 is the one", "Version 15 is the one")):
            with self.subTest(a): self.assertEqual(self.repeats(a, b), [])

    def test_real_retakes_are_still_cut(self):
        for a, b in (("Step 1 is to open the", "Step 1 is to open the settings page"),
                     ("So today we are going to make", "So today we are going to build a shed")):
            with self.subTest(a): self.assertEqual(self.repeats(a, "um", b), [0])


if __name__ == "__main__":
    unittest.main()
