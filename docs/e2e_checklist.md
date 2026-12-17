# Checklist kiểm thử end-to-end (TPVA-79)

Owner: M6. Chỉ ghi **PASS/FAIL** cho bước đã thực sự chạy. Bước cần môi trường
thật mà chưa chạy được thì ghi **CHƯA CHẠY**, kèm lý do và cách tái hiện.

Lần chạy gần nhất: 2026-12-17, `main` @ `ada2306` (tag `1.0.0`), Python 3.14.4, WSL2 Linux.

- Backend: `cd backend && python -m pytest -q` → **1365 passed, 7 skipped, 1 xfailed, 0 failed**.
  7 skip và 1 xfail có sẵn từ trước.
- Frontend (giống CI): `npm test` → **136 tests: 134 pass, 2 skipped, 0 fail**;
  `npm run build` → **build thành công**.

Lần chạy đầu (TPVA-79): 2026-12-07 23:29 (+07), nhánh `feat/TPVA-46-89-79-m6-backend`
(cha: `439f940`) → backend 908 passed (baseline 849), frontend 101 pass.
- Secret scan (giống CI): không tìm thấy mẫu `AIza…` trong file được track.

## Cách giả lập trong test tự động

| Thành phần | Giả lập ở đâu | Phần chạy code thật |
|---|---|---|
| Google Sign-In | `google.oauth2.id_token.verify_oauth2_token` | Header `Authorization: Bearer`, `get_current_user`/`get_optional_user`, kiểm tra audience `GOOGLE_CLIENT_ID` |
| LLM (FreeModel) | `itinerary_generator.request_text` | Parse JSON, schema CandidatePlan, grounding, M4 feasibility, ranking, stream |
| Dataset | Dataset tổng hợp nhỏ (`tests/test_e2e_flow.py`) | Toàn bộ thuật toán M4 |
| SQLite | File tạm qua `TRIPS_DATABASE_PATH` | `trip_store.py` thật, gồm cả migration |

## Luồng chính

| # | Bước | Test | Kết quả |
|---|---|---|---|
| 1 | Đăng nhập (token giả hợp lệ) → lưu draft trip A theo `tripId` của form | `test_e2e_flow.py::test_full_flow_two_trips_and_reopen` | PASS |
| 2 | Generate qua `/itineraries/pipeline-stream`: từng plan được stream ra rồi lưu vào trip A | như trên | PASS |
| 3 | Compare/rank: `/itineraries/rank` cho cùng status với stream (plan-1 FEASIBLE được xếp hạng, plan-2 UNVERIFIED bị loại) | như trên | PASS |
| 4 | Lưu A: `POST /api/trips` hoàn tất **chính** trip A (cùng id), không tạo bản trùng | như trên | PASS |
| 5 | Start New Trip: trip B có `tripId` mới, draft/plan/lựa chọn riêng | như trên | PASS |
| 6 | Mở lại A: còn itinerary, tên, plans và draft của A; B không ảnh hưởng A | như trên | PASS |

## Ca phụ

| # | Ca | Test | Kết quả |
|---|---|---|---|
| 7 | Chưa đăng nhập: vẫn generate được, không lưu gì; mọi route `/api/trips` trả 401 | `test_not_signed_in_can_generate_but_not_save` | PASS |
| 8 | Token sai/hết hạn: 401 với thông báo rõ ràng (cả `/api/trips` lẫn pipeline-stream) | `test_invalid_token_is_a_clear_401` | PASS |
| 9 | Server chưa cấu hình `GOOGLE_CLIENT_ID`: 503 "Google Sign-In is not configured" | `test_google_not_configured_is_503` | PASS |
| 10 | Hai tài khoản: B nhận 404 khi đọc/sửa/đổi tên/xoá/ghi draft/generate vào trip của A; dữ liệu A không đổi | `test_second_account_cannot_read_or_change_the_first`, `test_trip_drafts.py::test_another_account_gets_404_everywhere` | PASS |
| 11 | LLM timeout sau plan đầu (stream): giữ plan 1, `pipelineStatus: PARTIAL`, warning `TIMEOUT` + `INSUFFICIENT_CANDIDATES`, plan 1 đã được lưu | `test_llm_failure_after_first_plan_keeps_it[TIMEOUT]` | PASS |
| 12 | LLM lỗi HTTP 503 sau plan đầu (stream): như ca 11, warning `API_ERROR` | `test_llm_failure_after_first_plan_keeps_it[API_ERROR]` | PASS |
| 13 | LLM timeout ngay từ đầu (stream): event `error` có `code: TIMEOUT` và message; không tạo trip rỗng | `test_llm_failure_before_any_plan_is_a_clear_error` | PASS |
| 14 | `/itineraries/pipeline` (không stream): timeout sau plan đầu → 200 PARTIAL; timeout ngay từ đầu → 504 `TIMEOUT` | `test_non_stream_pipeline_partial_on_llm_timeout`, `test_non_stream_pipeline_timeout_before_any_plan_is_504` | PASS |
| 15 | Back từ Results về form: draft cập nhật, plan vẫn còn, `resume` trỏ về đúng bước | `test_back_from_results_and_reopen_draft` | PASS |
| 16 | Trip chỉ có draft (chưa có itinerary) không làm hỏng trip history ở lần generate sau | `test_selected_trip_keeps_history_for_the_next_generation` | PASS |

## Luồng mới của TPVA-89

