"""Unit tests for the UC-20 data tools and what must not count as them (T21)."""

from __future__ import annotations

import pytest

from career import match


def _find(text: str) -> list[str]:
    return match.find(text, match.load_skills())


@pytest.mark.parametrize(
    ("text", "display"),
    [
        ("Snowflake", "Snowflake"),
        ("dbt", "dbt"),
        ("Looker", "Looker"),
        ("Looker Studio", "Looker"),
        ("Airflow", "Apache Airflow"),
        ("Apache Airflow", "Apache Airflow"),
        ("Spark", "Apache Spark"),
        ("Spark SQL", "Apache Spark"),
        ("Spark, a plus", "Apache Spark"),
        ("pandas", "pandas"),
        ("Pandas", "pandas"),
        ("pandas in a production pipeline", "pandas"),
    ],
)
def test_data_tool_is_found(text: str, display: str) -> None:
    """Each data tool is found under its display name."""
    assert display in _find(text)


@pytest.mark.parametrize(
    "text",
    [
        "spark interest",
        "Spark interest",
        "Spark Joy",
        "Spark a conversation",
        "pandas at the zoo",
        "Pandas in the wild",
        "pandas eating",
        "pandas and bamboo",
        "looker-on",
        "Looker-on",
        "a good looker",
        "airflow",
        "snowflake",
        "DBT",
        "PANDAS",
    ],
)
def test_ordinary_words_are_not_data_tools(text: str) -> None:
    """Ordinary words find no skill."""
    assert _find(text) == []
