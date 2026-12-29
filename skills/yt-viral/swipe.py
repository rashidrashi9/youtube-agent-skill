#!/usr/bin/env python3
"""swipe.py - rank collected videos by how far each beat its OWN channel, then name the formula.

    python3 swipe.py collected.json
    python3 swipe.py collected.json --min 2.0 --json

Input is a list you collected - one object per video:

    [{"channel":"Some Channel","title":"...","views":412000,"url":"...","duration":613}, ...]

The output of `yt-dlp --flat-playlist -J <channel URL> [<channel URL> ...]` works as it is, including
the several documents it prints when you give it several channels.

Raw view counts rank channel size, not ideas. A 400k video on a 2M-subscriber channel is a normal
Tuesday; a 400k video on a channel whose median is 30k is the thing worth studying. So every video
is scored as a MULTIPLE OF ITS OWN CHANNEL'S MEDIAN, which needs at least four videos per channel
to mean anything - the tool says so rather than quietly ranking on noise.

The formula comes from skills/yt-script/hooks.json, matched against the TITLE. It is a judgement
about the words on screen, not a claim about why the video worked.
"""
import json, os, re, statistics, sys

HERE = os.path.dirname(os.path.abspath(__file__))
FORMULAS = json.load(open(os.path.join(HERE, "..", "yt-script", "hooks.json")))["hooks"]

def classify(title):
    scored = []
    for f in FORMULAS:
        n = sum(1 for p in f["match"] if re.search(p, title, re.I))
        if n: scored.append((n, f["name"]))
    scored.sort(reverse=True)
    return scored[0][1] if scored else "Unclassified"

def read_docs(path):
    """Every JSON document in the file. yt-dlp prints one per URL, so there may be several."""
    raw, docs, i = open(path, encoding="utf-8-sig").read(), [], 0
    dec = json.JSONDecoder()
    while raw[i:].strip():
        while raw[i].isspace(): i += 1
        doc, i = dec.raw_decode(raw, i)
        docs.append(doc)
    return docs

def videos(node, channel=None):
    """Flatten our own list, {"videos": [...]}, or a yt-dlp playlist into one shape.

    yt-dlp leaves the channel off each entry of a channel listing and names it on the playlist, and
    a bare channel URL nests one playlist per tab (Videos, Shorts, Live)."""
    if isinstance(node, list):
        return [v for n in node for v in videos(n, channel)]
    if not isinstance(node, dict): return []
    channel = node.get("channel") or node.get("uploader") or node.get("playlist_channel") or channel
    for key in ("videos", "entries"):
        if isinstance(node.get(key), list): return videos(node[key], channel)
    if "title" not in node and "views" not in node and "view_count" not in node: return []
    views = node["views"] if node.get("views") is not None else node.get("view_count")
    return [{"channel": channel or "?", "title": node.get("title") or "", "views": views,
             "url": node.get("url") or node.get("webpage_url") or ""}]

def main():
    a = sys.argv[1:]
    as_json = "--json" in a; a = [x for x in a if x != "--json"]
    lo = float(a[a.index("--min") + 1]) if "--min" in a else 1.5
    files = [x for x in a if not x.startswith("--") and not re.match(r"^[\d.]+$", x)]
    if not files or not os.path.exists(files[0]): print(__doc__); sys.exit(1)
    try: found = videos(read_docs(files[0]))
    except ValueError as e: print(f"{files[0]} is not valid JSON: {e}"); sys.exit(1)
    if not found:
        print("no videos in that file - expected a list of videos or yt-dlp --flat-playlist -J output")
        sys.exit(1)
    # An upcoming stream or members-only video has no view count. Counting it as 0 would drag the
    # channel's median down and inflate every multiple.
    rows = [r for r in found if r["views"] is not None]
    unknown = len(found) - len(rows)
    by = {}
    for r in rows: by.setdefault(r.get("channel", "?"), []).append(r)
    out, thin = [], []
    for ch, vids in by.items():
        views = [float(v.get("views", 0) or 0) for v in vids]
        med = statistics.median(views) if views else 0
        if len(vids) < 4:
            thin.append((ch, len(vids)))
            continue
        for v in vids:
            m = (float(v.get("views", 0) or 0) / med) if med else 0
            out.append({"channel": ch, "title": v.get("title", ""), "views": int(v.get("views", 0) or 0),
                        "median": int(med), "multiple": round(m, 2),
                        "formula": classify(v.get("title", "")), "url": v.get("url", "")})
    out = [r for r in out if r["multiple"] >= lo]
    out.sort(key=lambda r: -r["multiple"])
    if as_json: print(json.dumps({"outliers": out, "skipped_thin_channels": thin,
                                  "skipped_no_views": unknown}, indent=1)); return
    print(f"\n  {len(rows)} videos across {len(by)} channels, outliers at {lo}x or better\n")
    for r in out[:25]:
        print(f"    {r['multiple']:5.2f}x  {r['views']:>9,}  vs {r['median']:>9,} median   {r['channel'][:22]:<22} {r['title'][:52]}")
        print(f"            {r['formula']}")
    if not out: print("    nothing cleared the threshold - collect more per channel or lower --min")
    if thin:
        print(f"\n  skipped {len(thin)} channel(s) with under 4 videos collected - a median off one or")
        print( "  two videos is not a median: " + ", ".join(f"{c} ({n})" for c, n in thin[:6]))
    if unknown: print(f"\n  skipped {unknown} video(s) with no view count")
    counts = {}
    for r in out: counts[r["formula"]] = counts.get(r["formula"], 0) + 1
    if counts:
        print("\n  formulas among the outliers")
        for f, n in sorted(counts.items(), key=lambda x: -x[1]):
            print(f"    {n:2d}x  {f}")
    print()

if __name__ == "__main__":
    main()
