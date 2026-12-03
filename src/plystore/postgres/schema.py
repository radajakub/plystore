from __future__ import annotations

from sqlalchemy import BigInteger, Boolean, Column, DateTime, Double, ForeignKey, Identity, Index, Integer, MetaData, SmallInteger, Table, Text, func, text
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.types import TypeEngine

from plystore import mapping
from plystore.formats import FORMATS

# The tables of every format (formats/), generated from the formats themselves, so the mapping and the database cannot drift apart; the migrations
# (migrations/versions) are generated from this metadata (plystore-admin revision). Tables carry no schema: a connection sets its search_path
# to the schema of the repo it writes for, and every schema has every table.
#
# - records: one row per key, the catalog (keys, exists, delete). Every root row references its key there, ON DELETE CASCADE, and every child
#   row its parent: deleting a prefix of records deletes everything under it.
# - texts: SHARED columns hold the sha256 of their text; the text is kept here once.
# - a format's root table: key, folder (records link by folder), saved, `replaced` for formats that keep history, the columns, extra.
# - a child table: parent_id, position (order in the list or dict), part (which node of several sharing it), its dict key columns.
# - unmapped / unmapped_lines: documents and log records no format keeps, whole.

KEY = Text(collation="C")  # byte order: prefix ranges and sorting as Python sorts str


def _type(kind: str) -> TypeEngine:
    if kind in (mapping.STR, mapping.SHARED):
        return Text()
    if kind == mapping.INT:
        return BigInteger()
    if kind == mapping.FLOAT:
        return Double()
    if kind == mapping.BOOL:
        return Boolean()
    if kind == mapping.JSON:
        return JSONB(none_as_null=True)
    if kind == mapping.STRS:
        return ARRAY(Text())
    if kind == mapping.INTS:
        return ARRAY(BigInteger())
    if kind == "shape":
        return SmallInteger()
    raise ValueError(f"unknown column type {kind}")


UNMAPPED = mapping.Table("unmapped", None, {"data": mapping.JSON, "text": mapping.STR})
UNMAPPED_LINES = mapping.Table("unmapped_lines", None, {"data": mapping.JSON}, log=True)
STATS_TABLES = ("stats_matchups", "stats_games", "stats_steps", "stats_training_runs")


def definitions(formats: tuple[mapping.Format, ...] = FORMATS) -> dict[str, mapping.Table]:
    return {**mapping.tables(formats), UNMAPPED.name: UNMAPPED, UNMAPPED_LINES.name: UNMAPPED_LINES}


