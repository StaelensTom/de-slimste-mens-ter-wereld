-- Supabase is the single source of truth for questions and media.
-- Safe to apply while the old app version is still running: it only adds
-- functions and removes things the app never used through the anon key.

-- 1. Lock the tables down. The app talks to Supabase with the secret
--    (service role) key, which bypasses RLS. These "allow everything"
--    policies applied to every role, so anyone holding the public anon key
--    could read, change or delete all questions.
drop policy if exists "Enable all access for service role" on public.question_sets;
drop policy if exists "Enable all access for service role" on public.questions;

-- 2. media_files was never filled (media are tracked by Storage itself).
drop table if exists public.media_files;

-- 3. Only known rounds can be stored.
alter table public.questions
  drop constraint if exists questions_round_type_check,
  add constraint questions_round_type_check check (round_type in
    ('3-6-9', 'Open deur', 'Puzzel', 'Galerij', 'Collectief geheugen', 'Finale'));
alter table public.questions alter column question_set_id set not null;

-- 4. Replace one round in a single transaction.
--    Returns the round's new version (a timestamp). When p_check_version is
--    true and the round changed since p_expected_version, nothing is written
--    and the call fails with HTTP 409 (PostgREST maps SQLSTATE PT409).
create or replace function public.save_round(
  p_set text,
  p_round text,
  p_questions jsonb,
  p_expected_version timestamptz default null,
  p_check_version boolean default false
) returns timestamptz
language plpgsql
security definer
set search_path = public
as $$
declare
  v_set_id uuid;
  v_current timestamptz;
  v_now timestamptz := now();  -- same value the updated_at triggers use
begin
  if jsonb_typeof(p_questions) is distinct from 'array' then
    raise exception 'questions must be a JSON array' using errcode = '22023';
  end if;

  if p_round not in ('3-6-9', 'Open deur', 'Puzzel', 'Galerij', 'Collectief geheugen', 'Finale') then
    raise exception 'Unknown round "%"', p_round using errcode = '22023';
  end if;

  select id into v_set_id from question_sets where name = p_set for update;
  if v_set_id is null then
    raise exception 'Question set "%" does not exist', p_set using errcode = 'PT404';
  end if;

  if p_check_version then
    select max(updated_at) into v_current
      from questions where question_set_id = v_set_id and round_type = p_round;
    if v_current is distinct from p_expected_version then
      raise exception 'Round "%" of "%" was changed by someone else', p_round, p_set
        using errcode = 'PT409';
    end if;
  end if;

  delete from questions where question_set_id = v_set_id and round_type = p_round;

  insert into questions (question_set_id, round_type, position, data, created_at, updated_at)
  select v_set_id, p_round, (q.ord - 1)::int, q.value, v_now, v_now
    from jsonb_array_elements(p_questions) with ordinality as q(value, ord);

  update question_sets set updated_at = v_now where id = v_set_id;

  -- An empty round has no version
  return case when jsonb_array_length(p_questions) = 0 then null else v_now end;
end;
$$;

-- 5. Create a set as a copy of another one (the template), atomically.
create or replace function public.create_question_set(p_name text, p_source text default 'default')
returns void
language plpgsql
security definer
set search_path = public
as $$
declare
  v_new_id uuid;
  v_source_id uuid;
begin
  select id into v_source_id from question_sets where name = p_source;
  if v_source_id is null then
    raise exception 'Template set "%" does not exist', p_source using errcode = 'PT404';
  end if;

  insert into question_sets (name, is_template) values (p_name, false) returning id into v_new_id;

  insert into questions (question_set_id, round_type, position, data)
  select v_new_id, round_type, position, data from questions where question_set_id = v_source_id;
end;
$$;

-- 6. All sets with the number of questions per round, in one call.
create or replace function public.question_set_summaries()
returns table (name text, is_template boolean, updated_at timestamptz, round_counts jsonb)
language sql
stable
security definer
set search_path = public
as $$
  select s.name, coalesce(s.is_template, false), s.updated_at,
         coalesce((select jsonb_object_agg(c.round_type, c.n)
                     from (select round_type, count(*) as n from questions q
                            where q.question_set_id = s.id group by round_type) c), '{}'::jsonb)
    from question_sets s
   order by s.name
$$;

revoke all on function public.question_set_summaries() from public, anon, authenticated;
grant execute on function public.question_set_summaries() to service_role;

revoke all on function public.save_round(text, text, jsonb, timestamptz, boolean) from public, anon, authenticated;
revoke all on function public.create_question_set(text, text) from public, anon, authenticated;
grant execute on function public.save_round(text, text, jsonb, timestamptz, boolean) to service_role;
grant execute on function public.create_question_set(text, text) to service_role;
