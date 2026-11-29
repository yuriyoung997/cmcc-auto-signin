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


if __name__ == "__main__":
    unittest.main()
