#!/usr/bin/env python3
"""FOLLOWS PER REEL (Aleko 20 Nov: "we can finally see the followers ... do this every day").
The IG API refuses per-reel follows for reels, so the daily autopilot reads them from Instagram web insights in his
logged-in Chrome (autopilot/FOLLOWS_CHECK.md). This tool does the non-browser parts:
  python3 tools/follows_tool.py list [days]   -> posts/follows_todo.json: [{pk, url, sc, id, posted}] for reels posted in the last N days (default 21)
  python3 tools/follows_tool.py merge FILE    -> merges browser readings [{pk, views, follows, saves, shares}] into
                                                 posts/follows_per_reel.json (latest + daily history) and rewrites posts/follows_report.md
pk = the reel shortcode base64-decoded (alphabet A-Z a-z 0-9 - _); insights page = https://www.instagram.com/insights/media/<pk>/
"""
import json, sys, importlib.util, urllib.request, urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "posts" / "follows_per_reel.json"
REPORT = ROOT / "posts" / "follows_report.md"
A = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
sys.path.insert(0, str(ROOT / "tools"))


def pk(sc):
    n = 0
    for ch in sc[:11]: n = n * 64 + A.index(ch)
    return str(n)


def token():
    p = Path.home() / "aleko-content-buckets/scripts/ig_daily.py"
    s = importlib.util.spec_from_file_location("igd", p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    return m.sb("ig_config?key=eq.access_token&select=value")[0]["value"]


def queue_ids():
    from queue_upload import rest
    return {r["permalink"].rstrip("/").split("/")[-1]: r for r in rest("GET", "ig_post_queue?select=variant,trial,permalink&status=eq.posted&permalink=not.is.null")}


def do_list(days=21):
    since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()[:16]
    url = "https://graph.instagram.com/v21.0/me/media?" + urllib.parse.urlencode(
        {"fields": "id,caption,timestamp,permalink,media_product_type", "limit": 100, "access_token": token()})
    q = queue_ids(); out = []
    while url:
        r = json.load(urllib.request.urlopen(url, timeout=30))
        for x in r["data"]:
            if x["timestamp"][:16] < since: url = None; break
            if x.get("media_product_type") != "REELS": continue
            sc = x["permalink"].rstrip("/").split("/")[-1]; row = q.get(sc, {})
            out.append({"mid": x["id"], "pk": pk(sc), "url": f"https://www.instagram.com/insights/media/{pk(sc)}/", "sc": sc,
                        "id": row.get("variant") or "manual: " + (x.get("caption") or "")[:45].replace("\n", " "),
                        "trial": row.get("trial"), "posted": x["timestamp"][:16]})
        else:
            url = r.get("paging", {}).get("next")
    json.dump(out, open(ROOT / "posts" / "follows_todo.json", "w"), indent=1)
    print(f"{len(out)} reels -> posts/follows_todo.json")


def enrich(db):
    """API signals the web page lacks (Aleko 20 Nov: "contrast the follows to skip rates and other insights")."""
    import subprocess
    tok = token()
    for k, e in db.items():
        if not e.get("mid"): continue
        m = {}
        for met in ("reels_skip_rate", "ig_reels_avg_watch_time", "reach", "total_interactions"):
            try:
                r = json.load(urllib.request.urlopen(f"https://graph.instagram.com/v21.0/{e['mid']}/insights?" + urllib.parse.urlencode({"metric": met, "access_token": tok}), timeout=30))
                m[met] = r["data"][0]["values"][0]["value"]
            except Exception: pass
        e["skip_rate"] = m.get("reels_skip_rate"); e["avg_watch_s"] = round(m["ig_reels_avg_watch_time"] / 1000, 1) if m.get("ig_reels_avg_watch_time") else None
        e["reach"] = m.get("reach")
        vid = ROOT / "out" / k / "preview.mp4"
        if vid.exists() and not e.get("length_s"):
            try: e["length_s"] = round(float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(vid)], capture_output=True, text=True).stdout.strip()), 1)
            except Exception: pass
        if e.get("length_s") and e.get("avg_watch_s"): e["watch_pct"] = round(min(e["avg_watch_s"] / e["length_s"], 3) * 100)
        if e.get("views"):
            e["saves_1k"] = round((e.get("saves") or 0) / e["views"] * 1000, 1); e["shares_1k"] = round((e.get("shares") or 0) / e["views"] * 1000, 1)


