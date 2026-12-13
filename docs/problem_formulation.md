# Mục 2: Định nghĩa bài toán (Problem Formulation)

- **Phân hệ**: Module M1 — Requirements & Input
- **Tác giả**: Nguyen Huy Khanh (`25127375`)
- **Jira**: `TPVA-114`
- **Cập nhật**: `2026-12-13` (đối chiếu đồng bộ với mã nguồn trên `main` / `feat/m1-tpva-111-114`)

---

## 2.1 Bối cảnh và vấn đề

Khi lên kế hoạch cho một chuyến du lịch tự túc hoặc theo nhóm nhỏ, người dùng thường phải tự tổng hợp thông tin rời rạc từ nhiều nguồn: điểm tham quan, quán ăn, nơi lưu trú, phương tiện di chuyển, giờ mở cửa, thời lượng tham quan và chi phí dự kiến. Việc tự ghép lịch trình thủ công dễ dẫn đến hai nhóm vấn đề chính:

1. **Quá tải thông tin và sai lệch tính khả thi thực tế**: Người lập lịch khó cân đối đồng thời ngân sách, thời gian di chuyển giữa các điểm, ca mở cửa của từng địa điểm và sở thích của cả nhóm, dẫn tới lịch trình bị chồng chéo giờ, thiếu thời gian di chuyển hoặc vượt ngân sách.
2. **Hạn chế của các công cụ LLM thuần túy**: Khi dùng mô hình ngôn ngữ lớn (LLM) sinh lịch trình trực tiếp mà không có ràng buộc dữ liệu, mô hình thường bịa đặt tên địa điểm, giá vé/giá phòng, giờ mở cửa hoặc tự gắn nhãn "khả thi" dù chưa kiểm chứng nguồn. Khoản chi phí chưa biết nếu bị mặc định bằng `0 VND` sẽ làm sai lệch nghiêm trọng kết luận ngân sách.

**Hướng giải quyết của hệ thống (Travel Planning Virtual Assistant)**: Tách bạch hoàn toàn bước sinh gợi ý bằng AI với bước kiểm chứng tất định (deterministic). Người dùng nhập yêu cầu có cấu trúc qua **M1** (chuẩn hóa thành `TravelRequest`); **M3** sử dụng LLM (**FreeModel**) kết hợp grounding trên bộ dữ liệu tuyển chọn của **M2** để đề xuất tối đa 3 phương án ứng viên (`CandidatePlan`); **M4** thực hiện kiểm tra khả thi đa tiêu chí, minh bạch chi phí và xếp hạng phương án; **M5** và **M6** cung cấp giao diện so sánh, bản đồ trực quan, chỉnh sửa điểm dừng và lưu chuyến đi.

---

## 2.2 Người dùng mục tiêu & Các bên liên quan

| Nhóm đối tượng | Mô tả & Vai trò | Nhu cầu / Trách nhiệm chính |
| --- | --- | --- |
| **Người dùng chính (End Users)** | Khách du lịch cá nhân hoặc nhóm nhỏ (`1–99` người theo `MAX_TRAVELERS = 99` ở frontend và `GET /api/v1/requests/budget-suggestion`; phổ biến `1–4` người qua các nút chọn nhanh `1`, `2`, `3`, `4+` trên form) đi du lịch nội địa Việt Nam ngắn ngày (`1–3` ngày). | Nhập nhanh điểm đi/đến, ngày đi, số người, ngân sách VND, sở thích, nhịp độ và điểm muốn đến; nhận các phương án lịch trình minh bạch về chi phí, giờ mở cửa, lộ trình bản đồ và lưu lại để sử dụng. |
| **Người quản trị / biên soạn dữ liệu (M2 — Data Curators)** | Thành viên phụ trách thu thập, làm sạch và chuẩn hóa dữ liệu du lịch trong `backend/app/data/`. | Duy trì thông tin 11 tỉnh/thành phố, cập nhật giá vé/quán ăn/khách sạn, giờ mở cửa, tọa độ, ma trận di chuyển (`travel_matrix.json`) và gắn nguồn kiểm chứng (`priceStatus`, `sourceUrl`). |
| **Nhóm phát triển & vận hành hệ thống (M1–M6)** | Các kỹ sư phụ trách Input (M1), Data (M2), AI Generation (M3), Algorithms (M4), UI/UX (M5) và Backend/CI (M6). | Bảo đảm nhất quán hợp đồng API (`travel_request.py`, `travelRequest.schema.json`, `docs/api_contract.md`), không đánh tráo dữ liệu thiếu thành `0`, và duy trì kiểm thử tự động trên GitHub Actions CI. |