| # | Ca | Test (`tests/test_trip_drafts.py`) | Kết quả |
|---|---|---|---|
| 17 | 2 draft khác nhau, đọc lại đủ dữ liệu form và bước | `test_two_drafts_keep_their_own_form_data` | PASS |
| 18 | Đổi tên trip; tên mặc định dạng "Huế · 12/2026" | `test_rename_trip`, `test_default_trip_name` | PASS |
| 19 | Chuyển trạng thái draft → planned → selected → draft; 409 khi thiếu dữ liệu | `test_status_moves_only_when_the_data_exists` | PASS |
| 20 | Mở lại draft sau khi Back không mất dữ liệu | `test_back_and_reopen_draft_keeps_everything` | PASS |
| 21 | Danh sách My Trips: mặc định chỉ trip đã chọn; `?status=all` gồm draft/planned | `test_list_defaults_to_selected_and_can_include_drafts` | PASS |
| 22 | Migration: DB cũ giữ nguyên dữ liệu, cột chỉ thêm một lần | `test_migration_keeps_rows_saved_before_tpva_89` | PASS |
| 23 | Stream lưu từng plan theo trip id; lỗi lưu không làm hỏng generate | `test_stream_saves_each_plan_under_the_trip_id`, `test_stream_still_completes_when_saving_fails` | PASS |

## Nhất quán evaluate/rank (TPVA-46)

| # | Ca | Test (`tests/test_evaluate_rank_consistency.py`) | Kết quả |
|---|---|---|---|
| 24 | Cùng request + candidate → cùng status và reasons (FEASIBLE / UNVERIFIED / INFEASIBLE) | `test_same_request_and_candidate_give_same_status_and_reasons` | PASS |
| 25 | Thiếu dữ liệu → UNVERIFIED; dataset/evaluator lỗi → 500, không bao giờ FEASIBLE | `test_missing_data_is_unverified_never_feasible`, `test_service_failure_never_returns_feasible` | PASS |
| 26 | Không mutate input/dataset | `test_inputs_and_dataset_are_not_mutated` | PASS |
| 27 | `/rank` không dùng status/score/cost do client gửi (từ chối 422 trước khi M4 chạy) | `test_rank_never_uses_client_status_or_score`, `test_rank_envelope_refuses_client_verdicts_and_costs` | PASS |

## CHƯA CHẠY (cần môi trường thật)

| # | Bước | Lý do chưa chạy | Cách tái hiện |
|---|---|---|---|
| A | Đăng nhập Google thật trên trình duyệt | Cần tài khoản Google, OAuth client thật và trình duyệt; test tự động chỉ giả lập phần xác minh token | Đặt cùng một Client ID cho `GOOGLE_CLIENT_ID` (`backend/.env`) và `VITE_GOOGLE_CLIENT_ID` (`frontend/.env`). Thêm đúng origin đang mở app (ví dụ `http://localhost:5173`; `127.0.0.1` là origin khác) vào Authorized JavaScript origins. Khởi động lại backend và Vite rồi đăng nhập. |
| B | Generate với FreeModel thật | Cần `FREEMODEL_API_KEY` và mạng; tốn quota | Đặt key trong `backend/.env`, chạy `uvicorn app.main:app --port 3001`, tạo trip Huế 1–3 ngày trên UI rồi theo dõi stream. |
| C | Luồng UI My Trips với draft/planned | Frontend chưa gọi các endpoint mới (`PUT …/draft`, `PATCH`, `?status=all`); phần này thuộc M5 | Sau khi M5 nối API: tạo trip, dừng ở bước 2, mở My Trips, chọn trip, kiểm tra form mở lại đúng bước. |
| D | Deploy (CORS khác origin, DB trên ổ lưu bền) | Chưa có môi trường deploy | Đặt `ALLOWED_ORIGIN` và `TRIPS_DATABASE_PATH`, rồi thử DELETE/PATCH từ frontend ở domain khác. |
| E | Mở đồng thời trên 2 thiết bị cùng tài khoản | Cần 2 trình duyệt và Google thật | Đăng nhập cùng tài khoản ở 2 trình duyệt, lưu draft ở một bên, tải lại My Trips ở bên kia. |

## Lỗi chặn demo tìm được

| Lỗi | Xử lý | Commit/test |
|---|---|---|
| `trip_history` đọc `itinerary` của mọi trip; trip chỉ có draft (itinerary `null`) sẽ làm generate lỗi 500 khi người dùng đã đăng nhập | Đã sửa (`saved.get("itinerary") or {}`) | TPVA-89; test #16 |
| CORS thiếu `DELETE` (và `PATCH` mới): xoá trip từ frontend ở domain khác sẽ bị trình duyệt chặn khi deploy | Đã thêm vào `allow_methods` | TPVA-89; chưa kiểm trên deploy thật (bước D) |
| Chọn plan sẽ tạo trip thứ hai trùng với trip planned do stream đã lưu | `POST /api/trips` hoàn tất trip theo `itinerary.request.tripId` | TPVA-89; test #4, #19 |
| Cấu hình local: `backend/.env` còn Client ID mẫu `000000000000-example…` nên mọi token bị 401 | Không phải lỗi code; đã ghi vào cách tái hiện bước A | — |

Ghi nhận, chưa sửa: với token hết hạn, `pipeline-stream` trả 401 thay vì generate
ẩn danh. Frontend đã tự bỏ token hết hạn trước khi gửi (`authSession.getAuthToken`),
nên lỗi chỉ xảy ra khi đồng hồ máy lệch. Cần M5/M6 quyết định có nên hạ xuống ẩn danh không.
