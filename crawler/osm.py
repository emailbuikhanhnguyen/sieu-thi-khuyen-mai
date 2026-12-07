"""Tìm cửa hàng thực tế (kể cả WinMart+ không bán online) quanh tọa độ bằng OpenStreetMap Overpass.
Dữ liệu OSM do cộng đồng đóng góp nên có thể thiếu; muốn bổ sung thì thêm vào stores_manual.json."""
import json
import re

import requests

from common import ROOT, haversine_km

# Overpass yêu cầu User-Agent thật, ghi rõ ứng dụng (UA giả trình duyệt bị trả 406)
OSM_UA = "sieu-thi-khuyen-mai/1.0 (+https://github.com/emailbuikhanhnguyen/sieu-thi-khuyen-mai)"


def chain_of(name: str) -> str | None:
    n = (name or "").lower()
    if "winmart" in n or "vinmart" in n:
        return "winmart"
    if re.search(r"co\.?op", n):
        return "coop"
    if "go!" in n or "big c" in n:
        return "go"
    return None


def fetch_stores(cfg: dict) -> list[dict]:
    c, o = cfg["center"], cfg["osm"]
    radius_m = int(cfg["radius_km"] * 1000)
    q = f"""[out:json][timeout:60];
nwr(around:{radius_m},{c['lat']},{c['lng']})[shop][name~"{o['name_regex']}",i];
out center tags;"""
    errors = []
    for ep in o["endpoints"]:
        try:
            r = requests.post(ep, data={"data": q}, headers={"User-Agent": OSM_UA, "Accept": "application/json"}, timeout=90)
            r.raise_for_status()
            els = r.json().get("elements", [])
            break
        except Exception as e:
            errors.append(f"{ep.split('/')[2]}: {str(e)[:80]}")
            print(f"  [osm] {ep} lỗi: {e}")
    else:
        raise RuntimeError("Tất cả Overpass endpoint đều lỗi: " + " | ".join(errors))

    out = []
    for e in els:
        lat = e.get("lat") or (e.get("center") or {}).get("lat")
        lng = e.get("lon") or (e.get("center") or {}).get("lon")
        if lat is None:
            continue
        t = e.get("tags", {})
        chain = chain_of(t.get("name"))
        if not chain:
            continue
        addr = " ".join(x for x in [t.get("addr:housenumber"), t.get("addr:street")] if x) or None
        out.append({
            "chain": chain, "id": f"osm-{e['type']}-{e['id']}", "name": t.get("name"),
            "address": addr, "lat": lat, "lng": lng,
            "km": round(haversine_km(c["lat"], c["lng"], lat, lng), 2),
            "online": False, "source": "OpenStreetMap",
        })
    return out


def manual_stores(cfg: dict) -> list[dict]:
    """Cửa hàng tự nhập tay trong stores_manual.json (mảng các object chain/name/address/lat/lng)."""
    path = ROOT / "stores_manual.json"
    if not path.exists():
        return []
    c = cfg["center"]
    out = []
    for i, s in enumerate(json.loads(path.read_text(encoding="utf-8"))):
        s = {"id": f"manual-{i}", "online": False, "source": "nhập tay", **s}
        s["km"] = round(haversine_km(c["lat"], c["lng"], s["lat"], s["lng"]), 2)
        out.append(s)
    return out
