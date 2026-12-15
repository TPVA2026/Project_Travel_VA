# M4: kiểm chứng và xếp hạng lịch trình

Thư mục này quyết định một lịch trình do AI sinh ra có khả thi không và lịch nào phù
hợp hơn. Code ở đây tất định: không gọi AI, không gọi mạng, không sửa dữ liệu đầu vào.

Quy tắc chi tiết: [feasibility_rules.md](../../../docs/feasibility_rules.md),
[ranking_rules.md](../../../docs/ranking_rules.md),
[algorithm_design.md](../../../docs/algorithm_design.md).

## Các file

| File | Việc | Hàm chính |
|---|---|---|
| `feasibility.py` | Điểm vào: ghép ba bộ kiểm tra thành một kết luận | `evaluate_feasibility` |
| `cost_validator.py` | Tổng chi phí so với ngân sách | `evaluate_candidate_costs` |
| `cost_estimates.py` | Tiền khách sạn và vé liên tỉnh từ dataset | `estimated_accommodation`, `estimated_transport` |
| `cost_range.py` | Khoảng chi phí thấp nhất đến cao nhất | `item_range`, `trip_range` |
| `schedule_validator.py` | Ngày, giờ, giờ mở cửa, khoảng trống giữa hai điểm | `validate_schedule` |
| `travel_validator.py` | Chặng di chuyển và giới hạn của người dùng | `validate_travel` |
| `validation_common.py` | Phần dùng chung: gộp check, tra chặng, ước lượng chặng | `result_from_checks`, `route_estimate` |
| `user_messages.py` | Câu giải thích và gợi ý sửa cho người dùng | `fill_user_text`, `budget_text` |
| `ranking.py` | Chấm điểm và xếp hạng lịch khả thi | `rank_candidates` |
| `diversity.py` | Đo độ giống nhau giữa các lịch | `compare_plans`, `too_similar_to_any` |
| `quality.py` | Cảnh báo mềm, không đổi trạng thái | `evaluate_quality` |
| `presentation.py` | Hiện hay ẩn một lịch | `presentation`, `primary_candidate` |
| `constraint_conflict.py` | Giải thích khi mọi lịch đều không khả thi | `attach_constraint_conflict` |
| `retime.py` | Dời giờ cho đủ thời gian di chuyển | `retime_for_travel` |
| `stop_change.py` | Đổi một điểm rồi kiểm tra lại | `revalidate_stop_change` |

## Dùng từ module khác

```python
from app.algorithms.feasibility import evaluate_feasibility
from app.algorithms.ranking import rank_candidates

evaluation = evaluate_feasibility(request, plan, dataset)
# evaluation["status"]: FEASIBLE | INFEASIBLE | UNVERIFIED
# evaluation["reasons"]: các check chưa đạt, có userMessage và có thể có fixSuggestion

ranking = rank_candidates(request, plans, dataset)
# ranking["ranked"], ranking["unscored"], ranking["excluded"]
```

Thứ tự kết luận: `INFEASIBLE` > `UNVERIFIED` > `FEASIBLE`. Dữ liệu thiếu không bao giờ
được tính là 0.

## Quy tắc giá

- Giá có số trong dataset là giá dùng được, kể cả khi nhãn cũ ghi `ESTIMATED`. Không có
  số thì khoản đó thiếu và kết quả là `UNVERIFIED`.
- Mọi nơi lấy giá qua `planning_price()` (`app/services/ai/planning_price.py`), để AI và M4
  dùng cùng một số: `FREE` là 0, `RANGE` là điểm giữa `(min + max) / 2`, `FROM` là `min`.
- Nếu AI ghi một giá khác giá dataset, khoản đó không được chấp nhận.
- Giá theo người được nhân số người. Ngân sách `perPerson` cũng được nhân số người trước
  khi so sánh. Thiếu phạm vi giá (theo người hay theo nhóm) thì chưa xác minh.
- Giá cao nhất chỉ dùng cho `budgetWarning`; nó không đổi trạng thái.

`validate_cost_budget({"budget": ...}, {"costs": {...}})` là phần lõi, nhận tổng tiền VND của
cả nhóm cho cả chuyến ở bốn nhóm `transport`, `accommodation`, `dining`, `activities`.
`None` là chưa biết, `0` là miễn phí.

## Chạy test

Từ thư mục `backend`:

```powershell
..\.venv\Scripts\python.exe -m pytest -q
```
