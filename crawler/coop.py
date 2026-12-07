"""Crawler Co.opmart / Co.op Online (cooponline.vn, nền tảng Teko).

API công khai mà web gọi: POST https://discovery.tekoapis.com/api/v2/search-skus-v2
với terminalId (siêu thị), slug danh mục, page, pageSize (tối đa 100).
Mỗi sản phẩm có latestPrice, supplierRetailPrice, discountPercent và benefitLabel
(ví dụ "MUA 3 Bịch GIÁ 35.000Đ").

Lưu ý: chọn siêu thị trên web cần đăng nhập, nên đang dùng terminal mặc định của Co.op Online.
"""
import re

from common import PoliteSession, pct

API = "https://discovery.tekoapis.com/api/v2/search-skus-v2"
WEB = "https://cooponline.vn"
CHAIN = "coop"

# Danh mục gốc (quét hết rồi lọc món đang giảm); bổ sung thêm các trang khuyến mãi tìm thấy trên trang chủ
BASE_SLUGS = [
    "rau-cu-trai-cay", "thit-trung-hai-san", "thuc-an-che-bien-bun-tuoi", "thuc-pham-dong-mat",
    "sua-san-pham-tu-sua", "thuc-uong", "banh-keo-snack", "gia-vi-gao-thuc-pham-kho",
    "san-pham-cho-be", "cham-soc-ca-nhan", "nha-cua-va-doi-song",
]
PROMO_RE = re.compile(r"gia-soc|giam|sale|deal|khuyen-mai|uu-dai|hot-|ky-\d")


def _session():
    s = PoliteSession(delay=0.4, referer=WEB + "/")
    s.headers["Origin"] = WEB
    return s


def _promo_slugs(s) -> list[str]:
    try:
        r = s.get(WEB + "/", timeout=30, headers={"Accept": "text/html"})
        slugs = set(re.findall(r'href="/c/([a-z0-9-]+)"', r.text))
        return sorted(x for x in slugs if PROMO_RE.search(x))
    except Exception as e:
        print(f"  [coop] không đọc được trang chủ: {e}")
        return []


def _post(s, body: dict) -> dict:
    import time
    for attempt in range(3):
        try:
            r = s.post(API, json=body, timeout=30)
            if 400 <= r.status_code < 500:  # lỗi do yêu cầu => không thử lại
                r.raise_for_status()
            r.raise_for_status()
            return r.json()
        except Exception as e:
            resp = getattr(e, "response", None)
            if attempt == 2 or (resp is not None and 400 <= resp.status_code < 500):
                raise
            time.sleep(2 * (attempt + 1))


def fetch_promotions(cfg: dict) -> list[dict]:
    c = cfg["coop"]
    s = _session()
    slugs = _promo_slugs(s) + BASE_SLUGS
    print(f"  [coop] {len(slugs)} danh mục")
    seen: dict[str, dict] = {}
    ok_slugs = 0
    for slug in slugs:
        for page in range(1, 60):
            try:
                j = _post(s, {
                    "terminalId": c["terminal_id"], "page": page, "pageSize": 100,
                    "slug": f"/c/{slug}", "filter": {}, "returnFilterable": [],
                    "sorting": {"sort": "SORT_BY_UNSPECIFIED", "order": "ORDER_BY_UNSPECIFIED"},
                    "isNeedFeaturedProducts": False,
                })
            except Exception as e:  # slug không phải danh mục (trang landing...) => bỏ qua
                print(f"  [coop] bỏ qua {slug} trang {page}: {e}")
                break
            ok_slugs += page == 1
            data = j.get("data") or {}
            items = data.get("products") or []
            for it in items:
                sku = it.get("sku")
                if not sku or sku in seen:
                    continue
                price = int(float(it.get("supplierRetailPrice") or 0)) or None
                sale = int(float(it.get("latestPrice") or 0)) or None
                label = (it.get("benefitLabel") or "").strip() or None
                if not ((price and sale and sale < price) or label):
                    continue
                seen[sku] = {
                    "chain": CHAIN,
                    "id": sku,
                    "name": (it.get("name") or "").strip(),
                    "unit": it.get("uomName"),
                    "price": price or sale,
                    "sale": sale,
                    "pct": pct(price, sale),
                    "brand": it.get("brandName"),
                    "url": f"{WEB}/{it['canonical']}" if it.get("canonical") else None,
                    "img": it.get("imageUrl"),
                    "note": label,
                    "flash": bool(PROMO_RE.search(slug)),
                    "scope": "Giá Co.op Online (siêu thị mặc định)",
                }
            total = data.get("total") or 0
            if not items or page * 100 >= total:
                break
    if not ok_slugs:
        raise RuntimeError("Không đọc được danh mục nào của Co.op Online")
    return list(seen.values())
