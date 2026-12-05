# Ajker Bazar (আজকের বাজার)

Crowdsourced daily commodity prices for Bangladesh. See [plan.md](plan.md) for the design and roadmap.

| Folder | What it is |
|---|---|
| `docs/` | **The site.** Static HTML/JS, served by GitHub Pages. Talks straight to Supabase |
| `supabase/` | `schema.sql` (tables, access rules, validation) `seed.sql` (regions, products, markets, units), then numbered changes (`002_…`) |
| `app.py` and friends | The old local Python prototype. Still runs, but is not used by the site |

Login is **Google only**. Anyone can browse; anyone can submit, but anonymous submissions wait for a moderator. Logged-in submissions on listed markets go live unless flagged as outliers. Moderators' own submissions always go live, and a market they type is added to the list.

Contributors have an account page (their name in the menu) to set a public display name and see their submissions.

All rules (unit conversion, one price per day, outlier flagging, who may moderate) are enforced inside Supabase, not in the page. The page only holds a public key, which is safe to publish.

## Set up (once)

### 1. Supabase

1. Create a project at https://supabase.com.
2. SQL Editor: run `supabase/schema.sql`, then `supabase/seed.sql`, then `supabase/002_names_and_moderators.sql` `supabase/003_my_submissions.sql` `supabase/004_no_reserved_names.sql`. After step 4 below, run `supabase/005_reserved_names.sql`, then `supabase/006_locality.sql` and `supabase/007_bazar_shortlist.sql`.
3. Project Settings → API: copy the **Project URL** and the **anon / publishable** key into `docs/config.js`. Never use the `service_role` or secret key there.

### 2. Google login

1. In Google Cloud Console, create an OAuth client of type **Web application**.
   Under *Authorized redirect URIs* add `https://<your-project-ref>.supabase.co/auth/v1/callback`.
2. In Supabase: Authentication → Providers → **Google**. Enable it and paste the client ID and secret.
3. Authentication → Providers → **Email**: turn it **off**, so Google is the only way in.
4. Authentication → URL Configuration:
   - Site URL: your Pages address, e.g. `https://statmania.github.io/ajker-bazar/`
   - Redirect URLs: add the same address (with the trailing slash), plus `http://localhost:8000/` for local testing.

### 3. GitHub Pages

Repository Settings → Pages → Source: **Deploy from a branch**, branch `main`, folder `/docs`. Commit and push; the site appears at `https://<owner>.github.io/ajker-bazar/`.

### 4. Make yourself a moderator

After logging in once, run this in the Supabase SQL Editor (use your Google email, lower-case):

```sql
insert into public.admins values ('you@gmail.com');
```

A **Moderation** link then appears in the menu.

To reserve another name for yourself:

```sql
insert into public.reserved_names values (public.name_key('Some Name'), 'you@gmail.com');
```

## Try it locally

```sh
cd docs && python3 -m http.server 8000     # http://localhost:8000/
```

This uses the real Supabase project from `docs/config.js`, so test data lands in your real database.

## Good to know

- The Supabase free tier pauses a project after about a week without activity. Open the dashboard to resume it.
- Anonymous submissions are limited to 20 per hour per address, and 500 can wait in the queue at once.
- To change a rule, edit it in Supabase (SQL Editor). `supabase/schema.sql` is the starting point, not a migration tool.
- Language texts are in `docs/i18n.js`; styles are in `docs/style.css`.

## Old local prototype

```sh
python3 app.py --demo --dev     # http://127.0.0.1:8000, Python 3.8+, no install
```

It keeps its own SQLite file (`ajker_bazar.db`), separate from Supabase.
