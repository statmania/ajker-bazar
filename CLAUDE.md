I'll converse in English. Don't let that affect the rule: must have locale to switch between English and Bangla, defaulting to Bangla.

# Site design

Mirrors ../smroot (or statmania.github.io)

The Supabase site (`docs/`) uses a light theme.

# Branding

The "Stat Mania" text next to the logo in the navbar is always English, in every locale. Do not translate it. The site name (আজকের বাজার / Ajker Bazar) follows the locale.

# Language

Never show text in both languages at once. Every label and every name (products, regions, markets, product types) appears only in the active locale. The only exceptions are the English "Stat Mania" text in the navbar and contributors' display names, shown as typed.

# MVP scope

No SMS in the MVP. Contributors sign up and log in with Google (via Supabase Auth). SMS is a later-phase option.

# Stack

Static site in `docs/` on GitHub Pages, backed by Supabase (Postgres + Google auth). Validation and moderation rules live in the SQL files in `supabase/`, not in the browser. The Python files at the root are the old local prototype.
