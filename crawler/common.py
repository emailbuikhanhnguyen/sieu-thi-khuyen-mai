"""Hàm dùng chung cho các crawler."""
import json
import math
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "docs" / "data"
VN_TZ = timezone(timedelta(hours=7))

UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)


def load_config() -> dict:
    return json.loads((ROOT / "config.json").read_text(encoding="utf-8"))


def now_iso() -> str:
    return datetime.now(VN_TZ).isoformat(timespec="seconds")


def haversine_km(lat1, lng1, lat2, lng2) -> float:
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


class PoliteSession(requests.Session):
    """Session có User-Agent, timeout và nghỉ giữa các request để không làm phiền server."""

    def __init__(self, delay: float = 0.4, referer: str | None = None):
        super().__init__()
        self.delay = delay
        self.headers.update({"User-Agent": UA, "Accept": "application/json"})
        if referer:
            self.headers["Referer"] = referer
        self._last = 0.0

    def get_json(self, url: str, **kw):
        wait = self.delay - (time.time() - self._last)
        if wait > 0:
            time.sleep(wait)
        for attempt in range(3):
            try:
                r = self.get(url, timeout=30, **kw)
                self._last = time.time()
                r.raise_for_status()
                return r.json()
            except (requests.RequestException, ValueError):
                if attempt == 2:
                    raise
                time.sleep(2 * (attempt + 1))


def write_json(name: str, data) -> Path:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    path = DATA_DIR / name
    # Ghi gọn (không thụt lề) để file nhẹ, trang web tải nhanh
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    return path


def read_json(name: str, default=None):
    path = DATA_DIR / name
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def pct(price, sale) -> int | None:
    if price and sale and sale < price:
        return round((price - sale) * 100 / price)
    return None
