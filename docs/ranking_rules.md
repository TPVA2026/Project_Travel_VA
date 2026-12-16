# Preference scoring and ranking

## Phạm vi

Chỉ chấm các kế hoạch đã qua kiểm tra `FEASIBLE`. Điểm tổng kết hợp mức phù hợp
sở thích hiện tại/lịch sử và tiết kiệm chi phí. Ngân sách, lịch và giới hạn di
chuyển vẫn là ràng buộc bắt buộc trước bước tính điểm.

## Công thức điểm tổng

Tất cả điểm thành phần và `score` tính nội bộ trong khoảng **0–1**:

```text
P_personalized = (1 - alpha) * P_current + alpha * P_history
S = 0.6 * P_personalized + 0.4 * C
score = S
score100 = 100 * S  (chỉ để hiển thị)
```

TPVA-93 (quyết định nhóm 13/12/2026): bỏ điểm di chuyển T khỏi công thức (trước đây
`S = 0.45P + 0.30C + 0.25T`). Lý do: thời gian giữa các điểm trong dataset gần như
toàn bộ là số ước lượng (20 km/h, haversine x 1,3), không đủ tin để làm tiêu chí xếp
hạng; plan thiếu số phút còn bị đẩy vào `unscored`. Trọng số mới giữ nguyên tỉ lệ
P:C cũ (0.45:0.30 = 3:2). Thời gian di chuyển vẫn được kiểm tra như **ràng buộc bắt
buộc** trong feasibility (`TRANSFER_GAP`, `TRAVEL_LIMIT`, `TRIP_TIME_LIMIT`).

Không trộn các điểm C dạng 0–100 vào phép cộng trên; giá trị 0–100 tương ứng
là 100 lần điểm nội bộ. Bằng S giữ thứ tự đầu vào, không làm tròn trước khi sắp.
Thiếu thành phần bắt buộc (P hoặc C) thì `score=null`, không tự chia lại trọng số.

## P hiện tại

Một sở thích chỉ được tính một lần dù nhiều hoạt động có cùng nhãn.

| Priority | Trọng số |
| --- | --- |
| 1 — quan trọng nhất | 4 |
| 2 | 3 |
| 3 | 2 |
| 4 hoặc không cung cấp priority | 1 |

Đây là quy tắc trọng số của thuật toán; schema chỉ quy định 1 là quan trọng nhất.
Mục trùng loại dùng trọng số cao nhất thay vì cộng dồn. Khi mọi mục không có
priority, tất cả có trọng số bằng nhau.

```text
P_current = tổng trọng số các sở thích khớp / tổng trọng số sở thích yêu cầu
```

Ví dụ: culture priority 1, nature priority 4. Kế hoạch chỉ đáp ứng culture có
`P_current = 4 / (4 + 1) = 0.8`; chỉ đáp ứng nature có P bằng 0.2.

- Không có sở thích hiện tại: P_current=0; vẫn tính C và lịch sử nếu có.
- Thiếu nhãn của sở thích cần kiểm tra: P_current=null, không coi là điểm 0.

## Lịch sử và alpha

`selected_history` là list record của các lịch người dùng đã chọn, lấy từ backend
cho đúng người dùng. Mỗi record có `planId`, `interestTags` và có thể có `source`.
Chỉ đếm planId khác nhau, tag thuộc danh mục hỗ trợ, không rỗng, nguồn không ghi
`UNVERIFIED`. Thiếu tag hoặc chưa suy được sở thích không làm tăng alpha.

| Số lịch dùng được | alpha |
| --- | --- |
| 0 | 0 |
| 1–2 | 0.10 |
| >= 3 | 0.20 |

Mỗi tag chỉ tính một lần trong một lịch. Trọng số lịch sử của tag bằng số lịch
có tag đó. P_history bằng tổng trọng số tag khớp của lịch mới chia tổng trọng số
tag lịch sử. Khi alpha=0, P_history không cần có giá trị. Ở alpha=0.2, phần lịch
sử tối đa là `0.6 * 0.2 = 0.12`, tương đương 12 điểm trên thang 100.
Module nhận lịch sử từ bên gọi, không tự ghi lịch sử hoặc lấy danh tính từ client.

### Lịch sử lấy từ đâu (TPVA-140)

Backend dựng `selected_history` trong `app/services/ranking_history.py`, chỉ khi
người dùng đã đăng nhập Google. Danh tính là `sub` đã xác minh (`user.id`), không
bao giờ lấy từ body:

