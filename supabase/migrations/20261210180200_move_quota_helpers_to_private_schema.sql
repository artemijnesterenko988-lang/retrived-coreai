create schema if not exists private;
revoke all on schema private from public, anon;
grant usage on schema private to authenticated, service_role;

create or replace function private.consume_request_for_user(p_user_id uuid, p_requested_tokens integer)
returns json language plpgsql security definer set search_path = ''
as $function$
declare
  v_plan public.plans%rowtype;
  v_period date := date_trunc('month', now())::date;
  v_window timestamptz := date_trunc('minute', now());
  v_used integer;
  v_rate_count integer;
begin
  if p_user_id is null then raise exception 'Нужна авторизация'; end if;
  select pl.* into v_plan from public.profiles pr join public.plans pl on pl.id = pr.plan where pr.id = p_user_id;
  if not found then raise exception 'Профиль не найден'; end if;
  if p_requested_tokens is null or p_requested_tokens < 1 or p_requested_tokens > v_plan.max_tokens_per_request then
    return json_build_object('allowed', false, 'reason', 'token_limit', 'plan', v_plan.id);
  end if;
  insert into public.usage_records (user_id, period, requests) values (p_user_id, v_period, 0)
  on conflict (user_id, period) do nothing;
  select requests into v_used from public.usage_records where user_id = p_user_id and period = v_period for update;
  if v_used >= v_plan.requests_per_month then return json_build_object('allowed', false, 'reason', 'monthly_limit', 'plan', v_plan.id); end if;
  insert into public.api_rate_limits (user_id, window_start, request_count) values (p_user_id, v_window, 1)
  on conflict (user_id) do update set window_start = excluded.window_start,
    request_count = case when public.api_rate_limits.window_start = excluded.window_start then public.api_rate_limits.request_count + 1 else 1 end
  returning request_count into v_rate_count;
  if v_rate_count > v_plan.rate_limit_per_minute then return json_build_object('allowed', false, 'reason', 'rate_limit', 'plan', v_plan.id); end if;
  update public.usage_records set requests = requests + 1, tokens = tokens + p_requested_tokens
  where user_id = p_user_id and period = v_period;
  return json_build_object('allowed', true, 'plan', v_plan.id, 'max_context_messages', v_plan.max_context_messages,
    'remaining', v_plan.requests_per_month - v_used - 1);
end;
$function$;

create or replace function private.consume_request_for_authenticated(p_requested_tokens integer)
returns json language plpgsql security definer set search_path = ''
as $function$
begin return private.consume_request_for_user(auth.uid(), p_requested_tokens); end;
$function$;

revoke all on function private.consume_request_for_user(uuid, integer) from public, anon, authenticated, service_role;
revoke all on function private.consume_request_for_authenticated(integer) from public, anon;
grant execute on function private.consume_request_for_authenticated(integer) to authenticated;

create or replace function public.consume_request(p_requested_tokens integer)
returns json language sql security invoker set search_path = ''
as $function$
  select private.consume_request_for_authenticated(p_requested_tokens);
$function$;

create or replace function public.consume_api_key_request(p_user_id uuid, p_requested_tokens integer)
returns json language plpgsql security definer set search_path = ''
as $function$
begin
  if coalesce(auth.role(), '') <> 'service_role' then raise exception 'Недостаточно прав'; end if;
  return private.consume_request_for_user(p_user_id, p_requested_tokens);
end;
$function$;

revoke all on function public.consume_request(integer) from public, anon;
grant execute on function public.consume_request(integer) to authenticated;
revoke all on function public.consume_api_key_request(uuid, integer) from public, anon, authenticated;
grant execute on function public.consume_api_key_request(uuid, integer) to service_role;
drop function if exists public.consume_request_for_user(uuid, integer);