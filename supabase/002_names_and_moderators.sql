-- Public display names, and moderators' own prices publish without review.
-- Run once in the Supabase SQL editor, after schema.sql and seed.sql.
begin;

create table public.profiles(
  user_id uuid primary key references auth.users(id) on delete cascade,
  display_name text not null check (char_length(display_name) between 2 and 30));
create unique index profiles_name on public.profiles(lower(display_name));
alter table public.profiles enable row level security;
revoke all on public.profiles from anon, authenticated;     -- reached only through the functions and view below

create function public.my_name() returns text
language sql stable security definer set search_path = '' as $$
  select display_name from public.profiles where user_id = auth.uid()
$$;

-- An empty name removes it. Returns {ok:true, name} or {ok:false, error:<i18n key>}.
create function public.set_name(p_name text)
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
  if regexp_replace(lower(v), '[\s._-]', '', 'g') = any (array['admin','administrator','moderator','statmania','ajkerbazar',
      'anonymous','contributor','আজকেরবাজার','অ্যাডমিন','মডারেটর','নামহীন','অবদানকারী']) then
    return json_build_object('ok', false, 'error', 'n_taken'); end if;
  begin
    insert into public.profiles(user_id, display_name) values (auth.uid(), v)
      on conflict (user_id) do update set display_name = excluded.display_name;
  exception when unique_violation then
    return json_build_object('ok', false, 'error', 'n_taken');
  end;
  return json_build_object('ok', true, 'name', v);
end $$;

revoke execute on function public.my_name(), public.set_name(text) from public, anon, authenticated;
grant execute on function public.my_name(), public.set_name(text) to authenticated;

-- Public price list gains the contributor's chosen name (never the email or user id).
create or replace view public.prices as
  select s.id, s.product_id, s.market_id, s.custom_market, s.district_id, s.region_id, s.price, s.unit, s.quantity,
         s.price_per_base, s.price_date, pr.display_name as contributor, s.user_id is null as anonymous
  from public.submissions s left join public.profiles pr on pr.user_id = s.user_id
  where s.status = 'verified';

create or replace function public.submit_price(
  p_product int, p_upazila int, p_market int, p_custom_market text,
  p_price double precision, p_quantity double precision, p_unit text, p_date date, p_note text)
returns json language plpgsql security definer set search_path = '' as $$
declare
  v_today date := (now() at time zone 'Asia/Dhaka')::date;
  v_uid uuid; v_who text; v_ip text; v_headers json;
  v_prod public.products; v_upz public.regions; v_conv public.unit_conversions;
  v_custom text := ''; v_ppb double precision; v_med double precision; v_n int;
  v_reasons text[] := '{}'; v_status text;
  v_market int := p_market; v_admin boolean := public.is_admin();
begin
  if p_price is null or p_quantity is null or p_product is null or p_upazila is null then
    return json_build_object('ok', false, 'error', 'e_fill'); end if;
  -- NaN sorts above every number in Postgres, so these bounds reject it too
  if not (p_price > 0 and p_price < 10000000 and p_quantity > 0 and p_quantity < 100000) then
    return json_build_object('ok', false, 'error', 'e_range'); end if;
  select * into v_prod from public.products where id = p_product;
  select * into v_upz from public.regions where id = p_upazila and type in ('upazila','city');
  select * into v_conv from public.unit_conversions where unit = p_unit;
  if v_prod.id is null or v_upz.id is null or v_conv.unit is null then
    return json_build_object('ok', false, 'error', 'e_unknown'); end if;
  if v_conv.base_unit <> v_prod.base_unit then
    return json_build_object('ok', false, 'error', 'e_unit'); end if;
  if p_market is not null then
    if not exists(select 1 from public.markets where id = p_market and region_id = p_upazila) then
      return json_build_object('ok', false, 'error', 'e_mk_upz'); end if;
  else
    v_custom := left(btrim(regexp_replace(coalesce(p_custom_market, ''), '\s+', ' ', 'g')), 80);
    if v_custom = '' then return json_build_object('ok', false, 'error', 'e_mk_none'); end if;
  end if;
  if p_date is null or p_date < v_today - 7 or p_date > v_today then
    return json_build_object('ok', false, 'error', 'e_date_rng'); end if;

  select id into v_uid from auth.users where id = auth.uid() and email_confirmed_at is not null;
  if v_uid is not null then
    v_who := v_uid::text;
  else
    v_headers := nullif(current_setting('request.headers', true), '')::json;
    v_ip := coalesce(v_headers->>'cf-connecting-ip', split_part(v_headers->>'x-forwarded-for', ',', 1), '');
    v_who := 'anon:' || left(md5(v_ip), 12);
    -- per-address and overall caps, so the review queue cannot be flooded without limit
    if (select count(*) from public.submissions where submitter = v_who and submitted_at > now() - interval '1 hour') >= 20
       or (select count(*) from public.submissions where user_id is null and status in ('pending','flagged')) >= 500 then
      return json_build_object('ok', false, 'error', 'e_limit'); end if;
    v_reasons := array_append(v_reasons, 'anon');
  end if;
  if p_market is null and not v_admin then v_reasons := array_append(v_reasons, 'newmkt'); end if;
  v_status := case when cardinality(v_reasons) = 0 then 'verified' else 'pending' end;

  v_ppb := p_price / p_quantity / v_conv.factor;
  select percentile_cont(0.5) within group (order by price_per_base), count(*) into v_med, v_n
    from public.submissions
    where product_id = p_product and district_id = v_upz.parent_id and price_date = p_date and status = 'verified';
  if not v_admin and v_n >= 3 and abs(v_ppb - v_med) / v_med > 0.40 then
    v_status := 'flagged';
    v_reasons := array_append(v_reasons, format('out|%s|%s|%s|%s%%', round(v_ppb::numeric), v_prod.base_unit,
      round(v_med::numeric), case when v_ppb > v_med then '+' else '' end || round(((v_ppb - v_med) / v_med * 100)::numeric)));
  end if;

  begin
    -- a moderator's typed market joins the list straight away
    if v_admin and v_market is null then
      select id into v_market from public.markets where region_id = p_upazila and lower(name_en) = lower(v_custom) limit 1;
      if v_market is null then
        insert into public.markets(name_en, region_id, district_id, type)
          values (v_custom, p_upazila, v_upz.parent_id, 'retail') returning id into v_market;
      end if;
      v_custom := '';
    end if;
    insert into public.submissions(product_id, market_id, custom_market, district_id, region_id, price, unit, quantity,
      price_per_base, submitter, user_id, note, price_date, status, flag_reason)
    values (p_product, v_market, v_custom, v_upz.parent_id, p_upazila, p_price, p_unit, p_quantity,
      v_ppb, v_who, v_uid, left(coalesce(p_note, ''), 200), p_date, v_status, array_to_string(v_reasons, ';'));
  exception when unique_violation then
    return json_build_object('ok', false, 'error', 'e_dup');
  end;
  return json_build_object('ok', true, 'status', v_status, 'reason', array_to_string(v_reasons, ';'),
    'ppb', v_ppb, 'base_unit', v_prod.base_unit);
end $$;

-- Publish what moderators had already submitted while logged in and is still waiting.
-- (Typed-market ones stay in the queue: use "Approve + add market".)
update public.submissions s set status = 'verified'
  from auth.users u join public.admins a on a.email = lower(u.email)
  where s.user_id = u.id and s.status in ('pending','flagged') and s.market_id is not null;
commit;