---

## 2.3 Phạm vi hệ thống

### 2.3.1 Phạm vi địa lý, thời gian và tiền tệ

- **11 tỉnh/thành phố được hỗ trợ** (xác minh từ `backend/app/data/destinations.json`):
  1. Huế (`H` — `Hue`)
  2. Nha Trang / Khánh Hòa (`NT` — `Khanh Hoa`)
  3. TP. Hồ Chí Minh (`HCM` — `Ho Chi Minh City`)
  4. Hà Nội (`VN_01` — `Hanoi`)
  5. Lào Cai (`VN_15` — `Lao Cai`)
  6. Quảng Ninh (`VN_22` — `Quang Ninh`)
  7. Ninh Bình (`VN_37` — `Ninh Binh`)
  8. Quảng Trị (`VN_44` — `Quang Tri`)
  9. Đà Nẵng (`VN_48` — `Da Nang`)
  10. Lâm Đồng (`VN_68` — `Lam Dong`)
  11. An Giang (`VN_91` — `An Giang`)
- **Độ dài chuyến đi**: Chuẩn hóa cho các chuyến đi ngắn ngày **1–3 ngày** (`MAX_TRIP_DAYS = 3` trên UI và kiểm tra `1 <= durationDays <= 3` ở `/itineraries/pipeline-stream` trong `backend/app/api/itineraries.py`; schema tổng quát `TravelRequest` hỗ trợ `durationDays >= 1`).
- **Đơn vị tiền tệ**: Chỉ hỗ trợ **VND** (`budget.currency = "VND"`), biểu diễn bằng số nguyên không âm.

### 2.3.2 Giới hạn ngoài phạm vi (Out-of-Scope)

- **Không** thực hiện đặt vé máy bay/tàu/xe hay đặt phòng khách sạn trực tuyến.
- **Không** tích hợp cổng thanh toán online.
- **Không** cung cấp dự báo thời tiết thời gian thực (trường `travelPeriod.month` chỉ mang ý nghĩa tháng dự kiến `YYYY-MM`).
- **Không** tự suy đoán hoặc hợp thức hóa dữ liệu thiếu: mọi khoản ước tính (`ESTIMATED`) hoặc chưa xác minh (`UNVERIFIED`) đều được gắn nhãn tách bạch rõ với giá đã kiểm chứng (`KNOWN`).

### 2.3.3 Phân tách Ràng buộc bắt buộc và Sở thích / Yêu cầu ưu tiên

`TravelRequest` (`backend/app/schemas/travel_request.py`, cấu hình `extra="forbid"`) và tầng nhập liệu frontend (`frontend/src/components/input/travelRequest.js`) phân tách rạch ròi giữa ràng buộc cứng và tín hiệu ưu tiên:

