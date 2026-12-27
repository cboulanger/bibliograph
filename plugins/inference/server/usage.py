"""Counts how much the language models are used."""

import sqlite3
from datetime import UTC, datetime, timedelta

from bibliograph.plugin_api import Database
from inference_kit import InferenceCall
from pydantic import BaseModel

KEEP = timedelta(days=730)


class UsageRow(BaseModel):
    """What a user has done with a model."""

    user: str
    """Name of the user"""
    provider: str
    model: str
    calls: int
    failed: int
    """Calls without an answer"""
    input_tokens: int
    output_tokens: int
    own_key: bool
    """Whether the user has used a key of their own"""


def create_table(connection: sqlite3.Connection) -> None:
    """The table with one row for each call. It contains nothing of what was sent."""
    connection.execute("""
        CREATE TABLE inference_usage (
            time TEXT NOT NULL,
            user TEXT NOT NULL,
            provider TEXT NOT NULL,
            model TEXT NOT NULL,
            purpose TEXT NOT NULL,
            own_key INTEGER NOT NULL,
            outcome TEXT NOT NULL,
            input_tokens INTEGER,
            output_tokens INTEGER,
            duration_ms INTEGER NOT NULL
        )
    """)
    connection.execute("CREATE INDEX inference_usage_time ON inference_usage (time)")


class UsageStore:
    """The calls of the last two years."""

    def __init__(self, database: Database):
        self._database = database

    def add(self, call: InferenceCall) -> None:
        """Store a call, and delete those that are too old."""
        now = datetime.now(UTC)
        with self._database.write() as connection:
            connection.execute("DELETE FROM inference_usage WHERE time < ?", ((now - KEEP).isoformat(),))
            connection.execute(
                "INSERT INTO inference_usage VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    now.isoformat(),
                    call.username,
                    call.provider_id,
                    call.model_id,
                    call.context.feature or "",
                    call.own_key,
                    call.outcome,
                    call.usage.prompt_tokens,
                    call.usage.completion_tokens,
                    call.duration_ms,
                ),
            )

    def summary(self, days: int, user_id: str | None, names: dict[str, str]) -> list[UsageRow]:
        """The sums by user, provider and model, the largest first.

        Args:
            days: How far to look back
            user_id: Only this user. None: all
            names: Names of the users by their IDs
        """
        since = (datetime.now(UTC) - timedelta(days=days)).isoformat()
        with self._database.read() as connection:
            rows = connection.execute(
                """
                SELECT user, provider, model, own_key, count(*) AS calls, sum(outcome != 'ok') AS failed,
                    coalesce(sum(input_tokens), 0) AS input_tokens, coalesce(sum(output_tokens), 0) AS output_tokens
                FROM inference_usage WHERE time >= ? AND (? IS NULL OR user = ?)
                GROUP BY user, provider, model, own_key
                ORDER BY sum(coalesce(input_tokens, 0) + coalesce(output_tokens, 0)) DESC, calls DESC
                """,
                (since, user_id, user_id),
            ).fetchall()
        return [UsageRow(**{**dict(row), "user": names.get(row["user"], row["user"])}) for row in rows]
