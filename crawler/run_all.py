"""Chạy tất cả crawler rồi ghi docs/data/{stores,promotions,meta}.json.

Nguồn nào lỗi thì giữ dữ liệu cũ của nguồn đó, để trang web không bị trống.
Chạy:  python crawler/run_all.py            (tất cả)
       python crawler/run_all.py winmart    (chỉ một số nguồn: bhx | winmart | coop | go | osm)
"""
import sys
import traceback

import bhx
import coop
import go
import osm
import winmart
from common import haversine_km, load_config, now_iso, read_json, write_json


SOURCE_RANK = {"bachhoaxanh.com": 0, "winmart.vn": 0, "nhập tay": 1, "OpenStreetMap": 2}


def dedupe_stores(stores: list[dict], within_km: float = 0.25) -> list[dict]:
    """Gộp các điểm cùng chuỗi cách nhau < within_km; ưu tiên nguồn chính thức > nhập tay > OSM."""
    kept: list[dict] = []
    for st in sorted(stores, key=lambda x: (SOURCE_RANK.get(x.get("source"), 3), x["km"])):
        if any(k["chain"] == st["chain"] and
               haversine_km(k["lat"], k["lng"], st["lat"], st["lng"]) < within_km for k in kept):
            continue
        kept.append(st)
    return sorted(kept, key=lambda x: x["km"])


def main(only: set[str]):
    cfg = load_config()
    old_stores = read_json("stores.json", [])
    old_promos = read_json("promotions.json", [])
    meta = read_json("meta.json", {}) or {}
    sources = meta.get("sources", {})

    stores: dict[str, list] = {}
    promos: dict[str, list] = {}
    extra = meta.get("bhx_categories")

    def run(key, fn):
        if only and key not in only:
            return None
        print(f"== {key}")
        try:
            res = fn()
            n = len(res) if isinstance(res, list) else "ok"
            sources[key] = {"ok": True, "at": now_iso(), "count": n}
            print(f"   -> {n}")
            return res
        except Exception as e:
            traceback.print_exc()
            sources[key] = {**sources.get(key, {}), "ok": False, "error": str(e)[:300],
                            "failed_at": now_iso()}
            return None

    if cfg["bhx"]["enabled"]:
        st = run("bhx_stores", lambda: bhx.fetch_stores(cfg))
        if st is not None:
            stores["bhx"] = st
            if st:
                cats = run("bhx_categories", lambda: bhx.fetch_promo_categories(cfg, st[0]["id"]))
                if cats is not None:
                    extra = {"store_id": st[0]["id"], "store_address": st[0]["address"],
                             "categories": cats}
        pr = run("bhx", lambda: bhx.fetch_promotions(cfg))
        if pr is not None:
            promos["bhx"] = pr

    if cfg["winmart"]["enabled"]:
        if not only or "winmart" in only:
            stores["winmart_online"] = winmart.fetch_store(cfg)
        pr = run("winmart", lambda: winmart.fetch_promotions(cfg))
        if pr is not None:
            promos["winmart"] = pr

    if cfg.get("coop", {}).get("enabled"):
        pr = run("coop", lambda: coop.fetch_promotions(cfg))
        if pr is not None:
            promos["coop"] = pr

    catalogues = read_json("catalogues.json", []) or []
    if cfg.get("go", {}).get("enabled"):
        cl = run("go", lambda: go.fetch_catalogues(cfg))
        if cl is not None:
            catalogues = cl

    if cfg["osm"]["enabled"]:
        st = run("osm", lambda: osm.fetch_stores(cfg))
        if st is not None:
            stores["osm"] = st
    stores["manual"] = osm.manual_stores(cfg)

    # Ghép với dữ liệu cũ cho những nguồn không chạy / bị lỗi
    def source_of_store(s):
        if s["source"] == "bachhoaxanh.com":
            return "bhx"
        if s["source"] == "winmart.vn":
            return "winmart_online"
        if s["source"] == "OpenStreetMap":
            return "osm"
        return "manual"

    for s in old_stores:
        k = source_of_store(s)
        if k not in stores:
            stores.setdefault(f"_old_{k}", []).append(s)
    for p in old_promos:
        if p["chain"] not in promos:
            promos.setdefault(f"_old_{p['chain']}", []).append(p)

    all_stores = dedupe_stores([s for v in stores.values() for s in v])
    all_promos = sorted((p for v in promos.values() for p in v),
                        key=lambda p: -(p.get("pct") or 0))

    write_json("stores.json", all_stores)
    write_json("promotions.json", all_promos)
    write_json("catalogues.json", catalogues)
    write_json("meta.json", {
        "updated_at": now_iso(),
        "center": cfg["center"],
        "radius_km": cfg["radius_km"],
        "winmart_store": {k: cfg["winmart"][k] for k in ("store_code", "store_name", "note")},
        "coop_note": cfg.get("coop", {}).get("note"),
        "bhx_categories": extra,
        "sources": sources,
    })
    print(f"Xong: {len(all_stores)} cửa hàng, {len(all_promos)} sản phẩm khuyến mãi")
    # Mọi nguồn khuyến mãi được chạy đều lỗi => báo fail để GitHub gửi email
    ran = [k for k in ("bhx", "winmart", "coop") if not only or k in only]
    if ran and all(not promos.get(k) for k in ran):
        sys.exit(1)


if __name__ == "__main__":
    main(set(sys.argv[1:]))