| Phân loại | Trường / Tham số | Quy tắc & Ý nghĩa trong hệ thống |
| --- | --- | --- |
| **Ràng buộc bắt buộc (Hard Constraints)** | `travelPeriod` | `DatePeriod` (`startDate` bắt buộc dạng `YYYY-MM-DD`, `endDate >= startDate` tùy chọn) hoặc `MonthPeriod` (`month` dạng `YYYY-MM`). Không gửi đồng thời cả hai. |
| | `durationDays` | Số nguyên `>= 1` (khớp số ngày liên tiếp bao gồm cả `startDate` và `endDate` khi có `endDate`; UI và pipeline giới hạn `1–3` ngày). |
| | `departureLocation` | Chuỗi khác rỗng (`1–200` ký tự), xác định điểm xuất phát để đối chiếu chặng di chuyển và gợi ý chi phí liên tỉnh. |
| | `travelers.count` | Số nguyên `>= 1`, dùng để nhân chi phí theo đầu người (`avgPricePerPersonVnd`, vé theo người, số phòng khách sạn) và quy đổi ngân sách `perPerson`. *(Trường tùy chọn `travelers.characteristics` chỉ là ghi chú ngữ cảnh nhóm, không làm thay đổi ràng buộc ngân sách.)* |
| | `budget` | Gồm `amount` (số nguyên `>= 0`), `currency: "VND"`, `scope: "perPerson" \| "group"`. Ngân sách `perPerson` được nhân `travelers.count` thành ngân sách cả nhóm khi kiểm tra khả thi. Giá trị `0` giữ nguyên là `0` để bộ kiểm tra từ chối nếu có chi phí dương. |
| | `limits` *(tùy chọn, bắt buộc khi có)* | Gồm `appliesTo` (`fromDeparture` \| `betweenActivities` \| `daily`) cùng ít nhất một ngưỡng dương `maxDistanceKm > 0` hoặc `maxTravelTimeMinutes > 0`. Khi `limits` xuất hiện, bộ kiểm tra **M4** bắt buộc kiểm tra và không được bỏ qua để làm đẹp kết quả. |
| **Sở thích & Yêu cầu ưu tiên (Soft Preferences & Must-Visit)** | `preferences.destination` | Tỉnh/thành phố mong muốn (`1–200` ký tự); nếu bỏ trống, hệ thống có thể gợi ý điểm đến phù hợp. |
| | `preferences.interests` | Danh sách sở thích thuộc `{sightseeing, culture, nature, relaxation}`, mỗi mục có thể kèm `priority` từ `1` (quan trọng nhất) đến `4`. Chỉ dùng để sinh phương án và tính điểm xếp hạng, không vô hiệu hóa ràng buộc cứng. |
| | `tripPace` *(UI)* | Nhịp độ chuyến đi trên giao diện (`relaxed`, `balanced`, `packed`). Do `TravelRequest` dùng `extra="forbid"`, lựa chọn khác mặc định (`balanced`) được `formatPaceNote()` mã hóa thành tiền tố trong `additionalRequirements` để hướng dẫn **M3** điều chỉnh mật độ điểm tham quan. |
| | `preferences.mustVisitLocations` | Danh sách tối đa `10` tên địa điểm (`1–120` ký tự/mục), được `input_service.py` tách theo dấu phẩy/xuống dòng, cắt khoảng trắng và loại trùng không phân biệt hoa/thường; hỗ trợ grounding địa điểm bắt buộc cho **M3** (`TPVA-106`). |
| | `preferences.dining` | Hai danh sách `preferred` và `avoid` (mỗi chuỗi `1–80` ký tự) biểu thị món ăn/phong cách ưu tiên hoặc cần tránh. |
| | `preferences.transportation` | Danh sách phương tiện mong muốn (`1–80` ký tự/mục). |
| | `additionalRequirements` | Văn bản tự do tùy chọn (`1–500` ký tự sau khi trim). Các trường có cấu trúc luôn được ưu tiên hơn nếu xảy ra mâu thuẫn với văn bản tự do. |

---

## 2.4 Mục tiêu và tiêu chí đánh giá quan sát được

Các mục tiêu của hệ thống được thiết kế để có thể đo lường và kiểm chứng trực tiếp qua mã nguồn và bộ kiểm thử tự động:

1. **Sinh tối đa 3 phương án đối chiếu bằng FreeModel kèm grounding dataset thật**:
   - Pipeline (`run_itinerary_pipeline` trong `backend/app/services/planning_service.py` và `/itineraries/pipeline-stream` trong `backend/app/api/itineraries.py`) sinh tối đa `3` `CandidatePlan` qua **FreeModel** (`gpt-6-luna`, tool call `submit_itinerary` — `docs/m3-freemodel.md`).
   - Mọi phương án phải vượt qua kiểm định Pydantic (`CandidatePlan`) và hàm `check_grounding` (`backend/app/services/ai/itinerary_generator.py`): `placeId` và `hotelId` phải tồn tại đúng điểm đến trong dataset; kiểm tra độ khác biệt giữa các phương án bằng hệ số Jaccard (`TOO_SIMILAR_THRESHOLD = 0.6` trong `backend/app/algorithms/diversity.py`).
