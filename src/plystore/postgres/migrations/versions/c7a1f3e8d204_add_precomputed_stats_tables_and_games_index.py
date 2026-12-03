# add precomputed stats tables and games (folder, game_round) index
from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "c7a1f3e8d204"
down_revision: str | None = "90f393b0252b"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index("games_folder_round", "games", ["folder", "game_round"], unique=False)
    op.create_table(
        "stats_matchups",
        sa.Column("folder", sa.Text(collation="C"), nullable=False),
        sa.Column("experiment", sa.Text(), nullable=False),
        sa.Column("game_config", sa.Text(), nullable=False),
        sa.Column("game_type", sa.Text(), nullable=False),
        sa.Column("parent_game_type", sa.Text(), nullable=True),
        sa.Column("is_obfuscation", sa.Boolean(), nullable=False),
        sa.Column("is_solvable", sa.Boolean(), nullable=False),
        sa.Column("game_params", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column("i_config", sa.Text(), nullable=False),
        sa.Column("o_config", sa.Text(), nullable=False),
        sa.Column("i_player_hash", sa.Text(), nullable=True),
        sa.Column("o_player_hash", sa.Text(), nullable=True),
        sa.Column("i_player_type", sa.Text(), nullable=False),
        sa.Column("o_player_type", sa.Text(), nullable=False),
        sa.Column("i_player_params", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column("o_player_params", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column("i_provider", sa.Text(), nullable=True),
        sa.Column("i_model", sa.Text(), nullable=True),
        sa.Column("i_model_key", sa.Text(), nullable=True),
        sa.Column("i_thinking_enabled", sa.Boolean(), nullable=False),
        sa.Column("i_reasoning_effort", sa.Text(), nullable=True),
        sa.Column("o_provider", sa.Text(), nullable=True),
        sa.Column("o_model", sa.Text(), nullable=True),
        sa.Column("o_model_key", sa.Text(), nullable=True),
        sa.Column("o_thinking_enabled", sa.Boolean(), nullable=False),
        sa.Column("o_reasoning_effort", sa.Text(), nullable=True),
        sa.Column("n_games", sa.Integer(), nullable=False),
        sa.Column("total_moves", sa.Integer(), nullable=False),
        sa.Column("i_llm_calls", sa.Integer(), nullable=False),
        sa.Column("i_input_tokens", sa.BigInteger(), nullable=False),
        sa.Column("i_output_tokens", sa.BigInteger(), nullable=False),
        sa.Column("i_cost_usd", sa.Double(), nullable=True),
        sa.Column("o_llm_calls", sa.Integer(), nullable=False),
        sa.Column("o_input_tokens", sa.BigInteger(), nullable=False),
        sa.Column("o_output_tokens", sa.BigInteger(), nullable=False),
        sa.Column("o_cost_usd", sa.Double(), nullable=True),
        sa.Column("win_rate", sa.Double(), nullable=True),
        sa.Column("draw_rate", sa.Double(), nullable=True),
        sa.Column("loss_rate", sa.Double(), nullable=True),
        sa.Column("fail_rate", sa.Double(), nullable=True),
        sa.Column("score", sa.Double(), nullable=True),
        sa.Column("optimality_rate", sa.Double(), nullable=True),
        sa.Column("optimality_rate_non_trivial", sa.Double(), nullable=True),
        sa.Column("regret", sa.Double(), nullable=True),
        sa.Column("recognition_rate", sa.Double(), nullable=True),
        sa.Column("input_tokens_per_move", sa.Double(), nullable=True),
        sa.Column("input_tokens_n", sa.Integer(), nullable=True),
        sa.Column("output_tokens_per_move", sa.Double(), nullable=True),
        sa.Column("output_tokens_n", sa.Integer(), nullable=True),
        sa.Column("metrics", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=False),
        sa.Column("source_n_games", sa.Integer(), nullable=False),
        sa.Column("stats_version", sa.Integer(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("folder"),
    )
    op.create_index("stats_matchups_experiment", "stats_matchups", ["experiment"], unique=False)
    op.create_index("stats_matchups_game_opp", "stats_matchups", ["game_config", "o_config"], unique=False)
    op.create_index("stats_matchups_i_model", "stats_matchups", ["i_model_key"], unique=False)
    op.create_table(
        "stats_games",
        sa.Column("folder", sa.Text(collation="C"), nullable=False),
        sa.Column("game_round", sa.BigInteger(), nullable=False),
        sa.Column("total_moves", sa.Integer(), nullable=False),
        sa.Column("total_input_tokens", sa.Integer(), nullable=False),
        sa.Column("total_output_tokens", sa.Integer(), nullable=False),
        sa.Column("input_tokens_per_move", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column("output_tokens_per_move", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column("optimality_rate", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column("optimality_rate_non_trivial", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.Column("regret", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
        sa.ForeignKeyConstraint(["folder"], ["stats_matchups.folder"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("folder", "game_round"),
    )
    op.create_table(
        "stats_steps",
        sa.Column("folder", sa.Text(collation="C"), nullable=False),
        sa.Column("game_round", sa.BigInteger(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("state_class", sa.Text(), nullable=True),
        sa.Column("is_trivial", sa.Boolean(), nullable=True),
        sa.Column("is_optimal", sa.Boolean(), nullable=True),
        sa.Column("regret", sa.Double(), nullable=True),
        sa.ForeignKeyConstraint(["folder"], ["stats_matchups.folder"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("folder", "game_round", "seq"),
    )
    op.create_table(
        "stats_training_runs",
        sa.Column("folder", sa.Text(collation="C"), nullable=False),
        sa.Column("experiment", sa.Text(), nullable=False),
        sa.Column("game_config", sa.Text(), nullable=False),
        sa.Column("trainee_config", sa.Text(), nullable=False),
        sa.Column("trainer_config", sa.Text(), nullable=False),
        sa.Column("training_config", sa.Text(), nullable=False),
        sa.Column("replicate", sa.Integer(), nullable=False),
        sa.Column("n_epochs", sa.Integer(), nullable=False),
        sa.Column("total_games", sa.Integer(), nullable=False),
        sa.Column("metrics", postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=False),
        sa.Column("source_n_games", sa.Integer(), nullable=False),
        sa.Column("stats_version", sa.Integer(), nullable=False),
        sa.Column("computed_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("folder"),
    )
    op.create_index("stats_training_runs_experiment", "stats_training_runs", ["experiment"], unique=False)
    op.create_index("stats_training_runs_game", "stats_training_runs", ["game_config"], unique=False)


def downgrade() -> None:
    op.drop_index("stats_training_runs_game", table_name="stats_training_runs")
    op.drop_index("stats_training_runs_experiment", table_name="stats_training_runs")
    op.drop_table("stats_training_runs")
    op.drop_table("stats_steps")
    op.drop_table("stats_games")
    op.drop_index("stats_matchups_i_model", table_name="stats_matchups")
    op.drop_index("stats_matchups_game_opp", table_name="stats_matchups")
    op.drop_index("stats_matchups_experiment", table_name="stats_matchups")
    op.drop_table("stats_matchups")
    op.drop_index("games_folder_round", table_name="games")
