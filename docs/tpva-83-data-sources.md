# TPVA-83 — Nguồn dữ liệu và các trường còn thiếu

Sinh tự động bởi `backend/scripts/tpva83/report_tpva83.py` từ dữ liệu trong `backend/app/data`. Đừng sửa tay; chạy lại script sau khi đổi dữ liệu.

## Cách đọc

- Mọi giá là **ước tính** (`priceStatus: ESTIMATED`), không phải báo giá đặt chỗ. Giá 0 chỉ dùng khi một nguồn ghi miễn phí.
- **Bảng tổng hợp**: bảng do người phụ trách tổng hợp từ Google Maps, Booking.com, Traveloka ngày 05/12/2026 (`backend/scripts/tpva83/user_table_v3_2026-12-05.csv`); không có link cho từng dòng.
- Khi nguồn web và bảng tổng hợp lệch nhau, giá lưu dạng khoảng bao cả hai (`priceRangeVnd`) và giờ mở cửa lấy phần giao nhau. Giá trị gốc của từng nguồn nằm trong `priceNotes` và `userProvidedTable`.
- Toạ độ: giữ điểm OpenStreetMap của bản ghi OpenTripMap; dùng toạ độ bảng khi bản ghi chưa có toạ độ hoặc chỉ có điểm Wikidata (thô). Lệch hơn 1 km được ghi ở `coordinateConflictKm` để kiểm tra trên bản đồ.
- Thời lượng tham quan: phần lớn là mức dự trù theo loại điểm (`durationStatus: ESTIMATED`); `SOURCED` khi nguồn có nêu.

## Lâm Đồng — khu Đà Lạt

- Điểm tham quan curated: **25** (toạ độ 25, giờ mở cửa 25, giá 25).
- Khách sạn / lựa chọn phòng: **50**.
- Giá phương tiện: **3** tuyến.

### Điểm tham quan