2. **Kiểm tra khả thi đa tiêu chí (`FEASIBLE` / `INFEASIBLE` / `UNVERIFIED`)**:
   - `evaluate_feasibility` (`docs/feasibility_rules.md`) đánh giá độc lập ba nhóm: chi phí/ngân sách (`BUDGET`), lịch trình/giờ mở cửa/điểm dừng lặp (`OUTSIDE_OPENING_HOURS`, `VISIT_DURATION`, `REPEATED_STOP`), và thời gian/giới hạn di chuyển (`TRANSFER_GAP`, `TRAVEL_LIMIT`, `UNSUPPORTED_LEG`).
   - Thứ tự ưu tiên trạng thái: `INFEASIBLE > UNVERIFIED > FEASIBLE`. Phương án `INFEASIBLE` nhận `presentation.display = "HIDDEN"` kèm `userMessage` và `fixSuggestion`/`fixOptions` để ẩn khỏi bảng so sánh chính; nếu mọi phương án đều bất khả thi, hệ thống trả khối `constraintConflict` (`NO_FEASIBLE_PLAN`).
3. **Minh bạch chi phí thiếu — tách biệt miễn phí (`0 VND`) và chưa xác minh (`UNVERIFIED`)**:
   - Khoản thiếu giá (`null` hoặc không có nguồn hợp lệ) **không bao giờ** bị gán thành `0 VND` (`cost_validator.py`, `cost_range.py`).
   - Hệ thống chỉ tính `0 VND` khi nguồn dữ liệu xác nhận miễn phí — điển hình như `Xuan Huong Lake` (`id: "OTM_VN_68_N6861462190"`, `destinationId: "VN_68"`) trong `backend/app/data/LamDong/attractions/sightseeing.json` có `priceVnd: 0`, `priceStatus: "KNOWN"`, `durationMin: 60` và `priceSourceUrl` xác thực. Khoảng chi phí `costRange` tách biệt các hạng mục `KNOWN`, `FREE`, `RANGE`, `ESTIMATED` và `UNKNOWN` (khi có khoản `UNKNOWN`, `max` là `null` và UI hiển thị `"From X VND"`).
4. **Xếp hạng các phương án khả thi**:
   - Chỉ các phương án đạt `FEASIBLE` mới được đưa vào bước xếp hạng (`rank_candidates`).
   - Theo định hướng chuẩn hóa trong báo cáo nhóm (Mục 2 / M4), công thức xếp hạng tập trung vào hai thành phần chính sau khi bỏ điểm routing `T`:
     $$S = 0.6\,P + 0.4\,C$$
     trong đó $P \in [0, 1]$ là điểm khớp sở thích (tính theo trọng số ưu tiên `priority` và lịch sử nếu có) và $C = \text{clamp}(1 - \text{total\_cost} / \text{budget}, 0, 1)$ là hiệu quả chi phí.
   - *Đối chiếu mã nguồn hiện hành*: Tại `backend/app/algorithms/ranking.py` (`calculate_total_score`) và `docs/ranking_rules.md`, phiên bản hiện đang chạy trong repo sử dụng công thức $S = 0.45\,P_{\text{personalized}} + 0.30\,C + 0.25\,T$ (với $T$ chuẩn hóa thời gian di chuyển theo giới hạn hoặc min–max); khi chuẩn hóa bỏ thành phần $T$, trọng số được quy về $S = 0.6\,P + 0.4\,C$.