def _add_stats_tables(metadata: MetaData) -> None:
    # Derived precomputed statistics per matchup, game, step and training run: populated by plybench-stats (and plyagents) so readers (web, analysis)
    # get summary metrics and confidence intervals in one fast query while still reading raw games and steps from the same schema.
    Table(
        "stats_matchups",
        metadata,
        Column("folder", KEY, primary_key=True),
        Column("experiment", Text, nullable=False),
        Column("game_config", Text, nullable=False),
        Column("game_type", Text, nullable=False),
        Column("parent_game_type", Text, nullable=True),
        Column("is_obfuscation", Boolean, nullable=False),
        Column("is_solvable", Boolean, nullable=False),
        Column("game_params", JSONB(none_as_null=True), nullable=True),
        Column("i_config", Text, nullable=False),
        Column("o_config", Text, nullable=False),
        Column("i_player_hash", Text, nullable=True),
        Column("o_player_hash", Text, nullable=True),
        Column("i_player_type", Text, nullable=False),
        Column("o_player_type", Text, nullable=False),
        Column("i_player_params", JSONB(none_as_null=True), nullable=True),
        Column("o_player_params", JSONB(none_as_null=True), nullable=True),
        Column("i_provider", Text, nullable=True),
        Column("i_model", Text, nullable=True),
        Column("i_model_key", Text, nullable=True),
        Column("i_thinking_enabled", Boolean, nullable=False),
        Column("i_reasoning_effort", Text, nullable=True),
        Column("o_provider", Text, nullable=True),
        Column("o_model", Text, nullable=True),
        Column("o_model_key", Text, nullable=True),
        Column("o_thinking_enabled", Boolean, nullable=False),
        Column("o_reasoning_effort", Text, nullable=True),
        Column("n_games", Integer, nullable=False),
        Column("total_moves", Integer, nullable=False),
        Column("i_llm_calls", Integer, nullable=False),
        Column("i_input_tokens", BigInteger, nullable=False),
        Column("i_output_tokens", BigInteger, nullable=False),
        Column("i_cost_usd", Double, nullable=True),
        Column("o_llm_calls", Integer, nullable=False),
        Column("o_input_tokens", BigInteger, nullable=False),
        Column("o_output_tokens", BigInteger, nullable=False),
        Column("o_cost_usd", Double, nullable=True),
        Column("win_rate", Double, nullable=True),
        Column("draw_rate", Double, nullable=True),
        Column("loss_rate", Double, nullable=True),
        Column("fail_rate", Double, nullable=True),
        Column("score", Double, nullable=True),
        Column("optimality_rate", Double, nullable=True),
        Column("optimality_rate_non_trivial", Double, nullable=True),
        Column("regret", Double, nullable=True),
        Column("recognition_rate", Double, nullable=True),
        Column("input_tokens_per_move", Double, nullable=True),
        Column("input_tokens_n", Integer, nullable=True),
        Column("output_tokens_per_move", Double, nullable=True),
        Column("output_tokens_n", Integer, nullable=True),
        Column("metrics", JSONB(none_as_null=True), nullable=False),
        Column("source_n_games", Integer, nullable=False),
        Column("stats_version", Integer, nullable=False),
        Column("computed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
        Index("stats_matchups_experiment", "experiment"),
        Index("stats_matchups_game_opp", "game_config", "o_config"),
        Index("stats_matchups_i_model", "i_model_key"),
    )
    Table(
        "stats_games",
        metadata,
        Column("folder", KEY, ForeignKey("stats_matchups.folder", ondelete="CASCADE"), primary_key=True),
        Column("game_round", BigInteger, primary_key=True),
        Column("total_moves", Integer, nullable=False),
        Column("total_input_tokens", Integer, nullable=False),
        Column("total_output_tokens", Integer, nullable=False),
        Column("input_tokens_per_move", JSONB(none_as_null=True), nullable=True),
        Column("output_tokens_per_move", JSONB(none_as_null=True), nullable=True),
        Column("optimality_rate", JSONB(none_as_null=True), nullable=True),
        Column("optimality_rate_non_trivial", JSONB(none_as_null=True), nullable=True),
        Column("regret", JSONB(none_as_null=True), nullable=True),
    )
    Table(
        "stats_steps",
        metadata,
        Column("folder", KEY, ForeignKey("stats_matchups.folder", ondelete="CASCADE"), primary_key=True),
        Column("game_round", BigInteger, primary_key=True),
        Column("seq", Integer, primary_key=True),
        Column("state_class", Text, nullable=True),
        Column("is_trivial", Boolean, nullable=True),
        Column("is_optimal", Boolean, nullable=True),
        Column("regret", Double, nullable=True),
    )
    Table(
        "stats_training_runs",
        metadata,
        Column("folder", KEY, primary_key=True),
        Column("experiment", Text, nullable=False),
        Column("game_config", Text, nullable=False),
        Column("trainee_config", Text, nullable=False),
        Column("trainer_config", Text, nullable=False),
        Column("training_config", Text, nullable=False),
        Column("replicate", Integer, nullable=False),
        Column("n_epochs", Integer, nullable=False),
        Column("total_games", Integer, nullable=False),
        Column("metrics", JSONB(none_as_null=True), nullable=False),
        Column("source_n_games", Integer, nullable=False),
        Column("stats_version", Integer, nullable=False),
        Column("computed_at", DateTime(timezone=True), nullable=False, server_default=func.now()),
        Index("stats_training_runs_experiment", "experiment"),
        Index("stats_training_runs_game", "game_config"),
    )


def build(formats: tuple[mapping.Format, ...] = FORMATS) -> MetaData:
    metadata = MetaData()
    Table(
        "records",
        metadata,
        Column("key", KEY, primary_key=True),
        Column("format", Text, nullable=False),
        Column("saved", DateTime(timezone=True), nullable=False, server_default=func.now()),
    )
    Table("texts", metadata, Column("hash", Text, primary_key=True), Column("text", Text, nullable=False))
    for table in definitions(formats).values():
        columns: list[Column] = [Column("id", BigInteger, Identity(), primary_key=True)]
        indexes: list[Index] = []
        if table.parent is None:
            columns += [
                Column("key", KEY, ForeignKey("records.key", ondelete="CASCADE"), nullable=False),
                Column("folder", KEY, nullable=False),
                Column("saved", DateTime(timezone=True), nullable=False, server_default=func.now()),
            ]
            if table.history:
                columns.append(Column("replaced", DateTime(timezone=True)))
                indexes.append(Index(f"{table.name}_current", "key", unique=True, postgresql_where=text("replaced IS NULL")))
                indexes.append(Index(f"{table.name}_key", "key"))
            else:
                indexes.append(Index(f"{table.name}_key", "key", unique=not table.log))
            indexes.append(Index(f"{table.name}_folder", "folder"))
            if table.name == "games":
                indexes.append(Index("games_folder_round", "folder", "game_round"))
        else:
            columns += [Column("parent_id", BigInteger, ForeignKey(f"{table.parent}.id", ondelete="CASCADE"), nullable=False), Column("position", Integer, nullable=False)]
            if table.part:
                columns.append(Column("part", Text, nullable=False, server_default=""))
            indexes.append(Index(f"{table.name}_parent", "parent_id"))
        columns += [Column(name, _type(kind), nullable=not (table.parent is not None and name in table.by)) for name, kind in table.columns.items()]
        columns.append(Column("extra", JSONB(none_as_null=True)))
        Table(table.name, metadata, *columns, *indexes)
    _add_stats_tables(metadata)
    return metadata


METADATA = build()
