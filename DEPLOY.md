# Deploying KenyaBudget Tracker on Render

The included `render.yaml` configures a free Render web service.

1. Push this repository to GitHub.
2. In Render, choose **New + > Blueprint** and connect this repository.
3. Review the `kenyabudget-tracker` web service and choose **Apply**.
4. Wait for the first deploy, then open the service URL provided by Render.

The Blueprint installs `requirements.txt`, runs `gunicorn app:app`, and
generates a `SECRET_KEY` for the service. Render selects the Python runtime.
The app creates its SQLite tables on startup. No additional environment
variables are required for a basic demo.

## Free-plan limitations

This configuration is for demos only. The SQLite database is on the service's
ephemeral filesystem, so user accounts, budgets, and expenses can be lost when
Render restarts, redeploys, or sleeps the service. Do not rely on it for real
financial records. Render's free plan also blocks SMTP, so password-reset links
are printed in the service logs instead of emailed.

For ongoing use, switch to a paid service with a persistent disk mounted at
`/var/data` and set `DATABASE_URL` to `sqlite:////var/data/database.db`.
Configure an SMTP provider separately if you want password-reset emails.

Render sets the `RENDER` environment variable automatically; the app uses it
to enable secure cookies and HTTPS behavior. Before deploying real user data,
remove any demo account and never upload `instance/database.db`.
