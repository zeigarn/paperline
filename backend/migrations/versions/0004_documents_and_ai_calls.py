"""Documents, and a log of the requests to models

Revision: 0004
Previous: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "documents",
        sa.Column("uploaded_by", sa.UUID(), nullable=False),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("media_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.LargeBinary(), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"], ["users.id"], name=op.f("fk_documents_uploaded_by")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_documents")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_documents_storage_key")),
    )
    op.create_table(
        "ai_calls",
        sa.Column("node_attempt_id", sa.UUID(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("provider", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("prompt_version", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("raw_response", sa.Text(), nullable=True),
        sa.Column("problem", sa.Text(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('valid', 'invalid', 'unavailable', 'timeout', 'too_large')",
            name=op.f("ck_ai_calls_known_status"),
        ),
        sa.ForeignKeyConstraint(
            ["node_attempt_id"], ["node_attempts.id"], name=op.f("fk_ai_calls_node_attempt_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_ai_calls")),
    )
    op.create_index(
        op.f("ix_ai_calls_node_attempt_id"), "ai_calls", ["node_attempt_id"], unique=False
    )
    op.add_column("workflow_runs", sa.Column("document_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_workflow_runs_document_id"), "workflow_runs", "documents", ["document_id"], ["id"]
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_workflow_runs_document_id"), "workflow_runs", type_="foreignkey")
    op.drop_column("workflow_runs", "document_id")
    op.drop_index(op.f("ix_ai_calls_node_attempt_id"), table_name="ai_calls")
    op.drop_table("ai_calls")
    op.drop_table("documents")
