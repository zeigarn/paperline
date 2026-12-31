"""Recognise the same document and the same case again

Revision: 0007
Previous: 0006
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Older requests stay without a key: their workflow did not say which values identify the case.
    # They are still found by the bytes of their document.
    op.add_column("approval_requests", sa.Column("case_key", sa.LargeBinary(), nullable=True))
    op.create_index(
        "ix_approval_requests_case_key",
        "approval_requests",
        ["case_key"],
        postgresql_where=sa.text("case_key IS NOT NULL"),
    )
    op.create_index("ix_documents_sha256", "documents", ["sha256"])
    op.create_index("ix_workflow_runs_document_id", "workflow_runs", ["document_id"])


def downgrade() -> None:
    op.drop_index("ix_workflow_runs_document_id", table_name="workflow_runs")
    op.drop_index("ix_documents_sha256", table_name="documents")
    op.drop_index("ix_approval_requests_case_key", table_name="approval_requests")
    op.drop_column("approval_requests", "case_key")
