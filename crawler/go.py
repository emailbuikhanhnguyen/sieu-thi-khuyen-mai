"""Crawler GO! (Big C cũ) — sieuthi-go.vn.

GO! không bán online trên web nên không có danh sách sản phẩm. Khuyến mãi được đăng dưới dạng
CATALOGUE (ảnh từng trang + file PDF) theo từng siêu thị.
- Mở trang khuyến mãi bằng Playwright, chọn siêu thị bằng chính nút chọn siêu thị của web
  (li.choose-store-modal-value[data-id=...]).
- Đọc từng catalogue: tên, thời gian áp dụng, ảnh bìa, ảnh các trang, link PDF.
- Nếu PDF có lớp chữ thì trích chữ từng trang để trang web tìm kiếm được trong catalogue.
"""
import io
import re

import requests

from common import UA

WEB = "https://sieuthi-go.vn"
PROMO_PAGE = WEB + "/about-us/khuyen-mai.html"
CHAIN = "go"

LIST_JS = r"""
() => [...document.querySelectorAll('.catalogue-holder')].map(h => {
  const a = h.querySelector('a[href*="/khuyen-mai/"]');
  if (!a) return null;
  const img = h.querySelector('img');
  const dates = [...h.querySelectorAll('.catalogue-description strong')].map(s => s.textContent.trim());
  return { url: a.href, title: img?.alt || a.title || '', cover: img?.src || null,
           from: dates[0] || null, to: dates[1] || null };
}).filter(Boolean)
"""

DETAIL_JS = r"""
() => {
  const imgs = [...document.querySelectorAll('img')]
    .map(i => i.getAttribute('data-src') || i.getAttribute('src') || '')
    .filter(s => /\/cdn\/files\/pdf\//.test(s));
  const pdf = [...document.querySelectorAll('a, iframe, embed')]
    .map(e => e.href || e.src || '').find(h => /\.pdf(\?|$)/i.test(h)) || null;
  return { pages: [...new Set(imgs)].map(s => new URL(s, location.href).href), pdf,
           title: document.querySelector('h1, h2, .title')?.textContent?.trim() || document.title };
}
"""


def _pdf_text(url: str, max_mb: int = 40) -> list[str]:
    """Trích chữ từng trang PDF (nếu có). Lỗi thì trả về [] để không ảnh hưởng phần khác."""
    try:
        from pypdf import PdfReader
        r = requests.get(url, headers={"User-Agent": UA}, timeout=(15, 120), stream=True)
        r.raise_for_status()
        buf = io.BytesIO()
        for chunk in r.iter_content(1 << 20):
            buf.write(chunk)
            if buf.tell() > max_mb << 20:
                print(f"  [go] PDF quá lớn, bỏ qua trích chữ: {url}")
                return []
        reader = PdfReader(buf)
        out = []
        for p in reader.pages:
            t = re.sub(r"\s+", " ", p.extract_text() or "").strip()
            out.append(t[:4000])
        return out if any(out) else []
    except Exception as e:
        print(f"  [go] không trích được chữ PDF: {e}")
        return []


def fetch_catalogues(cfg: dict) -> list[dict]:
    from playwright.sync_api import sync_playwright

    g = cfg["go"]
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(locale="vi-VN", user_agent=UA)
        page.goto(PROMO_PAGE, wait_until="domcontentloaded", timeout=60000)
        sel = f'li.choose-store-modal-value[data-id="{g["store_id"]}"]'
        page.wait_for_selector(sel, state="attached", timeout=30000)
        page.evaluate(f"document.querySelector('{sel}').click()")
        page.wait_for_timeout(3000)
        page.goto(PROMO_PAGE, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_selector(".catalogue-holder a[href*='/khuyen-mai/']", timeout=30000)
        store_txt = page.evaluate(
            "document.querySelector('.txt-promotion-now')?.textContent?.trim() || ''")
        if g["store_name"].upper() not in store_txt.upper():
            raise RuntimeError(f"Chọn siêu thị không thành công (trang đang hiện: {store_txt!r})")
        cats = page.evaluate(LIST_JS)

        out = []
        for c in cats:
            page.goto(c["url"], wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(1500)
            d = page.evaluate(DETAIL_JS)
            out.append({
                "chain": CHAIN, "store": g["store_name"], "title": c["title"] or d["title"],
                "from": c["from"], "to": c["to"], "url": c["url"], "cover": c["cover"],
                "pdf": d["pdf"], "pages": [{"n": i + 1, "img": u} for i, u in enumerate(d["pages"])],
            })
        browser.close()

    if g.get("extract_pdf_text", True):
        for c in out:
            if not c["pdf"]:
                continue
            texts = _pdf_text(c["pdf"])
            for i, t in enumerate(texts):
                if i < len(c["pages"]):
                    c["pages"][i]["text"] = t
                else:
                    c["pages"].append({"n": i + 1, "img": None, "text": t})
            c["has_text"] = bool(texts)
    return out
