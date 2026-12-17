# 4. Algorithm Design — pipeline và cách kiểm chứng lịch trình

Tài liệu cho mục 4 của báo cáo (TPVA-96). Mọi bước, mã lỗi và ngưỡng trong đây lấy từ
code trên nhánh `main`; tên hàm được ghi kèm để đối chiếu. Phần sinh lịch bằng AI (4.3)
tóm tắt từ code và `docs/m3-freemodel.md`; M3 bổ sung chi tiết prompt nếu cần.

Hình: `docs/figures/algorithm_flowchart.png` (và `.svg`), vẽ từ sơ đồ Mermaid ở 4.1.

## 4.1 Sơ đồ toàn pipeline

```mermaid
flowchart TD
    A([Người dùng nhập yêu cầu chuyến đi]) --> B{"Kiểm tra TravelRequest<br/>chuẩn hóa + Pydantic"}
    B -- sai --> B1[/"422: trường thiếu hoặc mâu thuẫn"/]
    B -- đúng --> C["Lấy dữ liệu: chỉ thư mục của đúng điểm đến<br/>+ lịch sử chuyến cùng điểm đến (nếu đăng nhập)"]
    C --> D{"Có địa điểm<br/>trong dataset?"}
    D -- không --> D1[/"NO_DATA: không gọi AI"/]
    D -- có --> E["M3: dựng context, gọi LLM gpt-6-luna<br/>(function calling theo schema CandidatePlan)"]
    E --> F{"Schema + grounding:<br/>placeId có thật, giờ không chồng,<br/>giá và chặng khớp dataset, đủ bữa ăn"}
    F -- lỗi --> G["Sửa cục bộ (repair_schedule),<br/>nếu chưa được thì LLM sửa 1 lần"]
    G --> G2{"Còn lỗi?"}
    G2 -- còn --> H["Bỏ plan, sinh lại<br/>(tối đa 3 × số plan lần thử)"]
    G2 -- hết --> I
    F -- đạt --> I{"Trùng plan trước?<br/>cùng chữ ký, Jaccard ≥ 0.6,<br/>trùng chủ đề"}
    I -- trùng --> H
    H --> E
    I -- khác --> J["M4: evaluate_feasibility<br/>chi phí và ngân sách, lịch và giờ mở cửa,<br/>chặng di chuyển và giới hạn"]
    J --> K{"Trạng thái<br/>INFEASIBLE > UNVERIFIED > FEASIBLE"}
    K -- INFEASIBLE --> K3{"Lịch AI vừa sinh,<br/>sửa chưa đủ 2 lần?"}
    K3 -- có --> R["AI sửa lịch theo các lỗi M4 tìm thấy,<br/>giữ nguyên yêu cầu (TPVA-141)"]
    R -- "kiểm tra lại" --> J
    R -- "AI lỗi hoặc trùng lịch khác" --> K1
    K3 -- không --> K1["Ẩn khỏi danh sách chính,<br/>kèm lý do và gợi ý sửa"]
    K -- UNVERIFIED --> K2["Hiện, ghi rõ phần chưa xác minh;<br/>không xếp hạng"]
    K -- FEASIBLE --> L["Xếp hạng: S = 0.6·P + 0.4·C"]
    K1 --> M["Trả từng phương án qua stream (NDJSON);<br/>UI so sánh các phương án"]
    K2 --> M
    L --> M
    M --> N([Người dùng chọn và sửa lịch])
    N -- "đổi yêu cầu (ngân sách, ...)" --> J
    N -- "nhờ AI sửa lịch (autoRegenerate)" --> F
    N -- "đổi một điểm (TPVA-92)" --> J
```

Ba nguyên tắc xuyên suốt:

1. **AI chỉ đề xuất, không tự kết luận.** Plan do LLM sinh luôn ở trạng thái UNVERIFIED.
   Mọi trường trạng thái hoặc điểm do model tự điền đều bị schema loại. Chỉ M4 (thuật
   toán tất định, không gọi AI) quyết định khả thi và thứ hạng.
2. **Thiếu dữ liệu không bao giờ được tính là 0.** Giá, giờ mở cửa hay số phút di chuyển
   bị thiếu đều làm kết quả thành UNVERIFIED, không được coi là miễn phí hoặc tức thời.
