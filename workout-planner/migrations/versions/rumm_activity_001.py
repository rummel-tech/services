"""Distributed exercise activity events."""

from alembic import op

revision = "rumm_activity_001"
down_revision = "561152f2b473"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE exercise_set_events (
            id UUID PRIMARY KEY,
            user_id TEXT NOT NULL,
            exercise TEXT NOT NULL CHECK (
                exercise IN (
                    'pull_up', 'push_up', 'air_squat'
                )
            ),
            repetitions INTEGER NOT NULL CHECK (
                repetitions BETWEEN 1 AND 1000
            ),
            performed_at TIMESTAMPTZ NOT NULL
                DEFAULT now(),
            created_at TIMESTAMPTZ NOT NULL
                DEFAULT now()
        )
    """)

    op.execute("""
        CREATE INDEX idx_exercise_events_user_time
        ON exercise_set_events (
            user_id, performed_at DESC
        )
    """)


def downgrade():
    op.drop_table("exercise_set_events")
