from datetime import date

import pytest

from flaky_detector.config import ConfigError
from flaky_detector.metadata import load_metadata


def write(tmp_path, text):
    p = tmp_path / "meta.yaml"
    p.write_text(text)
    return p


def test_no_path_means_no_metadata():
    assert load_metadata(None) == {}


def test_loads_entries(tmp_path):
    meta = load_metadata(write(tmp_path, """
tests:
  "a.b::test_x":
    ignore: true
    owner: team-a
    date_added: 2026-11-30
  "a.b::test_y": {}
"""))
    x = meta["a.b::test_x"]
    assert (x.ignore, x.owner, x.date_added) == (True, "team-a", date(2026, 11, 30))
    y = meta["a.b::test_y"]
    assert (y.ignore, y.owner, y.date_added) == (False, "", None)


@pytest.mark.parametrize(
    "body",
    [
        '  "a::b":\n    ignore: yes please\n',
        '  "a::b":\n    colour: red\n',
        '  "a::b":\n    date_added: last week\n',
    ],
)
def test_rejects_bad_entries(tmp_path, body):
    with pytest.raises(ConfigError):
        load_metadata(write(tmp_path, "tests:\n" + body))
