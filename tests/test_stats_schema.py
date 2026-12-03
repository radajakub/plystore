from __future__ import annotations

from plystore.memory import MemoryStore
from plystore.postgres import migrations, schema
from plystore.routed import Route, RoutedStore

# Schema, migration and in-memory stats checks that run without a live PostgreSQL server (the full Postgres checks are in test_postgres.py).


def test_stats_tables_and_games_round_index_are_in_metadata() -> None:
    tables = schema.METADATA.tables
    for name in schema.STATS_TABLES:
        assert name in tables
    game_indexes = {str(index.name): [col.name for col in index.columns] for index in tables["games"].indexes}
    assert game_indexes["games_folder_round"] == ["folder", "game_round"]
    matchup_indexes = {str(index.name) for index in tables["stats_matchups"].indexes}
    assert {"stats_matchups_experiment", "stats_matchups_game_opp", "stats_matchups_i_model"} <= matchup_indexes


def test_migration_head_is_linear_and_points_to_stats_revision() -> None:
    assert migrations.head() == "c7a1f3e8d204"


def test_memory_and_routed_store_stats_staleness_and_cleanup() -> None:
    backend = MemoryStore()
    routed = RoutedStore([Route("", backend)])
    folder = "results/benchmarks/ttt/tic_tac_toe_10/llm_opt"
    routed.put(f"{folder}/metadata.json", {"experiment": "ttt", "n_games": 10, "completed": [1]})
    routed.put(f"{folder}/game_1.json", {"game_round": 1})
    assert routed.stale_matchup_folders() == [folder]
    routed.upsert_matchup_stats({"folder": folder, "source_n_games": 1, "stats_version": 1}, games=[{"folder": folder, "game_round": 1}])
    assert routed.stale_matchup_folders() == []
    assert routed.stale_matchup_folders(stats_version=2) == [folder]
    routed.put(f"{folder}/game_2.json", {"game_round": 2})
    assert routed.stale_matchup_folders() == [folder]
    routed.delete("results/benchmarks/ttt")
    assert backend._stats_matchups == {}
