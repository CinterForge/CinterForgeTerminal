"""CinterForgeLogging — the Python service's bounded persistent Server Log.

PURPOSE: Own the one file-backed, cursor-addressable Server tab log. The HTTP
service and VM supervisor append status here; this component never starts,
restarts or stops a guest, and does not handle authentication or HTTP routing.

CLASS AND METHODS:
- CinterForgeRuntimeLog.__init__ opens a new log under an authorized caller
  supplied directory, with an in-memory bounded ring for browser polling.
- append writes redacted/structured *caller-provided* status lines and flushes.
- since retrieves a cursor-limited batch without re-reading the whole file.
- close flushes and releases the log handle on HTTP server shutdown.

LIFECYCLE: The outer server selects the correct developer Builds or Steam Logs
root and owns this instance from HTTP startup through shutdown. Keep sensitive
secrets out of append messages; no alternate runtime-state store is created.
"""
from __future__ import annotations
from collections import deque
from pathlib import Path
import os
import re
import secrets
import threading
import time

def redact_debug_message(message, private_values=()):
    """Bound diagnostics and remove known credentials, query strings and payloads.

    Browser instrumentation sends metadata, not request bodies or objects.
    Treat text as untrusted; omit sensitive-content messages rather than serialize them.
    """
    value = str(message)
    for secret in private_values:
        if secret:
            value = value.replace(secret, '[redacted]')
    if re.search(r'(?i)\b(?:authorization|bearer|cookie|password|passwd|api[_ -]?key|access[_ -]?token|refresh[_ -]?token|secret|prompt|conversation|card contents)\b', value):
        return '[sensitive diagnostic omitted]'
    value = re.sub(r'(?i)(?:data:|blob:)[^\s<>"\']+', '[data/blob URL omitted]', value)
    value = re.sub(r'([^\s<>"\'?]+)\?[^\s<>"\']*', r'\1?[query omitted]', value)
    value = re.sub(r'[\x00-\x1f\x7f]', ' ', value)
    return value[:1800]


class CinterForgeRuntimeLog:
    """Thread-safe, bounded live Server tab with a persistent session log."""
    def __init__(self, directory: Path, *, memory_lines: int = 2048, batch_lines: int = 120):
        self.batch_lines = batch_lines
        if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
            raise RuntimeError('Unsafe CinterForge Terminal log directory: ' + str(directory))
        directory.mkdir(parents=True, exist_ok=True)
        filename = 'server.log'
        self.path = directory / filename
        if self.path.is_symlink():
            raise RuntimeError('Unsafe Terminal server log: ' + str(self.path))
        self.stream = self.path.open('w', encoding='utf-8', buffering=1)
        self.lock = threading.Lock()
        self.cursor = 0
        self.lines = deque(maxlen=memory_lines)
        self.append('HTTP/Python server log opened; path=' + str(self.path))

    def append(self, message: str) -> None:
        # Never log API tokens, request bodies, cookies, or whole URL queries.
        line = time.strftime('%Y-%m-%dT%H:%M:%S') + ' ' + str(message).replace('\r', ' ').replace('\x00', '')
        with self.lock:
            for part in line.splitlines():
                self.cursor += 1
                self.lines.append((self.cursor, part))
                self.stream.write(part + '\n')
            self.stream.flush()

    def since(self, cursor: int) -> dict:
        if cursor < 0:
            raise ValueError('Invalid Server log cursor')
        with self.lock:
            values = [(i, line) for i, line in self.lines if i > cursor][:self.batch_lines]
            return {'lines': [line for _, line in values],
                    'cursor': values[-1][0] if values else max(cursor, self.cursor),
                    'log_path': str(self.path), 'read_only': True,
                    'truncated': bool(self.lines and cursor < self.lines[0][0]-1)}

    def close(self) -> None:
        with self.lock:
            if not self.stream.closed:
                self.stream.flush()
                self.stream.close()