def signals(db):
    """which signal predicts follows per 1k views? Spearman rank correlation across reels with 1k+ views."""
    rows = [e for e in db.values() if (e.get("views") or 0) >= 1000 and e.get("f_per_1k") is not None]
    def rank(xs):
        o = sorted(range(len(xs)), key=lambda i: xs[i]); r = [0] * len(xs)
        for j, i in enumerate(o): r[i] = j
        return r
    out = []
    for sig in ("skip_rate", "avg_watch_s", "watch_pct", "saves_1k", "shares_1k", "views"):
        pr = [(e[sig], e["f_per_1k"]) for e in rows if e.get(sig) is not None]
        if len(pr) < 6: continue
        a, b = rank([x for x, _ in pr]), rank([y for _, y in pr]); n = len(pr)
        rho = 1 - 6 * sum((x - y) ** 2 for x, y in zip(a, b)) / (n * (n * n - 1))
        out.append((sig, round(rho, 2), n))
    return out


def num(v):
    if v in (None, ""): return None
    v = str(v).replace(",", "")
    mult = 1000 if v.endswith("K") else 1_000_000 if v.endswith("M") else 1
    return int(float(v.rstrip("KM")) * mult)


def do_merge(path):
    todo = {t["pk"]: t for t in json.load(open(ROOT / "posts" / "follows_todo.json"))}
    db = json.load(open(DB)) if DB.exists() else {}
    if isinstance(db, list): db = {}  # first version was a flat list
    today = datetime.now().strftime("%Y-%m-%d")
    for r in json.load(open(path)):
        t = todo.get(str(r["pk"]), {"id": str(r["pk"]), "posted": "", "sc": "", "trial": None})
        v, f = num(r.get("views")), num(r.get("follows"))
        if v is None: continue  # page didn't load; keep yesterday's
        e = db.setdefault(t["id"], {"posted": t["posted"], "url": f"https://www.instagram.com/reel/{t['sc']}/", "trial": t["trial"], "history": {}})
        if e.get("follows_app") is not None and (f or 0) < e["follows_app"]: f = e["follows_app"]  # app numbers from Aleko win; web lags
        e.update(views=v, follows=f, saves=num(r.get("saves")), shares=num(r.get("shares")),
                 f_per_1k=round(f / v * 1000, 2) if (f is not None and v) else None, read_at=today)
        e["history"][today] = [v, f]
        if t.get("mid"): e["mid"] = t["mid"]
    enrich(db)
    json.dump(db, open(DB, "w"), indent=1)
    report(db)


SUN_INTROS = {f"IMG_{n}.MOV" for n in list(range(6351, 6361)) + list(range(5980, 5994)) + [6368, 6369]}
TOPICS = {"ancient/warrior": r"spartan|greek|roman|ancient|warrior|athlete|hippocrates|egypt",
          "sun/light": r"sun|light|cortisol|circadian|morning|dark", "food": r"honey|milk|olive|yogurt|jam|steak|coffee|ice cream|food",
          "toxins/home": r"nontoxic|plastic|bathroom|bedroom|label|seed oil|swap", "list": r"normal|things|never buy|signs"}


def traits(rid):
    """features of a reel from its spec, so the report can learn what converts (Aleko 20 Nov: intro clip + diagram + topic)"""
    import re
    sp = ROOT / "specs" / f"{rid}.json"
    if not sp.exists(): return {}
    s = json.load(open(sp)); G = s.get("segs") or s.get("slides") or []
    h = s["hook"] if isinstance(s.get("hook"), dict) else (G[0] if G else {})
    clip = str(h.get("clip", "")); title = (h.get("title") or "").lower()
    t = {"intro": "sun selfie" if clip in SUN_INTROS else "other",
         "hook_diagram": "yes" if (h.get("cards") or h.get("stickers")) else "no",
         "format": "list" if "items" in s or s.get("format") == "photo_list" else "talking" if "takes" in s else "slides",
         "topic": next((k for k, rx in TOPICS.items() if re.search(rx, rid + " " + title)), "other")}
    try: t["proof"] = json.load(open(ROOT / "posts" / "proof_style.json")).get(rid, "on_screen?")
    except Exception: pass
    return t


