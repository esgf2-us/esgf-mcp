import asyncio
from collections.abc import Callable
from typing import Any, TypeVar

from esgf_mcp.config import Settings

T = TypeVar("T")


class Runner:
    """Run blocking intake-esgf calls in threads with a timeout and concurrency cap.

    A timed-out call cannot be cancelled and finishes in the background; the
    semaphore is held until it does, so a burst of slow queries cannot pile up.
    """

    def __init__(self, timeout: float, concurrency: int) -> None:
        self.timeout = timeout
        self._semaphore = asyncio.Semaphore(concurrency)

    async def run(self, fn: Callable[..., T], *args: Any) -> T:
        await self._semaphore.acquire()
        task = asyncio.create_task(asyncio.to_thread(fn, *args))
        task.add_done_callback(lambda _: self._semaphore.release())
        try:
            return await asyncio.wait_for(asyncio.shield(task), self.timeout)
        except TimeoutError:
            raise TimeoutError(
                f"ESGF query exceeded {self.timeout:.0f}s; add more facet filters "
                "(for example source_id, experiment_id, variable_id) to narrow it"
            ) from None


_runners: dict[tuple[float, int, int], Runner] = {}


def get_runner(settings: Settings) -> Runner:
    """One runner per (settings, event loop), shared by all tool plugins."""
    key = (
        settings.search_timeout,
        settings.max_concurrent_searches,
        id(asyncio.get_running_loop()),
    )
    if key not in _runners:
        _runners[key] = Runner(settings.search_timeout, settings.max_concurrent_searches)
    return _runners[key]
