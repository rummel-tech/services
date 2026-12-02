"""Configurable exercise volume targets."""

from alembic import op

revision = "rumm_activity_002"
down_revision = "rumm_activity_001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE exercise_volume_targets (
            user_id TEXT NOT NULL,
            exercise TEXT NOT NULL CHECK (
                exercise IN (
                    'pull_up', 'push_up', 'air_squat'
                )
            ),
            daily_target INTEGER CHECK (
                daily_target BETWEEN 0 AND 10000
            ),
            weekly_target INTEGER CHECK (
                weekly_target BETWEEN 0 AND 70000
            ),
            updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, exercise)
        )
    """)


def downgrade():
    op.drop_table("exercise_volume_targets")
