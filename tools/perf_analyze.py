#!/usr/bin/env python3
"""Always-on performance analysis of EVERY reel on @alekokourtidis (trials + main feed) (Aleko 18 Nov:
"i want you to be constantly analyzing all our vids and seeing what does good"). Runs from autopilot/run.sh every 2h.
  python3 tools/perf_analyze.py        -> writes posts/perf_report.md (+ posts/perf_data.json), prints the headline
Per reel: views, reach, saves, shares, likes, comments, avg watch time, % of reel watched, saves+shares per 1k views.
Follows: the API gives no per-reel follows for reels, so we use (a) daily new followers from account insights,
split across that day's posts by views, and (b) posts/follows_manual.txt lines "<variant or media_id> <follows>"
for numbers Aleko reads in the app (exact, overrides the estimate).
Features compared (only once each group has 3+ mature reels): reel family/topic, trial vs main, caption style
(posts/caption_ab.json A=long, B=one line), song, slot hour, length bucket, has study card.
Mature = 36h+ old (IG has mostly finished testing it)."""
import json, statistics, sys, time, urllib.request, urllib.error, collections
from datetime import datetime, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from ig_post import token
from queue_upload import rest, ROOT, TZ

G = "https://graph.instagram.com/v23.0"
tok = token()


def g(path, **q):
    q["access_token"] = tok
    u = f"{G}/{path}?" + "&".join(f"{k}={v}" for k, v in q.items())
    try: return json.load(urllib.request.urlopen(u, timeout=60))
    except urllib.error.HTTPError as e: return {"error": e.read().decode()[:200]}


def media():
    out, nxt = [], f"{G}/me/media?fields=id,caption,timestamp,media_product_type,permalink&limit=50&access_token={tok}"
    while nxt and len(out) < 300:
        j = json.load(urllib.request.urlopen(nxt, timeout=60)); out += j.get("data", []); nxt = j.get("paging", {}).get("next")
    return [m for m in out if m.get("media_product_type") == "REELS"]


def insights(mid):
    m = {}
    for s in ["views,reach,shares,saved,likes,comments", "ig_reels_avg_watch_time"]:
        for d in g(f"{mid}/insights", metric=s).get("data", []):
            m[d["name"]] = d.get("values", [{}])[0].get("value", 0)
    return m


