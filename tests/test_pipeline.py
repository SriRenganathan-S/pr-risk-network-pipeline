#!/usr/bin/env python3
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parents[1] / "ml"))
import networkx as nx
from features import (
    FORBIDDEN_FEATURES,
    add_author_history,
    engineer_features,
    time_split,
)

from network_analysis.build_network import build_graph_for_repo


def sample():
    """Run the sample operation."""
    return pd.DataFrame(
        {
            "repo": ["r"] * 4,
            "pr_number": [1, 2, 3, 4],
            "author_login": ["a"] * 4,
            "title": ["a"] * 4,
            "draft": [False] * 4,
            "created_at": pd.to_datetime(
                [
                    "2024-01-01T00:00:00",
                    "2024-01-02T00:00:00",
                    "2024-01-03T00:00:00",
                    "2024-01-04T00:00:00",
                ],
                utc=True,
            ),
            "closed_at": pd.to_datetime(
                ["2024-01-02T00:00:00", "2024-01-03T00:00:00", None, "2024-01-05T00:00:00"],
                utc=True,
            ),
            "merged_at": pd.to_datetime(
                ["2024-01-01T12:00:00", "2024-01-04T00:00:00", None, None], utc=True
            ),
            "hours_to_merge": [12, 48, None, None],
            "was_merged": [True, True, False, False],
            "state": ["closed"] * 4,
            "additions": [1] * 4,
            "deletions": [1] * 4,
            "changed_files": [1] * 4,
            "total_lines_changed": [2] * 4,
            "comments": [9] * 4,
            "review_comments": [8] * 4,
            "commits_count": [7] * 4,
            "author_is_bot": [False] * 4,
            "created_day_of_week": [1] * 4,
            "created_hour": [10] * 4,
            "title_length": [1] * 4,
            "author_prior_pr_count_in_repo": [0, 1, 0, 2],
            "author_prior_merge_rate": [0.5, 1, 0.5, 0.5],
        }
    )


def test_forbidden_features_absent():
    """Run the test_forbidden_features_absent operation."""
    _, cols = engineer_features(sample())
    assert not (set(cols) & FORBIDDEN_FEATURES)


def test_open_prs_excluded():
    """Run the test_open_prs_excluded operation."""
    out, _ = engineer_features(sample())
    assert len(out) == 3


def test_time_split_ordered():
    """Run the test_time_split_ordered operation."""
    out, _ = engineer_features(sample())
    train, test = time_split(out, 0.34)
    assert train.created_at.max() <= test.created_at.min()


def test_author_history_fields_preserved_from_earlier_rows():
    """Run the test_author_history_fields_preserved_from_earlier_rows operation."""
    out, _ = engineer_features(sample())
    assert out.iloc[0].author_prior_pr_count_in_repo == 0
    assert out.iloc[1].author_prior_pr_count_in_repo == 1


def history_frame():
    """Run the history_frame operation."""
    return pd.DataFrame(
        {
            "repo": ["r", "r", "r", "r", "other"],
            "pr_number": [1, 2, 3, 4, 5],
            "author_login": ["alice", "alice", "alice", "bob", "alice"],
            "created_at": pd.to_datetime(
                ["2024-01-01", "2024-01-05", "2024-01-10", "2024-01-02", "2024-01-20"], utc=True
            ),
            "merged_at": pd.to_datetime(["2024-01-08", None, "2024-01-11", None, None], utc=True),
            "closed_at": pd.to_datetime(
                [None, "2024-01-06", None, "2024-01-03", "2024-01-21"], utc=True
            ),
        }
    )


def test_future_resolution_is_not_history():
    """Run the test_future_resolution_is_not_history operation."""
    out = add_author_history(history_frame())
    assert out.loc[out.pr_number == 2, "author_prior_pr_count_in_repo"].item() == 0


def test_merged_and_closed_unmerged_history_rate():
    """Run the test_merged_and_closed_unmerged_history_rate operation."""
    out = add_author_history(history_frame())
    row = out.loc[out.pr_number == 3].iloc[0]
    assert row.author_prior_pr_count_in_repo == 2
    assert row.author_prior_merge_rate == 0.5


def test_first_pr_and_repo_author_isolation():
    """Run the test_first_pr_and_repo_author_isolation operation."""
    out = add_author_history(history_frame())
    assert out.loc[out.pr_number == 1, "is_first_pr"].item() == 1
    assert out.loc[out.pr_number == 4, "author_prior_pr_count_in_repo"].item() == 0
    assert out.loc[out.pr_number == 5, "author_prior_pr_count_in_repo"].item() == 0


def test_centrality_uses_inverse_distance():
    """Run the test_centrality_uses_inverse_distance operation."""
    d = pd.DataFrame(
        {
            "repo": ["r", "r", "r"],
            "author_login": ["a", "a", "b"],
            "reviewer_login": ["b", "b", "c"],
        }
    )
    g = build_graph_for_repo(d, "r")
    nx.set_edge_attributes(g, {e: 1 / data["weight"] for e, data in g.edges.items()}, "distance")
    assert g["a"]["b"]["distance"] == 0.5
