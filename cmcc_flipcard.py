#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""中国移动「山海漳州，感恩四季」翻牌抽奖自动点击。

链路（wx.10086.cn，2026-11-29 抓包实测）：
  1. 复用 qwhdhub 会话（entry 换成翻牌活动页，拿 QWHD_SESSION_TOKEN）
  2. GET /qwhdhub/redeem/getUserChance   → CAN_PLAY / CAN_DO_TASK / CANNOT_PLAY
  3. GET /qwhdhub/lottery/lotterySafely  → 无参数，直接抽
  4. 重复 2~3 直到没有机会

限制：活动限漳州移动（cityCode=0596），到 2026-12-31 结束；每天机会有限，
任务栏（task/list）可补充机会，但抓包里为空、且做任务需真实操作，脚本只负责抽。
中奖后需到「我的卡券」手动点「立即使用」兑换，脚本不代替兑换。

用法：
  python cmcc_flipcard.py --config configs/5693.json            # 只查机会
  python cmcc_flipcard.py --config configs/5693.json --go       # 实际抽
  python cmcc_flipcard.py --all --go                            # 全部账号
"""
from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

import requests

import region
from cmcc_extra import ActConfig, api_call
from cmcc_sign import Config, exchange_session, notify
from common import account_configs, app_base, record_award

log = logging.getLogger("cmcc_flipcard")

FLIPCARD_URL = "https://wx.10086.cn/qwhdhub/flipcard/1026091528?A_C_CODE=SJU8qQs1Lm"
CHANCE_PATH = "/qwhdhub/redeem/getUserChance"
LOTTERY_PATH = "/qwhdhub/lottery/lotterySafely"
MAX_DRAWS = 10  # 防止服务端异常时无限抽


def _session(cfg: Config) -> tuple[requests.Session, str]:
    return exchange_session(ActConfig(cfg, FLIPCARD_URL))


def check_chance(s: requests.Session, referer: str) -> dict:
    return api_call(s, referer, "GET", CHANCE_PATH)


def draw(s: requests.Session, referer: str) -> dict:
    return api_call(s, referer, "GET", LOTTERY_PATH)


def run(cfg: Config, go: bool, max_draws: int = MAX_DRAWS) -> list[str]:
    lines = [f"账号 {cfg.phone[-4:] if cfg.phone else '????'}:"]
    # 活动限漳州移动：已识别为别的地市就不换票了，没识别交给服务端判
    ok, why = region.gate("zhangzhou", cfg)
    if not ok:
        return lines + [f"  {why}"]
    if "未识别" in why:
        lines.append(f"  {why}")
    s, referer = _session(cfg)
    draws = 0
    while draws < max_draws:
        chance = check_chance(s, referer)
        code = str(chance.get("code") or "")
        if code == "CAN_PLAY":
            if not go:
                lines.append("  有机会，可抽（dry-run 未抽）")
                return lines
            result = draw(s, referer)
            draws += 1
            status = str(result.get("status") or result.get("code") or "")
            if status in ("WON", "SUCCESS", "GET_PRIZE"):
                prize = (result.get("data") or {}).get("prizeName") or status
                lines.append(f"  第 {draws} 抽：中奖 {prize}")
                record_award(cfg.phone[-4:], "翻牌抽奖", str(prize), kind="flow")
            elif status == "OPPORTUNITY":
                lines.append(f"  第 {draws} 抽：抽中参与机会（可继续）")
            else:
                lines.append(f"  第 {draws} 抽：{status or '未中奖'}")
            continue
        if code == "CAN_DO_TASK":
            lines.append("  有机会需先做任务（task/list 抓包为空，不代为操作）")
            break
        if code == "CANNOT_PLAY":
            lines.append(f"  今日机会已用完（共抽 {draws} 次）")
            break
        lines.append(f"  查询机会失败：{code} {chance.get('msg') or ''}")
        break
    if draws and go:
        lines.append(f"本次共抽 {draws} 次")
    return lines


def main() -> int:
    from features import blocked
    if blocked("flipcard"):
        return 0
    parser = argparse.ArgumentParser(description="漳州移动翻牌抽奖自动点击")
    parser.add_argument("--config", default="", help="单账号配置")
    parser.add_argument("--all", action="store_true", help="处理 configs 下全部账号")
    parser.add_argument("--go", action="store_true", help="实际抽奖；默认只查机会")
    parser.add_argument("--dry-run", action="store_true", help="仅查询")
    parser.add_argument("--max-draws", type=int, default=MAX_DRAWS)
    parser.add_argument("--no-notify", action="store_true")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")

    go = args.go and not args.dry_run
    paths = (account_configs(app_base() / "configs") if args.all
             else [Path(args.config)] if args.config else [])
    if not paths:
        parser.error("请指定 --config 或 --all")
    failed = 0
    for path in paths:
        if not path.is_file():
            print(f"配置不存在：{path}")
            failed += 1
            continue
        cfg = Config(str(path))
        if err := cfg.validate():
            print(f"{path.stem}: {err}")
            failed += 1
            continue
        try:
            for line in run(cfg, go, args.max_draws):
                print(line)
        except Exception as exc:
            msg = str(exc)
            log.error("%s 抽奖失败: %s", path.stem, msg)
            failed += 1
            if not args.no_notify:
                notify(cfg, "翻牌抽奖失败", f"{msg}\n手机尾号 {cfg.phone[-4:] if cfg.phone else '????'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
