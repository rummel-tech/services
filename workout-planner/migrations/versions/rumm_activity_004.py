"""Structured session results and reusable workout templates."""
from alembic import op
revision = "rumm_activity_004"
down_revision = "rumm_activity_003"
branch_labels = None
depends_on = None

def upgrade():
    op.execute("""
        CREATE TABLE training_session_results (
            user_id text NOT NULL,
            id uuid NOT NULL,
            task_id uuid NOT NULL,
            performed_on date NOT NULL,
            modality text NOT NULL,
            duration_minutes integer NOT NULL CHECK(duration_minutes BETWEEN 1 AND 1440),
            payload jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY(user_id,id),
            UNIQUE(user_id,task_id)
        );
        CREATE INDEX training_results_history ON training_session_results(user_id,performed_on DESC);
        CREATE TABLE training_templates (
            user_id text NOT NULL,
            id uuid NOT NULL,
            payload jsonb NOT NULL,
            created_at timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY(user_id,id)
        );
    """)

def downgrade():
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM training_session_results) OR EXISTS (SELECT 1 FROM training_templates) THEN
            RAISE EXCEPTION 'Training records exist; restore a matching backup instead';
        END IF;
    END $$""")
    op.drop_table("training_templates")
    op.drop_table("training_session_results")
