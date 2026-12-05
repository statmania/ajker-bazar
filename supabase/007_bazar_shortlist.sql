-- A user's shortlist of bazars for quick selection on the submit form. Private, at most 10.
-- Run once in the Supabase SQL editor, after 006.
begin;
create table public.saved_bazars(
  id bigint generated always as identity primary key,
  user_id uuid not null references auth.users(id) on delete cascade,
  upazila_id int not null references public.regions(id),
  market_id int references public.markets(id) on delete cascade,
  custom_market text not null default '',                  -- a bazar that isn't listed
  check (market_id is not null or custom_market <> ''));
create unique index saved_bazars_once on public.saved_bazars(user_id, upazila_id, coalesce(market_id, 0), lower(custom_market));
alter table public.saved_bazars enable row level security;
revoke all on public.saved_bazars from anon, authenticated;

create function public.my_bazars()
returns table(id bigint, upazila_id int, market_id int, custom_market text)
language sql stable security definer set search_path = '' as $$
  select b.id, b.upazila_id, b.market_id, b.custom_market from public.saved_bazars b
  where b.user_id = auth.uid() order by b.id
$$;

create function public.add_bazar(p_upazila int, p_market int, p_custom_market text)
returns void language plpgsql security definer set search_path = '' as $$
declare v_custom text := '';
begin
  if not exists(select 1 from auth.users where id = auth.uid() and email_confirmed_at is not null) then
    raise exception 'not allowed' using errcode = '42501'; end if;
  if not exists(select 1 from public.regions where id = p_upazila and type in ('upazila','city')) then
    raise exception 'e_mk_none'; end if;
  if p_market is not null then
    if not exists(select 1 from public.markets where id = p_market and region_id = p_upazila) then
      raise exception 'e_mk_upz'; end if;
  else
    v_custom := left(btrim(regexp_replace(coalesce(p_custom_market, ''), '\s+', ' ', 'g')), 80);
    if v_custom = '' then raise exception 'e_mk_none'; end if;
  end if;
  if (select count(*) from public.saved_bazars where user_id = auth.uid()) >= 10 then
    raise exception 'b_full'; end if;
  insert into public.saved_bazars(user_id, upazila_id, market_id, custom_market)
    values (auth.uid(), p_upazila, p_market, v_custom) on conflict do nothing;
end $$;

create function public.remove_bazar(p_id bigint)
returns void language sql security definer set search_path = '' as $$
  delete from public.saved_bazars where id = p_id and user_id = auth.uid()
$$;

revoke execute on function public.my_bazars(), public.add_bazar(int, int, text), public.remove_bazar(bigint)
  from public, anon, authenticated;
grant execute on function public.my_bazars(), public.add_bazar(int, int, text), public.remove_bazar(bigint) to authenticated;
commit;
