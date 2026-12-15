"""merge fork device-grants head with upstream 2026-12-15

Revision ID: 584a72a2895f
Revises: nn1a2b3c4d5e, oe1a2b3c4d5f
Create Date: 2026-12-15 10:28:02.726000
"""

from __future__ import annotations

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "584a72a2895f"
down_revision: str | Sequence[str] | None = ("nn1a2b3c4d5e", "oe1a2b3c4d5f")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
