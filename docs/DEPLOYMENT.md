# Deployment checklist

Deploy on Ubuntu behind a TLS reverse proxy. Use PostgreSQL, a restricted service account, managed environment secrets, exact CORS origins, HTTPS, persistent backups, and a reviewed provider contract. `uvicorn app.main:app` is suitable for local development; use a production process manager and multiple workers only after DB/session behavior and rate limiting are backed by shared infrastructure. Print the QR only after configuring the production attendance URL. Verify camera permissions on the real HTTPS domain.
