import pytest

from flaky_detector.config import ConfigError, FlakyConfig, load_config


def write(tmp_path, text):
    p = tmp_path / "flaky.yaml"
    p.write_text(text)
    return p


def test_defaults_when_no_path():
    assert load_config(None) == FlakyConfig()


def test_loads_values(tmp_path):
    text = "min_runs: 4\nwindow: 8\nfail_rate_range: [0.1, 0.9]\nretry_pass: false\n"
    cfg = load_config(write(tmp_path, text))
    assert cfg == FlakyConfig(min_runs=4, window=8, fail_rate_range=(0.1, 0.9), retry_pass=False)


def test_empty_file_gives_defaults(tmp_path):
    assert load_config(write(tmp_path, "")) == FlakyConfig()


@pytest.mark.parametrize(
    "text",
    [
        "min_runs: 0\n",
        "min_runs: 10\nwindow: 5\n",
        "fail_rate_range: [0.9, 0.1]\n",
        "fail_rate_range: [0.1]\n",
        "retry_pass: maybe\n",
        "min_runs: many\n",
        "ignore: ['test_x']\n",  # ignore lives in the metadata file, not here
        "- just\n- a list\n",
    ],
)
def test_rejects_bad_config(tmp_path, text):
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, text))


def test_missing_file_is_a_config_error(tmp_path):
    with pytest.raises(ConfigError):
        load_config(tmp_path / "nope.yaml")


def test_config_is_frozen():
    with pytest.raises(AttributeError):
        FlakyConfig().min_runs = 3  # type: ignore[misc]