def report(db):
    rows = sorted(db.items(), key=lambda kv: (-(kv[1].get("follows") or 0), -(kv[1].get("f_per_1k") or 0)))
    L = [f"# Follows per reel (Instagram web insights), updated {datetime.now():%Y-%m-%d %H:%M}",
         "follows / views / follows per 1k views / saves / shares. 'no follows line' = IG hid the Follows row (usually 0 or still counting).", ""]
    for k, e in rows:
        f = e.get("follows")
        L.append(f"- {f if f is not None else '?':>3} follows | {e.get('views', 0):>6} views | {e.get('f_per_1k') if e.get('f_per_1k') is not None else '-':>5}/1k | "
                 f"{e.get('saves') or 0} sv {e.get('shares') or 0} sh | {e.get('posted', '')[:10]} | {'trial' if e.get('trial') else 'main' if e.get('trial') is False else 'manual'} | {k}")
    # LEARN: follows per 1k views by trait (only reels >= 2 days old with a spec)
    from collections import defaultdict
    cut = (datetime.now(timezone.utc) - timedelta(hours=20)).strftime("%Y-%m-%dT%H:%M")  # most of a reel's follows land in its first day
    agg = defaultdict(lambda: [0, 0, 0])
    for k, e in db.items():
        if not e.get("views") or e.get("follows") is None or e.get("posted", "9") > cut: continue
        for tk, tv in traits(k).items():
            a = agg[(tk, tv)]; a[0] += e["follows"]; a[1] += e["views"]; a[2] += 1
    if agg:
        L += ["", "## What converts, by trait (reels 20h+ old; follows per 1k views, n = reels)"]
        for (tk, tv), (f, v, n) in sorted(agg.items(), key=lambda kv: (kv[0][0], -kv[1][0] / max(kv[1][1], 1))):
            L.append(f"- {tk:12} {tv:12} {f / v * 1000:5.2f}/1k  ({f} follows / {v} views, n={n})")
    # Aleko 20 Nov goal: 10k followers by Dec 31 (996 on Nov 20). Checkpoints on the 10k path vs the current-pace path.
    try:
        fc = json.load(urllib.request.urlopen("https://graph.instagram.com/v21.0/me?fields=followers_count&access_token=" + token(), timeout=30))["followers_count"]
        L += ["", f"## 10k goal check: {fc} followers today ({datetime.now():%b %d})",
              "- 10k path: Dec 1 ~1,650 | Dec 15 ~3,600 | Dec 31 10,000 (needs pace growing ~7%/day; 2-3 big hits)",
              "- current-pace path: Dec 1 ~1,400 | Dec 15 ~1,900 | Dec 31 ~2,500"]
    except Exception: pass
    sg = signals(db)
    if sg:
        L += ["", "## Which signal predicts follows? (Spearman rho vs follows per 1k views; +1 = moves together, -1 = opposite)"]
        L += [f"- {sig:12} rho {rho:+.2f}  (n={n})" for sig, rho, n in sorted(sg, key=lambda x: -abs(x[1]))]
        L += ["", "| reel | follows | /1k | skip % | avg watch s | watch % | saves/1k | shares/1k |", "|---|---|---|---|---|---|---|---|"]
        for k, e in sorted(db.items(), key=lambda kv: -(kv[1].get("f_per_1k") or 0)):
            if (e.get("views") or 0) >= 1000:
                L.append(f"| {k[:40]} | {e.get('follows')} | {e.get('f_per_1k')} | {e.get('skip_rate')} | {e.get('avg_watch_s')} | {e.get('watch_pct')} | {e.get('saves_1k')} | {e.get('shares_1k')} |")
    open(REPORT, "w").write("\n".join(L) + "\n")
    print("\n".join(L[:25]))


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "list"
    if cmd == "list": do_list(int(sys.argv[2]) if len(sys.argv) > 2 else 21)
    elif cmd == "merge": do_merge(sys.argv[2])
    elif cmd == "report": report(json.load(open(DB)))
