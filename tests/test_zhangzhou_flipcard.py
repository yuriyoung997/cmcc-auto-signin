# -*- coding: utf-8 -*-
"""漳州专属翻卡抽奖：纯 mock，不触网、不写真实配置/台账。"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _guard  # noqa: F401,E402
import cmcc_zhangzhou as Z  # noqa: E402


class ProtocolTest(unittest.TestCase):
    def test_can_play_status(self):
        self.assertTrue(Z.can_play({"code": "CAN_PLAY"}))
        self.assertFalse(Z.can_play({"code": "CANNOT_PLAY"}))
        self.assertFalse(Z.can_play({}))

    def test_prize_only_from_success_draw(self):
        self.assertEqual(Z._prize_name({"code": "SUCCESS", "data": {"prizeName": "5GB流量包"}}),
                         "5GB流量包")
        self.assertEqual(Z._prize_name({"code": "NOT_WON", "data": None}), "")
        self.assertEqual(Z._prize_name({"code": "SUCCESS", "data": {"activityInfo": {}}}), "")


class RunTest(unittest.TestCase):
    def test_dry_run_never_draws(self):
        with mock.patch.object(Z, "open_session", return_value=("s", "ref")), \
             mock.patch.object(Z, "get_chance", return_value={"code": "CAN_PLAY"}), \
             mock.patch.object(Z, "draw") as d:
            out = Z.run(mock.Mock(phone="13800001234"), dry_run=True)
        d.assert_not_called()
        self.assertTrue(out["can_play"])

    def test_no_chance_skips(self):
        with mock.patch.object(Z, "open_session", return_value=("s", "ref")), \
             mock.patch.object(Z, "get_chance", return_value={"code": "CANNOT_PLAY"}), \
             mock.patch.object(Z, "draw") as d:
            out = Z.run(mock.Mock(phone="13800001234"))
        d.assert_not_called()
        self.assertEqual(out["draws"], 0)

    def test_draws_until_no_chance_and_records_prize(self):
        chances = iter([{"code": "CAN_PLAY"}, {"code": "CAN_PLAY"},
                        {"code": "CANNOT_PLAY"}])
        draws = iter([{"code": "SUCCESS", "data": {"prizeName": "5GB流量包"}},
                      {"code": "NOT_WON", "data": None}])
        with mock.patch.object(Z, "open_session", return_value=("s", "ref")), \
             mock.patch.object(Z, "get_chance", side_effect=lambda s, r: next(chances)), \
             mock.patch.object(Z, "draw", side_effect=lambda s, r: next(draws)), \
             mock.patch.object(Z.time, "sleep"), \
             mock.patch.object(Z, "record_award") as rec:
            out = Z.run(mock.Mock(phone="13800001234"), max_draws=5)
        self.assertEqual(out["draws"], 2)
        self.assertEqual(out["prizes"], ["5GB流量包"])
        rec.assert_called_once_with("13800001234", Z.AWARD_SOURCE, "5GB流量包")

    def test_max_draws_cap(self):
        with mock.patch.object(Z, "open_session", return_value=("s", "ref")), \
             mock.patch.object(Z, "get_chance", return_value={"code": "CAN_PLAY"}), \
             mock.patch.object(Z, "draw", return_value={"code": "NOT_WON"}), \
             mock.patch.object(Z.time, "sleep"):
            out = Z.run(mock.Mock(phone="13800001234"), max_draws=2)
        self.assertEqual(out["draws"], 2)


if __name__ == "__main__":
    unittest.main()
