-- A logged-in user's own submission history, for the account page.
-- Run once in the Supabase SQL editor, after 002.
begin;
create function public.my_submissions()
returns table(id bigint, product_id int, market_id int, custom_market text, price double precision, unit text,
  quantity double precision, price_per_base double precision, price_date date, status text, flag_reason text)
language sql stable security definer set search_path = '' as $$
  select s.id, s.product_id, s.market_id, s.custom_market, s.price, s.unit, s.quantity, s.price_per_base,
         s.price_date, s.status, s.flag_reason
  from public.submissions s where s.user_id = auth.uid()
  order by s.price_date desc, s.id desc limit 200
$$;
revoke execute on function public.my_submissions() from public, anon, authenticated;
grant execute on function public.my_submissions() to authenticated;
commit;
