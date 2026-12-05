-- Any display name may be chosen: no reserved list. Names stay unique (ignoring case).
-- Run once in the Supabase SQL editor, after 003.
begin;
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
  begin
    insert into public.profiles(user_id, display_name) values (auth.uid(), v)
      on conflict (user_id) do update set display_name = excluded.display_name;
  exception when unique_violation then
    return json_build_object('ok', false, 'error', 'n_taken');
  end;
  return json_build_object('ok', true, 'name', v);
end $$;
commit;
