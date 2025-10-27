#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
NowPlaying 插件 → 极简轮询演示（无线程）
"""
import json
import re
import time
import requests
import hid

BASE_URL = "http://127.0.0.1:9863"

# ---------- 数据缓存 ----------
info_cache = {}          # 上一次 /query 结果
alltime_bak = 0          # 备份 duration
now_bak = 0              # 备份 progress
lyric_lines = []         # 解析后的歌词数组
song_id = None           # 上一次歌曲 ID

# ---------- 工具函数 ----------
def parse_lrc(lrc: str):
    """返回 [{time: 秒, text: 歌词}, ...] 且按时间排序"""
    lines = []
    time_re = re.compile(r"\[(\d{2}):(\d{2}(?:\.\d{2,4})?)\](.*)")
    for line in lrc.splitlines():
        m = time_re.match(line)
        if m:
            min_, sec_, text = m.groups()
            t = int(min_) * 60 + float(sec_)
            text = text.strip()
            if text:
                lines.append({"time": t, "text": text})
    lines.sort(key=lambda x: x["time"])
    return lines

def get_current_lyric(now_sec: float, song_name: str = ""):
    """给定当前秒数，返回该显示的歌词"""
    for line in reversed(lyric_lines):
        if now_sec >= line["time"]:
            return line["text"]
    return song_name

def get_next_lyric(now_sec: float):
    """返回下一句歌词"""
    for i, line in enumerate(lyric_lines):
        if now_sec < line["time"]:
            return line["text"]
        if i == len(lyric_lines) - 1:
            return ""
    return ""

# ---------- 拉取接口 ----------
def fetch_info():
    global alltime_bak, now_bak, song_id, lyric_lines
    r = requests.get(f"{BASE_URL}/query", timeout=5)
    r.raise_for_status()
    data = r.json()

    # 备份逻辑与 JS 保持一致
    if data["track"]["duration"] <= 0:
        data["track"]["duration"] = alltime_bak
    if data["player"]["seekbarCurrentPosition"] <= 0:
        data["player"]["seekbarCurrentPosition"] = now_bak
    alltime_bak = data["track"]["duration"]
    now_bak = data["player"]["seekbarCurrentPosition"]

    # 歌曲切换 → 重新拉歌词
    new_id = data["track"]["id"]
    if new_id != song_id:
        fetch_lyric()
        song_id = new_id

    return data

def fetch_progress():
    global now_bak
    r = requests.get(f"{BASE_URL}/query/progress", timeout=5)
    r.raise_for_status()
    p = r.json()["progress"]
    return p if p > 0 else now_bak

def fetch_lyric():
    global lyric_lines
    try:
        r = requests.get(f"{BASE_URL}/api/lyric", timeout=5)
        r.raise_for_status()
        data = r.json()
        lyric_lines = parse_lrc(data.get("lrc") or "")
    except Exception as e:
        print("[lyric] 获取失败:", e)
        lyric_lines = []


vendor_id = 0x2D99
product_id = 0xA106
path = b'\\\\?\\HID#VID_2D99&PID_A106&MI_04&Col02#9&24d1586c&0&0001#{4d1e55b2-f16f-11cf-88cb-001111000030}'


def send_text(str, h):
    # 包头
    # str按字符转为asii 16进制
    data = bytes([])
    count = 0
    for c in str:
        if ord(c) > 255:
            # 中文字符按utf-8编码
            utf8_bytes = c.encode('utf-8')
            data += utf8_bytes
            count = count + len(utf8_bytes)
        else:
            data += bytes([ord(c)])
            count = count + 1
    head = bytes([0x2E,0xAA,0xEC,0xE8,0x00,] + list(bytes([count + 2])) + [0x00] + list(bytes([count])))
    # 全部异或
    crc = 0
    for b in data:
        crc += b

    end = crc + 0xAA + 0xEC + 0xE8 + 0x00 + head[5] + 0x00 + head[7]
    # 取end的低8位
    end = end & 0xFF
    data += bytes([end])
    # 补齐64字节
    data += bytes([0]*(64 - len(head) - len(data)))
    # 16进制print
    # for b in head + data:
    #     print(f"{b:02X}", end=' ')
    result = [b for b in head + data]
    h.write(result)



# ---------- 主循环 ----------
def main():
    h = hid.device()
    h.open_path(path)
    while True:
        try:
            info = fetch_info()
            progress_ms = fetch_progress()
            now_sec = progress_ms / 1000

            cur = get_current_lyric(now_sec, info["track"]["title"])
            # nxt = get_next_lyric(now_sec)
            text = cur
            send_text(text, h)
            # print(f"\r{info['track']['title']}-{cur}", end="")
        except requests.exceptions.RequestException as e:
            print("\r[ERROR]", e, " "*30, end="")
        time.sleep(0.3)

if __name__ == "__main__":
    main()