-- Names (and their variants) that only their owner may use.
-- Run once in the Supabase SQL editor, after 004, once your email is in public.admins.
begin;

-- "Stat Mania", "stat_mania", "STAT-MANIA." all give the same key
create function public.name_key(p text) returns text
language sql immutable set search_path = '' as $$
  select regexp_replace(lower(p), '[\s!-/:-@\[-`{-~\u200C\u200D]', '', 'g')
$$;

create table public.reserved_names(
  key text primary key,                                     -- as returned by name_key()
  owner_email text not null check (owner_email = lower(owner_email)));
alter table public.reserved_names enable row level security;
revoke all on public.reserved_names from anon, authenticated;
revoke execute on function public.name_key(text) from public, anon, authenticated;

-- Reserved for the moderator. Edit this list as you like.
insert into public.reserved_names(key, owner_email)
  select public.name_key(n), a.email
  from unnest(array['Stat Mania', 'Stat Mania BD', 'Stat Mania Official', 'Stat Mania Admin',
                    'স্ট্যাট ম্যানিয়া', 'স্ট্যাট মেনিয়া']) n
  cross join (select email from public.admins order by email limit 1) a
  on conflict (key) do nothing;

-- anyone else already using one loses it
delete from public.profiles p using public.reserved_names r, auth.users u
  where r.key = public.name_key(p.display_name) and u.id = p.user_id and r.owner_email <> lower(u.email);

create or replace function public.set_name(p_name text)
returns json language plpgsql security definer set search_path = '' as $$
declare v text := btrim(regexp_replace(coalesce(p_name, ''), '\s+', ' ', 'g'));
begin
  if not exists(select 1 from auth.users where id = auth.uid() and email_confirmed_at is not null) then
    raise exception 'not allowed' using errcode = '42501'; end if;
  if v = '' then
    delete from public.profiles where user_id = auth.uid();
    return json_build_object('ok', true, 'name', null);
  end if;
  -- no addresses, markup, control or invisible direction characters
  if char_length(v) < 2 or char_length(v) > 30 or v ~ '[@<>[:cntrl:]\u200B\u200E\u200F\u202A-\u202E\u2066-\u2069\uFEFF]' then
    return json_build_object('ok', false, 'error', 'n_bad'); end if;
  if exists(select 1 from public.reserved_names r join auth.users u on u.id = auth.uid()
            where r.key = public.name_key(v) and r.owner_email <> lower(u.email)) then
    return json_build_object('ok', false, 'error', 'n_taken');
  end if;
  begin
    insert into public.profiles(user_id, display_name) values (auth.uid(), v)
      on conflict (user_id) do update set display_name = excluded.display_name;
  exception when unique_violation then
    return json_build_object('ok', false, 'error', 'n_taken');
  end;
  return json_build_object('ok', true, 'name', v);
end $$;
commit;
