"""Webhook destinations

Revision: 0005
Previous: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "webhook_destinations",
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("secret_name", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "secret_name ~ '^WEBHOOK_SECRET_[A-Z0-9_]+$'",
            name=op.f("ck_webhook_destinations_secret_prefix"),
        ),
        sa.CheckConstraint("url ~ '^https?://'", name=op.f("ck_webhook_destinations_web_address")),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_webhook_destinations_created_by")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_webhook_destinations")),
        sa.UniqueConstraint("name", name=op.f("uq_webhook_destinations_name")),
    )
    # A published workflow must always send to the address that it was published for.
    op.execute(
        """
        CREATE TRIGGER webhook_destinations_keep_their_address
        BEFORE UPDATE ON webhook_destinations
        FOR EACH ROW WHEN (OLD.url IS DISTINCT FROM NEW.url)
        EXECUTE FUNCTION reject_change()
        """
    )


def downgrade() -> None:
    op.drop_table("webhook_destinations")
