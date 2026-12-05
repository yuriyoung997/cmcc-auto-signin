import multiprocessing
import os
from pathlib import Path

import pytest

import common
import webauth
from cmcc_platform import paths


def _increment(path):
    for _ in range(15):
        common.update_json(path, lambda obj: obj.update(n=obj.get("n", 0) + 1))


def test_process_lock_prevents_lost_updates(tmp_path):
    path = str(tmp_path / "state.json")
    workers = [multiprocessing.Process(target=_increment, args=(path,)) for _ in range(4)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(30)
        assert worker.exitcode == 0
    assert common.load_json(path)["n"] == 60


def test_data_paths(monkeypatch, tmp_path):
    legacy = tmp_path / "old"
    legacy.mkdir()
    monkeypatch.setattr(paths, "code_dir", lambda: legacy)
    monkeypatch.setattr(paths.sys, "platform", "linux")
    monkeypatch.delenv("CMCC_DATA_DIR", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert paths.data_dir() == tmp_path / "xdg" / "中国移动自动签到"
    (legacy / "gui_data").mkdir()
    assert paths.data_dir() == legacy
    monkeypatch.setenv("CMCC_DATA_DIR", str(tmp_path / "override"))
    assert paths.data_dir() == tmp_path / "override"


def test_authentication_and_authorities(tmp_path):
    path = tmp_path / "token"
    token = webauth.create_token(path)
    assert path.read_text() == token
    if os.name != "nt":
        assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        webauth.create_token(path)
    assert webauth.verify_token(token, token)
    assert not webauth.verify_token(token, "wrong")
    assert not webauth.verify_token("", "")
    assert webauth.bind_policy("127.0.0.1", None)
    with pytest.raises(ValueError):
        webauth.bind_policy("0.0.0.0", "")
    assert webauth.bind_policy("0.0.0.0", token)
    assert webauth.valid_host_origin("example.com:443", "https://example.com:443", {"example.com:443"})
    assert not webauth.valid_host_origin("evil.example", None, {"example.com"})
    assert not webauth.valid_host_origin("example.com", "https://evil.example", {"example.com"})
