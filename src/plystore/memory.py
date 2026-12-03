from __future__ import annotations

import json
import threading
from collections.abc import Mapping, Sequence
from typing import Any

from plystore.keys import LOG, DocumentExists, check, check_prefix, kind, under
from plystore.store import check_log, check_prefix_to_delete, decode, encode, encode_record

# Everything in a dict, for tests and for runs that leave nothing behind. Documents are kept encoded, so a value is checked and copied as the
# other backends do: a caller changing its object later does not change what was stored.


class MemoryStore:
    def __init__(self) -> None:
        self._documents: dict[str, str] = {}
        self._logs: dict[str, list[str]] = {}
        self._stats_matchups: dict[str, dict[str, Any]] = {}
        self._stats_games: dict[str, list[dict[str, Any]]] = {}
        self._stats_steps: dict[str, list[dict[str, Any]]] = {}
        self._stats_training_runs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def put(self, key: str, value: Any, *, replace: bool = False) -> None:
        text = encode(check(key), value)
        with self._lock:
            if not replace and key in self._documents:
                raise DocumentExists(key)
            self._documents[key] = text

    def put_many(self, values: Mapping[str, Any]) -> None:
        texts = {check(key): encode(key, value) for key, value in values.items()}
        with self._lock:
            if there := [key for key in texts if key in self._documents]:
                raise DocumentExists(", ".join(there))
            self._documents.update(texts)

    def get(self, key: str) -> Any | None:
        if kind(check(key)) == LOG:
            raise ValueError(f"{key} is a log: read it with read_log")
        text = self._documents.get(key)
        return None if text is None else decode(key, text)

    def get_many(self, keys: Sequence[str]) -> dict[str, Any]:
        return {key: value for key in keys if (value := self.get(key)) is not None}

    def exists(self, key: str) -> bool:
        return check(key) in self._documents or key in self._logs

    def keys(self, prefix: str = "") -> list[str]:
        check_prefix(prefix)
        with self._lock:
            return sorted(key for key in [*self._documents, *self._logs] if under(key, prefix))

    def append(self, key: str, record: Any) -> None:
        self.append_many(key, [record])

    def append_many(self, key: str, records: Sequence[Any]) -> None:
        lines = [encode_record(check(key), record) for record in records]
        with self._lock:
            self._logs.setdefault(key, []).extend(lines)

    def read_log(self, key: str) -> list[Any]:
        check_log(check(key))
        with self._lock:
            return [json.loads(line) for line in self._logs.get(key, [])]

    def delete(self, prefix: str) -> int:
        clean = check_prefix(prefix)
        check_prefix_to_delete(clean)
        with self._lock:
            gone = [key for key in [*self._documents, *self._logs] if under(key, clean)]
            for key in gone:
                self._documents.pop(key, None)
                self._logs.pop(key, None)
            for folder in [folder for folder in self._stats_matchups if under(folder, clean)]:
                self._stats_matchups.pop(folder, None)
                self._stats_games.pop(folder, None)
                self._stats_steps.pop(folder, None)
            for folder in [folder for folder in self._stats_training_runs if under(folder, clean)]:
                self._stats_training_runs.pop(folder, None)
        return len(gone)

    def upsert_matchup_stats(
        self,
        matchup: Mapping[str, Any],
        games: Sequence[Mapping[str, Any]] = (),
        steps: Sequence[Mapping[str, Any]] = (),
    ) -> None:
        folder = matchup["folder"]
        with self._lock:
            self._stats_matchups[folder] = dict(matchup)
            self._stats_games[folder] = [dict(row) for row in games]
            self._stats_steps[folder] = [dict(row) for row in steps]

    def upsert_training_run_stats(self, run: Mapping[str, Any]) -> None:
        with self._lock:
            self._stats_training_runs[run["folder"]] = dict(run)

    def delete_matchup_stats(self, folder: str) -> int:
        with self._lock:
            existed = folder in self._stats_matchups
            self._stats_matchups.pop(folder, None)
            self._stats_games.pop(folder, None)
            self._stats_steps.pop(folder, None)
            return int(existed)

    def stale_matchup_folders(self, *, experiment: str | None = None, stats_version: int = 1, benchmarks_only: bool = True) -> list[str]:
        with self._lock:
            stale: list[str] = []
            for key, raw in sorted(self._documents.items()):
                if not key.endswith("/metadata.json") or not key.startswith("results/"):
                    continue
                meta = json.loads(raw)
                if benchmarks_only and meta.get("place") is not None:
                    continue
                if experiment is not None and meta.get("experiment") != experiment:
                    continue
                folder = key.rsplit("/", 1)[0]
                game_count = sum(1 for doc in self._documents if doc.startswith(f"{folder}/game_") and doc.endswith(".json"))
                current = self._stats_matchups.get(folder)
                if current is None or current.get("source_n_games") != game_count or current.get("stats_version") != stats_version:
                    stale.append(folder)
            return stale
