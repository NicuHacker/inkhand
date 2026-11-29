"""Background jobs for slow work (building a library), with coarse progress for polling.

Jobs live in memory on a small thread pool: OpenCV and NumPy release the GIL for the heavy
parts, and a thread pool keeps progress reporting trivial. A job's final outcome is also written
to the library's meta.json, so the library itself survives a restart even though the job does not.
"""
from __future__ import annotations

import logging
import secrets
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

log = logging.getLogger("inkhand_api.jobs")
KEEP_FINISHED_S = 24 * 3600

Report = Callable[[str, float], None]


@dataclass
class Job:
    id: str
    kind: str
    state: str = "queued"          # queued | running | done | failed
    step: str = "queued"
    progress: float = 0.0
    message: str = ""
    result: dict | None = None
    created: float = field(default_factory=time.time)
    finished: float | None = None


class Jobs:
    def __init__(self, workers: int = 2):
        self._pool = ThreadPoolExecutor(max_workers=workers, thread_name_prefix="inkhand-job")
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def submit(self, kind: str, fn: Callable[[Report], dict],
               on_done: Callable[[dict], None] | None = None,
               on_error: Callable[[str], None] | None = None) -> Job:
        """Run `fn(report)` in the background. `fn` returns the result dict or raises.

        On failure the user sees the exception text only for ValueError (raised by us, worded for
        people). Anything else is logged with its traceback and reported generically, so server
        paths and internals never reach the client.
        """
        job = Job(secrets.token_hex(16), kind)
        with self._lock:
            self._prune()
            self._jobs[job.id] = job

        def report(step: str, progress: float) -> None:
            job.step, job.progress = step, max(job.progress, min(progress, 1.0))

        def run() -> None:
            job.state = "running"
            try:
                job.result = fn(report)
                if on_done:
                    on_done(job.result)
                job.state, job.step, job.progress = "done", "done", 1.0
            except Exception as e:  # noqa: BLE001 - a background job must never die silently
                if isinstance(e, ValueError):
                    job.message = str(e)
                else:
                    job.message = "Something went wrong while processing this photo."
                    log.exception("job %s (%s) failed", job.id, kind)
                job.state, job.step = "failed", "failed"
                if on_error:
                    try:
                        on_error(job.message)
                    except Exception:  # noqa: BLE001 - e.g. the library was deleted while building
                        log.warning("job %s: could not record the failure", job.id)
            finally:
                job.finished = time.time()

        self._pool.submit(run)
        return job

    def get(self, job_id: str) -> Job | None:
        return self._jobs.get(job_id)

    def _prune(self) -> None:
        now = time.time()
        for jid in [j.id for j in self._jobs.values() if j.finished and now - j.finished > KEEP_FINISHED_S]:
            del self._jobs[jid]

    def shutdown(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
