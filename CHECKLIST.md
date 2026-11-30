> FIRST, for ANY reel (main or trial): read autopilot/RULES_FROM_REVIEWS.md and run `python3 tools/review_digest.py` (all of Aleko's notes from BOTH tabs). Everything he told either tab applies everywhere.

# REEL CHECKLIST — run for EVERY reel before it goes in any queue or folder (Aleko 19 Nov)
"have a list of all the rules and go through those rules for every single video ... check every box"
Machine part: `python3 tools/preflight.py <id>` (queue_upload blocks new uploads without a pass). Then WATCH out/<id>/strip.png and sign the boxes.

1. HOOK: 2 of every 3 reels use a PROVEN hook format (posts/HOOK_HISTORY.md WORKED list: "X is heart medicine", "N things normalized", "Why Spartans...", "Why you should always X"). 1 in 3 can experiment. Hook promises exactly what the whole reel delivers.
2. STORY ARC: hook -> context/tradition -> (the test) -> result -> why it works -> TAKEAWAY slide (what to do) -> face + CTA outro. A stranger can tell what the reel is about.
3. NOT EVERYTHING IS A STUDY: vary formats (photo list, tradition explainer, swaps, myth vs truth, how-to steps). Copy formats from creators that work.
4. ENOUGH TEXT: every info slide = 2 distinct paragraphs, enough that people pause to read.
5. DIAGRAMS: on most info slides, a SMALL cluster of 2-3 related stickers ABOVE the text (tools/fred_collage.py), styled like the r014 sun-heart collages (stickers/library/collages/r014_*.png). Never one big lone or unrelated picture. Skip a diagram rather than force a random one.
6. STUDIES: any slide about a study shows the real paper screenshot (stickers/library/studies/), below the text.
7. B-ROLL ALIGNS with the line on screen (olive oil line -> olive grove/mill/oil; skin -> sun on skin). Intro = him (ideally with the food). Ancestral look. Spread env clips (clips/ENV_BY_USE.txt).
8. ONE LANE per reel: don't mix still-photo slides with moving b-roll + studies. Photo-list reels are all photos (tools/photo_list_reel.py) with a "(pause to read)" hook.
9. All hard rules (tools/hard_rules.py): no I, never soften, no cities, titles ~0.3, banned songs/words, no stock drone, b-roll-is-the-video, no near-dupe clips, clip length.
10. OUTRO = him in the SUN (barely-used sun selfie). Coffee clips IMG_6497-6513 ONLY in coffee-related reels.
11. TITLES IN PLAIN WORDS a stranger understands ("kids who spend more time outside", not "outdoor kids"). Buzzwords that land are fine ("foot prisons").
12. EXPLAIN THE MECHANISM (why/how it works), then use the study as proof. Never just narrate a study.
13. HOOK STICKERS: multi-sticker esoteric/old-world clusters, never one realistic lone object. Check every clip's ORIENTATION in the strip (IMG_6350 renders upside down).
14. ANSWER YOUR OWN HOOK (Aleko: "you're literally just explaining a study instead of answering your own question, you do this a lot"): the first info slides directly answer the hook's question with the mechanism. Study = 1 proof slide max, after the answer. Structure: hook -> answer (mechanism) -> proof (1 study slide + screenshot) -> takeaway -> outro.
15. OUTRO CLIP fits the topic: him outdoors/in the sun or eating real food outside (sun selfies, backyard A2 yogurt clips). Never the coffee clips unless it's a coffee reel.
16. NOTHING IN THE TOP 20% of the screen, stickers included. With a hook sticker cluster, move the title down (anchor ~0.38) and put the cluster between 20% and the title.
17. BEAT SYNC every reel: render with mix_reel.py (cuts snap to bass hits, the drop lands on the hook cut). preflight checks cuts.json.
18. HOOK STICKER must relate to the title (no random tribesman on a gut-microbes hook). Build a real diagram cluster for the idea.
19. B-ROLL SETTING matches the topic: outdoors topics -> outdoor footage.
20. SAFE ZONE (HARD, NEVER): nothing in the top 15% or bottom 25% of the frame. Check the strip: every word and card sits between 15% and 75% height.
21. VOICE: no "folks" (say "people"); copy sounds ancestral, not folksy or corporate.

## Variants (Aleko 20 Nov, via REEL BOSS)
- A variant must change the ANGLE, never just paraphrase its siblings: a different hook premise, a different lead fact/study, and a different slide order/structure. Keep it ancestral and keep a real study card. (honey gel v1-v4 were all "maltodextrin -> Spain cave painting" paraphrases; v5 was rewritten as "why you should eat honey before a workout" with two gut doors, a honeyguide bird and Fortis 2025.)
- Winning formula (morning sun v4, 4.3k views at 9h): intro clip = Aleko in the sun (sun + headphones clips IMG_6351-6360, rotate them) + a great, well-placed diagram cluster on slide 0 (y ~0.31, max_h ~0.2, title anchor ~0.42 under it). Prefer this intro for upcoming variants.
- Pick a song whose drop is >= the hook length (beats.find_drop); songs with no drop (e.g. DfiEybuPhK2) can't pass the BEAT check.
- (Aleko 20 Nov) Trials are ONLY variations of ideas already on main (posted, approved or to approve). Some of them (not all; ~1 in 3 per family) carry a slightly DIFFERENT IDEA (new hook premise + new lead fact), so if one wins it can go to the main feed without repeating a post. Mark these with "angle": "<one line>" in the spec; the review site tags them purple "NEW ANGLE". The rest are re-cuts (new clips/song/order of the same idea).
23. RULES_FROM_REVIEWS.md: every rule in it checked on the strip before signing.
- Aleko 26 Nov: IMG_7130.MOV BANNED (backyard pull-up bar dead hang, long khaki/'yellow' shorts). Never use; clips.json folder=_rejected.
- 26 Nov (Aleko): ANY reel about a people or era (Inuit, Spartans, Hopi, Maasai, 1940s doctors, WP 1920s...) uses REAL footage of that group/time on those lines. His own clips only on hook/face beats + outro. ("the ones of me are so random")
- 26 Nov (Aleko): PREFER COLOR archive clips over black-and-white wherever both exist.
- 26 Nov (Aleko): ROTATE his clips. For own-clip beats pick least-recently-used first: python3 tools/me_clips.py --lru [keyword]. 309 of his clips never used (posts/UNDERUSED_CLIPS_1126.md), incl. bathroom ones.
- 26 Nov (Aleko) ZERO CONTEXT HARD RULE: assume every viewer has NO idea what the video is about. Hooks and slide text must NAME the subject (Inuit, 1940s doctors, Himalayan porters, Scottish strongmen). Never "their/they/them/these people/this" without a named subject on screen first. ("what lifting giant stones did for their health" is his example of horrible.)
- 26 Nov (Aleko): sync demo rejected ("the before is better"). NO beat_reveal. Keep one clip per text group as-is.
- 26 Nov (Aleko) THEN vs NOW: hook format "[X] [N] years ago vs now" (e.g. "School lunch 80 years ago vs now"). THEN side = real archive VIDEO (not stills). Final NOW clip usually modern footage of the same thing, rarely him. NOW side may use bleak photos (experiment, tag variants __nowphoto). Only use then/now when the reel actually shows a modern contrast; otherwise just describe the historical thing.
- 26 Nov rule 228 COHESION: body = ONE visual type (white-bg photos OR his b-roll OR archive film OR split). Study screenshots go as overlay cards on video slides.
- SKIPPED reels (then=claude): fix against ALL rules above (zero context, dramatic titles, real footage, color archive, one clip per text group, LRU clips, then/now format, cohesion).
- 26 Nov (Aleko, r921): in LIST reels the ancestral/nature items go FIRST (sun, outdoors, garden, farm, local dairy, raw/whole food, movement); institutional/logistical details last or cut.
- 26 Nov (Aleko): visually emotional topics (a tribe, people, an era, a place) = FULL-SCREEN real images/archive of it (not cards/insets). His b-roll/object b-roll is for mechanisms, studies, explanations.
- 26 Nov (Aleko) BATCH RULE: one QC checker agent per BATCH (all reels waiting for QC), never one per reel; builders take several reels each. Avoid spawning many small agents ("one per batch. we need to be doing things in batches more").
- 26 Nov (Aleko) REVIEW IN BATCHES: present reels to him as a whole batch, collect all notes, fix all in one pass, re-render, present the batch again. No single-reel trickle into 1 To approve. Before anything reaches him, check against EVERY past note (CHECKLIST.md, fail_lessons, preflight) so no note repeats.

## 229. HIS CLIPS NEVER NEXT TO OTHER VISUALS IN THE BODY (Aleko 26 Nov 17:45, HARD)
"combining my own b roll with other photos ... this should be a rule now". If ANY body slide uses a photo, archive film or stock clip,
NO body slide may use his clips (IMG_####.MOV / folder intro). His clips = hook + outro only. preflight MINE+OTHER hard-fails it.

## 230. SYNC = HIS DROP ON THE HOOK CUT, THEN A CUT EVERY 2 BARS (Aleko 26 Nov 18:20, HARD)
Demo C (r986): "c is good on the first beta drop thats PERFEECT". The drop is the second HE hears, stored in music/drops.json
(DfLQ-U1hL3q = 17.33s), and it lands exactly on the hook cut. Body cuts: "the second one is around 6 seconds ... it should be 2 [bars]"
= every 2 bars (8 beats) after the drop. Never 3 bars, and never onset/"kick" snapping that drifts. snare_phase stays off.

## 231. A SONG HE CALLED PERFECTLY SYNCED IS COPIED BY EVERY LATER REEL (Aleko 26 Nov 18:30, HARD)
"for the reels that i tell you the song is synced perfectly ... you need to remember to copy every next reel based on that".
music/synced_templates.json has, per song, his drop (lands ON the hook cut) and the cut step. tools/mix_reel.py applies it automatically.
When he praises a reel's sync, ADD that song to synced_templates.json right away (drop = music_start + hook cut; step = its cut spacing).
Current songs: DdnZ0Z-TSi0 (r903 pharma v4), DfLQ-U1hL3q (r986 demo C), DfNr0dOSyiI (r990 drop).

232. CAPTIONS: NO credit lines (Aleko 27 Nov). No "CC BY", "Photo credits", "Footage: ... Wikimedia", "Archive film: ..." paragraphs in any caption. Tag/credit a creator ONLY when our reel is basically an exact copy of their video. (12 captions stripped 27 Nov; backup posts/captions.json.bak_credits1127.)
233. AI-colorized archive photos are FINE (Aleko 27 Nov). Color still beats B&W when both exist.
234. REVIEW SITE = QC-PASSED ONLY (Aleko 27 Nov HARD): "only ever show the approved ones on the site, the ones that are still being checked should never be shown for review". tools/review_app.py qc_ok(): a reel shows only if THIS exact file (sha1) has a latest PASS in work/qc/verdicts.jsonl. Never put an unchecked file in "1 To approve"; never two copies of one reel there (no TRIAL_ + AI_ duplicates).

235. FACE WINDOWS = WARNING ONLY (Aleko 27 Nov 09:00 via BOSS: "the bad face windows you mentioned arent that bad. the other ones yes are problems"). Squint, head tilt, flushed skin, bottle over face never FAIL a reel. Real fails stay: MINE+OTHER, beat/sync, real footage, cohesion, text over face/off film.
236. REVIEW ORDER = SCORE ONLY, best first (Aleko 27 Nov). Every reel delivered to 1 To approve gets a score in autopilot/review_priority.json ([id, "#N of M · score X · reason"]); unscored = bottom, so score before delivering. top_first no longer jumps the queue on ?pri=1.
