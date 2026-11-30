select cron.unschedule('ig-poster') where exists (select 1 from cron.job where jobname='ig-poster');
select cron.schedule('ig-poster', '*/5 * * * *', $$
  select net.http_post(
    url := 'https://YOUR_PROJECT_REF.supabase.co/functions/v1/ig-poster',
    headers := '{"x-cron-secret": "54ccf34b6b4e02c931cc25990dcd3bb887a8d858ad652cbf", "Content-Type": "application/json"}'::jsonb,
    body := '{}'::jsonb, timeout_milliseconds := 60000);
$$);
