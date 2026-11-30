// Cloud poster for @alekokourtidis trial reels. Runs every 5 min from pg_cron, Mac can be off.
// Two phases so no single run waits on Instagram: (1) due + approved row -> create container from a
// public Storage URL; (2) later run sees container FINISHED -> publish, comment, delete file.
// Only rows with status 'approved' are ever posted (Aleko approves each weekly batch).
import { createClient } from "npm:@supabase/supabase-js@2";

const IG_ID = "17841473874340681"; // @alekokourtidis, aleko-content app (Instagram Login)
const API = "https://graph.instagram.com/v23.0";
const BUCKET = "ig-uploads";
const sb = createClient(Deno.env.get("SUPABASE_URL")!, Deno.env.get("SUPABASE_SERVICE_ROLE_KEY")!);

async function ig(method: string, path: string, params: Record<string, string>) {
  const url = new URL(`${API}/${path}`);
  const init: RequestInit = { method };
  if (method === "GET") Object.entries(params).forEach(([k, v]) => url.searchParams.set(k, v));
  else init.body = new URLSearchParams(params);
  const r = await fetch(url, init);
  const j = await r.json();
  if (j.error) throw new Error(JSON.stringify(j.error).slice(0, 400));
  return j;
}

async function token() {
  const { data } = await sb.from("ig_config").select("value,updated_at").eq("key", "access_token").single();
  let tok = data!.value as string;
  // keep the 60-day token alive even if the Mac cron never runs
  if (Date.now() - new Date(data!.updated_at).getTime() > 3 * 86400e3) {
    try {
      const r = await ig("GET", "refresh_access_token", { grant_type: "ig_refresh_token", access_token: tok });
      if (r.access_token) {
        tok = r.access_token;
        await sb.from("ig_config").update({ value: tok, updated_at: new Date().toISOString() }).eq("key", "access_token");
      }
    } catch (_) { /* old token still valid */ }
  }
  return tok;
}

Deno.serve(async (req) => {
  if (req.headers.get("x-cron-secret") !== Deno.env.get("CRON_SECRET")) return new Response("no", { status: 401 });
  const log: string[] = [];
  const tok = await token();

  // phase 0: refresh stats of trials posted in the last 14 days, at most once an hour each
  const since = new Date(Date.now() - 14 * 86400e3).toISOString();
  const stale = new Date(Date.now() - 3600e3).toISOString();
  const { data: track } = await sb.from("ig_post_queue").select("id,media_id,metrics_at").eq("status", "posted")
    .gte("posted_at", since).or(`metrics_at.is.null,metrics_at.lt.${stale}`).limit(10);
  for (const row of track ?? []) {
    try {
      const m: Record<string, number> = {};
      for (const set of ["views,reach,shares,saved,likes,comments", "ig_reels_avg_watch_time"]) {
        const r = await ig("GET", `${row.media_id}/insights`, { metric: set, access_token: tok });
        for (const d of r.data) m[d.name] = d.values?.[0]?.value ?? d.total_value?.value ?? 0;
      }
      await sb.from("ig_post_queue").update({ metrics: m, metrics_at: new Date().toISOString() }).eq("id", row.id);
    } catch (e) { log.push(`metrics ${row.id} ${e}`); }
  }

  // phase 2: finish anything processing
  const { data: proc } = await sb.from("ig_post_queue").select("*").eq("status", "processing");
  for (const row of proc ?? []) {
    try {
      const st = await ig("GET", row.container_id, { fields: "status_code,status", access_token: tok });
      if (st.status_code === "FINISHED") {
        const pub = await ig("POST", `${IG_ID}/media_publish`, { creation_id: row.container_id, access_token: tok });
        const upd: Record<string, unknown> = { status: "posted", media_id: pub.id, posted_at: new Date().toISOString() };
        try { upd.permalink = (await ig("GET", pub.id, { fields: "permalink", access_token: tok })).permalink; } catch (_) {}
        if (row.comment) {
          try { await ig("POST", `${pub.id}/comments`, { message: row.comment, access_token: tok }); }
          catch (e) { upd.error = "comment failed: " + e; }
        }
        await sb.storage.from(BUCKET).remove([row.storage_path]);
        await sb.from("ig_post_queue").update(upd).eq("id", row.id);
        log.push(`posted ${row.id} ${pub.id}`);
      } else if (st.status_code === "ERROR" || st.status_code === "EXPIRED" || row.attempts > 30) {
        await sb.from("ig_post_queue").update({ status: "failed", error: JSON.stringify(st) }).eq("id", row.id);
        log.push(`failed ${row.id}`);
      } else {
        await sb.from("ig_post_queue").update({ attempts: row.attempts + 1 }).eq("id", row.id);
        log.push(`waiting ${row.id} ${st.status_code}`);
      }
    } catch (e) {
      await sb.from("ig_post_queue").update({ status: "failed", error: String(e) }).eq("id", row.id);
      log.push(`error ${row.id} ${e}`);
    }
  }
  if ((proc ?? []).length) return Response.json(log);

  // phase 1: start the next due post (one at a time)
  const { data: due } = await sb.from("ig_post_queue").select("*").eq("status", "approved")
    .lte("slot_at", new Date().toISOString()).order("slot_at").limit(1);
  for (const row of due ?? []) {
    try {
      const url = sb.storage.from(BUCKET).getPublicUrl(row.storage_path).data.publicUrl;
      const p: Record<string, string> = { media_type: "REELS", video_url: url, caption: row.caption, share_to_feed: "true", access_token: tok };
      if (row.trial) p.trial_params = JSON.stringify({ graduation_strategy: "MANUAL" });
      const c = await ig("POST", `${IG_ID}/media`, p);
      await sb.from("ig_post_queue").update({ status: "processing", container_id: c.id, attempts: 0 }).eq("id", row.id);
      log.push(`started ${row.id} ${c.id}`);
    } catch (e) {
      await sb.from("ig_post_queue").update({ status: "failed", error: String(e) }).eq("id", row.id);
      log.push(`error ${row.id} ${e}`);
    }
  }
  return Response.json(log.length ? log : ["nothing due"]);
});
