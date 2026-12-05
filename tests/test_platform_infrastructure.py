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


def test_frozen_darwin_ignores_read_only_bundle_data(monkeypatch, tmp_path):
    legacy = tmp_path / 'bundle'
    (legacy / 'gui_data').mkdir(parents=True)
    monkeypatch.setattr(paths, 'code_dir', lambda: legacy)
    monkeypatch.setattr(paths.sys, 'platform', 'darwin')
    monkeypatch.setattr(paths.sys, 'frozen', True, raising=False)
    monkeypatch.setattr(paths.Path, 'home', lambda: tmp_path)
    monkeypatch.delenv('CMCC_DATA_DIR', raising=False)
    assert paths.data_dir() == tmp_path / 'Library' / 'Application Support' / '中国移动自动签到'
    monkeypatch.setenv('CMCC_DATA_DIR', str(tmp_path / 'custom'))
    assert paths.data_dir() == tmp_path / 'custom'


def test_data_and_script_paths_agree_from_other_working_directory(tmp_path):
    import json
    import subprocess
    import sys
    root = Path(common.__file__).resolve().parent
    data = tmp_path / 'data'
    (data / 'configs').mkdir(parents=True)
    (data / 'configs' / 'sample.json').write_text('{}', encoding='utf-8')
    env = os.environ.copy()
    env['CMCC_DATA_DIR'] = str(data)
    env['CMCC_NO_RUNNER_PERSIST'] = '1'
    env['PYTHONPATH'] = str(root)
    code = ('import json, dashboard, run_all, common; '
            'print(json.dumps([str(dashboard.safe_conf_path("configs/sample.json")), '
            'str(run_all.PLATFORMS["qwhd"]["dir"] / "sample.json"), '
            'str(common.script_path("run_all.py"))]))')
    proc = subprocess.run([sys.executable, '-c', code], cwd=tmp_path, env=env,
                          capture_output=True, text=True, encoding='utf-8', timeout=30, check=True)
    paths_seen = json.loads(proc.stdout.splitlines()[-1])
    assert Path(paths_seen[0]) == Path(paths_seen[1]) == data / 'configs' / 'sample.json'
    assert Path(paths_seen[2]) == root / 'run_all.py'
    command = subprocess.run([sys.executable, str(root / 'run_all.py'), '--scheduler-cli', '--help'],
                             cwd=tmp_path, env=env, capture_output=True, timeout=30)
    assert command.returncode == 0
