"""Crawler Bách Hóa Xanh.

- Cửa hàng: API công khai GetStoresByLocation (có lat/lng), lọc theo bán kính quanh tọa độ.
- Số lượng khuyến mãi theo nhóm hàng của cửa hàng gần nhất: API ListPromotionItemBase.
- Sản phẩm khuyến mãi: mở trang https://www.bachhoaxanh.com/khuyen-mai bằng Playwright,
  cuộn để trang tự tải thêm, rồi đọc thẻ sản phẩm trong DOM.
  Lưu ý: khi chưa đăng nhập, web hiển thị giá theo khu vực mặc định (TP.HCM),
  nên giá có thể chênh nhẹ so với cửa hàng ở Bến Tre.
"""
from common import PoliteSession, haversine_km, pct

API = "https://api.bachhoaxanh.com"
WEB = "https://www.bachhoaxanh.com"
CHAIN = "bhx"


def _session():
    s = PoliteSession(delay=0.5, referer=WEB + "/")
    s.headers["Origin"] = WEB
    return s


def fetch_stores(cfg: dict) -> list[dict]:
    center, radius = cfg["center"], cfg["radius_km"]
    province = cfg["bhx"]["province_id"]
    s = _session()
    stores, page = [], 0
    while True:
        j = s.get_json(
            f"{API}/gw/Location/V2/GetStoresByLocation",
            params={"provinceId": province, "wardId": 0, "pageSize": 50, "pageIndex": page},
        )
        batch = (j.get("data") or {}).get("stores") or []
        stores += batch
        total = (j.get("data") or {}).get("total") or 0
        page += 1
        if not batch or len(stores) >= total or page > 40:
            break

    out = []
    for st in stores:
        if not st.get("lat") or not st.get("lng"):
            continue
        km = haversine_km(center["lat"], center["lng"], st["lat"], st["lng"])
        if km <= radius:
            out.append({
                "chain": CHAIN,
                "id": str(st["storeId"]),
                "name": "Bách Hóa Xanh",
                "address": st.get("storeAddress") or st.get("storeLocation"),
                "lat": st["lat"],
                "lng": st["lng"],
                "hours": st.get("openHour"),
                "km": round(km, 2),
                "online": True,
                "source": "bachhoaxanh.com",
            })
    return sorted(out, key=lambda x: x["km"])


def fetch_promo_categories(cfg: dict, store_id: str) -> list[dict]:
    s = _session()
    j = s.get_json(
        f"{API}/gw/Promotion/ListPromotionItemBase",
        params={"ProvinceId": cfg["bhx"]["province_id"], "WardId": 0, "StoreId": store_id},
    )
    cats = []
    for c in j.get("data") or []:
        g = c.get("general") or {}
        cats.append({"id": g.get("categoryId"), "name": g.get("title"), "total": g.get("total"),
                     "url": f"{WEB}/{g.get('url')}" if g.get("url") else None})
    return cats


# JS chạy trong trang để đọc thẻ sản phẩm (đã kiểm tra với giao diện web tháng 12/2026)
EXTRACT_JS = r"""
() => {
  const num = s => s ? (parseInt(s.replace(/\D/g, '')) || null) : null;
  return [...document.querySelectorAll('div.box_product')].map(c => {
    let meta = {};
    try { meta = JSON.parse(c.getAttribute('data-view-item') || '{}'); } catch (e) {}
    const pe = c.querySelector('.product_price');
    const old = pe?.querySelector('.line-through')?.textContent;
    const badge = [...c.querySelectorAll('span')].map(s => s.textContent.trim())
                  .find(t => /^-\d+%$/.test(t));
    const nameEl = c.querySelector('.product_name');
    const unit = nameEl?.parentElement?.nextElementSibling?.textContent?.trim();
    const notes = [...c.querySelectorAll('div')].filter(d => d.children.length === 0)
                  .map(d => d.textContent.trim())
                  .filter(t => /^(Còn|Tối đa|Mua|Tặng|COMBO)/i.test(t));
    return {
      id: meta.item_id, name: meta.item_name || nameEl?.textContent?.trim(),
      price_now: num(pe?.firstChild?.textContent), price_old: num(old), badge, unit,
      href: c.querySelector('a')?.getAttribute('href'),
      img: c.querySelector('img')?.getAttribute('src'),
      notes, flash: !!c.querySelector('img[src*="flashsale"]')
    };
  });
}
"""


def fetch_promotions(cfg: dict) -> list[dict]:
    from playwright.sync_api import sync_playwright

    center = cfg["center"]
    rounds = cfg["bhx"].get("max_scroll_rounds", 40)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        ctx = browser.new_context(
            locale="vi-VN",
            user_agent=PoliteSession().headers["User-Agent"],
            geolocation={"latitude": center["lat"], "longitude": center["lng"]},
            permissions=["geolocation"],
            viewport={"width": 1280, "height": 900},
        )
        page = ctx.new_page()
        resp = page.goto(WEB + "/khuyen-mai", wait_until="domcontentloaded", timeout=60000)
        try:
            page.wait_for_selector("div.box_product", timeout=60000)
        except Exception:
            # Ghi lại trang nhận được để biết bị chặn hay đổi giao diện
            body = page.evaluate("document.body ? document.body.innerText.slice(0, 300) : ''")
            raise RuntimeError(
                f"Không thấy sản phẩm. HTTP {resp.status if resp else '?'}, "
                f"title={page.title()!r}, body={body!r}"
            )

        last, stable = 0, 0
        for _ in range(rounds):
            page.mouse.wheel(0, 6000)
            page.wait_for_timeout(1800)
            n = page.locator("div.box_product").count()
            stable = stable + 1 if n == last else 0
            last = n
            if stable >= 3:
                break
        raw = page.evaluate(EXTRACT_JS)
        browser.close()

    seen, out = set(), []
    for r in raw:
        if not r.get("id") or r["id"] in seen:
            continue
        seen.add(r["id"])
        price, sale = r.get("price_old"), r.get("price_now")
        if not price:  # không có giá gạch => có thể là KM dạng tặng kèm
            price = sale
        out.append({
            "chain": CHAIN,
            "id": str(r["id"]),
            "name": r.get("name"),
            "unit": r.get("unit"),
            "price": price,
            "sale": sale,
            "pct": pct(price, sale) or (int(r["badge"][1:-1]) if r.get("badge") else None),
            "url": WEB + r["href"] if r.get("href") else None,
            "img": r.get("img"),
            "note": " · ".join(r.get("notes") or []) or None,
            "flash": r.get("flash", False),
            "scope": "Giá web khu vực mặc định (chưa chọn cửa hàng)",
        })
    return out
