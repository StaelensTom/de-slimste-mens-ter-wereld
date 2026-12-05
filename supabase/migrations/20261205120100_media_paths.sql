-- Apply right after the app version with Supabase-only storage is deployed.
-- Rewrites bare media file names (which pointed into the old repo folders)
-- to paths of the static files that now ship with the app.
-- New uploads are stored in the "question-media" Storage bucket as full URLs.

create or replace function pg_temp.media_path(p_set text, p_value jsonb) returns jsonb
language sql immutable as $$
  select case
    when jsonb_typeof(p_value) = 'string'
     and p_value #>> '{}' <> ''
     and p_value #>> '{}' !~ '^(https?:)?/'
    then to_jsonb('/static/media/' || p_set || '/' || (p_value #>> '{}'))
    else p_value
  end
$$;

update public.questions q
set data = (
  select jsonb_object_agg(
    k.key,
    case
      when k.key in ('image', 'video') then pg_temp.media_path(s.name, k.value)
      when k.key = 'images' and jsonb_typeof(k.value) = 'array' then
        (select coalesce(jsonb_agg(pg_temp.media_path(s.name, e.value) order by e.ord), '[]'::jsonb)
           from jsonb_array_elements(k.value) with ordinality as e(value, ord))
      else k.value
    end)
  from jsonb_each(q.data) k
)
from public.question_sets s
where s.id = q.question_set_id
  and s.name in ('default', 'fam-staelens-wang');