def main():
    q = {r["media_id"]: r for r in rest("GET", "ig_post_queue?select=variant,family,trial,media_id,posted_at,caption&status=eq.posted") if r.get("media_id")}
    ab = json.load(open(ROOT / "posts/caption_ab.json")) if (ROOT / "posts/caption_ab.json").exists() else {}
    manual = {}
    mf = ROOT / "posts/follows_manual.txt"
    if mf.exists():
        for l in mf.read_text().splitlines():
            p = l.split()
            if len(p) >= 2 and not l.startswith("#"): manual[p[0]] = int(p[1])
    now = int(time.time())
    fol = {}  # date (UTC end_time day) -> new followers that day
    for chunk in range(0, 30, 29):
        j = g("me/insights", metric="follower_count", period="day", since=now - (chunk + 29) * 86400, until=now - chunk * 86400)
        for d in j.get("data", []):
            for v in d["values"]: fol[v["end_time"][:10]] = v["value"]
    rows = []
    for m in media():
        r = q.get(m["id"], {})
        t = datetime.fromisoformat(m["timestamp"].replace("+0000", "+00:00"))
        var = r.get("variant") or ("main:" + (m.get("caption") or "")[:40].split("\n")[0])
        spec = ROOT / "specs" / f"{r.get('variant')}.json"
        sp = json.load(open(spec)) if r.get("variant") and spec.exists() else {}
        dur = sum(s.get("dur", 0) for s in sp.get("slides", [])) or None
        ins = insights(m["id"])
        v = ins.get("views", 0) or 0
        rows.append(dict(id=m["id"], variant=var, family=r.get("family") or "main(manual)", trial=bool(r.get("trial")),
                         posted=t.isoformat(), age_h=round((datetime.now(timezone.utc) - t).total_seconds() / 3600),
                         hour=t.astimezone(TZ).hour, dur=dur, song=sp.get("music"), cap=ab.get(r.get("variant"), "A" if r else "manual"),
                         study=any(s.get("sub") and " et al" in (s.get("sub") or "") for s in sp.get("slides", [])),
                         link=m.get("permalink"), views=v, reach=ins.get("reach", 0), saves=ins.get("saved", 0), shares=ins.get("shares", 0),
                         likes=ins.get("likes", 0), comments=ins.get("comments", 0), watch_s=round((ins.get("ig_reels_avg_watch_time") or 0) / 1000, 1),
                         val=round(1000 * (ins.get("saved", 0) + ins.get("shares", 0)) / max(v, 1), 1)))
        rows[-1]["watch_pct"] = round(100 * rows[-1]["watch_s"] / dur) if dur else None
    # follows: exact if Aleko told us, else that day's new followers split by views among that day's posts
    byday = collections.defaultdict(list)
    for r in rows: byday[(datetime.fromisoformat(r["posted"]) .astimezone(timezone.utc)).date().isoformat()].append(r)
    for day, rs in byday.items():
        nxt = (datetime.fromisoformat(day + "T00:00:00+00:00").date().toordinal() + 1)
        new = fol.get(datetime.fromordinal(nxt).date().isoformat(), 0) + fol.get(datetime.fromordinal(nxt + 1).date().isoformat(), 0)
        tv = sum(r["views"] for r in rs) or 1
        for r in rs: r["follows_est"] = round(new * r["views"] / tv, 1)
    for r in rows:
        k = manual.get(r["variant"]) if r["variant"] in manual else manual.get(r["id"])
        r["follows"] = k if k is not None else None
    json.dump(rows, open(ROOT / "posts/perf_data.json", "w"), indent=1)

    mat = [r for r in rows if r["age_h"] >= 36]
    L = [f"# Reel performance ({datetime.now(TZ):%a %b %d %I:%M%p} ET)", "",
         f"{len(rows)} reels tracked, {len(mat)} mature (36h+). Follows: exact where Aleko gave them (posts/follows_manual.txt), else estimated from daily new followers.", "",
         "| reel | type | age | views | watch % | saves+shares /1k | likes | follows |", "|---|---|---|---|---|---|---|---|"]
    for r in sorted(rows, key=lambda r: -r["views"]):
        f = f"**{r['follows']}**" if r["follows"] is not None else f"~{r['follows_est']}"
        L.append(f"| {r['variant'][:40]} | {'trial' if r['trial'] else 'MAIN'} | {r['age_h']}h | {r['views']} | {r['watch_pct'] if r['watch_pct'] is not None else '-'} | {r['val']} | {r['likes']} | {f} |")
    L += ["", "## What's working (mature reels; groups need 3+ reels to count)", ""]
    def comp(name, key):
        grp = collections.defaultdict(list)
        for r in mat: grp[key(r)].append(r)
        grp = {k: v for k, v in grp.items() if len(v) >= 3 and k is not None}
        if len(grp) < 2: return
        L.append(f"**{name}**: " + ", ".join(f"{k}: median {statistics.median(x['views'] for x in v):.0f} views, {statistics.median(x['val'] for x in v):.0f} val/1k (n={len(v)})"
                                            for k, v in sorted(grp.items(), key=lambda kv: -statistics.median(x['views'] for x in kv[1]))))
    comp("Trial vs main", lambda r: "trial" if r["trial"] else "main")
    comp("Reel topic", lambda r: r["family"])
    comp("Caption (A long / B one line)", lambda r: r["cap"] if r["trial"] else None)
    comp("Post hour ET", lambda r: r["hour"])
    comp("Length", lambda r: None if not r["dur"] else ("<20s" if r["dur"] < 20 else "20-30s" if r["dur"] <= 30 else ">30s"))
    comp("Study card", lambda r: "study" if r["study"] else "no study" if r["trial"] else None)
    comp("Song", lambda r: r["song"])
    if len(L) and not L[-1].startswith("**"): L.append("Not enough mature reels per group yet to compare.")
    (ROOT / "posts/perf_report.md").write_text("\n".join(L) + "\n")
    top = max(rows, key=lambda r: (r["follows"] or r["follows_est"] or 0)) if rows else None
    print(f"perf: {len(rows)} reels, {len(mat)} mature; most follows: {top['variant'] if top else '-'}")


if __name__ == "__main__":
    main()
