"""Crawler WinMart (trước đây là VinMart).

Dùng API mà web winmart.vn gọi công khai (không cần đăng nhập):
- /mt/api/web/v1/category                 : cây danh mục
- /it/api/web/v3/item/category?slug=...   : sản phẩm theo danh mục, có price và salePrice theo cửa hàng
- /mt/api/web/v1/store-by-chain           : cửa hàng bán online theo phường (có lat/lng)

Sản phẩm được tính là khuyến mãi khi salePrice < price.
"""
from common import PoliteSession, haversine_km, pct

API = "https://api-crownx.winmart.vn"
WEB = "https://winmart.vn"
IMG_PREFIX = "https://s3-hcmc02.higiocloud.vn/images/"
CHAIN = "winmart"


def _session():
    s = PoliteSession(delay=0.35, referer=WEB + "/")
    s.headers["Origin"] = WEB
    return s


def fetch_store(cfg: dict) -> list[dict]:
    w, c = cfg["winmart"], cfg["center"]
    km = haversine_km(c["lat"], c["lng"], w["store_lat"], w["store_lng"])
    return [{
        "chain": CHAIN, "id": w["store_code"], "name": w["store_name"],
        "address": None, "lat": w["store_lat"], "lng": w["store_lng"],
        "km": round(km, 2), "online": True, "source": "winmart.vn",
        "note": w.get("note"),
    }]


def _slugs(s) -> list[tuple[str, str]]:
    cats = s.get_json(f"{API}/mt/api/web/v1/category").get("data") or []
    out = []
    for c in cats:
        parent = c.get("parent") or {}
        kids = c.get("lstChild") or []
        if kids:
            for k in kids:
                slug = k.get("seoName") or (k.get("parent") or {}).get("seoName")
                if slug:
                    out.append((slug, parent.get("name")))
        elif parent.get("seoName"):
            out.append((parent["seoName"], parent.get("name")))
    return out


def fetch_promotions(cfg: dict) -> list[dict]:
    w = cfg["winmart"]
    s = _session()
    seen = {}
    for slug, top in _slugs(s):
        for page in range(1, 11):
            try:
                j = s.get_json(f"{API}/it/api/web/v3/item/category", params={
                    "orderByDesc": "true", "pageNumber": page, "pageSize": 100, "slug": slug,
                    "storeCode": w["store_code"], "storeGroupCode": w["store_group_code"],
                })
            except Exception as e:  # danh mục lỗi thì bỏ qua, không dừng cả crawler
                print(f"  [winmart] bỏ qua {slug}: {e}")
                break
            for it in (j.get("data") or {}).get("items") or []:
                price, sale = it.get("price"), it.get("salePrice")
                if not (price and sale and sale < price) or it.get("sku") in seen:
                    continue
                img = it.get("mediaUrl") or ""
                seen[it["sku"]] = {
                    "chain": CHAIN,
                    "id": it.get("itemNo"),
                    "name": (it.get("name") or "").strip(),
                    "unit": it.get("uomName"),
                    "price": int(price),
                    "sale": int(sale),
                    "pct": pct(price, sale),
                    "barcode": it.get("barcode"),
                    "category": top,
                    "url": (f"{WEB}/products/{it.get('seoName')}?storeGroupCode="
                            f"{w['store_group_code']}&storeCode={w['store_code']}")
                           if it.get("seoName") else None,
                    "img": img,
                    "note": None,
                    "flash": slug.startswith("gia-sieu-re"),
                    "scope": f"Giá online tại {w['store_name']}",
                }
            paging = j.get("paging") or {}
            if page >= (paging.get("totalPages") or 1):
                break
    return list(seen.values())
