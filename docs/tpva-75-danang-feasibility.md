# TPVA-75 — dữ liệu feasibility Đà Nẵng

## Phạm vi và lần rà dữ liệu 2026-12-16

Địa phương được chọn là **Đà Nẵng** (`VN_48`, folder `DaNang`). Bộ kiểm thử dùng
validator hiện có qua `POST /itineraries/evaluate`; không gọi AI và không tự bổ
sung dữ liệu giả vào production dataset. Lần rà này đối chiếu số lượng dữ liệu,
nhãn xác minh và việc các giờ ước lượng có bị dùng làm ràng buộc cứng hay không.

| Nhóm dữ liệu | Hiện có | Vấn đề còn lại |
|---|---:|---|
| Attraction | 615 | 25 giá, 430 thời lượng ước lượng. 2 giờ được ghi từ nguồn du lịch nhưng chưa xác nhận với địa điểm; các giờ chỉ là ước lượng đã được bỏ khỏi `openingHours`. |
| Restaurant | 7 | Cả 7 giá là `ESTIMATED`; 6 giờ ước lượng không còn nằm trong trường hard `openingHours`. |
| Accommodation | 27 | 25 giá là ước lượng; 2 mức giá còn lại là trung bình listing Traveloka, không phải quote cho ngày lưu trú. |
| Transport | 4 | Có giá một chiều nhưng cả 4 đều `ESTIMATED`, nguồn/quote đang pending. |
| Route nội thành | 2 hướng cho cặp điểm fixture | Có dòng 9.9 km/24 phút mỗi hướng, nhưng cả hai là mô hình ước lượng, không phải thời gian đường đo được. |

Hai địa điểm dùng để chạy lại là `OTM_VN_48_N4944327526` (Linh Ung Pagoda) và
`OTM_VN_48_W302872188` (Museum of Cham Sculpture). Linh Ung có giá 0 được nguồn
ghi nhận miễn phí và thời lượng 60 phút ước lượng; giờ 07:00–17:00 chỉ là giờ
lập kế hoạch nên đã bỏ khỏi `openingHours`. Bảo tàng Chăm có giá 60.000đ; nguồn
du lịch Đà Nẵng ghi giờ 07:30–17:00 nên giờ dữ liệu đã được sửa khớp với nguồn.
Giờ bảo tàng chưa được xác nhận trực tiếp; thời lượng 90 phút là ước lượng.

## Kết quả thực tế

Fixture: `backend/tests/fixtures/acceptance/danang_feasibility_scenarios.json`.

| Ca | Kết quả | Mã lý do trọng tâm | Kết luận |
|---|---|---|---|
| `DN01_structurally_valid_baseline` | `UNVERIFIED` | `BUDGET`, `OPENING_HOURS` | Cấu trúc lịch hợp lệ; giờ Linh Ung chưa xác nhận nên không còn bị coi là giờ mở cửa cứng. |
| `DN02_missing_route_evidence` | `UNVERIFIED` | `MISSING_LEG`, `UNSUPPORTED_LEG`, `TRAVEL_DATA`, `TRANSFER_GAP` | Dataset có route estimate nhưng plan bỏ chặng; estimate không biến thành route đã đo hoặc đã xác minh. |
| `DN03_proven_day_count_violation` | `INFEASIBLE` | `DAY_COUNT` | Kế hoạch có hai ngày trong khi request yêu cầu một ngày; dữ liệu khác còn thiếu không che mất vi phạm. |

Không có ca nào đạt `FEASIBLE` với production dataset hiện tại. Đây là kết quả
đúng: validator phân biệt `UNVERIFIED` do thiếu bằng chứng với `INFEASIBLE` do
vi phạm xác định.

## Dữ liệu tối thiểu cần bổ sung

Để một lịch Đà Nẵng có thể đạt `FEASIBLE`, Data cần cung cấp cho đúng những địa
điểm/chặng xuất hiện trong lịch:

1. Attraction và restaurant: giá VND, phạm vi giá (`perPerson` hoặc `group`),
   giờ mở cửa được xác nhận và thời lượng tham quan phù hợp.
2. Route có hướng cho từng cặp hoạt động liên tiếp: `from`, `to`,
   `durationMin`, `distanceKm`, phương tiện và nguồn đã xác minh. Không suy chặng
   ngược chiều.
3. Restaurant đủ để lập các bữa ăn: giá menu/giá mỗi người, giờ mở cửa xác nhận
   trực tiếp và nguồn cụ thể cho từng giá.
4. Accommodation cho chuyến nhiều ngày: quote theo ngày lưu trú, hạng phòng,
   sức chứa người lớn, thuế/phí, tiền tệ và nguồn.
5. Transport từ nơi khởi hành đến Đà Nẵng: quote theo ngày/loại khách, phạm vi
   giá, tiền tệ và nguồn; các con số hiện tại chỉ là ước lượng.

Giá hoặc route chưa biết phải tiếp tục là `null`/`UNVERIFIED`; không ghi 0 trừ
khi có bằng chứng khoản đó thực sự miễn phí.

## Chạy lại

Từ thư mục `backend`:

```powershell
..\.venv\Scripts\python.exe -m pytest tests/test_tpva_75_danang_feasibility.py -q
```

Test gọi endpoint thật trong process và kiểm tra status, code và path của từng
lý do. Khi Data bổ sung bằng chứng, cập nhật fixture và bảng kết quả theo output
mới; chỉ đổi kỳ vọng sang `FEASIBLE` khi toàn bộ cost, schedule và travel đều có
bằng chứng đầy đủ.
