# Content Pipeline

The system that makes, checks, schedules and learns from the short-form videos on my Instagram health account (3,300+ followers, 1.9M views in 14 days, Nov 2026).

I built it with Claude Code. This repo is a cleaned-up copy of the core of it: no footage, music, keys or account data.

## What it does

1. **Renders reels** from a JSON spec: my tagged clips, text cards, cut-outs and music, cut to the beat (`tools/render.py`, `tools/beats.py`, `tools/cardlib.py`).
2. **Checks every reel before it can be queued.** `tools/preflight.py` and `tools/hard_rules.py` run the rules in `rules.json` and `CHECKLIST.md` (hook form, text overlap, repeated clips, language, topic spacing). `tools/queue_upload.py` refuses any reel without a passing check.
3. **Schedules and posts.** Reels go into a Supabase queue with a database trigger that caps posting at Instagram's daily limit. A `pg_cron` job and an edge function (`cloud/`) publish them through the Instagram API, so posting runs even when my laptop is off.
4. **Learns from results.** `tools/perf_analyze.py`, `tools/follows_tool.py` and `tools/trial_report.py` pull views, shares and follows per reel, so the next batch copies what gained followers.
5. **Turns my feedback into rules.** Every correction I give becomes a written rule in `rules.json` that the checks enforce from then on, instead of something I have to repeat.

## Layout

- `tools/` — rendering, QC, scheduling and analytics scripts (Python), plus small Swift helpers that use Apple's Vision framework for subject cut-outs, face boxes and OCR
- `cloud/` — Postgres schema, cron jobs and the Supabase edge functions that post and report
- `rules.json` — the machine-enforced rule list
- `CHECKLIST.md` — the per-reel checklist the QC step signs off on
