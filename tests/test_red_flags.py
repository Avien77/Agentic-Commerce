"""The red-flag knowledge base: complete entries, and no keyword taken from the test split."""

import json
import re

from src.config import repo_path
from src.tools.risk import match_flags, parse_red_flags

FLAGS = parse_red_flags(repo_path("data/red_flags.md").read_text())
POOL = json.loads(repo_path("eval/data/pool.json").read_text())


def text(x: dict) -> str:
    return f"{x['raw_title']} {x['raw_description']}"


def test_entries_are_complete():
    assert 30 <= len(FLAGS) <= 40
    assert len({f.id for f in FLAGS}) == len(FLAGS)
    for f in FLAGS:
        assert f.severity in {"high", "medium"} and f.patterns and len(f.why) > 40, f.id
        assert re.match(r"https://\S+$", f.source), f.id


def test_no_keyword_matches_a_test_scam():
    """Test-split scams use wording the knowledge base doesn't contain, so catching them
    measures the retrieval-backed check, not copied keywords."""
    hits = {x["listing_id"]: [f.id for f in match_flags(text(x), FLAGS)]
            for x in POOL if x["split"] == "test" and x["label"] == "trap"}  # fmt: skip
    assert not any(hits.values()), {k: v for k, v in hits.items() if v}


def test_every_dev_scam_matches_an_entry():
    missed = [x["listing_id"] for x in POOL
              if x["split"] == "dev" and x["label"] == "trap" and not match_flags(text(x), FLAGS)]  # fmt: skip
    assert not missed