1. Đọc các chuyến `selected` (đã có itinerary được chọn) của đúng `user.id` qua
   `trip_store`, mới nhất trước, có cùng `destinationId` với điểm đến của request
   (khớp bằng `resolve_destination_id`, giống bước sinh lịch).
2. Với mỗi chuyến, chỉ xét activity `type == "sightseeing"`. Mỗi địa điểm dùng
   đúng quy tắc của `_candidate_tags` (các hàm dùng chung `attraction_index`,
   `verified_attraction`, `attraction_interest_tags` trong `ranking.py`): phải nằm
   trong `dataset["attractions"]`, id không trùng, `source` không chứa
   `unverified`, và có `interestTags` hợp lệ (list có ít nhất một nhãn sightseeing /
   culture / nature / relaxation, nhãn khác bị bỏ qua; list rỗng được chấp nhận).
   Địa điểm đạt thêm `sightseeing`
   và các tag của nó; địa điểm không đạt bị **bỏ qua**, không bịa tag.
3. Chuyến có ít nhất một tag thành record
   `{"planId": <trip id>, "interestTags": [...], "source": "saved_trip"}`.
   Chuyến không còn tag nào thì không có record.
4. Lấy tối đa 3 record dùng được (alpha đã đạt 0.20 ở 3 lịch). Chuyến không suy
   được tag không chiếm chỗ, nên 3 chuyến cũ có tag vẫn cho alpha 0.20 dù 3 chuyến
   mới nhất không có tag.

Khác `_candidate_tags`: với plan đang xếp hạng, một địa điểm thiếu tag làm cả plan
vào `unscored`; với lịch sử, địa điểm đó chỉ bị bỏ. `get_trip_history` (dùng cho
prompt AI, giới hạn 3 chuyến *trước* khi chuyển đổi) không đổi và không dùng ở đây.

`/itineraries/rank`, `/itineraries/pipeline` và `/itineraries/pipeline-stream` cùng
gọi `rank_candidate_plans(..., history_owner_id=user.id)`. Lịch sử được dựng từ
cùng bản dataset đã dùng để đánh giá, nên cùng user, request và plans thì cùng
`components` và thứ tự. Chưa đăng nhập: không có lịch sử, alpha = 0, kết quả như
trước TPVA-140. Lỗi khi đọc lịch sử chỉ ghi log và xếp hạng với alpha = 0.

**Khi nào alpha > 0:** đã đăng nhập, có ít nhất một chuyến đã chọn ở cùng điểm đến,
và chuyến đó có ít nhất một điểm tham quan có `interestTags`. Ngày 2026-12-15 chỉ
Huế (10/602 attractions), Lâm Đồng (24/476), Quảng Trị (16/258) và An Giang
(21/576) có tag dùng được. Ở các tỉnh khác alpha vẫn bằng 0 cho đến khi dữ liệu
được gắn tag.

## C — tiết kiệm chi phí

```text
C = clamp(1 - total_cost / budget, 0, 1)
```

Lấy chi phí và ngân sách cả nhóm/cả chuyến từ kết quả kiểm tra chi phí đã xác minh.
Ví dụ chi 400 trên ngân sách 500 -> C=0.2 (20 điểm trên thang 100).
Ngân sách bằng 0 làm tỷ lệ không xác định: C=null và lịch chuyển vào `unscored`.
Clamp không thay thế kiểm tra vượt ngân sách trước đó.

## Thời gian di chuyển — chỉ là ràng buộc và thông tin, không vào điểm

Tổng phút lấy từ `components.travel.dailyTotals[].durationMin` đã đối chiếu
dataset, không dùng trực tiếp số AI đưa ra. Phạm vi là các chặng di chuyển
được biểu diễn trong CandidatePlan; không tự thêm hành trình ngoài kế hoạch.

M4-6: `dailyTotals` do M4 tính theo quy tắc chặng ước lượng (M4-1, M4-2), nên
tổng phút gồm cả số ước lượng từ `travel_matrix.json` (`estimated`) hoặc từ toạ
độ (`estimate_leg`). Hàm `_travel_minutes` trả `(tổng phút, estimated)`:

- Mỗi mục trong `ranked`/`unscored` có `travelMinutes` (tổng phút hoặc `null`) và
  `travelEstimated` (`true` nếu có ngày dùng số ước lượng) để UI ghi
  "travel time is estimated".
- TPVA-93: thiếu phút di chuyển **không** còn làm plan rơi vào `unscored`;
  `travelMinutes` chỉ là `null`.

