"""Execute portable model SQL against fixtures; warehouse syntax is checked separately."""

from datetime import date, datetime, timedelta, timezone
from hashlib import md5
from pathlib import Path
import sqlite3

from jinja2 import Environment, StrictUndefined
import pytest


PROJECT = Path(__file__).resolve().parents[1] / "dbt_publisher_intel"


def render_model(path, incremental=False):
    env = Environment(undefined=StrictUndefined)
    context = {
        "config": lambda **kwargs: "",
        "ref": lambda name: name,
        "is_incremental": lambda: incremental,
        "this": "existing_facts",
    }
    macros = "\n".join(p.read_text() for p in (PROJECT / "macros").glob("*.sql"))
    return env.from_string(macros + (PROJECT / path).read_text()).render(**context)


def test_future_snapshot_check_uses_utc_at_local_midnight_boundary():
    # At 7:39pm Pacific on Oct 17, an Oct 18 UTC snapshot is already valid.
    local_time = datetime.fromisoformat("2026-10-17T19:39:05-07:00")
    utc_time = local_time.astimezone(timezone.utc)
    assert local_time.date() < utc_time.date()
    with sqlite3.connect(":memory:") as conn:
        conn.create_function("sysdate", 0, lambda: utc_time.isoformat())
        conn.create_function("to_date", 1, lambda value: value[:10])
        conn.execute(
            "create table fct_daily_video_performance "
            "(performance_pk text, video_id text, snapshot_date text)"
        )
        conn.executemany(
            "insert into fct_daily_video_performance values (?,?,?)",
            [
                ("past", "v1", "2026-10-17"),
                ("today", "v1", "2026-10-18"),
                ("future", "v1", "2026-10-19"),
            ],
        )
        rows = conn.execute(
            render_model("tests/assert_snapshot_date_not_future.sql")
        ).fetchall()
        assert rows == [("future", "v1", "2026-10-19")]


@pytest.fixture
def database():
    with sqlite3.connect(":memory:") as conn:
        conn.row_factory = sqlite3.Row
        conn.create_function(
            "datediff",
            3,
            lambda unit, start, end: (
                (date.fromisoformat(end) - date.fromisoformat(start)).days
                if start and end
                else None
            ),
        )
        conn.create_function(
            "dateadd",
            3,
            lambda unit, days, value: (
                date.fromisoformat(value) + timedelta(days=days)
            ).isoformat(),
        )
        conn.create_function("to_date", 1, lambda value: value)
        conn.create_function("to_char", 2, lambda value, fmt: value)
        conn.create_function("concat", -1, lambda *values: "".join(values))
        conn.create_function("md5", 1, lambda value: md5(value.encode()).hexdigest())
        conn.execute(
            """
            create table stg_youtube__videos (
                video_id text, channel_id text, video_title text, channel_title text,
                published_at text, snapshot_date text, extracted_at text,
                view_count integer, like_count integer, comment_count integer,
                publisher_segment text default 'boutique_technical'
            )
        """
        )
        rows = [
            (
                "v1",
                "ch1",
                "Video",
                "Old name",
                "2020-01-01",
                "2026-09-01",
                "2026-09-01T01:00:00",
                100,
                10,
                2,
            ),
            (
                "v1",
                "ch1",
                "Video",
                "New name",
                "2020-01-01",
                "2026-09-02",
                "2026-09-02T01:00:00",
                130,
                12,
                3,
            ),
            (
                "v1",
                "ch1",
                "Video",
                "New name",
                "2020-01-01",
                "2026-09-05",
                "2026-09-05T01:00:00",
                190,
                15,
                4,
            ),
            (
                "v1",
                "ch1",
                "Video",
                "New name",
                "2020-01-01",
                "2026-09-06",
                "2026-09-06T01:00:00",
                180,
                14,
                3,
            ),
        ]
        conn.executemany(
            "insert into stg_youtube__videos "
            "(video_id,channel_id,video_title,channel_title,published_at,snapshot_date,"
            "extracted_at,view_count,like_count,comment_count) values (?,?,?,?,?,?,?,?,?,?)",
            rows,
        )
        yield conn


def test_daily_changes_distinguish_baselines_gaps_and_corrections(database):
    sql = render_model("models/intermediate/int_daily_video_metrics.sql")
    rows = database.execute(sql).fetchall()
    assert [r["daily_views"] for r in rows] == [None, 30, None, -10]
    assert [r["views_change"] for r in rows] == [None, 30, 60, -10]
    assert [r["days_since_previous_snapshot"] for r in rows] == [None, 1, 3, 1]
    assert [r["daily_likes"] for r in rows] == [None, 2, None, -1]
    assert [r["daily_comments"] for r in rows] == [None, 1, None, -1]
    assert [r["engagement_rate_pct"] for r in rows] == [12.0, 11.5385, 10.0, 9.4444]


def test_channel_rename_does_not_multiply_dimension_rows(database):
    rows = database.execute(render_model("models/marts/dim_channels.sql")).fetchall()
    assert len(rows) == 1
    assert rows[0]["channel_title"] == "New name"
    assert rows[0]["total_tracked_videos"] == 1
    assert rows[0]["publisher_segment"] == "boutique_technical"


def test_missing_counts_do_not_become_zero_growth_or_engagement(database):
    database.execute(
        "update stg_youtube__videos set like_count = null where snapshot_date = '2026-09-02'"
    )
    rows = database.execute(
        render_model("models/intermediate/int_daily_video_metrics.sql")
    ).fetchall()
    assert rows[1]["daily_likes"] is None
    assert rows[1]["engagement_rate_pct"] is None


def test_zero_views_have_unknown_engagement(database):
    database.execute("update stg_youtube__videos set view_count = 0")
    rows = database.execute(
        render_model("models/intermediate/int_daily_video_metrics.sql")
    ).fetchall()
    assert all(row["engagement_rate_pct"] is None for row in rows)


def test_incremental_load_recovers_from_empty_target(database):
    metrics = render_model("models/intermediate/int_daily_video_metrics.sql")
    database.execute("create view int_daily_video_metrics as " + metrics)
    database.execute("create table existing_facts (snapshot_date text)")
    sql = render_model("models/marts/fct_daily_video_performance.sql", incremental=True)
    rows = database.execute(sql).fetchall()
    assert len(rows) == 4
    assert len({r["performance_pk"] for r in rows}) == 4
    database.execute("insert into existing_facts values ('2026-09-06')")
    rows = database.execute(sql).fetchall()
    assert [r["snapshot_date"] for r in rows] == ["2026-09-05", "2026-09-06"]


def test_replayed_older_observation_cannot_replace_latest(database):
    database.execute(
        """
        create table observations (
            video_id text, snapshot_date text, extracted_at text,
            ingested_at text, source_file text, payload_hash text, views integer
        )
    """
    )
    database.executemany(
        "insert into observations values (?,?,?,?,?,?,?)",
        [
            ("v1", "2026-09-01", "2026-09-01T01:00:00", "2026-09-08", "old", "a", 100),
            ("v1", "2026-09-01", "2026-09-01T02:00:00", "2026-09-02", "new", "b", 150),
            ("v1", "2026-09-01", "2026-09-01T02:00:00", "2026-09-02", "new", "c", 151),
        ],
    )
    macro = (PROJECT / "macros/latest_observation_rank.sql").read_text()
    rank = (
        Environment(undefined=StrictUndefined)
        .from_string(macro + "{{ latest_observation_rank() }}")
        .render()
    )
    row = database.execute(
        f"select views from (select *, {rank} as rank from observations) where rank = 1"
    ).fetchone()
    assert row["views"] == 151
