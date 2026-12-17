# Kịch bản kiểm thử (TPVA-100)

Owner: M6.

Tài liệu này gom các kịch bản kiểm thử chính của TPVA. Mỗi kịch bản ghi: đầu vào, kết quả
mong đợi, test tự động chạy kịch bản đó và kết quả của lần chạy gần nhất. Mã `S01`–`S19`
dùng lại từ [mvp_acceptance_scenarios.md](mvp_acceptance_scenarios.md) (dữ liệu nằm ở
`backend/tests/fixtures/acceptance/hue_scenarios.json`); mã `T..` là kịch bản bổ sung chạy
trên dữ liệu kiểm thử nhỏ (`m4_case` trong `backend/tests/conftest.py`).

Kết quả mong đợi lấy từ [api_contract.md](api_contract.md) và
[feasibility_rules.md](feasibility_rules.md), không lấy từ output quan sát được.
Checklist end-to-end có giao diện nằm ở [e2e_checklist.md](e2e_checklist.md).

## Lần chạy

- Ngày 2026-12-14, nhánh `tpva-100-algorithms-tests-ci` (tách từ `main` @ `cc52887`), WSL2 Linux.
- `cd backend && python -m pytest -q` → **1143 passed, 7 skipped, 1 xfailed**
  (trước TPVA-100: 1100 passed; +43 test của `tests/test_cost_validator.py`).
- Không có `FREEMODEL_API_KEY`: các kịch bản cần gọi LLM thật ghi **CHƯA CHẠY**.
- Ngày 2026-12-15, nhánh `tpva-141-pipeline-repair` (tách từ `main` @ `85b7d76`), WSL2 Linux,
  Python 3.14: `python -m pytest -q` → **11 failed, 1191 passed, 7 skipped, 1 xfailed**.
  Trên `main` chưa sửa: 11 failed, 1172 passed; 11 test fail giống hệt nhau (do commit dữ liệu
  ngày 15/12, xem mục 14), +19 test mới của TPVA-141 đều PASS.

Kết quả: **PASS** = khớp mong đợi; **FAIL** = lệch (có ghi lỗi đã biết, chạy dưới dạng
`xfail`); **CHƯA CHẠY** = cần môi trường thật, ghi lý do.

Quy ước chung: dataset Huế hiện chưa có chặng di chuyển hay chi phí chuyến đi nào ở trạng thái
`VERIFIED`, nên không kịch bản nào trên dữ liệu thật được phép trả về `FEASIBLE`
(`test_never_feasible_without_evidence`).

Các tham chiếu test bên dưới tính từ thư mục `backend/`. `A[...]` là viết tắt của
`tests/test_acceptance_scenarios.py::test_acceptance_scenario[...]`.

## Tổng hợp

| # | Nhóm | Kịch bản | Kết quả |
| --- | --- | --- | --- |
| 1 | Yêu cầu bình thường | S01, S03 | PASS |
| 2 | Thiếu thông tin bắt buộc | S15, T01 | PASS |
| 3 | Input sai định dạng | S13, S14, S19 | PASS |
| 4 | Ngân sách không đủ | S07, S08, T02 | PASS |
| 5 | Không có điểm đến thoả ràng buộc | S17, T03 | PASS |
| 6 | Không có điểm đến (AI gợi ý) | S16 | **FAIL** (lỗi đã biết) |
| 7 | Thời lượng / hoạt động dataset không hỗ trợ | T04 | PASS |
| 8 | Xung đột lịch / thời gian di chuyển | S05, S06, S10, S11, S12 | PASS |
| 9 | Thiếu giờ mở cửa / chi phí | S09, T05 | PASS |
| 10 | So sánh nhiều plan khả thi | S04, T06 | PASS |
| 11 | Sửa input rồi đánh giá lại | T07 | PASS |
| 12 | Lỗi dịch vụ không biến thành FEASIBLE | T08 (thay S18) | PASS |
| 13 | Sinh lịch trình bằng LLM thật | S02 | CHƯA CHẠY |
| 14 | Tự sửa phương án INFEASIBLE sau M4 (TPVA-141) | R01–R09 | PASS (LLM giả lập) |

13 kịch bản: 11 PASS, 1 FAIL (lỗi đã biết), 1 CHƯA CHẠY.

## Chi tiết

### 1. Yêu cầu bình thường — S01, S03

