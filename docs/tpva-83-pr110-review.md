# TPVA-83 — Review dữ liệu PR #110 (Đà Nẵng, TP.HCM, Hà Nội, Ninh Bình)

Review ngày 05/12/2026 trên `main` (commit `51ebbae`), theo cùng tiêu chí của TPVA-83:
khoảng 8–10 điểm tham quan curated mỗi tỉnh, có toạ độ, giá vé (`null` nếu chưa rõ, 0 chỉ khi có nguồn
ghi miễn phí), giờ mở cửa `HH:MM - HH:MM`, thời lượng, nguồn và phân loại; khoảng 5 khách sạn có giá
và toạ độ; giá phương tiện từ 2–3 điểm xuất phát.

## Tóm tắt

| Tỉnh | Điểm curated | Có giờ mở cửa đọc được* | Khách sạn có giá VND + toạ độ | Tuyến phương tiện |
|---|---|---|---|---|
| Đà Nẵng | 2 | 0/2 | 6 | 0 |
| TP.HCM | 5 | 4/5 | 5 | 0 |
| Hà Nội | 2 | 0/2 | 5 | 0 |
| Ninh Bình | 5 | 0/5 | 5 | 1 (Hà Nội, xe khách) |

\* Planner đọc trường `openingHours`. Nhiều bản ghi chỉ có `planningOpeningHours`, nên planner coi là
chưa rõ giờ.

**Đạt:** khách sạn (5–6 khách sạn mỗi tỉnh có giá VND và toạ độ), phân loại điểm tham quan, toạ độ có
nguồn OpenStreetMap (trừ một trường hợp ở Hà Nội).

**Chưa đạt:** số điểm curated (2–5 so với 8–10), giờ mở cửa, nguồn cho giá vé, giá phương tiện.

## Vấn đề chung

1. **Thiếu điểm curated.** Mỗi tỉnh chỉ có 2–5 điểm. Còn lại là bản ghi OpenTripMap, planner chỉ dùng khi
   tỉnh không có điểm curated nào.
2. **Giờ mở cửa nằm sai trường.** 10/14 bản ghi có `openingHours: null`. Giờ chỉ nằm trong
   `planningOpeningHours` (`ESTIMATED`), mà planner không đọc trường này. Hướng sửa: chuyển giá trị có nguồn
   sang `openingHours` và thêm `"openingHours"` vào `unverifiedFields`. Nếu không có nguồn thì để `null`.
3. **Giá vé không có nguồn.** 12/14 bản ghi có `estimatedPriceBasis` là "Manual sample itinerary allowance
   for standard admission. Zero assumes no admission charge…". Như vậy:
   - Giá khác 0 (ví dụ Thung Nham 150.000, Thung Nắng 120.000, Vinpearl Aquarium 200.000) là mức tự đặt,
     không phải giá tra được.
   - Giá 0 là *giả định* miễn phí, trái với quy tắc "0 chỉ khi miễn phí có nguồn": Mỹ Khê, Cung Văn hoá
     Thiếu nhi Đà Nẵng, Tao Đàn, chợ Bến Thành, chợ Hồ Thị Kỷ, Văn Thánh, Cồn Nổi. Nếu không tìm được nguồn
     thì nên để `null`.
4. **Thời lượng** đều là `ESTIMATED`. Chấp nhận được, nhưng nên ghi rõ đó là mức dự trù.
5. **Giá phương tiện:** Đà Nẵng, TP.HCM, Hà Nội chưa có tuyến nào. Ninh Bình mới có 1 tuyến (cần 2–3).
6. **Nhà hàng:** cả 4 tỉnh đều có 7 nhà hàng. Theo phạm vi MVP, dữ liệu ăn uống chỉ dùng ở Huế, nên phần này
   thuộc TPVA-84 (chuyển vào archive).
7. **Khách sạn:** ngoài 5–6 khách sạn đạt yêu cầu, mỗi tỉnh còn 17–20 listing Traveloka `REFERENCE_ONLY`,
   chỉ có giá trung bình của listing, chưa có giá phòng, hạng phòng hay toạ độ. Không sai, nhưng planner
   không dùng được cho chi phí.

