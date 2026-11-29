-- Market desk: optional user accounts (Supabase).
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
