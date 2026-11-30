// Nightly trial-reel report to Aleko on Telegram (briefing bot). Runs in the cloud, Mac can be off.
// Saves a daily snapshot so every report compares against the day before.
import { createClient } from "npm:@supabase/supabase-js@2";
const IG_ID = "17841473874340681";
const API = "https://graph.instagram.com/v23.0";
const sb = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);
const fmt = (n: number) => n.toLocaleString("en-US");
const pct = (a: number, b: number) => (b ? `${a >= b ? "+" : ""}${Math.round((a - b) / b * 100)}%` : "n/a");
const nice = (v: string) => v.replace(/^r\d+b?_/, "").replace(/__v/, " v").replace(/_/g, " ");

Deno.serve(async (req) => {
  if (req.headers.get("x-cron-secret") !== Deno.env.get("CRON_SECRET")) return new Response("no", { status: 401 });
  const { data: cfg } = await sb.from("ig_config").select("value").eq("key", "access_token").single();
  const tok = cfg!.value;
  const me = await (await fetch(`${API}/${IG_ID}?fields=followers_count&access_token=${tok}`)).json();
  const followers = me.followers_count ?? 0;

  const { data: rows } = await sb.from("ig_post_queue").select("*").order("slot_at");
  const posted = (rows ?? []).filter((r) => r.status === "posted" && r.metrics);
  const per: Record<string, { views: number; saved: number; shares: number; likes: number }> = {};
  let views = 0, saves = 0, shares = 0, likes = 0;
  for (const r of posted) {
    const m = r.metrics;
    per[r.variant] = { views: m.views ?? 0, saved: m.saved ?? 0, shares: m.shares ?? 0, likes: m.likes ?? 0 };
    views += m.views ?? 0; saves += m.saved ?? 0; shares += m.shares ?? 0; likes += m.likes ?? 0;
  }
  const today = new Date(Date.now() - 5 * 3600e3).toISOString().slice(0, 10); // New York date
  const { data: prevRows } = await sb.from("ig_daily_snapshot").select("*").lt("day", today).order("day", { ascending: false }).limit(2);
  const prev = prevRows?.[0], prev2 = prevRows?.[1];
  await sb.from("ig_daily_snapshot").upsert({ day: today, followers, trial_views: views, trial_saves: saves, trial_shares: shares, trial_likes: likes, per });

  const L: string[] = [`📊 Trial reels, ${today}`];
  L.push(`Followers: ${fmt(followers)}${prev ? ` (${followers - prev.followers >= 0 ? "+" : ""}${followers - prev.followers} today)` : ""}`);
  if (prev) {
    const gained = views - prev.trial_views;
    const gainedPrev = prev2 ? prev.trial_views - prev2.trial_views : null;
    L.push(`Trial views today: ${fmt(gained)}${gainedPrev !== null ? ` (yesterday ${fmt(gainedPrev)}, ${pct(gained, gainedPrev)})` : ""}`);
    L.push(`Saves +${saves - prev.trial_saves}, shares +${shares - prev.trial_shares}, likes +${likes - prev.trial_likes}`);
  } else {
    L.push(`All trials so far: ${fmt(views)} views, ${saves} saves, ${shares} shares (day-over-day starts tomorrow)`);
  }
  const dayStart = new Date(`${today}T05:00:00Z`).getTime();
  const todays = posted.filter((r) => new Date(r.posted_at).getTime() >= dayStart);
  if (todays.length) {
    L.push("", "Posted today:");
    for (const r of todays) L.push(`• ${nice(r.variant)}: ${fmt(r.metrics.views ?? 0)} views, ${r.metrics.saved ?? 0} saves`);
  }
  const best = [...posted].sort((a, b) => (b.metrics.views ?? 0) - (a.metrics.views ?? 0)).slice(0, 3);
  if (best.length) {
    L.push("", "Top trials so far:");
    for (const r of best) L.push(`• ${nice(r.variant)}: ${fmt(r.metrics.views ?? 0)} views ${r.permalink ?? ""}`);
  }
  const failed = (rows ?? []).filter((r) => r.status === "failed" && new Date(r.slot_at).getTime() > Date.now() - 2 * 86400e3);
  const held = (rows ?? []).filter((r) => r.status === "held").length;
  const upcoming = (rows ?? []).filter((r) => r.status === "approved").length;
  L.push("", `Queue: ${upcoming} scheduled${held ? `, ${held} waiting for your OK` : ""}`);
  for (const r of failed) L.push(`⚠️ ${nice(r.variant)} failed to post: ${(r.error ?? "").slice(0, 120)}`);

  const t = await fetch(`https://api.telegram.org/bot${Deno.env.get("TG_TOKEN")}/sendMessage`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id: Deno.env.get("TG_CHAT"), text: L.join("\n"), disable_web_page_preview: true }),
  });
  return Response.json({ sent: t.ok, text: L });
});