## Theo từng tỉnh

### Đà Nẵng (VN_48)
- Điểm curated: Mỹ Khê Beach, Da Nang Children’s Cultural Center. Cần thêm 6–8 điểm, ví dụ Ngũ Hành Sơn,
  Bà Nà Hills, bán đảo Sơn Trà / chùa Linh Ứng, cầu Rồng, bảo tàng Điêu khắc Chăm.
- Cả 2 điểm: `openingHours` null (chỉ có `planningOpeningHours`); giá 0 là giả định.
- Khách sạn: 6 đạt (Wink, Sanouva, Sala, Four Points, Raon, Hyatt Regency).
- Phương tiện: chưa có.

### TP.HCM (HCM)
- Điểm curated: công viên Tao Đàn, chợ Bến Thành, dinh Gia Long, chợ Hồ Thị Kỷ, Văn Thánh. Cần thêm 3–5 điểm,
  ví dụ dinh Độc Lập, Nhà thờ Đức Bà / Bưu điện, bảo tàng Chứng tích Chiến tranh, phố đi bộ Nguyễn Huệ.
- Văn Thánh: `openingHours` null.
- Giá 0 của 4 điểm là giả định. Dinh Gia Long 30.000 không ghi nguồn giá riêng (`sourceUrl` là trang tổng
  hợp của Traveloka).
- Khách sạn: 5 đạt (Cochin Zen, The Hammock Bến Thành, Silverland Bến Thành, Majestic, Park Hyatt).
- Phương tiện: chưa có.

### Hà Nội (VN_01)
- Điểm curated: Hồ Hoàn Kiếm, Vinpearl Aquarium Times City. Cần thêm 6–8 điểm, ví dụ Văn Miếu, Lăng Bác /
  chùa Một Cột, Hoàng thành Thăng Long, phố cổ, hồ Tây, bảo tàng Dân tộc học.
- `ATTR_VN_01_ROYAL_CITY_AQUARIUM`: ID ghi Royal City nhưng tên là Times City. Cần kiểm tra lại đúng địa điểm
  và toạ độ. Bản ghi cũng không có `coordinateSourceUrl`.
- Cả 2 điểm: `openingHours` null.
- Khách sạn: 5 đạt (Tirant, La Siesta Classic Mã Mây, Wink Westlake, Lotte, Sofitel Metropole).
- Phương tiện: chưa có.

### Ninh Bình (VN_37)
- Điểm curated: Đồng Chương, Thung Nham, Thung Nắng, Cồn Nổi, Am Tiên. Thiếu các điểm chính như Tràng An,
  Tam Cốc – Bích Động, Bái Đính, Hang Múa, cố đô Hoa Lư.
- Cả 5 điểm: `openingHours` null. Giá (0–150.000) là mức tự đặt, không có nguồn.
- Cồn Nổi cách khu Tam Cốc / Tràng An khoảng 40 km, nằm ngoài cụm tham quan chính.
- Khách sạn: 5 đạt (Tam Coc Legend, Pomelo Garden, Tam Coc Holiday, Emeralda Vân Long, Emeralda Tam Cốc).
- Phương tiện: 1 tuyến (Hà Nội → Ninh Bình, xe khách 294.354đ, Traveloka). Cần thêm tàu từ Hà Nội và một
  điểm xuất phát khác.

## Đề xuất

1. Bổ sung điểm curated cho 4 tỉnh lên 8–10 điểm, ưu tiên các điểm chính nêu trên.
2. Chuyển giờ có nguồn sang `openingHours`; bỏ giá 0 giả định (để `null`) cho đến khi có nguồn.
3. Thêm 2–3 tuyến phương tiện cho mỗi tỉnh theo mẫu `Hue/transport.json`.
4. Chuyển nhà hàng ngoài Huế vào archive theo TPVA-84.

Có thể dùng cách làm của TPVA-83 (`backend/scripts/tpva83/`): bổ sung ngay trên bản ghi OpenTripMap sẵn có,
ghi nguồn cho từng thông tin, và lưu khoảng giá khi các nguồn lệch nhau.