3. **Sau mọi chỉnh sửa đều kiểm tra lại từ đầu.** Không dùng lại trạng thái hay điểm cũ.

## 4.2 Pseudocode — luồng chính

Ứng với `POST /itineraries/pipeline-stream` (`backend/app/api/itineraries.py`).

```text
PIPELINE(rawRequest, count = 3):
    request ← VALIDATE_REQUEST(rawRequest)          # chuẩn hóa + Pydantic; sai → 422
    if request.durationDays ∉ [1, 3]: return 422 INVALID_DURATION
    dataset ← LOAD_DATASET(request.destination)     # chỉ thư mục của điểm đến đó
    history ← TRIP_HISTORY(user, destination)       # [] nếu chưa đăng nhập

    plans ← [];  candidates ← [];  attempts ← 0
    while |candidates| < count and attempts < 4·count:   # /pipeline: 3·count; +1 mỗi lần cứu INVALID_PLAN (≤ count)
        plan ← GENERATE_CANDIDATE(request, dataset, plans, themeHint(attempts), history)   # 4.3
        attempts ← attempts + 1
        if plan failed: continue                    # lỗi AI tạm thời: thử lại có giới hạn
        if SIGNATURE(plan) đã gặp
           or ∃ p ∈ plans: JACCARD(places(plan), places(p)) ≥ 0.6
           or theme(plan) trùng: continue           # quá giống → sinh lại
        plans.append(plan)
        evaluation ← EVALUATE_FEASIBILITY(request, plan, dataset)                          # 4.4
        display ← (evaluation.status = INFEASIBLE) ? HIDDEN(reasons, fixes) : MAIN
        STREAM(plan, evaluation, display)           # UI hiện ngay, không chờ đủ 3 plan

    if candidates = []: STREAM(error); return
    ranking ← RANK(request, plans)                  # 4.5, chỉ plan FEASIBLE
    if mọi plan đều INFEASIBLE:
        conflict ← SUMMARIZE_CONFLICTS(candidates)  # ví dụ: cần ngân sách ít nhất X
    STREAM(complete: candidates, ranking, diversity, conflict, warnings)
```

## 4.3 Sinh lịch bằng AI và grounding (M3)

`generate_candidate` (`backend/app/services/ai/itinerary_generator.py`):

```text
GENERATE_CANDIDATE(request, dataset, previousPlans, themeHint, history):
    context ← BUILD_CONTEXT(request, dataset, themeHint)
        # chỉ địa điểm của đúng điểm đến; không đoán điểm đến
        # + thời gian di chuyển dự kiến, nhóm theo khu vực, gợi ý bữa ăn
    if context không có địa điểm: raise NO_DATA     # không để LLM tự bịa địa điểm
    text ← LLM(prompt(request, context, previousPlans, themeHint, history),
               tool = submit_itinerary(schema CandidatePlan))
    plan ← PARSE_JSON(text);  plan ← SCHEMA_CHECK(plan)
    errors ← GROUNDING(plan, context)               # placeId có trong dataset, giờ không chồng,
                                                    # giá và chặng khớp dataset
           + DAILY_PLACES(plan) + DAILY_DINING(plan) + TRANSFER_GAPS(plan, dataset)
    if errors:
        repaired ← REPAIR_SCHEDULE(plan)            # sửa cục bộ, không gọi AI
        if repaired hợp lệ: return repaired
        repaired ← LLM_REPAIR(plan, errors)         # gửi lỗi cho LLM, đúng 1 lần
        if GROUNDING(repaired) còn lỗi: raise INVALID_PLAN
        return repaired
    return plan                                     # trạng thái vẫn là UNVERIFIED
```

Grounding chỉ trả lời câu hỏi "plan có dùng dữ liệu thật không". Nó không kết luận plan
có khả thi hay không; việc đó là của M4.

## 4.4 Cách kiểm chứng lịch trình (M4)

`evaluate_feasibility` (`backend/app/algorithms/feasibility.py`) luôn tính lại từ request,
plan và dataset; nó không đọc trạng thái hay điểm có sẵn trong plan.

