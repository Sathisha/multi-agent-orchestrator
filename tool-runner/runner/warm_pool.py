"""Pre-started sandbox containers, to take container start-up off each call.

A warm container is started with exactly the flags of a cold one
(``build_run_command(..., warm=True)``), so it has the same limits, user,
read-only root and network. Its harness writes ``READY`` and then blocks on
stdin before any tool code exists in the container. A call takes one
container, sends its payload and the container exits with ``--rm`` when the
call ends. Containers are never returned to the pool or reused, so no state
(files in /tmp, imported modules, environment, processes) can pass from one
call to the next.

Containers for tools with network access sit on the internal egress network
with no proxy credentials; the call brings its own, signed for that call
only, in the payload. Idle containers are replaced after ``max_age`` seconds
(new image, fresh state), and they exit on their own if the runner goes away
(stdin closes). Standard library only.
"""

from __future__ import annotations

import collections
import logging
import select
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass

from .sandbox import SandboxConfig, build_run_command

logger = logging.getLogger("tool_runner.warm_pool")

READY = b"READY\n"
READY_TIMEOUT = 30
FAILURE_BACKOFF = 30


@dataclass
class WarmContainer:
    proc: subprocess.Popen
    name: str
    network: bool
    started: float


class WarmPool:
    def __init__(
        self,
        cfg: SandboxConfig,
        size: int,
        network_size: int | None = None,
        max_age: float = 600,
        ready_timeout: float = READY_TIMEOUT,
        popen=subprocess.Popen,
        clock=time.monotonic,
    ):
        self.cfg = cfg
        self.sizes = {False: max(0, size), True: max(0, size if network_size is None else network_size)}
        if cfg.egress_key is None:
            self.sizes[True] = 0  # network calls are refused anyway
        self.max_age = max_age
        self.ready_timeout = ready_timeout
        self._popen = popen
        self._clock = clock
        self._ready: dict[bool, collections.deque[WarmContainer]] = {
            False: collections.deque(),
            True: collections.deque(),
        }
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._backoff_until = 0.0
        self.hits = 0
        self.misses = 0

    @property
    def enabled(self) -> bool:
        return any(self.sizes.values())

    def take(self, network: bool) -> WarmContainer | None:
        """A ready container for one call, or None (start a cold one)."""
        stale = []
        found = None
        with self._lock:
            queue = self._ready[network]
            while queue:
                c = queue.popleft()
                if c.proc.poll() is None and self._clock() - c.started < self.max_age:
                    found = c
                    break
                stale.append(c)
            if found:
                self.hits += 1
            else:
                self.misses += 1
        for c in stale:
            self._discard(c)
        self._wake.set()  # refill in the background
        return found

    def ready_count(self, network: bool) -> int:
        with self._lock:
            return len(self._ready[network])

    # --- filling -----------------------------------------------------------

    def fill(self) -> None:
        """Bring each kind up to size and replace containers that are too old."""
        stale = []
        with self._lock:
            for queue in self._ready.values():
                keep = [
                    c for c in queue
                    if c.proc.poll() is None and self._clock() - c.started < self.max_age
                ]  # fmt: skip
                stale += [c for c in queue if c not in keep]
                queue.clear()
                queue.extend(keep)
        for c in stale:
            self._discard(c)
        if self._clock() < self._backoff_until:
            return
        for network, size in self.sizes.items():
            while self.ready_count(network) < size and not self._stop.is_set():
                c = self._launch(network)
                if c is None:
                    self._backoff_until = self._clock() + FAILURE_BACKOFF
                    return
                with self._lock:
                    self._ready[network].append(c)

    def _launch(self, network: bool) -> WarmContainer | None:
        name = f"tool-warm-{uuid.uuid4().hex[:16]}"
        cmd = build_run_command(self.cfg, name, network, warm=True)
        try:
            proc = self._popen(
                cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE
            )
        except OSError as e:
            logger.error("could not start a warm container: %s", e)
            return None
        c = WarmContainer(proc, name, network, self._clock())
        if not self._wait_ready(proc):
            logger.error("warm container %s did not become ready", name)
            self._discard(c)
            return None
        return c

    def _wait_ready(self, proc) -> bool:
        readable, _, _ = select.select([proc.stdout], [], [], self.ready_timeout)
        if not readable:
            return False
        return proc.stdout.readline(len(READY)) == READY

    def _discard(self, c: WarmContainer) -> None:
        """Stop an unused container. Closing stdin ends the harness; kill to be sure."""
        try:
            c.proc.stdin.close()
        except OSError:
            pass
        if c.proc.poll() is None:
            subprocess.run(
                [self.cfg.docker_bin, "kill", c.name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                check=False,
            )
            c.proc.kill()
        try:
            c.proc.wait(timeout=15)
        except subprocess.TimeoutExpired:
            pass

    # --- background thread -------------------------------------------------

    def start(self) -> None:
        if not self.enabled or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._loop, name="warm-pool", daemon=True)
        self._thread.start()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.fill()
            except Exception:
                logger.exception("warm pool refill failed")
            self._wake.wait(timeout=min(30.0, self.max_age / 4))
            self._wake.clear()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout=30)
        with self._lock:
            leftovers = [c for q in self._ready.values() for c in q]
            for q in self._ready.values():
                q.clear()
        for c in leftovers:
            self._discard(c)
