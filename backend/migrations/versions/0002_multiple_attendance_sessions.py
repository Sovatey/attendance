"""Allow repeated attendance sessions after a checkout.

Revision ID: 0002_multiple_sessions
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa


revision = "0002_multiple_sessions"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

OPEN_SESSION_INDEX = "uq_attendance_open_session_per_employee"
OLD_DAILY_CONSTRAINT = "uq_employee_attendance_date"
OPEN_SESSION_PREDICATE = sa.text("check_in IS NOT NULL AND check_out IS NULL")


def upgrade():
    connection = op.get_bind()
    inspector = sa.inspect(connection)

    unique_constraints = inspector.get_unique_constraints("attendance_records")
    if any(item.get("name") == OLD_DAILY_CONSTRAINT for item in unique_constraints):
        if connection.dialect.name == "sqlite":
            with op.batch_alter_table("attendance_records") as batch:
                batch.drop_constraint(OLD_DAILY_CONSTRAINT, type_="unique")
        else:
            op.drop_constraint(OLD_DAILY_CONSTRAINT, "attendance_records", type_="unique")

    inspector = sa.inspect(connection)
    if not any(item.get("name") == OPEN_SESSION_INDEX for item in inspector.get_indexes("attendance_records")):
        duplicates = connection.execute(sa.text(
            "SELECT employee_id, COUNT(*) FROM attendance_records "
            "WHERE check_in IS NOT NULL AND check_out IS NULL "
            "GROUP BY employee_id HAVING COUNT(*) > 1"
        )).all()
        if duplicates:
            employee_ids = ", ".join(str(row[0]) for row in duplicates)
            raise RuntimeError(
                "Cannot enable repeated attendance sessions while these employees have multiple "
                f"unfinished historical check-ins: {employee_ids}. Correct those records, then rerun the migration."
            )
        op.create_index(
            OPEN_SESSION_INDEX,
            "attendance_records",
            ["employee_id"],
            unique=True,
            sqlite_where=OPEN_SESSION_PREDICATE,
            postgresql_where=OPEN_SESSION_PREDICATE,
        )


def downgrade():
    connection = op.get_bind()
    inspector = sa.inspect(connection)
    if any(item.get("name") == OPEN_SESSION_INDEX for item in inspector.get_indexes("attendance_records")):
        op.drop_index(OPEN_SESSION_INDEX, table_name="attendance_records")

    duplicates = connection.execute(sa.text(
        "SELECT employee_id, attendance_date, COUNT(*) FROM attendance_records "
        "GROUP BY employee_id, attendance_date HAVING COUNT(*) > 1"
    )).all()
    if duplicates:
        raise RuntimeError(
            "Cannot restore one-record-per-day attendance while repeated sessions exist. "
            "Archive or consolidate the extra sessions before downgrading."
        )
    if connection.dialect.name == "sqlite":
        with op.batch_alter_table("attendance_records") as batch:
            batch.create_unique_constraint(
                OLD_DAILY_CONSTRAINT, ["employee_id", "attendance_date"]
            )
    else:
        op.create_unique_constraint(
            OLD_DAILY_CONSTRAINT, "attendance_records", ["employee_id", "attendance_date"]
        )
