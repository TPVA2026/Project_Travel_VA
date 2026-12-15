# TPVA-109 — Pseudocode sinh lịch trình AI (M3)

**Phạm vi:** Phần sinh lịch trình và kiểm tra dữ liệu của M3, dùng làm nội dung Mục 4 trong báo cáo và bàn giao cho M4 để ghép flowchart TPVA-96.

## 1. Mục tiêu

M3 sử dụng dữ liệu du lịch đã có để đề xuất lịch trình `CandidatePlan`. Mô hình ngôn ngữ **chỉ đề xuất** phương án; kết quả không tự động được công nhận là `FEASIBLE`. Quyết định về tính khả thi thuộc phần đánh giá M4.

## 2. Pseudocode chính

```text
FUNCTION GENERATE_CANDIDATE(travelRequest, dataset, options):
    IF dataset chưa được cung cấp:
        dataset ← LOAD_DATASET(travelRequest)

    context ← PREPARE_GENERATION_CONTEXT(travelRequest, dataset)
        // BUILD_CONTEXT: chọn điểm đến; lọc điểm tham quan, ăn uống,
        // khách sạn và các chặng đi lại có trong dữ liệu.
        // Giữ các điểm must-visit xác định được từ additionalRequirements.
        // Bổ sung thời gian di chuyển, nhóm địa lý và lựa chọn bữa ăn.

    IF không có destination hợp lệ trong context:
        RAISE NO_DATA
    IF không có placeId hợp lệ trong context:
        RAISE NO_DATA

    history ← FILTER_HISTORY_BY_SUPPORTED_PLACES(options.tripHistory, context)

    IF travelRequest có travelPeriod.startDate:
        outputSchema ← COMPACT_PLAN_SCHEMA
        useCompact ← TRUE
    ELSE:
        outputSchema ← CANDIDATE_PLAN_SCHEMA
        useCompact ← FALSE

    prompt ← BUILD_PROMPT(
        travelRequest, context,
        previousPlans=options.previousPlans,
        themeHint=options.themeHint,
        tripHistory=history,
        compactDataset=useCompact
    )

    text ← REQUEST_TEXT_FROM_FREEMODEL(prompt, outputSchema)

    TRY:
        raw ← PARSE_JSON(text)
    CATCH invalid JSON:
        RAISE MALFORMED

    IF useCompact:
        plan ← HYDRATE_PLAN(raw, context, travelRequest.startDate)
        IF số ngày không khớp durationDays:
            ghi lỗi INVALID_PLAN
    ELSE:
        plan ← VALIDATE_CANDIDATE_PLAN_WITH_PYDANTIC(raw)

    IF plan không hợp lệ theo schema:
        ghi lỗi schema
    ELSE:
        errors ← CHECK_GROUNDING(plan, context)
        errors ← errors + CHECK_DAILY_PLACES(plan)
        errors ← errors + CHECK_DAILY_DINING(plan)
        errors ← errors + CHECK_TRANSFER_GAPS(plan, dataset)
        IF themeHint được cung cấp:
            errors ← errors + CHECK_CANDIDATE_METADATA(plan)

    IF errors rỗng:
        RETURN plan             // vẫn chưa phải FEASIBLE

    IF options.repairInvalid = FALSE:
        RAISE INVALID_PLAN kèm errors

    IF plan tồn tại:
        repaired ← REPAIR_SCHEDULE_LOCALLY(plan, context, dataset)
        IF repaired tồn tại AND tất cả kiểm tra đều đạt:
            RETURN repaired

    IF raw là JSON object:
        repaired ← GENERATE_REPAIRED_CANDIDATE(
            travelRequest, previousPlan=raw,
            feedback=errors, dataset=dataset
        )
        RECHECK grounding, daily places, dining, transfer, metadata
        IF compact: RECHECK ngày và số thứ tự ngày
        IF tất cả kiểm tra đều đạt:
            RETURN repaired

    RAISE INVALID_PLAN
END FUNCTION
```

