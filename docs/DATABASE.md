# Database

SQLAlchemy 2 models live in `backend/app/models/models.py`; Alembic setup is in `backend/migrations`. SQLite is the default for local use. PostgreSQL is recommended for deployment. All persisted event timestamps are UTC; attendance dates are company-local calendar days. One employee may have one attendance record per local date, enforced by a unique constraint. Face templates are one active template per employee and encrypted before storage.

Back up the database and encryption key separately. Test restores and migrations against a staging copy before upgrading production.
