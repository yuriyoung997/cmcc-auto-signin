#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""全国「满意度2026 评价送流量」活动模块（集团渠道 ch=jituan_*）。

接口来自 2026-12-03 的 15:31 / 18:48 两份 ProxyPin 抓包，
域名 wap.fj.10086.cn，鉴权是 BASS H5 的 ``Authorization: Bearer <36位UUID>``。

注意：这是**全国**活动（referer 的 ch=jituan_3 / jituan_38_1100 是集团渠道），
不是漳州专属。漳州专属的是 qwhdhub「山海漳州，感恩四季」的抽奖（5GB 流量包），
由另一个模块负责。

  GET  /bass-cultivateGameServer/satisfaction/getScoreInfo       评分/机会状态
  GET  /bass-cultivateGameServer/satisfaction/getLotteryInfo     奖池与剩余机会
  GET  /bass-cultivateGameServer/satisfaction/getModules         模块列表
  POST /bass-cultivateGameServer/satisfaction/clickGuide         点引导（解锁第一步）
  POST /bass-cultivateGameServer/satisfaction/submitScore        提交评分 → 中奖+1 次机会
  POST /bass-cultivateGameServer/satisfaction/doLottery          消耗机会抽奖
  GET  /bass-cmccTopServer/H5Api/home/share/create               生成分享（可选，默认不调）

POST 体统一为 ``{"appId":0,"timestamp":<毫秒>}``，无签名无加密。
成功码是字符串 "0000"。

流程：clickGuide（未点时）→ submitScore（未评分时，中奖直接入账）→
把 submitScore 送的 1 次机会抽完 → 每次中奖都记入奖品台账。
share/create 需要真实分享才能加次数，默认不调用。

用法：
  python cmcc_satisfaction.py --config configs/6415.json --dry-run
  python cmcc_satisfaction.py --config configs/6415.json
  python cmcc_satisfaction.py --har ProxyPin.har --dry-run     # 从 HAR 提取 bearer
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import re
import sys
import time
from pathlib import Path

import requests

from common import emit_result, load_json, record_award, setup_utf8

setup_utf8()

log = logging.getLogger("satisfaction")

BASE = "https://wap.fj.10086.cn"
SAT = "/bass-cultivateGameServer/satisfaction"
P_SCORE = SAT + "/getScoreInfo"
P_LOTTERY_INFO = SAT + "/getLotteryInfo"
P_MODULES = SAT + "/getModules"
P_GUIDE = SAT + "/clickGuide"
P_SUBMIT = SAT + "/submitScore"
P_DRAW = SAT + "/doLottery"
P_SHARE = "/bass-cmccTopServer/H5Api/home/share/create"

DEFAULT_REFERER = ("https://wap.fj.10086.cn/bass-activityH5/pages/"
                   "satisfaction2026/index?ch=jituan_38_1100")
UA = ("Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) "
      "AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 "
      "wkwebview leadeon/12.5.8/CMCCIT")


class SatisfactionExpired(RuntimeError):
    """Bearer 失效或活动已结束。"""


def make_session(bearer: str, *, referer: str = DEFAULT_REFERER) -> requests.Session:
    s = requests.Session()
    s.trust_env = False
    s.headers.update({
        "User-Agent": UA,
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Origin": "https://wap.fj.10086.cn",
        "Referer": referer,
        "Authorization": "Bearer " + (bearer or "").strip(),
    })
    return s


def api(s: requests.Session, path: str, *, body: dict | None = None) -> dict:
    """调用一个 satisfaction 接口，返回 data 字典。非 0000 抛异常。"""
    url = BASE + path
    try:
        if body is None:
            r = s.get(url, timeout=25)
        else:
            payload = dict(body)
            payload.setdefault("appId", 0)
            payload.setdefault("timestamp", int(time.time() * 1000))
            r = s.post(url, json=payload, timeout=25)
        r.raise_for_status()
        j = r.json()
    except Exception as e:
        raise RuntimeError(f"{path} 请求失败：{e}") from None
    if not isinstance(j, dict):
        raise RuntimeError(f"{path} 响应不是对象")
    if str(j.get("code")) == "401" or any(
            k in str(j.get("msg") or "") for k in ("登录", "过期", "失效")):
        raise SatisfactionExpired(f"{path} 凭证失效：{j.get('msg')}")
    if str(j.get("code")) != "0000":
        raise RuntimeError(f"{path} 失败：{j.get('code')} {j.get('msg') or ''}".strip())
    d = j.get("data")
    return d if isinstance(d, dict) else {}


def get_score_info(s: requests.Session) -> dict:
    return api(s, P_SCORE)


def get_lottery_info(s: requests.Session) -> dict:
    return api(s, P_LOTTERY_INFO)


def get_modules(s: requests.Session) -> dict:
    return api(s, P_MODULES)


def click_guide(s: requests.Session) -> dict:
    return api(s, P_GUIDE, body={})


