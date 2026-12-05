-- A user's own locality, as deep as they like: division, district, upazila, then bazar. Private.
-- It only pre-fills the submit form; prices can still be submitted for any bazar.
-- Run once in the Supabase SQL editor, after 005.
begin;
create table public.localities(
  user_id uuid primary key references auth.users(id) on delete cascade,
  region_id int not null references public.regions(id),     -- division, district or upazila
  market_id int references public.markets(id) on delete set null,
  custom_market text not null default '');                  -- a bazar that isn't listed
alter table public.localities enable row level security;
revoke all on public.localities from anon, authenticated;

create function public.my_locality()
returns json language sql stable security definer set search_path = '' as $$
  select json_build_object('region_id', region_id, 'market_id', market_id, 'custom_market', custom_market)
  from public.localities where user_id = auth.uid()
$$;

-- A null region removes it. A bazar (listed or typed) is only kept under an upazila.
create function public.set_locality(p_region int, p_market int, p_custom_market text)
returns void language plpgsql security definer set search_path = '' as $$
declare v_type text; v_market int; v_custom text := '';
begin
  if not exists(select 1 from auth.users where id = auth.uid() and email_confirmed_at is not null) then
    raise exception 'not allowed' using errcode = '42501'; end if;
  if p_region is null then
    delete from public.localities where user_id = auth.uid();
    return;
  end if;
  select type into v_type from public.regions where id = p_region;
  if v_type is null then raise exception 'e_unknown'; end if;
  if v_type in ('upazila','city') then
    if p_market is not null then
      select id into v_market from public.markets where id = p_market and region_id = p_region;
      if v_market is null then raise exception 'e_mk_upz'; end if;
    else
      v_custom := left(btrim(regexp_replace(coalesce(p_custom_market, ''), '\s+', ' ', 'g')), 80);
    end if;
  end if;
  insert into public.localities values (auth.uid(), p_region, v_market, v_custom)
    on conflict (user_id) do update set region_id = excluded.region_id, market_id = excluded.market_id,
      custom_market = excluded.custom_market;
end $$;

revoke execute on function public.my_locality(), public.set_locality(int, int, text) from public, anon, authenticated;
grant execute on function public.my_locality(), public.set_locality(int, int, text) to authenticated;
commit;