5. **Thay đổi điểm dừng & Revalidation xung đột/chi phí**:
   - Tại màn hình lịch trình đã chọn (`/selected`), người dùng có thể đổi điểm dừng thông qua `getValidAlternatives` và `applyStopChange` (`frontend/src/services/itineraryEdit.js`, lọc ứng viên cùng loại, cùng điểm đến, phù hợp giờ mở cửa và không trùng điểm đã có).
   - Ở tầng backend (`revalidate_plan`, `revalidate_revision` trong `backend/app/services/planning_service.py` và `docs/revalidation.md`), mọi chỉnh sửa kế hoạch hoặc yêu cầu đều chạy lại toàn bộ `evaluate_feasibility` và `rank_candidates` trên dữ liệu hiện hành, tuyệt đối không tái sử dụng cache trạng thái cũ.
6. **Kiểm định tự động qua GitHub Actions CI**:
   - Workflow `.github/workflows/ci.yml` chạy tự động trên mỗi `push` vào `main` và mỗi `pull_request` với 3 job độc lập: `server` (`pytest` trên Python `3.12` và `3.14`), `frontend` (`npm ci`, `npm test`, `npm run build` trên Node `20`), và `secret-scan` (phát hiện khóa API lọt vào mã nguồn).

---

## 2.5 Use case tiêu biểu (Thao tác người dùng → Input → Output hệ thống)

Kịch bản thống nhất dùng cho kiểm thử và demo (Mục 5.4): **chuyến đi 2 ngày từ TP. Hồ Chí Minh đến Đà Lạt (tỉnh Lâm Đồng) cho 2 người, ngân sách nhóm 6,000,000 VND, nhịp độ `Balanced`, sở thích `Sightseeing` + `Nature`, bắt buộc ghé `Hồ Xuân Hương`, kèm ghi chú tránh đồ ăn quá cay và ưu tiên đi bộ ngắn quanh trung tâm**.

### 2.5.1 Luồng 4 bước thao tác người dùng

1. **Màn hình chào (`/welcome` — `WelcomePage.jsx`)**: Người dùng xem tổng quan quy trình 3 giai đoạn (`Trip details`, `Build itinerary`, `Review & save`), phạm vi 11 điểm đến cho chuyến đi 1–3 ngày, nhấn **Start planning** để vào màn hình nhập liệu (`/`).
2. **Bước 1 — `Trip details` (`/` — `HomePage.jsx` & `TravelForm.jsx`)**:
   - *Route*: Chọn `Departing from` = `Hồ Chí Minh` (`HCM`), `Destination` = `Lâm Đồng` (`VN_68`).
   - *Dates*: Chọn `Start date` = `2026-12-20`, thời lượng `2 days` (`endDate` tự động tính `2026-12-21`).
   - *Travelers & Budget*: Chọn `2 travelers`, nhập ngân sách nhóm `6,000,000 VND` (có thể đối chiếu nhanh 3 mức gợi ý từ `GET /api/v1/requests/budget-suggestion`).
   - *Style & Notes*: Giữ nhịp độ `Balanced`, tích chọn sở thích `Sightseeing` và `Nature`, nhập `Must-visit places` = `Hồ Xuân Hương`, nhập `Notes & extra details` = `Ưu tiên đi bộ ngắn quanh trung tâm, tránh đồ ăn quá cay`.
   - *Review*: Kiểm tra bảng tóm tắt, giữ hoặc chỉnh `Trip name` (kèm `tripId` tự sinh ở trường ẩn), nhấn **Create itinerary** để gọi `POST /api/v1/requests/validate`.
3. **Bước 2 — `Build itinerary` (`/results` — `ResultsPage.jsx`)**: Hệ thống gửi yêu cầu đã chuẩn hóa tới pipeline sinh phương án (`/itineraries/pipeline-stream`), hiển thị tối đa 3 phương án cạnh nhau (trừ các phương án `INFEASIBLE` bị ẩn cùng ghi chú sửa lỗi) để người dùng so sánh điểm nổi bật, chi phí và chọn 1 phương án.
4. **Bước 3 — `Review & save` (`/selected` & `/my-trips` — `SelectedPlanPage.jsx`, `MyTripsPage.jsx`)**: Người dùng xem timeline từng ngày, tương tác hai chiều với bản đồ OpenStreetMap (`ItineraryMap.jsx`), có thể thay thế điểm dừng, kiểm tra chi tiết chi phí/nguồn dữ liệu và nhấn **Save to My Trips** để lưu chuyến đi vào `/my-trips`.

