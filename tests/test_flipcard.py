"""漳州翻牌抽奖（cmcc_flipcard.py）回归测试。

接口路径与状态码来自 2026-11-29 抓包，不发真实网络请求。
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _guard  # noqa: F401,E402  隔离真实全局配置

import cmcc_flipcard as F  # noqa: E402


def cfg():
    c = mock.Mock()
    c.phone = "13800138000"
    return c


class TestFlow(unittest.TestCase):
    def test_dry_run_does_not_draw(self):
        with mock.patch.object(F, "_session", return_value=(mock.Mock(), "ref")), \
             mock.patch.object(F, "check_chance",
                               return_value={"code": "CAN_PLAY"}), \
             mock.patch.object(F, "draw") as draw:
            lines = F.run(cfg(), False)
        draw.assert_not_called()
        self.assertTrue(any("dry-run" in line for line in lines))

    def test_draw_until_no_chance(self):
        chances = [{"code": "CAN_PLAY"}, {"code": "CAN_PLAY"},
                   {"code": "CANNOT_PLAY", "msg": "没有机会"}]
        with mock.patch.object(F, "_session", return_value=(mock.Mock(), "ref")), \
             mock.patch.object(F, "check_chance", side_effect=chances), \
             mock.patch.object(F, "draw", return_value={"code": "NOT_WON", "status": "NOT_WON"}), \
             mock.patch.object(F, "record_award") as record:
            lines = F.run(cfg(), True)
        record.assert_not_called()
        self.assertTrue(any("共抽 2 次" in line for line in lines))

    def test_win_records_award(self):
        with mock.patch.object(F, "_session", return_value=(mock.Mock(), "ref")), \
             mock.patch.object(F, "check_chance",
                               side_effect=[{"code": "CAN_PLAY"}, {"code": "CANNOT_PLAY"}]), \
             mock.patch.object(F, "draw", return_value={
                 "code": "SUCCESS", "status": "WON",
                 "data": {"prizeName": "5GB流量券"}}), \
             mock.patch.object(F, "record_award") as record:
            lines = F.run(cfg(), True)
        record.assert_called_once()
        self.assertTrue(any("中奖" in line for line in lines))

    def test_can_do_task_is_reported(self):
        with mock.patch.object(F, "_session", return_value=(mock.Mock(), "ref")), \
             mock.patch.object(F, "check_chance",
                               return_value={"code": "CAN_DO_TASK"}), \
             mock.patch.object(F, "draw") as draw:
            lines = F.run(cfg(), True)
        draw.assert_not_called()
        self.assertTrue(any("先做任务" in line for line in lines))

    def test_max_draws_stops_loop(self):
        with mock.patch.object(F, "_session", return_value=(mock.Mock(), "ref")), \
             mock.patch.object(F, "check_chance", return_value={"code": "CAN_PLAY"}), \
             mock.patch.object(F, "draw", return_value={"code": "NOT_WON", "status": "NOT_WON"}):
            lines = F.run(cfg(), True, max_draws=3)
        self.assertTrue(any("共抽 3 次" in line for line in lines))


class TestApi(unittest.TestCase):
    def test_paths(self):
        self.assertEqual(F.CHANCE_PATH, "/qwhdhub/redeem/getUserChance")
        self.assertEqual(F.LOTTERY_PATH, "/qwhdhub/lottery/lotterySafely")
        self.assertIn("flipcard/1026091528", F.FLIPCARD_URL)

    def test_chance_is_get(self):
        with mock.patch.object(F, "api_call", return_value={}) as call:
            F.check_chance(mock.Mock(), "ref")
        call.assert_called_once_with(mock.ANY, "ref", "GET", F.CHANCE_PATH)

    def test_draw_is_get(self):
        with mock.patch.object(F, "api_call", return_value={}) as call:
            F.draw(mock.Mock(), "ref")
        call.assert_called_once_with(mock.ANY, "ref", "GET", F.LOTTERY_PATH)


@mock.patch.dict(__import__("os").environ, {"CMCC_ENABLE_WIP": "*"})
class TestMain(unittest.TestCase):
    def _main(self, argv, **patches):
        with mock.patch.object(sys, "argv", ["cmcc_flipcard.py"] + argv):
            return F.main()

    def test_all_uses_app_base_configs(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            (Path(td) / "configs").mkdir()
            (Path(td) / "configs" / "x.json").write_text("{}", encoding="utf-8")
            with mock.patch.object(F, "app_base", return_value=Path(td)),                  mock.patch.object(F, "Config") as C,                  mock.patch.object(F, "run", return_value=[]) as run:
                C.return_value.validate.return_value = None
                rc = self._main(["--all"])
        self.assertEqual(rc, 0)
        run.assert_called_once()
        self.assertEqual(Path(C.call_args[0][0]).parent, Path(td) / "configs")

    def test_exception_returns_nonzero(self):
        with mock.patch.object(F, "Config") as C,              mock.patch.object(Path, "is_file", return_value=True),              mock.patch.object(F, "run", side_effect=RuntimeError("boom")):
            C.return_value.validate.return_value = None
            C.return_value.phone = "13800138000"
            rc = self._main(["--config", "a.json", "--no-notify"])
        self.assertEqual(rc, 1)

    def test_missing_config_returns_nonzero(self):
        self.assertEqual(self._main(["--config", "no_such_file.json"]), 1)


if __name__ == "__main__":
    unittest.main()
