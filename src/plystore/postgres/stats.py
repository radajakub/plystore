from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from sqlalchemy import Engine, delete, func, insert, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from plystore.postgres.schema import METADATA

# Helpers for reading, upserting and finding stale rows in the derived stats_* tables of a plystore schema. Writers (plybench-stats, plyagents)
# call these instead of repeating SQLAlchemy Core boilerplate; readers (plyweb, analysis) query the tables directly via METADATA.

STATS_CHUNK = 2000


def upsert_matchup_stats(
    engine: Engine,
    matchup: Mapping[str, Any],
    games: Sequence[Mapping[str, Any]] = (),
    steps: Sequence[Mapping[str, Any]] = (),
) -> None:
    # Replaces one folder's matchup, game and step stats atomically in a single transaction.
    folder = matchup["folder"]
    stats_matchups = METADATA.tables["stats_matchups"]
    stats_games = METADATA.tables["stats_games"]
    stats_steps = METADATA.tables["stats_steps"]
    values = dict(matchup)
    update_cols = {col: values[col] for col in values if col != "folder"}
    update_cols["computed_at"] = func.now()
    with engine.begin() as conn:
        conn.execute(pg_insert(stats_matchups).values(values).on_conflict_do_update(index_elements=[stats_matchups.c.folder], set_=update_cols))
        conn.execute(delete(stats_games).where(stats_games.c.folder == folder))
        conn.execute(delete(stats_steps).where(stats_steps.c.folder == folder))
        for start in range(0, len(games), STATS_CHUNK):
            conn.execute(insert(stats_games), list(games[start : start + STATS_CHUNK]))
        for start in range(0, len(steps), STATS_CHUNK):
            conn.execute(insert(stats_steps), list(steps[start : start + STATS_CHUNK]))


def upsert_training_run_stats(engine: Engine, run: Mapping[str, Any]) -> None:
    stats_runs = METADATA.tables["stats_training_runs"]
    values = dict(run)
    update_cols = {col: values[col] for col in values if col != "folder"}
    update_cols["computed_at"] = func.now()
    with engine.begin() as conn:
        conn.execute(pg_insert(stats_runs).values(values).on_conflict_do_update(index_elements=[stats_runs.c.folder], set_=update_cols))


def delete_matchup_stats(engine: Engine, folder: str) -> int:
    stats_matchups = METADATA.tables["stats_matchups"]
    with engine.begin() as conn:
        return conn.execute(delete(stats_matchups).where(stats_matchups.c.folder == folder)).rowcount


def stale_matchup_folders(engine: Engine, *, experiment: str | None = None, stats_version: int = 1, benchmarks_only: bool = True) -> list[str]:
    # Returns matchup folders whose stats_matchups row is missing, computed on a different saved game count, or at another stats_version.
    matchups = METADATA.tables["matchups"]
    games = METADATA.tables["games"]
    stats = METADATA.tables["stats_matchups"]
    game_counts = select(games.c.folder, func.count(games.c.id).label("game_count")).group_by(games.c.folder).subquery("game_counts")
    actual_games = func.coalesce(game_counts.c.game_count, 0)
    query = (
        select(matchups.c.folder)
        .select_from(matchups.outerjoin(game_counts, matchups.c.folder == game_counts.c.folder).outerjoin(stats, matchups.c.folder == stats.c.folder))
        .where(or_(stats.c.folder.is_(None), stats.c.source_n_games != actual_games, stats.c.stats_version != stats_version))
        .order_by(matchups.c.folder)
    )
    if benchmarks_only:
        query = query.where(matchups.c.place_phase.is_(None))
    if experiment is not None:
        query = query.where(matchups.c.experiment == experiment)
    with engine.connect() as conn:
        return list(conn.execute(query).scalars())
