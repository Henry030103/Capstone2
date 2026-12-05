-- StockInsight: optional user accounts (Supabase).
-- Run this ONCE in your Supabase project: Dashboard -> SQL Editor -> New query -> paste -> Run.
-- It creates one table and the rules that let each signed-in user see and change ONLY their own row.
-- Passwords are NOT stored here: Supabase Auth keeps a salted hash in its own protected schema.

create table if not exists public.user_settings (
  user_id     uuid primary key references auth.users (id) on delete cascade,
  watchlist   text[]      not null default '{}',
  preferences jsonb       not null default '{}'::jsonb,
  updated_at  timestamptz not null default now()
);

alter table public.user_settings enable row level security;

-- Re-running this file is safe: drop the rules first, then create them again.
drop policy if exists "own row: read"   on public.user_settings;
drop policy if exists "own row: insert" on public.user_settings;
drop policy if exists "own row: update" on public.user_settings;
drop policy if exists "own row: delete" on public.user_settings;

create policy "own row: read"   on public.user_settings
  for select to authenticated using (auth.uid() = user_id);

create policy "own row: insert" on public.user_settings
  for insert to authenticated with check (auth.uid() = user_id);

create policy "own row: update" on public.user_settings
  for update to authenticated using (auth.uid() = user_id) with check (auth.uid() = user_id);

create policy "own row: delete" on public.user_settings
  for delete to authenticated using (auth.uid() = user_id);

-- Visitors who are not signed in (the public "anon" role) get no access at all.
revoke all on public.user_settings from anon;
grant select, insert, update, delete on public.user_settings to authenticated;

-- Keep updated_at honest.
create or replace function public.touch_user_settings() returns trigger
language plpgsql as $$
begin
  new.updated_at = now();
  return new;
end $$;

drop trigger if exists user_settings_touch on public.user_settings;
create trigger user_settings_touch before update on public.user_settings
  for each row execute function public.touch_user_settings();


-- ---------------------------------------------------------------------------
-- My desk (added later): "what changed since your last visit", notes and alert rules,
-- and the "You vs the model" guesses. Safe to run again.
-- ---------------------------------------------------------------------------

alter table public.user_settings add column if not exists last_seen    jsonb       not null default '{}'::jsonb;
alter table public.user_settings add column if not exists last_seen_at timestamptz;

-- One private note and alert rules per user and stock.
create table if not exists public.user_stock_notes (
  user_id    uuid        not null references auth.users (id) on delete cascade,
  ticker     text        not null check (ticker ~ '^[A-Z0-9][A-Z0-9.-]{0,11}$'),
  note       text        not null default '' check (char_length(note) <= 500),
  rules      jsonb       not null default '{}'::jsonb,
  updated_at timestamptz not null default now(),
  primary key (user_id, ticker)
);

-- The user's own Up/Down guesses, scored later against the real outcome.
create table if not exists public.user_guesses (
  id              bigint generated always as identity primary key,
  user_id         uuid  not null references auth.users (id) on delete cascade,
  ticker          text  not null check (ticker ~ '^[A-Z0-9][A-Z0-9.-]{0,11}$'),
  input_date      date  not null,
  target_date     date  not null,
  guess           text  not null check (guess in ('Bullish', 'Bearish')),
  model_direction text  check (model_direction in ('Bullish', 'Bearish')),
  actual          text  check (actual in ('Bullish', 'Bearish', 'Unchanged')),
  created_at      timestamptz not null default now(),
  resolved_at     timestamptz,
  unique (user_id, ticker, target_date)
);

alter table public.user_stock_notes enable row level security;
alter table public.user_guesses     enable row level security;

drop policy if exists "own notes: all"   on public.user_stock_notes;
drop policy if exists "own guesses: all" on public.user_guesses;

create policy "own notes: all"   on public.user_stock_notes
  for all to authenticated using (auth.uid() = user_id) with check (auth.uid() = user_id);
create policy "own guesses: all" on public.user_guesses
  for all to authenticated using (auth.uid() = user_id) with check (auth.uid() = user_id);

revoke all on public.user_stock_notes from anon;
revoke all on public.user_guesses     from anon;
grant select, insert, update, delete on public.user_stock_notes to authenticated;
grant select, insert, update, delete on public.user_guesses     to authenticated;
