from __future__ import annotations

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from conftest import SCHEMA
from records import DOCUMENTS, RUN
from sqlalchemy import text

from plystore.postgres import migrations, schema, stats
from plystore.postgres.store import PostgresStore

# What only the database backend does: rows in typed tables, history of replaced records, deleting with every child row, texts kept once,
# and refusing a schema of another migration. The contract every backend shares is in test_contract.py.

pytestmark = pytest.mark.postgres

GAME = "results/benchmarks/ttt/tic_tac_toe_100/llm_x_optimal/game_1.json"
METADATA = "results/benchmarks/ttt/tic_tac_toe_100/llm_x_optimal/metadata.json"
CODEBOOK = "analysis/ttt/reasoning/codebook.final-v1.manual.json"


def count(store: PostgresStore, sql: str) -> int:
    with store.engine.connect() as conn:
        return conn.execute(text(sql)).scalar_one()


def test_a_record_is_kept_in_typed_rows(postgres: PostgresStore) -> None:
    postgres.put(GAME, DOCUMENTS[GAME])
    with postgres.engine.connect() as conn:
        game = conn.execute(text("SELECT folder, game_round, i_player, end_result, has_ending, extra FROM games")).one()
        steps = conn.execute(text("SELECT seq, move, input_tokens, data_reasoning_trace FROM game_steps ORDER BY position")).all()
    assert tuple(game) == ("results/benchmarks/ttt/tic_tac_toe_100/llm_x_optimal", 1, "llm:x", 2, True, None)
    assert [tuple(step) for step in steps] == [(1, "x(1,1)", 300, "centre"), (2, "o(0,0)", None, None), (3, "FAIL: Refusal (none)", None, None)]
    assert count(postgres, "SELECT count(*) FROM step_calls") == 2


def test_games_join_their_matchup_by_folder(postgres: PostgresStore) -> None:
    postgres.put_many({GAME: DOCUMENTS[GAME], METADATA: DOCUMENTS[METADATA]})
    sql = "SELECT m.i_config, count(*), avg((g.end_result = 0)::int) FROM games g JOIN matchups m USING (folder) GROUP BY m.i_config"
    with postgres.engine.connect() as conn:
        assert [tuple(row) for row in conn.execute(text(sql))] == [("llm:x", 1, 0)]


def test_a_replaced_record_drops_its_old_rows_unless_its_format_keeps_history(postgres: PostgresStore) -> None:
    postgres.put(METADATA, DOCUMENTS[METADATA])
    postgres.put(METADATA, {**DOCUMENTS[METADATA], "completed": [1, 2, 3, 4]}, replace=True)
    assert count(postgres, "SELECT count(*) FROM matchups") == 1
    assert count(postgres, "SELECT count(*) FROM matchup_metrics") == 2
    first = DOCUMENTS[CODEBOOK]
    postgres.put(CODEBOOK, first)
    postgres.put(CODEBOOK, {**first, "version": "next", "codes": first["codes"][:1]}, replace=True)
    postgres.put(CODEBOOK, {**first, "version": "last", "codes": []}, replace=True)
    assert (postgres.get(CODEBOOK) or {}).get("version") == "last"
    with postgres.engine.connect() as conn:
        saves = conn.execute(text("SELECT c.version, count(k.id) FROM codebooks c LEFT JOIN codebook_codes k ON k.parent_id = c.id GROUP BY c.id ORDER BY c.id")).all()
    assert [tuple(save) for save in saves] == [("94d9f9cc399f", 2), ("next", 1), ("last", 0)]


def test_delete_removes_every_row_under_the_prefix(postgres: PostgresStore) -> None:
    run = {key: value for key, value in DOCUMENTS.items() if key.startswith(RUN)}
    postgres.put_many(run)
    assert count(postgres, "SELECT count(*) FROM learner_states") > 0
    assert postgres.delete(RUN) == len(run)
    for table in [
        "records",
        "games",
        "game_steps",
        "game_players",
        "matchups",
        "matchup_sessions_packages",
        "learner_states",
        "learner_updates",
        "update_writes",
    ]:
        assert count(postgres, f"SELECT count(*) FROM {table}") == 0, table


def test_a_shared_text_is_kept_once(postgres: PostgresStore) -> None:
    postgres.put(GAME, DOCUMENTS[GAME])
    postgres.put(GAME.replace("game_1", "game_2"), DOCUMENTS[GAME])
    # the step's system message and the two calls' (the same text): one row
    assert count(postgres, "SELECT count(*) FROM texts") == 2
    assert count(postgres, "SELECT count(DISTINCT data_system_message) FROM game_steps") == 1


def test_a_schema_of_another_migration_is_refused(postgres: PostgresStore, postgres_url: str) -> None:
    with pytest.raises(RuntimeError, match="plystore-admin migrate"):
        PostgresStore(postgres_url, "plystore_not_migrated")
    with postgres.engine.begin() as conn:
        conn.execute(text(f"UPDATE {SCHEMA}.alembic_version SET version_num = 'other'"))
    try:
        with pytest.raises(RuntimeError, match="at migration other"):
            PostgresStore(postgres_url, SCHEMA)
    finally:
        with postgres.engine.begin() as conn:
            conn.execute(text(f"UPDATE {SCHEMA}.alembic_version SET version_num = :head"), {"head": migrations.head()})