### 2.5.2 Input chuẩn hóa sau `POST /api/v1/requests/validate`

Payload JSON hợp lệ được backend (`validate_travel_request` trong `backend/app/services/input_service.py`) chuẩn hóa theo schema `TravelRequest`:

```json
{
  "travelPeriod": {
    "startDate": "2026-12-20",
    "endDate": "2026-12-21"
  },
  "durationDays": 2,
  "departureLocation": "Hồ Chí Minh",
  "travelers": {
    "count": 2,
    "characteristics": []
  },
  "budget": {
    "amount": 6000000,
    "currency": "VND",
    "scope": "group"
  },
  "limits": null,
  "preferences": {
    "destination": "Lâm Đồng",
    "transportation": [],
    "interests": [
      { "type": "sightseeing", "priority": null },
      { "type": "nature", "priority": null }
    ],
    "dining": null,
    "mustVisitLocations": ["Hồ Xuân Hương"]
  },
  "additionalRequirements": "Ưu tiên đi bộ ngắn quanh trung tâm, tránh đồ ăn quá cay",
  "tripId": "trip-dalat01",
  "tripName": "Lâm Đồng · 12/2026"
}
```

### 2.5.3 Output dự kiến của hệ thống

- **Tập phương án so sánh (`/results`)**: Tối đa **3 phương án** (`CandidatePlan`) thuộc điểm đến `VN_68`, mỗi phương án đi kèm trạng thái đánh giá từ **M4**:
  - `FEASIBLE`: Đạt tất cả kiểm tra ngân sách, giờ mở cửa, thời lượng và thời gian di chuyển (có thể kèm ghi chú `ESTIMATED_TRAVEL` / `ESTIMATED_COSTS` nếu dùng số ước lượng từ `travel_matrix.json` hoặc chi phí gắn nhãn `ESTIMATED`).
  - `UNVERIFIED`: Vẫn hiển thị để người dùng rà soát nếu thiếu giá vé/quán ăn/khách sạn hoặc thiếu dữ liệu chặng, kèm danh sách `missing_costs` / `reasons` cụ thể (không tự điền `0 VND`).
  - `INFEASIBLE` (nếu phát sinh): Không hiển thị ngang hàng với các phương án hợp lệ (`presentation.display = "HIDDEN"`), được gom vào mục thu gọn kèm `userMessage` và `fixSuggestion`.
- **Grounding địa điểm bắt buộc & minh bạch chi phí**:
  - Điểm tham quan `Xuan Huong Lake` (`id: "OTM_VN_68_N6861462190"`, tên nguồn `Hồ Xuân Hương`, `destinationId: "VN_68"`) được đối chiếu trực tiếp từ `backend/app/data/LamDong/attractions/sightseeing.json` với `priceVnd: 0`, `priceStatus: "KNOWN"`, `durationMin: 60` và liên kết nguồn `priceSourceUrl` — hiển thị rõ là miễn phí đã xác nhận (`0 VND`), tách biệt hoàn toàn với các khoản chưa xác minh giá.
- **Trực quan hóa và lưu trữ (`/selected` & `/my-trips`)**:
  - Hiển thị lịch trình 2 ngày (`2026-12-20` và `2026-12-21`) kèm lộ trình đánh số theo ngày trên bản đồ **OpenStreetMap** (`© OpenStreetMap contributors`, đồng bộ 2 chiều khi hover/click giữa thẻ hoạt động và marker bản đồ).
  - Cho phép đổi điểm dừng hợp lệ ngay trên giao diện và lưu toàn bộ chuyến đi (`tripId: "trip-dalat01"`, `tripName: "Lâm Đồng · 12/2026"`) vào **My Trips** (`/my-trips`) để mở lại hoặc chỉnh sửa sau này.