- **Đầu vào:** chuyến Huế 3 ngày, 2 người, ngân sách 3.000.000 VND (`scope: group`).
  S03 gửi kèm một plan dựng từ dataset.
- **Mong đợi:**
  - S01 `POST /api/v1/requests/validate` → 200 `valid: true`.
  - S03 `POST /itineraries/evaluate` → 200 `UNVERIFIED` với `BUDGET` và `ESTIMATED_LEG`,
    `estimated: true`, không bao giờ `FEASIBLE`.
- **Test:** `A[S01_valid_3day_validate]`, `A[S03_valid_3day_evaluate]`,
  `tests/test_acceptance_scenarios.py::test_never_feasible_without_evidence`.
- **Kết quả:** PASS (3/3).

### 2. Thiếu thông tin bắt buộc — S15, T01

- **Đầu vào:** S15: yêu cầu hợp lệ nhưng không có điểm đến. T01: chỉ gửi
  `{"durationDays": 2}`; request đầy đủ nhưng bỏ `budget`.
- **Mong đợi:**
  - S15 → 200, hệ thống không tự điền điểm đến.
  - T01 → bị từ chối (422 qua API), báo thiếu đúng `travelPeriod`, `departureLocation`,
    `travelers`, `budget`, không tự bịa giá trị.
- **Test:** `A[S15_no_destination_validate]`,
  `tests/test_input.py::test_missing_fields_are_named_and_not_invented`,
  `tests/test_requests.py::test_missing_budget`.
- **Kết quả:** PASS (3/3).

### 3. Input sai định dạng — S13, S14, S19

- **Đầu vào:** JSON hỏng gửi tới `/itineraries/evaluate` (S13) và tới
  `/api/v1/requests/validate` (S14); `transportation: [42]` (S19); bộ request không hợp lệ
  trong `tests/fixtures/invalidRequests.json`.
- **Mong đợi:** 422. S13/S14 trả `{detail: [...]}`. S19 không được lặng lẽ bỏ giá trị sai.
- **Test:** `A[S13_malformed_json_evaluate]`, `A[S14_malformed_json_validate]`,
  `A[S19_invalid_transport_type]`, `tests/test_input.py::test_invalid_requests_are_rejected`.
- **Kết quả:** PASS (11/11). S19 từng FAIL ở lần chạy 2026-11-11; lần này đã PASS (TPVA-53).

### 4. Ngân sách không đủ — S07, S08, T02

- **Đầu vào:** S07: ngân sách 300.000 VND `group`. S08: 300.000 VND `perPerson` × 2 người.
  T02: chi phí đã biết 400 trên ngân sách 399; hai plan cùng có chi phí 400 trên
  ngân sách 300.
- **Mong đợi:**
  - S07, S08 (dữ liệu thật) → 200 `UNVERIFIED` + `BUDGET`. Giá vé chưa được xác minh đầy đủ,
    nên hệ thống không kết luận `INFEASIBLE`, nhưng cũng không trả `FEASIBLE`.
  - T02 (chi phí đã xác minh) → `INFEASIBLE`. Khi mọi plan đều vượt ngân sách →
    `NO_FEASIBLE_PLAN`, `askUser: true`, xung đột `BUDGET` với `gap` = 100, kèm lựa chọn
    nâng `budget.amount` để người dùng quyết định.
- **Test:** `A[S07_over_budget_group]`, `A[S08_over_budget_per_person]`,
  `tests/test_cost_validator.py::test_over_budget`,
  `tests/test_constraint_conflict.py::test_all_plans_over_budget`.
- **Kết quả:** PASS (4/4).

### 5. Không có điểm đến thoả ràng buộc — S17, T03

- **Đầu vào:** S17: điểm đến "Atlantis" không có trong dataset. T03: lọc điểm đến với ngân
  sách 500 / 400 / 399 trong khi chi phí đã xác minh là 400; điểm đến không thuộc dataset;
  lựa chọn không được hỗ trợ.
- **Mong đợi:**
  - S17 → 422, không tự thay bằng thành phố khác.
  - T03: ngân sách 399 → `INFEASIBLE`, `feasibleDestinationIds: []`, input không bị thay đổi.
    Điểm đến lạ bị từ chối. Lựa chọn không hỗ trợ thì không gọi AI.