def test_the_migrations_create_what_the_formats_describe(postgres: PostgresStore) -> None:
    # a format changed without a new migration (plystore-admin revision) fails here
    with postgres.engine.connect() as conn:
        context = MigrationContext.configure(conn, opts={"include_name": lambda name, kind, _: not (kind == "table" and name == "alembic_version")})
        assert compare_metadata(context, schema.METADATA) == []


def _sample_matchup_stats(folder: str, source_n_games: int = 1, stats_version: int = 1) -> dict[str, object]:
    return {
        "folder": folder,
        "experiment": "ttt",
        "game_config": "tic_tac_toe",
        "game_type": "tic_tac_toe",
        "parent_game_type": None,
        "is_obfuscation": False,
        "is_solvable": True,
        "game_params": {},
        "i_config": "llm:x",
        "o_config": "optimal",
        "i_player_hash": "a1b2c3d4e5f6",
        "o_player_hash": "f6e5d4c3b2a1",
        "i_player_type": "LLM",
        "o_player_type": "OPTIMAL",
        "i_player_params": {},
        "o_player_params": {},
        "i_provider": "openai",
        "i_model": "gpt-5",
        "i_model_key": "openai:gpt-5",
        "i_thinking_enabled": False,
        "i_reasoning_effort": None,
        "o_provider": None,
        "o_model": None,
        "o_model_key": None,
        "o_thinking_enabled": False,
        "o_reasoning_effort": None,
        "n_games": source_n_games,
        "total_moves": 3,
        "i_llm_calls": 2,
        "i_input_tokens": 300,
        "i_output_tokens": 50,
        "i_cost_usd": 0.001,
        "o_llm_calls": 0,
        "o_input_tokens": 0,
        "o_output_tokens": 0,
        "o_cost_usd": None,
        "win_rate": 0.0,
        "draw_rate": 1.0,
        "loss_rate": 0.0,
        "fail_rate": 0.0,
        "score": 0.5,
        "optimality_rate": 0.5,
        "optimality_rate_non_trivial": 0.5,
        "regret": 0.25,
        "recognition_rate": None,
        "input_tokens_per_move": 150.0,
        "input_tokens_n": 2,
        "output_tokens_per_move": 25.0,
        "output_tokens_n": 2,
        "metrics": {"combined": {"nGames": source_n_games}, "iFirst": {"nGames": source_n_games}, "iSecond": {"nGames": 0}},
        "source_n_games": source_n_games,
        "stats_version": stats_version,
    }


def test_stats_upsert_staleness_and_delete_cleanup(postgres: PostgresStore) -> None:
    folder = "results/benchmarks/ttt/tic_tac_toe_100/llm_x_optimal"
    postgres.put_many({GAME: DOCUMENTS[GAME], METADATA: DOCUMENTS[METADATA]})
    assert stats.stale_matchup_folders(postgres.engine) == [folder]
    assert stats.stale_matchup_folders(postgres.engine, experiment="other") == []

    stats.upsert_matchup_stats(
        postgres.engine,
        _sample_matchup_stats(folder, source_n_games=1),
        games=[{"folder": folder, "game_round": 1, "total_moves": 3, "total_input_tokens": 300, "total_output_tokens": 50}],
        steps=[
            {"folder": folder, "game_round": 1, "seq": 1, "state_class": "decision", "is_trivial": False, "is_optimal": True, "regret": 0.0},
            {"folder": folder, "game_round": 1, "seq": 3, "state_class": "decision", "is_trivial": False, "is_optimal": False, "regret": 0.5},
        ],
    )
    assert stats.stale_matchup_folders(postgres.engine) == []
    assert count(postgres, "SELECT count(*) FROM stats_games") == 1
    assert count(postgres, "SELECT count(*) FROM stats_steps") == 2

    # Replacing stats updates the matchup row and replaces child game/step rows cleanly.
    postgres.upsert_matchup_stats(
        _sample_matchup_stats(folder, source_n_games=1, stats_version=2),
        games=[{"folder": folder, "game_round": 1, "total_moves": 3, "total_input_tokens": 300, "total_output_tokens": 50}],
        steps=[{"folder": folder, "game_round": 1, "seq": 1, "state_class": "decision", "is_trivial": False, "is_optimal": True, "regret": 0.0}],
    )
    assert stats.stale_matchup_folders(postgres.engine, stats_version=2) == []
    assert stats.stale_matchup_folders(postgres.engine, stats_version=3) == [folder]
    assert count(postgres, "SELECT count(*) FROM stats_steps") == 1

    # Adding another game marks the folder stale again.
    postgres.put(GAME.replace("game_1", "game_2"), DOCUMENTS[GAME])
    assert stats.stale_matchup_folders(postgres.engine, stats_version=2) == [folder]

    # Training run stats upsert + delete(prefix) cleans up derived stats tables too.
    stats.upsert_training_run_stats(
        postgres.engine,
        {
            "folder": f"{folder}/run_0",
            "experiment": "ttt",
            "game_config": "tic_tac_toe",
            "trainee_config": "llm:x",
            "trainer_config": "optimal",
            "training_config": "default",
            "replicate": 0,
            "n_epochs": 1,
            "total_games": 10,
            "metrics": {"epochs": []},
            "source_n_games": 10,
            "stats_version": 1,
        },
    )
    assert count(postgres, "SELECT count(*) FROM stats_training_runs") == 1

    postgres.delete("results/benchmarks/ttt")
    for table in ("stats_matchups", "stats_games", "stats_steps", "stats_training_runs"):
        assert count(postgres, f"SELECT count(*) FROM {table}") == 0, table