```text
EVALUATE_FEASIBILITY(request, plan, dataset):
    checks ← []
    if request hoặc plan sai schema: return UNVERIFIED(INVALID_INPUT)
    if plan.destinationId ∉ dataset: checks += INFEASIBLE(DESTINATION_ID)
    cost     ← CHECK_COST(request, plan, dataset)    # → một check BUDGET
    schedule ← CHECK_SCHEDULE(request, plan, dataset)
    travel   ← CHECK_TRAVEL(request, plan, dataset)
    checks += cost.check + schedule.checks + travel.checks
    status ← INFEASIBLE if ∃ check INFEASIBLE
             else UNVERIFIED if ∃ check UNVERIFIED
             else FEASIBLE
    return {status, checks, reasons = checks ≠ FEASIBLE, components}
```

Mỗi check có `userMessage` và, khi sửa được, có thêm `fixSuggestion`:

| Nhóm | INFEASIBLE (vi phạm đã xác nhận) | UNVERIFIED (thiếu dữ liệu để kết luận) |
|---|---|---|
| Chi phí (`cost_validator.py`) | `BUDGET`: tổng chi phí đã biết vượt ngân sách | `BUDGET`: còn khoản chưa có giá (vé, ăn, khách sạn, đi lại) |
| Lịch (`schedule_validator.py`) | `DAY_COUNT`, `DAY_NUMBER`, `TRAVEL_DATE`, `TRAVEL_MONTH`: sai số ngày hoặc ngày đi; `DAY_SCHEDULE`: giờ sai hoặc hai hoạt động chồng nhau; `ACTIVITY_ORDER`: không xếp theo giờ bắt đầu; `TRANSFER_GAP`: khoảng trống giữa hai điểm ngắn hơn thời gian di chuyển; `OUTSIDE_OPENING_HOURS`: đến khi chưa mở hoặc đã đóng cửa; `VISIT_DURATION`: ở ngắn hơn thời gian tối thiểu; `REPEATED_STOP`: cùng một điểm hai lần liền nhau | `TRANSFER_GAP` khi chưa có số phút di chuyển; `OPENING_HOURS`: chưa có giờ mở cửa; `VISIT_DURATION_DATA`; `PLACE_SOURCE`, `PLACE_DATA`: nguồn hoặc địa điểm chưa xác minh |
| Di chuyển (`travel_validator.py`) | `TRAVEL_LIMIT`: vượt giới hạn thời gian đi lại; `LEG_ENDPOINTS`, `LEG_ORDER`: chặng nối sai điểm; `TRAVEL_MISMATCH`: số phút khác dataset | `MISSING_LEG`, `UNSUPPORTED_LEG`, `TRAVEL_DATA`: thiếu số liệu chặng; `LIMIT_DATA`, `DAILY_LIMIT_DATA` |

Cách tính chi phí:

- Vé tham quan và bữa ăn lấy từ dataset, theo người hoặc theo nhóm.
- Khách sạn = giá phòng/đêm × số phòng × số đêm.
- Vé xe hoặc máy bay = vé rẻ nhất khớp điều kiện, tính hai chiều.
- Ngân sách tính theo người được đổi thành ngân sách cả nhóm.
- Tổng được ghi là **ước tính tối thiểu**, vì lấy vé rẻ nhất, giá phòng "từ", và chưa có
  giá di chuyển nội thành (TPVA-95).

Một số check không đổi trạng thái:

- `ESTIMATED_LEG` (FEASIBLE) ghi chú chặng có số phút là ước lượng.
- Cảnh báo `REPEATED_PLACE` báo việc quay lại một điểm sau khi đã đi chỗ khác.

## 4.5 Xếp hạng

`rank_candidates` (`backend/app/algorithms/ranking.py`). Chi tiết trong `docs/ranking_rules.md`.