- **Test:** `A[S17_unsupported_destination_validate]`,
  `tests/test_destination_filter_acceptance.py::test_budget_boundary_and_no_feasible_city`,
  `tests/test_feasibility.py::test_unknown_destination_is_rejected`,
  `tests/test_grounding_integration.py::test_unsupported_selection_does_not_call_ai`.
- **Kết quả:** PASS (8/8).

### 6. Không có điểm đến, mong AI gợi ý — S16

- **Đầu vào:** yêu cầu hợp lệ không có điểm đến, gửi tới `POST /itineraries/generate`.
- **Mong đợi (quyết định sản phẩm):** AI gợi ý một điểm đến → 200 `UNVERIFIED`.
- **Thực tế:** 422 `NO_DATA` ("The selected destination is not supported by the current
  dataset."), chưa gọi tới LLM.
- **Test:** `A[S16_no_destination_generate]` (chạy dưới dạng `xfail`).
- **Kết quả:** **FAIL**, lỗi đã biết, owner M3/M6: `suggest_destinations` chưa được nối vào
  `/generate`.

### 7. Thời lượng / hoạt động dataset không hỗ trợ — T04

- **Đầu vào:** `durationDays` = -2; `durationDays` = 0 hoặc 31 và `travelers` = 0 hoặc 100
  khi gọi `GET /api/v1/requests/budget-suggestion`; plan có địa điểm không thuộc điểm đến
  hoặc nằm ngoài ngữ cảnh đã lọc.
- **Mong đợi:** 422 cho giá trị ngoài miền hỗ trợ (`durationDays` 1–30). Grounding từ chối
  địa điểm ngoài dataset hoặc đã bị loại, kể cả khi AI tự đưa vào.
- **Test:** `tests/test_requests.py::test_invalid_duration`,
  `tests/test_budget_suggestion.py::test_budget_suggestion_http_endpoint_rejects_out_of_range_params`,
  `tests/test_grounding_integration.py::test_grounding_enforces_explicit_membership`,
  `tests/test_grounding_integration.py::test_generate_candidate_rejects_excluded_place`.
- **Kết quả:** PASS (8/8).

### 8. Xung đột lịch / thời gian di chuyển — S05, S06, S10, S11, S12

| # | Đầu vào | Mong đợi |
| --- | --- | --- |
| S05 | ATTR_H_08 (giờ mở cửa ước tính 07:00) xếp lúc 06:00 | 200 `INFEASIBLE`, `OUTSIDE_OPENING_HOURS` |
| S06 | Plan không có `travelLegs` giữa các hoạt động liên tiếp | 200 `UNVERIFIED`, `MISSING_LEG` |
| S10 | Hai hoạt động chồng giờ (08:00–11:00 và 10:30–12:00) | 422 `INVALID_PLAN` hoặc 200 `INFEASIBLE`; không `FEASIBLE` |
| S11 | Giới hạn `betweenActivities` 10 phút, chặng ngày 2 mất 22 phút (ước tính) | 200 `INFEASIBLE`, `TRAVEL_LIMIT` |
| S12 | Cùng địa điểm ATTR_H_03 hai lần liên tiếp | bị gắn cờ (`REPEATED_STOP`), không `FEASIBLE` |

- **Test:** `A[S05_attr_h_08_before_opening]`, `A[S06_missing_routing]`, `A[S10_time_overlap]`,
  `A[S11_travel_over_limit]`, `A[S12_duplicate_stop]`.
- **Kết quả:** PASS (5/5).

### 9. Thiếu giờ mở cửa / chi phí — S09, T05

- **Đầu vào:** S09: điểm ăn REST_H_01 không có giá trong dataset. T05: địa điểm thiếu hoặc có
  giờ mở cửa không đọc được; một khoản chi phí thiết yếu (`dining`) là `null`.
- **Mong đợi:** `UNVERIFIED`, không bao giờ `FEASIBLE`. Chi phí thiếu giữ nguyên `null`,
  không tính là 0. `total_cost` là `null` và `missing_costs` liệt kê đúng khoản bị thiếu.
- **Test:** `A[S09_missing_food_price]`,
  `tests/test_schedule_validator.py::test_unknown_schedule_data`,
  `tests/test_cost_validator.py::test_missing_essential_cost`.
- **Kết quả:** PASS (7/7).

### 10. So sánh nhiều plan khả thi — S04, T06

- **Đầu vào:** S04: xếp hạng plan của S03 trên dữ liệu thật. T06: từ hai plan khả thi trở lên
  trên dataset có bằng chứng xác minh.
- **Mong đợi:**
  - S04 → 200, `ranked: []`, plan nằm trong `excluded` (vì `UNVERIFIED`).
  - T06: mọi plan khả thi đều được chấm điểm và xếp hạng, thứ tự giải thích được bằng chi phí,
    từng plan được xếp hạng đều khả thi khi đánh giá riêng. Kết quả `/rank` khớp với gọi
    `/evaluate` cho từng plan.
- **Test:** `A[S04_valid_3day_rank]`, `tests/test_m4_11_feasible_ranking.py`,
  `tests/test_evaluate_rank_consistency.py::test_ranking_several_plans_matches_evaluating_each_one`.
- **Kết quả:** PASS (6/6).

### 11. Sửa input rồi đánh giá lại — T07

- **Đầu vào:** sửa ngân sách, sửa hoạt động hoặc thêm hoạt động mới trên plan đã đánh giá.
- **Mong đợi:** chi phí và điểm được tính lại mà không làm thay đổi input gốc. Plan
  `INFEASIBLE` có thể trở thành `FEASIBLE` sau khi sửa. Đổi ngân sách thì các plan khác cũng
  được kiểm tra lại. Chi phí mới bị thiếu thì không dùng lại tổng cũ. Hoạt động mới không dùng
  lại chặng đường cũ.
- **Test** (`tests/test_revalidation.py`):
  `test_valid_revision_recalculates_cost_and_score_without_mutation`,
  `test_infeasible_original_can_become_feasible`,
  `test_budget_revision_rechecks_other_candidates_too`,
  `test_missing_fresh_costs_do_not_reuse_previous_totals`,
  `test_new_activity_does_not_reuse_old_route`.
- **Kết quả:** PASS (5/5).

### 12. Lỗi dịch vụ không biến thành FEASIBLE — T08 (thay S18)

- **Ghi chú:** S18 (OSRM timeout) đã được gỡ bỏ. Toàn bộ code OSRM đã bị xoá khỏi backend ở
  commit `a9ae229` ("use FreeModel gpt-6-luna only; remove … OSRM"), nên không còn gì để
  kiểm thử. T08 kiểm tra cùng nguyên tắc với các lỗi còn tồn tại.
- **Đầu vào:** đọc dataset lỗi (`OSError`) hoặc bộ đánh giá bị crash, gọi cả `/evaluate` lẫn `/rank`.
- **Mong đợi:** 500 `DATASET_ERROR` / `INTERNAL`, không trả `FEASIBLE`, không lộ thông báo lỗi
  nội bộ ra response.
- **Test:** `tests/test_evaluate_rank_consistency.py::test_service_failure_never_returns_feasible`.
- **Kết quả:** PASS (2/2).

### 13. Sinh lịch trình bằng LLM thật — S02

- **Đầu vào:** yêu cầu Huế 3 ngày hợp lệ, gửi tới `POST /itineraries/generate`.
- **Mong đợi:** 200 `UNVERIFIED` kèm plan.
- **Test:** `A[S02_valid_3day_generate]` (luôn `skip` trong CI).
- **Kết quả:** **CHƯA CHẠY**, cần `FREEMODEL_API_KEY` và mạng. Tái hiện: đặt key trong
  `backend/.env` rồi chạy `python scripts/run_acceptance_scenarios.py`. Các bước parse, schema,
  grounding và stream đã được kiểm thử với LLM giả lập (xem [e2e_checklist.md](e2e_checklist.md)).

### 14. Tự sửa phương án INFEASIBLE sau M4 — R01–R09 (TPVA-141)

LLM được giả lập ở `itinerary_generator.request_text` như `tests/test_e2e_flow.py`; parse,
grounding, M4, phản hồi sửa và xếp hạng là code thật. Phương án vi phạm có hoạt động đầu tiên
lúc 06:00 trong khi điểm mở cửa 07:00 (`OUTSIDE_OPENING_HOURS`). Test nằm ở
`tests/test_tpva141_pipeline_repair.py` (viết tắt `R[...]`).

| # | Đầu vào | Mong đợi | Test |
| --- | --- | --- | --- |
| R01 | Phương án INFEASIBLE, lần sửa 1 trả bản hợp lệ | stream chỉ emit bản đã sửa, status khác INFEASIBLE, `repair.repairsUsed = 1`, `fixedCodes` chứa `OUTSIDE_OPENING_HOURS`, có `progress.phase = "repairing"` trước candidate | `R[test_stream_emits_only_the_repaired_plan]` |
| R02 | Sửa 2 lần vẫn INFEASIBLE | phương án bị ẩn (`display: HIDDEN`), `repairExhausted = true`, đúng `MAX_REPAIRS` lần gọi sửa | `R[test_repair_stops_after_max_repairs_and_hides_the_plan]` |
| R03 | `TIMEOUT`/`NETWORK`/`API_ERROR`/`MALFORMED`/`INVALID_PLAN` lúc sửa; lỗi lần sửa 2; lỗi bất ngờ | giữ bản đã đánh giá cuối cùng, warning `REPAIR_FAILED` kèm `errorCode`, stream kết thúc bằng `complete`, `/pipeline` trả 200 | `R[test_ai_error_during_repair_keeps_the_original]`, `R[test_timeout_on_second_repair_keeps_the_last_evaluated_plan]`, `R[test_unexpected_repair_error_does_not_break_either_pipeline]` |
| R04 | Bản sửa trùng phương án khác | không nhân đôi; `/pipeline` giữ bản gốc INFEASIBLE và warning `REPAIR_DUPLICATE` | `R[test_repaired_duplicate_is_not_delivered_twice_in_the_pipeline]`, `R[..._in_the_stream]`, `R[test_settle_repair_keeps_the_original_when_the_repair_duplicates]` |
| R05 | Ngân sách 100 VND (mọi phương án vượt) | request sau pipeline giống hệt request gửi lên (so sánh sâu); mọi lần sửa nhận đúng budget, số ngày, điểm đến; `NO_FEASIBLE_PLAN` + `askUser: true` | `R[test_over_budget_never_changes_the_request]` |
| R06 | Phương án FEASIBLE/UNVERIFIED ngay từ đầu | không gọi sửa (0 lần), không có `repair`, không có `phase: "repairing"` | `R[test_feasible_or_unverified_plans_are_never_repaired]` |
| R07 | Cùng dữ liệu giả lập cho `/pipeline` và `/pipeline-stream` | cùng status, `repair`, plan; `/rank` và `/evaluate` trên các phương án cuối cho cùng thứ tự và trạng thái | `R[test_pipeline_stream_and_rank_agree_after_repair]` |
| R08 | Đăng nhập + `tripId` | trip lưu bản cuối cùng (đã sửa) ở cả stream và `/pipeline` | `R[test_signed_in_trip_stores_the_final_plan]`, `R[test_signed_in_non_stream_pipeline_stores_the_final_plan]` |
| R09 | `count = 3`, mọi lần sinh và sửa đều INFEASIBLE | gọi sinh ≤ `count·3`, gọi sửa ≤ `count·MAX_REPAIRS` | `R[test_llm_calls_are_bounded]` |

- **Kết quả:** PASS (19/19), chạy lặp 8 lần các test stream không thấy dao động.
- **Test cũ của vòng sửa:** `tests/test_fix05_multiple_repair.py` PASS (3/3) sau khi
  `generate_candidates_with_repair` dùng `repair_until_feasible`.
- **Lỗi có sẵn, không thuộc TPVA-141** (fail cả trên `main` @ `85b7d76`):
  `A[S05_attr_h_08_before_opening]`, `test_canonical_collections.py` (2),
  `test_fix05_hue_acceptance.py::test_hue_day2_repair_and_reevaluate`,
  `test_hue_cost_projection.py::test_demo_estimates_cannot_become_known_costs`,
  `test_m4_11_feasible_ranking.py` (4), `test_tpva_75_danang_feasibility.py` (2).
- **Chưa chạy với LLM thật:** chưa đo tỉ lệ sửa thành công và thời gian chờ thực tế.

## Chạy lại

```bash
cd backend
python -m pytest -q                               # toàn bộ, giống CI
python -m pytest -q tests/test_acceptance_scenarios.py tests/test_cost_validator.py
python -m pytest -q tests/test_tpva141_pipeline_repair.py tests/test_fix05_multiple_repair.py
```
