# 🛒 Khuyến mãi siêu thị gần tôi

Gom khuyến mãi của **Bách Hóa Xanh**, **WinMart** (trước đây là VinMart), **Co.opmart** và **GO!** (Big C cũ), rồi hiện các cửa hàng gần một tọa độ trên bản đồ. Toàn bộ chạy miễn phí trên GitHub:

- **GitHub Actions** chạy crawler mỗi sáng (05:37 giờ VN) và commit dữ liệu mới vào `docs/data/`.
- **GitHub Pages** phục vụ trang `docs/index.html`. Trang dùng bản đồ Leaflet + OpenStreetMap nên không cần Google API key.

Tọa độ mặc định: **10°15'30.5"N 106°23'01.2"E** (Phú Khương, Bến Tre, nay thuộc tỉnh Vĩnh Long). Đổi trong `config.json`.

## Nguồn dữ liệu

| Chuỗi | Cửa hàng | Khuyến mãi | Ghi chú |
|---|---|---|---|
| Bách Hóa Xanh | API công khai `GetStoresByLocation` (có lat/lng), lọc theo bán kính | Playwright mở `bachhoaxanh.com/khuyen-mai`, cuộn trang rồi đọc thẻ sản phẩm | Khi chưa đăng nhập, web hiển thị giá theo khu vực mặc định (TP.HCM), nên có thể chênh nhẹ so với Bến Tre |
| WinMart | Cửa hàng bán online gần nhất (Mỹ Tho, mã 1704) và WinMart+ lấy từ OpenStreetMap | API danh mục và sản phẩm của winmart.vn theo `storeCode`, lấy những món có `salePrice < price` | Bến Tre chưa có cửa hàng WinMart bán online. Khuyến mãi kiểu "Mua 2 tặng 1" chưa được lấy |
| Co.opmart | Vị trí lấy từ Google Maps (`stores_manual.json`) và OpenStreetMap | API Co.op Online `discovery.tekoapis.com`: quét các danh mục, lấy món có giá giảm hoặc nhãn "Mua X giá Y" | Chọn Co.opmart Bến Tre trên web cần đăng nhập nên đang dùng giá Co.op Online mặc định |
| GO! | Như trên | Danh sách **catalogue** của GO! Bến Tre trên sieuthi-go.vn (ảnh từng trang và PDF) | GO! không bán online trên web nên không có danh sách sản phẩm. Nếu PDF có chữ thì trang web tìm kiếm được trong catalogue (máy chủ GitHub hiện không tải được PDF) |

Các cửa hàng OSM không có trên bản đồ thì tự thêm vào `stores_manual.json`:

```json
[{ "chain": "winmart", "name": "WinMart+ Nguyễn Thị Định", "address": "...", "lat": 10.25, "lng": 106.38 }]
```

## Cài đặt (một lần)

1. Tạo repo mới trên GitHub và đẩy toàn bộ thư mục này lên.
2. **Settings → Pages**: Source = *Deploy from a branch*, Branch = `main`, thư mục `/docs`.
3. (Không bắt buộc) workflow đã tự khai báo quyền `contents: write`.
4. Vào tab **Actions → Cập nhật khuyến mãi → Run workflow** để chạy lần đầu (mất khoảng 3–6 phút).
5. Mở `https://<tên-github>.github.io/<tên-repo>/`.

## Chạy Bách Hóa Xanh trên máy ở Việt Nam (self-hosted runner)

API của Bách Hóa Xanh cắt kết nối từ IP nước ngoài, nên máy chủ GitHub (đặt ở Mỹ) không lấy được dữ liệu. Job `bhx` vì vậy chạy trên một máy Windows ở Việt Nam:

1. Cài **Python 3.12** (tick *Add python.exe to PATH*) và **Git for Windows**.
2. Vào repo → **Settings → Actions → Runners → New self-hosted runner → Windows**, rồi chạy lần lượt các lệnh GitHub đưa trong PowerShell (ví dụ trong `C:\actions-runner`).
   - Khi `config.cmd` hỏi *labels*, nhập: `vn`
   - Khi hỏi *run as service*, chọn `Y` để runner tự chạy nền mỗi khi bật máy.
3. Vào **Settings → Secrets and variables → Actions → Variables → New repository variable**: tên `BHX_RUNNER`, giá trị `true`.
4. Vào **Actions → Cập nhật khuyến mãi → Run workflow** để chạy thử.

Nếu đến 05:37 mà máy đang tắt, job sẽ chờ trong hàng đợi (tối đa 24 giờ) và tự chạy khi máy bật lên.

> ⚠️ Repo này để public. **Đừng thêm trigger `pull_request`** vào workflow: nếu có, người lạ có thể gửi PR để chạy code trên máy của bạn. Workflow hiện chỉ chạy theo lịch hoặc khi bạn tự bấm.

## Chạy trên máy

```bash
pip install -r crawler/requirements.txt
python -m playwright install chromium
python crawler/run_all.py           # tất cả
python crawler/run_all.py winmart   # chỉ một số nguồn: bhx | winmart | coop | go | osm
python -m http.server -d docs 8000  # mở http://localhost:8000
```

## Cấu trúc

```
config.json              tọa độ, bán kính, mã tỉnh BHX, mã cửa hàng WinMart
stores_manual.json       cửa hàng tự nhập tay
crawler/
  common.py              hàm dùng chung (khoảng cách, session lịch sự, ghi JSON)
  bhx.py                 Bách Hóa Xanh
  coop.py                Co.opmart (Co.op Online)
  go.py                  GO! (catalogue)
  winmart.py             WinMart
  osm.py                 OpenStreetMap Overpass + cửa hàng nhập tay
  run_all.py             chạy tất cả; nguồn nào lỗi thì giữ dữ liệu cũ của nguồn đó
docs/
  index.html             trang bản đồ + tìm kiếm
  data/                  stores.json, promotions.json, catalogues.json, meta.json
.github/workflows/crawl.yml
```

## Khi crawler hỏng

Web siêu thị đổi giao diện hoặc API là crawler sẽ hỏng. Khi đó:

- Actions báo fail và GitHub gửi email cho bạn.
- `docs/data/meta.json` → `sources` ghi rõ nguồn nào lỗi; trang web hiện cảnh báo nhưng vẫn giữ dữ liệu cũ.
- Bách Hóa Xanh: nếu đổi giao diện thì sửa `EXTRACT_JS` trong `bhx.py` (đang đọc `div.box_product`, `.product_price`, thuộc tính `data-view-item`).

## Lưu ý sử dụng

Dự án dùng cho mục đích cá nhân, phi thương mại. Crawler có nghỉ giữa các request và chỉ chạy 1 lần/ngày. Giá và khuyến mãi lấy từ website công khai của từng chuỗi, có thể khác giá tại quầy; hãy kiểm tra lại trên app hoặc web chính thức trước khi mua. Nếu muốn dùng cho mục đích thương mại, hãy xin phép các chuỗi siêu thị.

## Hướng mở rộng

- Chọn đúng cửa hàng BHX ở Bến Tre (cần tìm cách đặt vị trí mà không đăng nhập).
- So giá cùng một sản phẩm giữa các chuỗi bằng mã vạch (WinMart có sẵn `barcode`).
- Lưu lịch sử giá và báo qua Telegram/Zalo khi món yêu thích giảm giá.
- Thêm Lotte Mart, MM Mega Market.
