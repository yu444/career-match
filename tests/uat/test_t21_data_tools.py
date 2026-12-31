"""UAT for the UC-20 data tools: the real CLI and the page's core script on the same job posts."""

from __future__ import annotations

from pathlib import Path

import test_t12_match_page as t12

RESUME = "Snowflake and pandas"
JOB = "We use Snowflake, dbt, Looker, Airflow, Spark and pandas."
ORDINARY = (
    "Our ads spark interest. Spark joy, Spark your career. We saw pandas at the zoo. Pandas eat bamboo. "
    "A looker-on; Looker-on. Good airflow and a snowflake pattern. DBT therapy."
)


def both(tmp_path: Path, resume: str, job: str) -> list[str]:
    """Return the CLI's lines after checking that the page gives the same."""
    lines = t12.cli_lines(tmp_path, resume, job)
    assert t12.page_lines(tmp_path, [(resume, job)]) == [lines]
    return lines


def test_tc214_data_tools_are_found(tmp_path: Path) -> None:
    """TC-214 the six data tools are found on the CLI and the page."""
    assert both(tmp_path, RESUME, JOB) == [
        "match: 2/6 skills (33%)",
        "have: Snowflake, pandas",
        "missing: dbt, Looker, Apache Airflow, Apache Spark",
    ]


def test_tc215_ordinary_words_are_not_data_tools(tmp_path: Path) -> None:
    """TC-215 ordinary uses of the same words find no listed skill on the CLI and the page."""
    assert both(tmp_path, "Python", ORDINARY) == ["match: no listed skills found in the job description"]
