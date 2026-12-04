from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from openarm_mcp.config import AdapterConfig, load_config, parse_config
from openarm_mcp.errors import ConfigError


def test_defaults_are_fixed_readonly_stdio():
    assert load_config() == AdapterConfig()
    with pytest.raises(FrozenInstanceError):
        load_config().read_only = False


def test_example_configuration():
    assert load_config(Path(__file__).resolve().parents[1] / "config.example.toml") == AdapterConfig()


@pytest.mark.parametrize("value", [
    None, [], {"robot": {}}, {"adapter": []},
    {"adapter": {"read_only": False}}, {"adapter": {"read_only": 1}},
    {"adapter": {"transport": "http"}}, {"adapter": {"log_level": "TRACE"}},
    {"adapter": {"log_level": []}}, {"adapter": {"tools": ["grasp"]}},
    {"adapter": {"command": "pwd"}}, {"adapter": {"api_key": "SECRET_SENTINEL"}},
    {"adapter": {"base_url": "http://127.0.0.1:18765"}},
])
def test_unsafe_or_invalid_configuration_is_rejected(value):
    with pytest.raises(ConfigError) as error:
        parse_config(value)
    assert "SECRET_SENTINEL" not in str(error.value)


def test_invalid_toml_and_missing_file_are_sanitized(tmp_path):
    p = tmp_path / "bad.toml"
    p.write_text('api_key = "SECRET_SENTINEL')
    for path in [p, tmp_path / "missing"]:
        with pytest.raises(ConfigError) as error:
            load_config(path)
        assert "SECRET_SENTINEL" not in str(error.value)


def test_debug_logging_does_not_enable_sdk_payload_logging(capsys):
    import logging
    from openarm_mcp.server import configure_logging

    try:
        configure_logging(AdapterConfig(log_level="DEBUG"))
        logging.getLogger("mcp.server").debug("SECRET_SENTINEL")
        logging.getLogger("openarm_mcp").debug("safe diagnostic")
        out, err = capsys.readouterr()
        assert out == ""
        assert "safe diagnostic" in err
        assert "SECRET_SENTINEL" not in err
    finally:
        # Do not leave pytest's capture stream attached to the root logger.
        logging.getLogger().handlers.clear()
