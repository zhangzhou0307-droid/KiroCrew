"""A start from a checkout, held against removal leases while it runs in the gateway.

A removal of a checkout runs in another process (an app's spawned backend) under a
removal lease (:mod:`kiro_crew.gateway_cutover.leases`); a start that runs from the same
checkout in the gateway's own process, such as a preview instance an in-process route
brings up from a worktree, must not begin while a removal holds the checkout, and no
removal may begin while it runs. The two meet in gateway memory: the start is recorded in
``leases._POD_STARTS``, which ``cutover.acquire_removal_lease`` reads, beside the leases
``leases._lease_names`` reads. This is the core spelling of that hold; the registries stay
in :mod:`~kiro_crew.gateway_cutover.leases`, read through the module at call time.
"""

from __future__ import annotations

import contextlib
from typing import Iterator

from kiro_crew.gateway_cutover import leases


@contextlib.contextmanager
def checkout_start_reservation(path: str) -> Iterator[bool]:
    """Gateway-local: hold the checkout at *path* against removal leases while a start runs.

    Yields whether the start may go ahead: ``False`` while a removal lease names *path*,
    live or inside its grace barrier, and nothing is recorded; otherwise the start is
    recorded in ``leases._POD_STARTS`` until the block exits, however it exits, and
    ``cutover.acquire_removal_lease`` refuses a lease on that checkout meanwhile. The
    check and the record are adjacent with no await between them, so on the loop that
    serves the lease routes no lease can be taken in between.
    """
    if leases._lease_names(path):
        yield False
        return
    key = leases._worktree_key(path)
    starts = leases._POD_STARTS
    starts[key] = starts.get(key, 0) + 1
    try:
        yield True
    finally:
        remaining = starts.get(key, 0) - 1
        if remaining > 0:
            starts[key] = remaining
        else:
            starts.pop(key, None)
