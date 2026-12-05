"""Owner-defined repetition-based movements."""
from alembic import op

revision = "rumm_activity_003"
down_revision = "rumm_activity_002"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""
        CREATE TABLE exercise_movements (
            user_id TEXT NOT NULL,
            exercise TEXT NOT NULL CHECK (exercise ~ '^[a-z][a-z0-9_]{0,63}$'),
            label TEXT NOT NULL CHECK (length(trim(label)) BETWEEN 1 AND 80),
            default_repetitions INTEGER NOT NULL CHECK (default_repetitions BETWEEN 1 AND 1000),
            active BOOLEAN NOT NULL DEFAULT true,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (user_id, exercise)
        )
    """)
    op.execute("""
        INSERT INTO exercise_movements (user_id, exercise, label, default_repetitions)
        SELECT owners.user_id, defaults.exercise, defaults.label, defaults.reps
        FROM (
            SELECT 'rumm-os-owner' AS user_id
            UNION SELECT user_id FROM exercise_set_events
            UNION SELECT user_id FROM exercise_volume_targets
        ) owners CROSS JOIN (VALUES
            ('push_up', 'Push-ups', 10),
            ('pull_up', 'Pull-ups', 5),
            ('air_squat', 'Squats', 15)
        ) defaults(exercise, label, reps)
    """)
    op.execute("CREATE UNIQUE INDEX exercise_movements_unique_label ON exercise_movements (user_id, lower(trim(label)))")
    for table in ("exercise_set_events", "exercise_volume_targets"):
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {table}_exercise_check")
        op.execute(f"ALTER TABLE {table} ADD CONSTRAINT {table}_movement_fk FOREIGN KEY (user_id, exercise) REFERENCES exercise_movements (user_id, exercise)")


def downgrade():
    # Refuse destructive rollback if custom records exist.
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM exercise_movements
                       WHERE exercise NOT IN ('pull_up', 'push_up', 'air_squat')) THEN
                RAISE EXCEPTION 'Custom movements exist; restore a matching backup instead';
            END IF;
        END $$
    """)
    for table in ("exercise_set_events", "exercise_volume_targets"):
        op.execute(f"ALTER TABLE {table} DROP CONSTRAINT {table}_movement_fk")
        op.execute(f"ALTER TABLE {table} ADD CHECK (exercise IN ('pull_up','push_up','air_squat'))")
    op.drop_table("exercise_movements")
