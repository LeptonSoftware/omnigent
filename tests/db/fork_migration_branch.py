"""The fork's own migration branch, for tests that step back to an upstream revision.

The fork adds ``nn1a2b3c4d5e`` off upstream's ``mm1a2b3c4d5e``. Downgrading head to
an upstream revision newer than that branch point leaves the fork revision applied
as a second head, so tests that read back a single revision roll it back as well.
"""

from __future__ import annotations

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy.engine import Connection

_FORK_HEAD = "nn1a2b3c4d5e"
_FORK_BRANCH_POINT = "mm1a2b3c4d5e"


def drop_fork_branch(config: Config, connection: Connection) -> None:
    """Roll back the fork-only revision when it stands beside another head.

    :param config: Alembic config whose ``connection`` attribute is ``connection``.
    :param connection: The connection the downgrade ran on.
    """
    heads = set(MigrationContext.configure(connection).get_current_heads())
    if _FORK_HEAD in heads and len(heads) > 1:
        command.downgrade(config, f"{_FORK_HEAD}@{_FORK_BRANCH_POINT}")