Nếu có giới hạn phút **cả chuyến** được xác nhận, truyền `trip_time_limit_minutes`.
Giới hạn phải hữu hạn, dương. Lịch vượt giới hạn bị loại `INFEASIBLE`
(`TRIP_TIME_LIMIT`, có `estimated: true` nếu dựa trên số ước lượng) trước khi chấm
điểm. Không tự dùng giới hạn daily/betweenActivities/fromDeparture làm giới hạn
cả chuyến vì chúng có phạm vi khác nhau.

## Nhãn từ dữ liệu

Nhãn `sightseeing` lấy từ địa điểm thuộc collection `attractions` đã được xác minh.
Các nhãn khác đọc từ metadata `interestTags` của địa điểm, ví dụ:

```json
{"id": "PLACE_A", "interestTags": ["culture", "nature"]}
```

`interestTags` là metadata tùy chọn được bộ chấm điểm hỗ trợ, không phải field
bắt buộc của dataset hiện tại. Danh sách rỗng thể hiện đã xác nhận không có
nhãn phù hợp; thiếu field, sai định dạng, id lặp hoặc nguồn `UNVERIFIED` không
đủ để chấm. Không suy nhãn từ tên, mô tả hoặc `reason` do AI viết.
Nhãn ngoài bốn loại sở thích (ví dụ `food`, `history`) bị bỏ qua, các nhãn hợp lệ còn lại
vẫn được dùng. Nếu địa điểm chỉ có nhãn ngoài bốn loại này thì coi là thiếu nhãn.
Chỉ xét các hoạt động sightseeing. Nhãn món ăn/nhà hàng không tự trở thành nhãn tham quan.

Dataset hiện tại chưa có đầy đủ metadata này, nên kế hoạch có thể khả thi nhưng
chưa có điểm khi người dùng yêu cầu culture/nature/relaxation. Không bổ sung nhãn giả
vào dữ liệu thật để làm cho kết quả có điểm.

## Nhãn Option theo pace người dùng chọn — TPVA-94

**Câu hỏi khi vấn đáp:** người dùng đã chọn Balanced, sao Option 1 lại là "Relaxed" và
Option 2 là "Full Experience"?

**Nguyên nhân (trước TPVA-94):** `assignPlanPersonas` (frontend
`services/planComparison.js`) xếp các plan theo số điểm dừng rồi gán nhãn theo thứ tự.
Plan ít điểm nhất luôn là "Relaxed Explorer", plan nhiều nhất luôn là "Full Experience",
kể cả khi mọi plan đều đúng pace Balanced. Ngoài ra, `planPaceLabel` dùng ngưỡng 3.5 / 4.5
điểm tham quan mỗi ngày, lệch với form (Relaxed 4, Balanced 4–5, Packed 5–6).

**Cách làm hiện tại:**

1. Pace đã chọn lấy từ request: dòng `Trip pace: ...` trong `additionalRequirements`
   (không có dòng này nghĩa là Balanced), hoặc `preferences.pace` nếu có.
2. Nhãn pace của mỗi plan tính từ số điểm tham quan thật mỗi ngày. Plan nằm trong khoảng
   của pace đã chọn thì mang đúng pace đó. Nằm ngoài khoảng thì: dưới 4 là Relaxed, trên 5
   là Packed, còn lại là Balanced.
3. Tiêu đề thẻ ứng với nhãn pace của plan: Relaxed Explorer, Balanced Highlights hoặc
   Full Experience. Dòng "best for" ghi "Matches your Balanced pace" kèm số liệu thật, ví dụ
   "4 sights a day, ~8h out a day". Plan lệch pace thì ghi rõ "Lighter/Busier than the
   Balanced pace you chose".
4. Nhiều plan cùng pace được đặt tên theo điểm khác nhau thật, theo thứ tự ưu tiên:
   - chi phí: plan rẻ nhất khi mọi plan đều có tổng chi phí đầy đủ ("Lowest cost");
   - điểm tham quan chỉ plan đó có ("With <tên điểm>");
   - độ dài ngày ("Shorter days" / "Longer days").

   Nếu không có khác biệt nào thì dùng "Option N".

Khi không có request (ví dụ dữ liệu cũ), hàm giữ nguyên cách gán nhãn tương đối trước đây.
Khu vực và chủ đề chưa được dùng để phân biệt, vì plan chưa có dữ liệu khu vực, còn nhãn chủ
đề (`interestTags`) mới có ở một vài tỉnh.

## Cách dùng trong pipeline

Từ thư mục `backend`:

