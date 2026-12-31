"""What the workers report, and an index for the numbers of the overview

Revision: 0006
Previous: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

COLUMNS = {
    "version": sa.Text(),
    "ai_provider": sa.Text(),
    "ai_model": sa.Text(),
    "ai_available": sa.Boolean(),
    "ai_detail": sa.Text(),
}


def upgrade() -> None:
    # Only signs of life of the last hours. Every running worker writes its row again.
    op.execute("DELETE FROM workers")
    for name, kind in COLUMNS.items():
        op.add_column("workers", sa.Column(name, kind, nullable=False))
    op.create_index("ix_workflow_runs_created_at", "workflow_runs", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_workflow_runs_created_at", table_name="workflow_runs")
    for name in reversed(COLUMNS):
        op.drop_column("workers", name)