def submit_score(s: requests.Session, score: int = 7) -> dict:
    """评分值在 URL query 里（抓包实证 ?score=7），body 只有 appId/timestamp。"""
    return api(s, f"{P_SUBMIT}?score={int(score)}", body={})


def do_lottery(s: requests.Session) -> dict:
    return api(s, P_DRAW, body={})


def create_share(s: requests.Session) -> dict:
    return api(s, P_SHARE)


def har_bearer(path) -> str:
    """从 HAR 只读提取 satisfaction 接口的 Bearer，不写盘、不打印。"""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8", errors="ignore"))
    except Exception as e:
        log.warning("HAR 解析失败：%s", e)
        return ""
    for e in (data.get("log") or {}).get("entries") or []:
        if "satisfaction/" not in str((e.get("request") or {}).get("url") or ""):
            continue
        for h in (e.get("request") or {}).get("headers") or []:
            if str(h.get("name") or "").lower() != "authorization":
                continue
            m = re.match(r"Bearer\s+([0-9a-fA-F-]{36})", str(h.get("value") or ""))
            if m:
                return m.group(1)
    return ""


def _record_prize(account: str, data: dict) -> str:
    """中奖结果入账；谢谢参与或无奖名返回空串。"""
    name = str((data or {}).get("prizeName") or "").strip()
    if not name or not (data or {}).get("win"):
        return ""
    record_award(account, "满意度2026（全国）", name)
    return name


def run(cfg: dict, *, bearer: str, dry_run: bool = False,
        max_draws: int = 5) -> dict:
    """跑一个号：点引导 → 评分 → 抽完送的机会。中奖自动入账。"""
    if not bearer:
        return {"plat": "satisfaction2026", "token": "missing", "skipped": True}
    account = str((cfg or {}).get("phone") or "")
    s = make_session(bearer)
    before = get_score_info(s)
    if before.get("activityEnded"):
        return {"plat": "satisfaction2026", "token": "ok",
                "ended": True, "skipped": True}

    out = {
        "plat": "satisfaction2026", "token": "ok",
        "dry_run": bool(dry_run), "guide_clicked": bool(before.get("guideClicked")),
        "has_scored": bool(before.get("hasScored")), "prizes": [], "draws": 0,
    }
    log.info("评分前：hasScored=%s guideClicked=%s 机会=%s",
             out["has_scored"], out["guide_clicked"], before.get("availableChance"))
    if dry_run:
        return out

    if not out["guide_clicked"]:
        click_guide(s)
        out["guide_clicked"] = True
        time.sleep(0.4)

    if not out["has_scored"]:
        prize = _record_prize(account, submit_score(s))
        out["has_scored"] = True
        if prize:
            out["prizes"].append(prize)
            log.info("评分中奖：%s", prize)
        time.sleep(0.6)

    state = get_score_info(s)
    left = int(state.get("availableChance") or 0)
    for _ in range(max(0, min(max_draws, left))):
        got = do_lottery(s)
        out["draws"] += 1
        left = int(got.get("availableChance") or 0)
        prize = _record_prize(account, got)
        if prize:
            out["prizes"].append(prize)
            log.info("抽奖中奖：%s", prize)
        else:
            log.info("抽奖未中")
        if left <= 0:
            break
        time.sleep(0.6)
    return out


def main() -> int:
    from features import blocked
    if blocked("satisfaction"):
        return 0
    ap = argparse.ArgumentParser(description="全国满意度2026 评价送流量（集团渠道）")
    ap.add_argument("--config", default="config.json", help="配置文件（读 phone / bearer）")
    ap.add_argument("--bearer", default=None, help="BASS H5 Bearer（36 位 UUID）")
    ap.add_argument("--har", default=None, help="从 HAR 只读提取 Bearer")
    ap.add_argument("--dry-run", action="store_true", help="只查状态，不评分不抽奖")
    ap.add_argument("--max-draws", type=int, default=5, help="最多抽几次，默认 5")
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s [%(levelname)s] %(message)s",
                        datefmt="%H:%M:%S")
    cfg = load_json(args.config, {}) or {}
    if not isinstance(cfg, dict):
        cfg = {}
    har = har_bearer(args.har) if args.har else ""
    bearer = str(args.bearer or os.environ.get("CMCC_SATISFACTION_BEARER")
                 or cfg.get("satisfaction_bearer_token") or har or "").strip()
    try:
        res = run(cfg, bearer=bearer, dry_run=args.dry_run,
                  max_draws=max(0, args.max_draws))
    except Exception as e:
        if args.debug:
            log.exception("执行失败")
        else:
            log.error("执行失败：%s", e)
        emit_result({"plat": "satisfaction2026", "token": "error",
                     "error": str(e)[:200]})
        return 1
    emit_result(res)
    return 0


if __name__ == "__main__":
    sys.exit(main())