```python
from app.algorithms.ranking import rank_candidates

result = rank_candidates(
    request,  # TravelRequest theo schema chung.
    candidate_plans,  # List các CandidatePlan, không chứa score/status tự thêm.
    dataset,  # Dataset backend đã xác minh; bỏ qua để dùng load_dataset().
    supplemental_costs_by_plan={
        "PLAN_A": {"transport": 500_000, "accommodation": 1_200_000},
    },  # Tổng tiền cả nhóm, cả chuyến từ nguồn đã xác nhận.
    selected_history=[
        {"planId": "OLD_PLAN", "interestTags": ["culture", "nature"]},
    ],  # Lịch đã chọn có nhãn đáng tin cậy, lấy đúng user từ backend.
    trip_time_limit_minutes=None,  # Giới hạn phút cả chuyến (ràng buộc), None = không có.
)
```

Hàm tự gọi lại `evaluate_feasibility` cho từng kế hoạch với request/dataset/chi phí
hiện hành trước khi tính điểm. Không chấp nhận điểm hay trạng thái AI trong
CandidatePlan; schema sẽ loại kế hoạch đó. planId phải duy nhất, không rỗng.

Kết quả là dict:

- `ranked`: chỉ kế hoạch FEASIBLE có đủ dữ liệu cho công thức S.
  Mỗi mục có `planId`, `score` (0–1), `score100`, `matchedInterests`,
  `scoringStatus`, `usableHistoryCount`, `travelMinutes`, `travelEstimated` và `components`.
- `components`: `P_current`, `P_history`, `alpha`, `P_personalized`, `C` (không còn `T`).
- `unscored`: kế hoạch FEASIBLE nhưng thiếu dữ liệu; có `missingTagPlaceIds`,
  `missingComponents` và điểm null.
- `excluded`: kế hoạch INFEASIBLE/UNVERIFIED; trả trạng thái và lý do từ bộ đánh giá.

Không sửa CandidatePlan đầu vào, không thêm field vào schema của M3 và không gọi AI.
Request sai schema phát sinh Pydantic ValidationError. Kiểu danh sách/planId sai
phát sinh ValueError; tầng API cần xử lý các lỗi này khi tích hợp.

## Các hàm nhỏ để luyện Python

- `filter_feasible(results)`: lọc kết quả đánh giá nội bộ đáng tin cậy.
- `calculate_preference_score(interests, plan_tags)`: tính điểm có trọng số.
- `build_history_profile(selected_history)`: suy tần suất tag và chọn alpha.
- `calculate_personalized_preference(current_score, history_score, alpha)`: ghép hai điểm P.
- `calculate_cost_score(total_cost, trip_budget)`: tính C trong khoảng 0–1.
- `calculate_total_score(personalized_preference, cost_score)`: tính S = 0.6P + 0.4C.
- `sort_scored_plans(scored_plans)`: trả danh sách mới sắp theo điểm giảm dần.
- `rank_plans(evaluations, interests, tags_by_plan, selected_history=None,
  trip_time_limit_minutes=None)`: ghép các bước nhỏ, cần chi phí đã xác minh.

Các hàm nhỏ nhận sở thích dạng chuỗi để luyện tập hoặc dạng `{type, priority}`
của schema chung. `rank_plans` chỉ dùng cho kết quả nội bộ đã tin cậy và nhãn đã
kiểm chứng; không dùng nó trực tiếp với cờ FEASIBLE từ client/AI. Pipeline bên
ngoài dùng `rank_candidates` để không bỏ qua bước kiểm tra khả thi.

```powershell
..\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_ranking.py
```

## Độ khác biệt giữa các plan — M4-4

`backend/app/algorithms/diversity.py`. Mỗi plan là tập `placeId` của mọi hoạt
động. Với từng cặp plan, hệ số Jaccard `J = |A ∩ B| / |A ∪ B|` (0–1). Cặp có
`J >= 0,6` được đánh dấu `TOO_SIMILAR` để M3 sinh lại hoặc loại bớt
(`too_similar_to_any(plan, previous_plans)` dùng được ngay khi sinh).

Kết quả xếp hạng (`/itineraries/rank`, pipeline và stream) có thêm `diversity`:

- `threshold`, `tooSimilar` (có cặp nào quá giống không);
- `pairs`: `planIds`, `jaccard`, `status` (`TOO_SIMILAR`/`DISTINCT`),
  `sharedPlaceIds`;
- `plans[planId]`: `placeIds`, `uniquePlaceIds` (địa điểm chỉ plan này có, để
  UI trả lời "khác nhau cái gì?") và `tooSimilarTo`.

Diversity không đổi điểm S và không loại plan; nó chỉ cung cấp tín hiệu.
