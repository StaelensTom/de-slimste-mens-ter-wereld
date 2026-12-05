# Deployment

The game runs as a free web service on [Render](https://render.com) and keeps all questions in [Supabase](https://supabase.com).

## Render

The service is described in `render.yaml` and redeploys automatically on every push to `main`.

| Setting | Value |
|---|---|
| Build command | `pip install -r requirements.txt` |
| Start command | `gunicorn --worker-class gthread -w 1 --threads 100 --bind 0.0.0.0:$PORT wsgi:app` |

Keep a **single worker** (`-w 1`): the running game lives in memory. `python dsmtw.py` also works as start command.

### Environment variables

| Name | Value |
|---|---|
| `SUPABASE_URL` | `https://<project-ref>.supabase.co` |
| `SUPABASE_SERVICE_KEY` | the project's **secret** key (`sb_secret_...`) from Supabase → Project Settings → API Keys |
| `SECRET_KEY` (or `EDITOR_SECRET_KEY`) | any long random string (generated automatically when deployed from `render.yaml`). Without it, editors are logged out at every restart |
| `EDITOR_PASSWORD` | password for the question editor. Without it the editor is open to anyone |
| `PYTHON_VERSION` | `3.12.8` |

Never commit these values; the repository is public.

The free tier sleeps after 15 minutes without visitors; the first visit after that takes up to a minute.

## Backups

In the question editor, **⬇️ Backup van alle sets** downloads every set as one JSON file, and **⬇️ Backup** next to a set downloads that set. **⬆️ Backup terugzetten** restores a single-set backup as a new set.

## Supabase

- Tables `question_sets` and `questions`, storage bucket `question-media` (public read).
- Schema changes live in `supabase/migrations/` and are applied in order (Supabase dashboard → SQL editor, or `supabase db push`).
- Only the server's secret key can read or write questions; the public (anon/publishable) key has no access.
- A free project is paused after a week without activity. The `Keep Supabase awake` GitHub workflow calls `/healthz` every 3 days to prevent that. If it still pauses, restore it from the Supabase dashboard.
