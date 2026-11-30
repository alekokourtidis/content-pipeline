create extension if not exists pg_cron;
create extension if not exists pg_net;
create table if not exists public.ig_post_queue (
  id bigserial primary key,
  slot_at timestamptz not null,
  storage_path text not null,
  family text, variant text,
  caption text not null default '',
  comment text,
  trial boolean not null default true,
  status text not null default 'approved',  -- approved | processing | posted | failed | held
  container_id text, media_id text, permalink text, error text,
  attempts int not null default 0,
  created_at timestamptz default now(), posted_at timestamptz
);
alter table public.ig_post_queue enable row level security;  -- service role only
create index if not exists ig_post_queue_due on public.ig_post_queue (status, slot_at);
