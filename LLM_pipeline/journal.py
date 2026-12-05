import hashlib
import json
import os
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile


_PHASE = {"preflight": 0, "dispatch": 1, "response": 2, "attempt": 3, "run_end": 4}


@contextmanager
def open_journal(output: Path):
    lock_path = output / ".runner.lock"
    database = output / ".runner.sqlite3"
    if lock_path.is_symlink() or database.is_symlink():
        raise ValueError("Runner state paths must not be symlinks.")
    with lock_path.open("a+b") as lock:
        # The OS releases the lock even if the runner is terminated.
        try:
            if os.name == "nt":
                import msvcrt

                lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise ValueError(f"Another runner is using {output}.") from error
        with closing(sqlite3.connect(database)) as connection:
            connection.execute("PRAGMA synchronous = EXTRA")
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(
                "CREATE TABLE IF NOT EXISTS runs "
                "(run_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE IF NOT EXISTS events ("
                "run_id TEXT NOT NULL REFERENCES runs(run_id), "
                "attempt_no INTEGER NOT NULL, phase INTEGER NOT NULL, record TEXT NOT NULL, "
                "PRIMARY KEY (run_id, attempt_no, phase))"
            )
            connection.commit()
            yield connection


class RunJournal:
    def __init__(self, connection: sqlite3.Connection, trace: Path, task: dict, config: dict):
        self._connection = connection
        self.trace = trace
        self.run_id = trace.stem
        inputs = json.dumps([task, config], sort_keys=True, allow_nan=False).encode("utf-8")
        self._fingerprint = hashlib.sha256(inputs).hexdigest()
        saved = connection.execute(
            "SELECT fingerprint FROM runs WHERE run_id = ?", (self.run_id,)
        ).fetchone()
        self.events = []
        if saved is not None:
            if saved[0] != self._fingerprint:
                raise ValueError(f"Task or config differs from the recorded run {self.run_id}.")
            rows = connection.execute(
                "SELECT record FROM events WHERE run_id = ? ORDER BY attempt_no, phase",
                (self.run_id,),
            )
            self.events = [json.loads(record) for (record,) in rows]

    def append(self, record: dict) -> None:
        if record["run_id"] != self.run_id or self.run_end is not None:
            raise ValueError(f"Cannot append a record to {self.run_id}.")
        phase = _PHASE[record["record_type"]]
        attempt_no = record.get("attempt_no", record.get("calls_used", 0))
        with self._connection:
            if not self.events:
                self._connection.execute(
                    "INSERT INTO runs VALUES (?, ?)", (self.run_id, self._fingerprint)
                )
            self._connection.execute(
                "INSERT INTO events VALUES (?, ?, ?, ?)",
                (self.run_id, attempt_no, phase, json.dumps(record, allow_nan=False)),
            )
        self.events.append(record)

    @property
    def run_end(self) -> dict | None:
        if self.events and self.events[-1]["record_type"] == "run_end":
            return self.events[-1]
        return None

    def trace_bytes(self) -> bytes:
        return "".join(
            json.dumps(record, allow_nan=False) + "\n"
            for record in self.events
            if record["record_type"] in {"attempt", "run_end"}
        ).encode("utf-8")

    def publish(self) -> None:
        if self.run_end is None:
            raise ValueError(f"Cannot publish an open run {self.run_id}.")
        if self.trace.exists() or self.trace.is_symlink():
            if self.trace.is_symlink() or self.trace.read_bytes() != self.trace_bytes():
                raise ValueError(f"Existing trace {self.trace} does not match the runner journal.")
            return
        # Write beside the destination so the final rename is atomic.
        with NamedTemporaryFile(dir=self.trace.parent, prefix=".runner-", suffix=".tmp", delete=False) as file:
            path = Path(file.name)
        try:
            with path.open("wb") as file:
                file.write(self.trace_bytes())
                file.flush()
                os.fsync(file.fileno())
            os.replace(path, self.trace)
        finally:
            path.unlink(missing_ok=True)