| Tên | Loại | Giá vé người lớn (VND) | Giờ mở cửa | Thời lượng | Nguồn | Ghi chú |
|---|---|---|---|---|---|---|
| Biệt thự Hằng Nga (Crazy House) | culture | 80.000 | 08:30 - 18:00 | 60 phút | [1](https://www.finhay.com.vn/dia-diem-du-lich-da-lat), bảng tổng hợp | — |
| Bảo tàng Lâm Đồng | culture | 20.000 | 07:30 - 11:30 & 13:30 - 17:00 | 60 phút | bảng tổng hợp | thiếu giờ mở cửa; giờ chia 2 ca, planner coi là chưa rõ |
| Chùa Linh Phước | culture | Miễn phí | 07:00 - 17:00 | 60 phút | [1](https://www.finhay.com.vn/dia-diem-du-lich-da-lat), bảng tổng hợp | — |
| Dinh Bảo Đại I (Dinh 1) | culture | 90.000 | 07:00 - 17:30 | 60 phút | bảng tổng hợp | — |
| Nhà thờ Con Gà (Nhà thờ Chánh Tòa) | culture | Miễn phí | 05:15 - 18:30 | 30 phút | bảng tổng hợp | — |
| Nhà thờ Domaine de Marie | culture | Miễn phí | 07:00 - 17:30 | 30 phút | bảng tổng hợp | — |
| Thiền viện Trúc Lâm | culture | Miễn phí | 05:00 - 21:00 | 60 phút | [1](https://www.finhay.com.vn/dia-diem-du-lich-da-lat), bảng tổng hợp | — |
| Đường hầm Điêu Khắc (Hồ Vô Cực) | culture | 120.000 | 07:30 - 17:00 | 90 phút | bảng tổng hợp | — |
| Núi Langbiang | nature | 50.000–60.000 | 07:00 - 17:00 | 180 phút (nguồn) | [1](https://www.finhay.com.vn/dia-diem-du-lich-da-lat), bảng tổng hợp | — |
| Thác Datanla | nature | 50.000 | 07:00 - 17:00 | 90 phút | [1](https://www.finhay.com.vn/dia-diem-du-lich-da-lat), bảng tổng hợp | — |
| Thác Pongour | nature | 20.000 | 07:00 - 17:00 | 90 phút | bảng tổng hợp | toạ độ bảng lệch 7.47 km; xa khu trung tâm |
| Thác Prenn | nature | 50.000 | 07:30 - 17:00 | 90 phút | bảng tổng hợp | toạ độ bảng lệch 2.05 km |
| Fresh Garden Đà Lạt | relaxation | 120.000 | 07:30 - 17:30 | 90 phút | bảng tổng hợp | toạ độ từ bảng |
| Mongo Land Đà Lạt | relaxation | 100.000–120.000 | 07:00 - 17:30 | 120 phút | bảng tổng hợp | toạ độ từ bảng |
| Puppy Farm (Nông trại Cún) | relaxation | 100.000 | 07:30 - 17:30 | 90 phút | bảng tổng hợp | toạ độ từ bảng |
| Thung lũng Tình Yêu | relaxation | 250.000 | 07:30 - 17:00 | 180 phút (nguồn) | [1](https://vinwonders.com/vi/wonderpedia/news/thung-lung-tinh-yeu-da-lat/), bảng tổng hợp | — |
| Vườn hoa thành phố Đà Lạt | relaxation | 40.000–100.000 | 07:00 - 18:00 | 120 phút (nguồn) | [1](https://vinwonders.com/vi/wonderpedia/news/vuon-hoa-thanh-pho-da-lat/), bảng tổng hợp | toạ độ từ bảng |
| Chợ đêm Đà Lạt | sightseeing | Miễn phí | 17:00 - 23:59 | 90 phút | bảng tổng hợp | — |
| Dinh III Bảo Đại | sightseeing | 40.000–50.000 | 07:00 - 17:30 | 60 phút | [1](https://www.finhay.com.vn/dia-diem-du-lich-da-lat), bảng tổng hợp | — |
| Ga Đà Lạt | sightseeing | 50.000 | 07:30 - 17:00 | 45 phút | [1](https://www.finhay.com.vn/dia-diem-du-lich-da-lat), bảng tổng hợp | — |
| Hồ Tuyền Lâm | sightseeing | Miễn phí | 24/7 | 90 phút | bảng tổng hợp | — |
| Hồ Xuân Hương | sightseeing | Miễn phí | 24/7 | 60 phút | [1](https://www.finhay.com.vn/dia-diem-du-lich-da-lat), bảng tổng hợp | — |
| Quảng trường Lâm Viên | sightseeing | Miễn phí | 24/7 | 45 phút | bảng tổng hợp | toạ độ từ bảng |
| Đồi Chè Cầu Đất | sightseeing | Miễn phí | 07:00 - 17:30 | 90 phút | bảng tổng hợp | toạ độ bảng lệch 6.44 km; xa khu trung tâm |
| Đồi Mộng Mơ | sightseeing | 250.000 | 07:30 - 17:00 | 120 phút | bảng tổng hợp | — |

**Toạ độ cần kiểm tra trên bản đồ** (OpenStreetMap / bảng tổng hợp):

- Thác Pongour: 11.68807, 108.26556 ([OpenTripMap](https://opentripmap.com/en/card/N669403184)) / 11.6885, 108.3342 — lệch 7.47 km
- Đồi Chè Cầu Đất: 11.87874, 108.56083 ([OpenTripMap](https://opentripmap.com/en/card/N5065340922)) / 11.9362, 108.5685 — lệch 6.44 km
- Thác Prenn: 11.87652, 108.47010 ([OpenTripMap](https://opentripmap.com/en/card/N4096525696)) / 11.8832, 108.4525 — lệch 2.05 km

### Khách sạn

- Có giá VND: 50/50, từ 200.000 đến 7.000.000 VND/đêm.
- Có toạ độ: 50/50.
- Trường còn thiếu (số bản ghi): hạng phòng 50, sức chứa 50, link nguồn 50.

### Giá phương tiện

| Từ | Đến | Loại | Giá (VND/người, 1 chiều) | Nguồn |
|---|---|---|---|---|
| Ho Chi Minh City | Da Lat | bus | 249.000 | [vexere.com](https://vexere.com/vi-VN/ve-xe-khach-tu-sai-gon-di-da-lat-lam-dong-129t23991.html) |
| Ho Chi Minh City | Da Lat | flight | 1.110.781 | [vexere.com](https://vexere.com/vn/ve-may-bay/tu-sai-gon-di-da-lat-lam-dong.29.457.vi) |
| Hanoi | Da Lat | flight | 1.542.781 | [vexere.com](https://vexere.com/vn/ve-may-bay/tu-ha-noi-di-da-lat.24.457.vi) |

## Quảng Trị — khu Phong Nha – Đồng Hới

- Điểm tham quan curated: **25** (toạ độ 25, giờ mở cửa 25, giá 25).
- Khách sạn / lựa chọn phòng: **50**.
- Giá phương tiện: **2** tuyến.

### Điểm tham quan

| Tên | Loại | Giá vé người lớn (VND) | Giờ mở cửa | Thời lượng | Nguồn | Ghi chú |
|---|---|---|---|---|---|---|
| Bảo tàng Tổng hợp Quảng Bình | culture | Miễn phí | 07:30 - 11:30 & 13:30 - 17:00 | 60 phút | bảng tổng hợp | thiếu giờ mở cửa; giờ chia 2 ca, planner coi là chưa rõ |
| Chùa Hoằng Phúc | culture | Miễn phí | 06:00 - 18:00 | 45 phút | bảng tổng hợp | toạ độ từ bảng; xa khu trung tâm |
| Chứng tích nhà thờ Tam Tòa | culture | Miễn phí | 24/7 | 30 phút | [1](https://vinpearl.com/vi/kham-pha-ve-dep-doc-dao-cua-nha-tho-tam-toa-quang-binh), bảng tổng hợp | — |
| Hang Tám Cô | culture | Miễn phí | 07:00 - 17:00 | 60 phút | bảng tổng hợp | toạ độ bảng lệch 6.38 km |
| Nhà lưu niệm Đại tướng Võ Nguyên Giáp | culture | Miễn phí | 07:00 - 17:00 | 45 phút | bảng tổng hợp | toạ độ từ bảng; xa khu trung tâm |
| Quảng Bình Quan | culture | Miễn phí | 24/7 | 30 phút | [1](https://vinpearl.com/vi/ghe-tham-di-tich-lich-su-tram-nam-tuoi-quang-binh-quan), bảng tổng hợp | — |
| Suối Nước Moọc | culture | 80.000–180.000 | 07:45 - 16:30 | 180 phút (nguồn) | [1](https://junglebosstours.com/vi/kham-pha/blog-du-lich/suoi-nuoc-mooc-quang-binh), bảng tổng hợp | — |
| Tượng đài Mẹ Suốt | culture | Miễn phí | 24/7 | 20 phút | bảng tổng hợp | — |
| Vũng Chùa - Đảo Yến | culture | Miễn phí | 07:00 - 17:00 | 60 phút | bảng tổng hợp | toạ độ bảng lệch 1.25 km; xa khu trung tâm |
| Thung lũng Hava (Thung lũng Ngọc Bích) | nature | 150.000–250.000 | 07:30 - 16:30 | 240 phút | bảng tổng hợp | toạ độ từ bảng |
| Đồi cát Quang Phú | nature | Miễn phí | 24/7 | 90 phút | bảng tổng hợp | toạ độ từ bảng |
| Động Phong Nha | nature | 150.000–205.000 | 07:30 - 16:00 | 150 phút (nguồn) | [1](https://junglebosstours.com/vi/kham-pha/blog-du-lich/gia-ve-diem-du-lich-quang-binh-1-ngay), [2](https://www.vietnamtourism.com/vi/ve-vuon-quoc-gia-phong-nha-ke-bang-huong-dan-gia-2026-va-cac), bảng tổng hợp | — |
| Động Thiên Đường | nature | 250.000 | 07:30 - 16:00 | 120 phút (nguồn) | [1](https://junglebosstours.com/vi/kham-pha/blog-du-lich/dong-thien-duong-quang-binh), [2](https://www.vietnamtourism.com/vi/ve-vuon-quoc-gia-phong-nha-ke-bang-huong-dan-gia-2026-va-cac), bảng tổng hợp | — |
| Động Tiên Sơn | nature | 80.000 | 07:30 - 16:00 | 60 phút | [1](https://junglebosstours.com/vi/kham-pha/blog-du-lich/gia-ve-diem-du-lich-quang-binh-1-ngay), bảng tổng hợp | — |
| Biển Nhật Lệ | relaxation | Miễn phí | 24/7 | 120 phút | [1](https://junglebosstours.com/vi/kham-pha/blog-du-lich/du-lich-dong-hoi-quang-binh), bảng tổng hợp | toạ độ từ bảng |
| Bãi biển Bảo Ninh | relaxation | Miễn phí | 24/7 | 120 phút | bảng tổng hợp | toạ độ từ bảng |
| Bãi Đá Nhảy | relaxation | Miễn phí | 24/7 | 90 phút | bảng tổng hợp | toạ độ từ bảng; xa khu trung tâm |
| Công viên Ozo (Ozo Park) | relaxation | 200.000 | 08:00 - 16:30 | 180 phút | bảng tổng hợp | toạ độ từ bảng |
| Suối khoáng nóng Bang | relaxation | 150.000–300.000 | 07:00 - 21:00 | 180 phút | bảng tổng hợp | toạ độ từ bảng; xa khu trung tâm |
| Chợ Đồng Hới | sightseeing | Miễn phí | 05:00 - 19:00 | 60 phút | bảng tổng hợp | toạ độ từ bảng |
| Làng bích họa Cảnh Dương | sightseeing | Miễn phí | 24/7 | 60 phút | bảng tổng hợp | toạ độ bảng lệch 1.92 km; xa khu trung tâm |
| Sông Chày - Hang Tối | sightseeing | 150.000–450.000 | 07:30 - 16:30 | 150 phút (nguồn) | [1](https://junglebosstours.com/vi/kham-pha/blog-du-lich/gia-ve-diem-du-lich-quang-binh-1-ngay), [2](https://www.vietnamtourism.com/vi/ve-vuon-quoc-gia-phong-nha-ke-bang-huong-dan-gia-2026-va-cac), bảng tổng hợp | toạ độ bảng lệch 3.45 km |
| Thành cổ Đồng Hới | sightseeing | Miễn phí | 24/7 | 30 phút | bảng tổng hợp | — |
| Vườn thực vật Phong Nha | sightseeing | 40.000 | 07:30 - 16:30 | 120 phút | [1](https://junglebosstours.com/vi/kham-pha/blog-du-lich/gia-ve-diem-du-lich-quang-binh-1-ngay), bảng tổng hợp | toạ độ bảng lệch 2.92 km |
| Đèo Ngang & Hoành Sơn Quan | sightseeing | Miễn phí | 24/7 | 60 phút | bảng tổng hợp | toạ độ bảng lệch 4.79 km; xa khu trung tâm |

**Toạ độ cần kiểm tra trên bản đồ** (OpenStreetMap / bảng tổng hợp):

- Hang Tám Cô: 17.50282, 106.26048 ([OpenTripMap](https://opentripmap.com/en/card/N4409318889)) / 17.4525, 106.2315 — lệch 6.38 km
- Đèo Ngang & Hoành Sơn Quan: 17.95634, 106.46969 ([OpenTripMap](https://opentripmap.com/en/card/N8250669293)) / 17.9485, 106.4252 — lệch 4.79 km
- Sông Chày - Hang Tối: 17.57378, 106.25417 ([OpenTripMap](https://opentripmap.com/en/card/N5063396623)) / 17.5482, 106.2358 — lệch 3.45 km
- Vườn thực vật Phong Nha: 17.54798, 106.29513 ([OpenTripMap](https://opentripmap.com/en/card/N4801183023)) / 17.5412, 106.2685 — lệch 2.92 km
- Làng bích họa Cảnh Dương: 17.87149, 106.44782 ([OpenTripMap](https://opentripmap.com/en/card/N5538133321)) / 17.8542, 106.4485 — lệch 1.92 km
- Vũng Chùa - Đảo Yến: 17.92477, 106.49499 ([OpenTripMap](https://opentripmap.com/en/card/N2495002567)) / 17.9342, 106.4885 — lệch 1.25 km

### Khách sạn

- Có giá VND: 50/50, từ 200.000 đến 4.500.000 VND/đêm.
- Có toạ độ: 50/50.
- Ở xa khu trung tâm: Tú Làn Lodge (About 32 km from the Phong Nha - Dong Hoi hub); Bang Onsen Spa & Resort (About 37 km from the Phong Nha - Dong Hoi hub).
- Trường còn thiếu (số bản ghi): hạng phòng 50, sức chứa 50, link nguồn 50.

### Giá phương tiện

| Từ | Đến | Loại | Giá (VND/người, 1 chiều) | Nguồn |
|---|---|---|---|---|
| Hanoi | Dong Hoi | flight | 787.181 | [vexere.com](https://vexere.com/vn/ve-may-bay/tu-ha-noi-di-quang-binh.24.46.vi) |
| Ho Chi Minh City | Dong Hoi | flight | 1.542.781 | [vexere.com](https://vexere.com/vn/ve-may-bay/tu-ho-chi-minh-di-quang-binh.29.46.vi) |

## An Giang — khu Châu Đốc

- Điểm tham quan curated: **24** (toạ độ 24, giờ mở cửa 24, giá 23).
- Khách sạn / lựa chọn phòng: **50**.
- Giá phương tiện: **3** tuyến.

### Điểm tham quan

| Tên | Loại | Giá vé người lớn (VND) | Giờ mở cửa | Thời lượng | Nguồn | Ghi chú |
|---|---|---|---|---|---|---|
| Chùa Bồ Đề Đạo Tràng | culture | Miễn phí | 06:00 - 18:00 | 30 phút | bảng tổng hợp | toạ độ bảng lệch 5.43 km |
| Chùa Hang (Phước Điền Tự) | culture | Miễn phí | 06:00 - 18:00 | 30 phút (nguồn) | [1](https://www.vietnamtourism.com/vi/huong-dan-du-lich-chau-doc-nui-sam-rung-tra-su-nha-be), bảng tổng hợp | — |
| Chùa Huỳnh Đạo | culture | Miễn phí | 06:00 - 18:00 | 30 phút | bảng tổng hợp | toạ độ từ bảng |
| Chùa Lầu (Phước Lâm Tự) | culture | Miễn phí | 06:00 - 18:00 | 30 phút | bảng tổng hợp | toạ độ bảng lệch 6.13 km |
| Chùa Tà Pạ | culture | Miễn phí | 06:00 - 18:00 | 30 phút | bảng tổng hợp | xa khu trung tâm |
| Chùa Tây An | culture | Miễn phí | 06:00 - 18:00 | 30 phút (nguồn) | [1](https://www.vietnamtourism.com/vi/huong-dan-du-lich-chau-doc-nui-sam-rung-tra-su-nha-be), bảng tổng hợp | — |
| Hồ Thủy Liêm & Chùa Vạn Linh (Núi Cấm) | culture | Miễn phí | 06:00 - 18:00 | 60 phút | bảng tổng hợp | toạ độ bảng lệch 2.18 km |
| Khu di tích lịch sử Đồi Tức Dụp | culture | 50.000 | 07:00 - 17:00 | 60 phút | bảng tổng hợp | xa khu trung tâm |
| Lăng Thoại Ngọc Hầu | culture | Miễn phí | 06:00 - 18:00 | 20 phút (nguồn) | [1](https://www.vietnamtourism.com/vi/huong-dan-du-lich-chau-doc-nui-sam-rung-tra-su-nha-be), bảng tổng hợp | — |
| Miếu Bà Chúa Xứ Núi Sam | culture | Miễn phí | 24/7 | 60 phút (nguồn) | [1](https://www.vietnamtourism.com/vi/huong-dan-du-lich-chau-doc-nui-sam-rung-tra-su-nha-be), bảng tổng hợp | — |
| Núi Cấm (Khu du lịch Lâm Viên Núi Cấm) | culture | 20.000 | 07:30 - 17:00 | 240 phút | [1](https://vinwonders.com/vi/wonderpedia/news/khu-du-lich-lam-vien-nui-cam-an-giang/), [2](https://sunparadiseland.com/SunParadiseLandPhuQuoc/tin-tuc/cap-treo-nui-cam-kinh-nghiem-moi-nhat-2026-gia-ve-di-chuyen-va-trai-nghiem-tron-ven-34846), bảng tổng hợp | toạ độ bảng lệch 3.75 km |
| Thánh đường Mubarak | culture | Miễn phí | 07:00 - 17:00 | 30 phút | [1](https://www.vietnamtourism.com/vi/huong-dan-du-lich-chau-doc-nui-sam-rung-tra-su-nha-be), bảng tổng hợp | toạ độ bảng lệch 1.09 km |
| Búng Bình Thiên (Hồ Nước Trời) | nature | Miễn phí | 06:00 - 18:00 | 90 phút | bảng tổng hợp | toạ độ từ bảng; xa khu trung tâm |
| Cánh đồng Thốt Nốt & Cổng Trời Tri Tôn | nature | Miễn phí | 24/7 | 60 phút | bảng tổng hợp | toạ độ từ bảng; xa khu trung tâm |
| Hồ Soài So | nature | Miễn phí | 24/7 | 60 phút | bảng tổng hợp | toạ độ từ bảng; xa khu trung tâm |
| Hồ Tà Pạ | nature | Miễn phí | 24/7 | 60 phút | bảng tổng hợp | toạ độ từ bảng; xa khu trung tâm |
| Hồ Ô Thum | nature | Miễn phí | 07:00 - 21:00 | 60 phút | bảng tổng hợp | toạ độ từ bảng; xa khu trung tâm |
| Núi Sam | nature | 20.000 | 06:00 - 18:00 | 120 phút (nguồn) | [1](https://vnexpress.net/cam-nang-du-lich-chau-doc-4733356.html), [2](https://www.vietnamtourism.com/vi/huong-dan-du-lich-chau-doc-nui-sam-rung-tra-su-nha-be), bảng tổng hợp | — |
| Công viên 30/4 & Ngã ba sông Châu Đốc | relaxation | Miễn phí | 24/7 | 45 phút | bảng tổng hợp | toạ độ từ bảng |
| Công viên nước Thanh Long (Núi Cấm) | relaxation | 100.000–150.000 | 08:00 - 17:00 | 180 phút | bảng tổng hợp | toạ độ từ bảng |
| Chợ Châu Đốc (Vương quốc mắm) | sightseeing | Miễn phí | 05:00 - 18:00 | 60 phút | bảng tổng hợp | toạ độ từ bảng |
| Chợ Tịnh Biên | sightseeing | Miễn phí | 06:00 - 18:00 | 60 phút | bảng tổng hợp | toạ độ từ bảng |
| Làng bè Châu Đốc | sightseeing | chưa rõ | 06:00 - 17:30 | 60 phút | [1](https://www.vietnamtourism.com/vi/huong-dan-du-lich-chau-doc-nui-sam-rung-tra-su-nha-be), bảng tổng hợp | thiếu giá vé; toạ độ bảng lệch 1.55 km |
| Rừng tràm Trà Sư | sightseeing | 100.000–270.000 | 07:00 - 17:00 | 150 phút (nguồn) | [1](https://mekongsmile.com/?p=68324), bảng tổng hợp | toạ độ bảng lệch 1.1 km |

**Toạ độ cần kiểm tra trên bản đồ** (OpenStreetMap / bảng tổng hợp):

- Chùa Lầu (Phước Lâm Tự): 10.60828, 104.96019 ([OpenTripMap](https://opentripmap.com/en/card/W680976906)) / 10.5885, 105.0125 — lệch 6.13 km
- Chùa Bồ Đề Đạo Tràng: 10.68213, 105.08230 ([OpenTripMap](https://opentripmap.com/en/card/N6518773230)) / 10.7062, 105.1255 — lệch 5.43 km
- Núi Cấm (Khu du lịch Lâm Viên Núi Cấm): 10.46893, 105.01893 ([OpenTripMap](https://opentripmap.com/en/card/N4991925425)) / 10.4958, 104.9982 — lệch 3.75 km
- Hồ Thủy Liêm & Chùa Vạn Linh (Núi Cấm): 10.50333, 104.98081 ([OpenTripMap](https://opentripmap.com/en/card/N6542793085)) / 10.4965, 104.9995 — lệch 2.18 km
- Làng bè Châu Đốc: 10.70635, 105.14071 ([OpenTripMap](https://opentripmap.com/en/card/N5520336324)) / 10.7135, 105.1285 — lệch 1.55 km
- Rừng tràm Trà Sư: 10.57011, 105.04734 ([OpenTripMap](https://opentripmap.com/en/card/N4303562091)) / 10.5782, 105.0415 — lệch 1.1 km
- Thánh đường Mubarak: 10.71027, 105.12878 ([OpenTripMap](https://opentripmap.com/en/card/N3913935263)) / 10.7185, 105.1342 — lệch 1.09 km

### Khách sạn

- Có giá VND: 50/50, từ 200.000 đến 3.800.000 VND/đêm.
- Có toạ độ: 50/50.
- Ở xa khu trung tâm: Homestay Rừng Tràm Trà Sư (About 16 km from the Chau Doc hub); Sang Như Ngọc Resort (About 26 km from the Chau Doc hub); Khách sạn Đông Xuyên (About 50 km from the Chau Doc hub); Khách sạn Hòa Bình 1 An Giang (About 49 km from the Chau Doc hub); Lâm Viên Hotel & Retreat Núi Cấm (About 25 km from the Chau Doc hub); Rồng Vàng Resort Tri Tôn (About 34 km from the Chau Doc hub); Khách sạn Long Xuyên (About 50 km from the Chau Doc hub); Khách sạn Đông Xuyên (About 50 km from the Chau Doc hub); An Giang Riverside Resort (About 49 km from the Chau Doc hub); Núi Cấm Eco-Lodge & Villa (About 27 km from the Chau Doc hub); Sang Như Ngọc Resort (About 26 km from the Chau Doc hub).
- Victoria Chau Doc Hotel: bảng tổng hợp và Booking.com lệch nhiều về giá; cần kiểm tra lại.
- Trường còn thiếu (số bản ghi): sức chứa 50, link nguồn 45, hạng phòng 42.

### Giá phương tiện

| Từ | Đến | Loại | Giá (VND/người, 1 chiều) | Nguồn |
|---|---|---|---|---|
| Ho Chi Minh City | Chau Doc | bus | 150.000 | [mia.vn](https://mia.vn/cam-nang-du-lich/xe-khach-hung-cuong-17835) |
| Can Tho | Chau Doc | bus | 140.000 | [www.momo.vn](https://www.momo.vn/ve-xe/ve-xe-khach-tu-can-tho-di-an-giang) |
| Dong Thap | Chau Doc | bus | 100.000 | [www.momo.vn](https://www.momo.vn/ve-xe/ve-xe-khach-tu-dong-thap-di-an-giang) |

## Lưu ý về giá phương tiện

- Giá máy bay là giá một chiều thấp nhất Vexere hiển thị ngày 05/12/2026; thay đổi theo ngày bay.
- TP.HCM → Đà Lạt (249.000đ) là giá giường nằm đôi nhà xe Trung Đức Phát trên Vexere.
- TP.HCM → Châu Đốc (150.000đ, nhà xe Hùng Cường) lấy từ một bài blog (mia.vn).
- Cần Thơ → Châu Đốc (140.000đ) và Đồng Tháp → Châu Đốc (100.000đ) là giá thấp nhất của cả tuyến trên MoMo (tuyến có điểm trả tại Châu Đốc); MoMo không ghi giá riêng cho Châu Đốc.
- Chưa có: tàu hoặc xe khách Hà Nội/Huế → Đồng Hới.

## Danh sách nguồn web

- https://junglebosstours.com/vi/kham-pha/blog-du-lich/dong-thien-duong-quang-binh
- https://junglebosstours.com/vi/kham-pha/blog-du-lich/du-lich-dong-hoi-quang-binh
- https://junglebosstours.com/vi/kham-pha/blog-du-lich/gia-ve-diem-du-lich-quang-binh-1-ngay
- https://junglebosstours.com/vi/kham-pha/blog-du-lich/suoi-nuoc-mooc-quang-binh
- https://mekongsmile.com/?p=68324
- https://mia.vn/cam-nang-du-lich/xe-khach-hung-cuong-17835
- https://sunparadiseland.com/SunParadiseLandPhuQuoc/tin-tuc/cap-treo-nui-cam-kinh-nghiem-moi-nhat-2026-gia-ve-di-chuyen-va-trai-nghiem-tron-ven-34846
- https://vexere.com/vi-VN/ve-xe-khach-tu-sai-gon-di-da-lat-lam-dong-129t23991.html
- https://vexere.com/vn/ve-may-bay/tu-ha-noi-di-da-lat.24.457.vi
- https://vexere.com/vn/ve-may-bay/tu-ha-noi-di-quang-binh.24.46.vi
- https://vexere.com/vn/ve-may-bay/tu-ho-chi-minh-di-quang-binh.29.46.vi
- https://vexere.com/vn/ve-may-bay/tu-sai-gon-di-da-lat-lam-dong.29.457.vi
- https://vinpearl.com/vi/ghe-tham-di-tich-lich-su-tram-nam-tuoi-quang-binh-quan
- https://vinpearl.com/vi/kham-pha-ve-dep-doc-dao-cua-nha-tho-tam-toa-quang-binh
- https://vinwonders.com/vi/wonderpedia/news/khu-du-lich-lam-vien-nui-cam-an-giang/
- https://vinwonders.com/vi/wonderpedia/news/thung-lung-tinh-yeu-da-lat/
- https://vinwonders.com/vi/wonderpedia/news/vuon-hoa-thanh-pho-da-lat/
- https://vnexpress.net/cam-nang-du-lich-chau-doc-4733356.html
- https://www.finhay.com.vn/dia-diem-du-lich-da-lat
- https://www.momo.vn/ve-xe/ve-xe-khach-tu-can-tho-di-an-giang
- https://www.momo.vn/ve-xe/ve-xe-khach-tu-dong-thap-di-an-giang
- https://www.vietnamtourism.com/vi/huong-dan-du-lich-chau-doc-nui-sam-rung-tra-su-nha-be
- https://www.vietnamtourism.com/vi/ve-vuon-quoc-gia-phong-nha-ke-bang-huong-dan-gia-2026-va-cac
