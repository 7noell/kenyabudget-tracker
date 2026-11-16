# Deploying KenyaBudget Tracker on Render

Build command:  pip install -r requirements.txt
Start command:  gunicorn app:app

Environment variables (Render > your service > Environment):
  SECRET_KEY     a long random value, set once and never changed
                 (generate: py -c "import secrets; print(secrets.token_hex(32))")
  DATABASE_URL   sqlite:////var/data/database.db      (needs a paid instance + persistent disk)
  MAIL_SERVER    smtp.gmail.com                        (SMTP is blocked on Render's free plan)
  MAIL_PORT      587
  MAIL_USERNAME  the sender email address
  MAIL_PASSWORD  the app password for that address
  CONTACT_EMAIL  the email shown on the Privacy Notice page
  DEVELOPER_NAME the name shown on the Privacy Notice page (optional)
  PYTHON_VERSION optional, e.g. the version printed by: py --version

Automatic on Render (the RENDER variable is set by Render): secure cookies, HTTPS
links in reset emails, HSTS header. The app refuses to start without a SECRET_KEY.
Before going live: delete the demo account (py tools/seed_demo_data.py --remove) locally,
and never upload instance/database.db.

Persistent disk: Advanced > Add Disk, mount path /var/data, size 1 GB.
Tables are created automatically on start-up.

FREE PLAN (demo only): leave DATABASE_URL and MAIL_* unset. Data is lost whenever the service
restarts or sleeps, and reset emails cannot be sent, so the reset link is printed in the
Render Logs tab instead (look for "[DEV] Password reset link").