```text
RANK(request, plans):
    for plan in plans:
        e ← EVALUATE_FEASIBILITY(request, plan)                  # đánh giá lại, không tin kết quả cũ
        if e.status ≠ FEASIBLE: excluded += (plan, e.reasons); continue
        P_current ← Σ trọng số sở thích khớp / Σ trọng số sở thích yêu cầu
                    # priority 1→4, 2→3, 3→2, còn lại →1; thiếu nhãn → null
        P ← (1 − α)·P_current + α·P_history                      # α ∈ {0, 0.1, 0.2} theo số chuyến đã chọn
        C ← clamp(1 − totalCost / budget, 0, 1)
        if P hoặc C = null: unscored += plan; continue            # không chia lại trọng số
        S ← 0.6·P + 0.4·C                                         # TPVA-93
        ranked += (plan, S)
    sort ranked by S giảm dần;  return top 3, unscored, excluded
```

- **Bỏ điểm thời gian di chuyển T khỏi công thức (TPVA-93):** số phút giữa các điểm gần như
  toàn là ước lượng. Thời gian di chuyển vẫn là ràng buộc bắt buộc ở bước 4.4.
- **Lịch sử (α) trong pipeline hiện tại (TPVA-140):** khi người dùng đã đăng nhập,
  `rank_candidate_plans` lấy lịch sử chuyến đi của đúng người đó để tính α và P_history.
  Chưa đăng nhập hoặc không đọc được lịch sử thì α = 0. Lịch sử không bao giờ lấy từ dữ
  liệu client gửi lên.
- **Nhãn trên thẻ so sánh (TPVA-94):** theo pace người dùng chọn và số điểm, số giờ thật
  mỗi ngày.

## 4.6 Sửa lịch và kiểm tra lại

| Thao tác | Hàm | Có gọi AI? | Kiểm tra lại |
|---|---|---|---|
| Đổi một trường của yêu cầu (ví dụ ngân sách) | `POST /itineraries/revise` → `revise_and_evaluate` | Không | `evaluate_plan` với plan cũ và yêu cầu mới |
| Nhờ AI sửa lịch theo yêu cầu mới | `/revise` với `autoRegenerate` → `revise_with_ai` | Có (M3) | Grounding rồi `evaluate_plan` |
| Đổi một điểm trong lịch | `revalidate_stop_change` (TPVA-92) | Không | Lấy giá từ dataset, dựng lại chặng, dời giờ, chạy lại `evaluate_feasibility` |

```text
REVALIDATE_STOP_CHANGE(request, plan, {day, activityId, newPlaceId}):
    kiểm tra: đúng ngày, đúng hoạt động, điểm mới có trong dataset, cùng loại,
              cùng điểm đến, chưa có trong lịch     # sai → lỗi có mã (422)
    activity.place ← newPlace;  activity.cost ← giá trong dataset (thiếu → null)
    kéo dài hoạt động nếu ngắn hơn minVisitMinutes
    REBUILD_TRAVEL_LEGS(day)                         # từ travel matrix
    RETIME_FOR_TRAVEL(plan)                          # dời các hoạt động sau cho đủ giờ đi lại
    e ← EVALUATE_FEASIBILITY(request, plan)
    return {status, plan, adjustments, conflicts = vi phạm INFEASIBLE còn lại}
```

## 4.7 Giới hạn hiện tại (để báo cáo trung thực)

- **Đổi điểm trên giao diện:** `applyStopChange` thay điểm ở phía trình duyệt, rồi giao diện gọi
  `POST /itineraries/evaluate` để kiểm tra lại; giờ của các hoạt động sau chưa được tự dời.
  Endpoint `POST /itineraries/replace-place` (TPVA-107) có dời giờ, dùng `place_replacement.py`
  chứ không dùng `revalidate_stop_change`, nhưng giao diện chưa gọi; phần nối là TPVA-121.
- **Số phút di chuyển phần lớn là ước lượng:** haversine × 1.3, tốc độ 20 km/h. Vì vậy
  thời gian di chuyển chỉ dùng làm ràng buộc, không dùng để chấm điểm.
- **Nhãn chủ đề (`interestTags`) mới có ở Huế, Lâm Đồng, Quảng Trị và An Giang.** Ở các tỉnh
  khác, P có thể thiếu, nên plan rơi vào `unscored`.
- **Gọi FreeModel thật chưa được kiểm chứng tự động:** test dùng mock
  (`docs/m3-freemodel.md`).
