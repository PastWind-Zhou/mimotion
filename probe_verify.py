# -*- coding: utf-8 -*-
"""临时探测脚本：找出可用的当日步数回读接口。
一次性使用，探测完成后即可删除。"""
import json
import os
import sys
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import requests
from util import aes_help
from util.zepp_helper import login_access_token, grant_login_tokens, get_beijing_time

UA = "MiFit6.14.0 (M2007J1SC; Android 12; Density/2.75)"


def get_app_token():
    """复用仓库已有的加密token，失效则用密码重登"""
    config = json.loads(os.environ.get("CONFIG", "{}"))
    user, pwd = config.get("USER"), config.get("PWD")
    aes_key = os.environ.get("AES_KEY", "")
    user_tokens = {}
    if aes_key and len(aes_key) == 16:
        try:
            with open("encrypted_tokens.data", "rb") as f:
                raw = aes_help.decrypt_data(f.read(), aes_key.encode("utf-8"), None)
                user_tokens = json.loads(raw.decode("utf-8", errors="strict"))
        except Exception as e:
            print(f"[probe] 解密token失败: {e}")
    key = user if (user.startswith("+86") or "@" in user) else "+86" + user
    info = user_tokens.get(key) or user_tokens.get(user) or {}
    access_token = info.get("access_token")
    device_id = info.get("device_id") or str(uuid.uuid4())
    user_id = info.get("user_id")
    is_phone = key.startswith("+86")

    if access_token:
        login_token, app_token, uid, msg = grant_login_tokens(access_token, device_id, is_phone)
        if app_token:
            print(f"[probe] 复用token成功 userid={uid}")
            return app_token, uid or user_id
        print(f"[probe] 旧token失效: {msg}")

    access_token, msg = login_access_token(key, pwd)
    if access_token is None:
        print(f"[probe] 密码登录失败: {msg}")
        return None, None
    login_token, app_token, uid, msg = grant_login_tokens(access_token, device_id, is_phone)
    if app_token is None:
        print(f"[probe] 换取app_token失败: {msg}")
        return None, None
    print(f"[probe] 密码重登成功 userid={uid}")
    return app_token, uid


def probe(app_token, user_id):
    bj = get_beijing_time()
    today_start = int(bj.replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    now = int(bj.timestamp())
    headers = {"apptoken": app_token, "User-Agent": UA}

    # (描述, url, params)
    rpc = {
        "r": str(uuid.uuid4()),
        "userid": str(user_id),
        "appid": "428135909242707968",
        "channel": "Normal",
        "country": "CN",
        "cv": "50818_6.14.0",
        "device": "android_31",
        "device_type": "android_phone",
        "lang": "zh_CN",
        "timezone": "Asia/Shanghai",
        "v": "2.0",
    }
    candidates = [
        ("sport/run/history from-to", "https://api-mifit-cn.huami.com/v1/sport/run/history.json",
         {"userid": user_id, "from": today_start, "to": now}),
        ("sport/run/history 无参", "https://api-mifit-cn.huami.com/v1/sport/run/history.json",
         {"userid": user_id}),
        ("sport/step/history", "https://api-mifit-cn.huami.com/v1/sport/step/history.json",
         {"userid": user_id, "from": today_start, "to": now}),
        ("data/band_data GET", "https://api-mifit-cn.huami.com/v1/data/band_data.json",
         {"userid": user_id, "t": str(now * 1000), "r": str(uuid.uuid4())}),
        ("getUserInfo RPC", "https://api-mifit-cn3.zepp.com/huami.health.getUserInfo.json", dict(rpc)),
        ("getStepHistory RPC", "https://api-mifit-cn3.zepp.com/huami.health.getStepHistory.json",
         dict(rpc, from_date=bj.strftime("%Y-%m-%d"), to_date=bj.strftime("%Y-%m-%d"))),
        ("getSteps RPC", "https://api-mifit-cn3.zepp.com/huami.health.getSteps.json", dict(rpc)),
        ("sport/run/history 毫秒", "https://api-mifit-cn.huami.com/v1/sport/run/history.json",
         {"userid": user_id, "from": today_start * 1000, "to": now * 1000}),
    ]

    for name, url, params in candidates:
        print("=" * 70)
        print(f"[probe] {name}\n        {url}")
        try:
            r = requests.get(url, params=params, headers=headers, timeout=10)
            print(f"[probe] HTTP {r.status_code}  len={len(r.text)}")
            body = r.text[:700]
            print(f"[probe] body: {body}")
        except Exception as e:
            print(f"[probe] 异常: {e}")
    print("=" * 70)


if __name__ == "__main__":
    token, uid = get_app_token()
    if token is None:
        print("[probe] 无法获取app_token，探测终止")
        sys.exit(0)
    probe(token, uid)