**Lưu ý:** Local repair và LLM repair chỉ diễn ra khi lời gọi có `repair_invalid=True`. Không mô tả đây là bước bắt buộc ở mọi request.

## 3. Pseudocode kiểm tra context và must-visit

```text
FUNCTION BUILD_CONTEXT(request, dataset):
    destination ← RESOLVE_DESTINATION(request, dataset.destinations)
    IF destination không hợp lệ hoặc mơ hồ: RETURN EMPTY_CONTEXT

    attractions ← VALIDATE_AND_FILTER(dataset.attractions, destination)
    dining ← VALIDATE_AND_FILTER(dataset.dining, destination)
    hotels ← VALIDATE_AND_FILTER(dataset.hotels, destination)

    mustVisitIds, warnings ← RESOLVE_MUST_VISITS(
        request.additionalRequirements, attractions
    )
    // Chỉ khớp với tên/alias được hỗ trợ; không tự bịa địa điểm.

    attractions ← RANK_AND_LIMIT_PLACES(attractions, request)
    attractions ← ENSURE_MUST_VISITS_INCLUDED(attractions, mustVisitIds)
    travelMatrix ← FILTER_SUPPORTED_LEGS(dataset.travelMatrix, attractions, dining)
    RETURN {destination, attractions, dining, hotels, travelMatrix, mustVisitIds, warnings}
END FUNCTION
```

## 4. Các bước sau khi M3 trả candidate

```text
FUNCTION EVALUATE_CANDIDATES(request, generatedPlans):
    FOR EACH plan IN generatedPlans:
        evaluation ← M4_EVALUATE_FEASIBILITY(request, plan)
        STORE {plan, evaluation.status, evaluation}

    ranking ← M4_RANK_CANDIDATES(request, generatedPlans)
    RETURN {candidates, ranking, warnings}
END FUNCTION
```

Trong pipeline nhiều candidates, `planning_service.py` còn kiểm tra chữ ký điểm đến, độ tương đồng và `planId` để hạn chế phương án trùng nhau. Các lỗi gọi mô hình có thể dẫn đến retry hoặc kết quả một phần theo logic ở tầng pipeline; **không phải mọi trường hợp lỗi đều được gọi mô hình lại vô hạn**.

## 5. Đầu vào, đầu ra và giới hạn trách nhiệm

| Thành phần | Nội dung |
|---|---|
| Đầu vào | TravelRequest, dataset đã biên soạn, tùy chọn theme/history/repair |
| Prompt | Tập địa điểm, điểm đến, tuyến đường có chứng cứ và yêu cầu người dùng |
| Đầu ra M3 | CandidatePlan hợp lệ về cấu trúc và bám dữ liệu |
| Kiểm tra M3 | Pydantic schema, grounding, giờ mở cửa khi bật, số điểm/ngày, bữa ăn, khoảng cách thời gian chuyển điểm |
| Repair | Thử sửa lịch cục bộ, sau đó có thể yêu cầu FreeModel sửa lại khi `repair_invalid=True` |
| Đánh giá M4 | Tính khả thi tổng thể, chi phí, giới hạn và ranking; quyết định FEASIBLE/UNVERIFIED/INFEASIBLE |

## 6. Nguồn code đã đối chiếu

- `backend/app/services/ai/context_builder.py`: `build_context`, lọc điểm đến và dữ liệu, must-visit.
- `backend/app/services/ai/must_visit.py`: `resolve_must_visits`.
- `backend/app/services/ai/itinerary_generator.py`: `prepare_generation_context`, `generate_candidate`, `check_grounding`, repair.
- `backend/app/services/planning_service.py`: `run_itinerary_pipeline`, đánh giá và ranking nhiều candidates.

**Bàn giao TPVA-96 (M4):** Ghép khối *M3 Candidate Generation* ở trên vào sơ đồ hệ thống; ngay sau `RETURN plan` nối tới *M4 Feasibility Evaluation* rồi *Ranking/Compare*.
