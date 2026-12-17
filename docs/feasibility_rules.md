# Feasibility rules

Owner: M4

Không dùng dịch vụ routing bên ngoài. Thời gian di chuyển lấy từ
`travel_matrix.json` của dataset; chặng ước lượng được dùng để kiểm tra lịch
theo quy tắc M4-1 ở mục "Chặng ước lượng".

## Trạng thái và thứ tự ưu tiên

- `INFEASIBLE`: có ít nhất một vi phạm đã được xác nhận bằng dữ liệu.
- `UNVERIFIED`: chưa phát hiện vi phạm nhưng còn dữ liệu bắt buộc chưa rõ,
  hoặc đầu vào không đúng schema. Dữ liệu thiếu không được coi là 0.
- `FEASIBLE`: các bộ kiểm tra đã thực hiện đều đạt và không còn dữ liệu bắt buộc
  chưa xác minh trong phạm vi được mô tả bên dưới. Kết quả có thể dựa trên
  chặng ước lượng; khi đó có `estimated: true` và ghi chú trong `notes`.

Thứ tự: `INFEASIBLE` > `UNVERIFIED` > `FEASIBLE`. Ví dụ chi phí chưa biết nhưng
hai hoạt động trùng giờ vẫn là `INFEASIBLE`. Sở thích không làm mất hiệu lực
ngân sách hoặc giới hạn bắt buộc; chấm điểm/xếp hạng thuộc TPVA-25.

## Đầu vào và kết quả

Hàm `evaluate_feasibility(request, plan, dataset=None, supplemental_costs=None)`
nhận TravelRequest và CandidatePlan theo schema chung. Nếu không truyền dataset,
hàm gọi `load_dataset()`; truyền `{}` là chủ động kiểm tra khi chưa có dữ liệu.
Không gọi AI, không sửa đầu vào, không ghi trạng thái ngược vào CandidatePlan.

Kết quả chứa `status`, `planId`, `checks`, `reasons`, `estimated`, `notes` và
`components` với `cost`, `schedule`, `travel`. Mỗi check có `status`, `code`,
`path`, `message` để UI giải thích kết quả; check dựa trên chặng ước lượng có
thêm `estimated: true`.

M4-3: `code` và `message` dành cho dev (message kỹ thuật, tiếng Việt). Mỗi check
không đạt có thêm `userMessage` bằng tiếng Anh (khớp giao diện), nói rõ vấn đề
kèm số cụ thể khi có, và `fixSuggestion` khi có cách sửa cụ thể. Ví dụ:

- `BUDGET`: "This plan is over budget by 1.2 million VND (...)" / "Switch from
  Hotel One to Hotel Two (300,000 VND per room night), or drop Museum, Boat
  (saves 1.4 million VND)." TPVA-88: câu gợi ý nêu tên khách sạn, điểm cần bỏ và
  số tiền tiết kiệm; check có thêm `fixOptions` (`DROP_NIGHT`, `CHEAPER_HOTEL`,
  `DROP_ACTIVITIES`, `RAISE_BUDGET`) để M3 sửa và M5 hiển thị. Các lựa chọn đủ bù
  phần vượt đứng trước; không lựa chọn nào đủ thì gợi ý tăng ngân sách.
- `OUTSIDE_OPENING_HOURS`: "Khai Dinh Tomb opens at 07:00, but this visit starts
  at 06:30." / "Move the visit to start at 07:00 or later."
- `TRANSFER_GAP`: "About 25 minutes are needed to travel from A to B, but there
  are only 10 minutes between them." / "Start B 15 minutes later."
  M4 có hàm dời giờ `retime_for_travel(request, plan, dataset)` trong
  `app/algorithms/retime.py`: hoạt động thiếu thời gian di chuyển được lùi giờ
  (làm tròn lên 5 phút, giữ thời lượng), các hoạt động sau chỉ lùi khi cần. Một
  ngày chỉ nhận giờ mới khi số check INFEASIBLE giảm, nên dời giờ không bao giờ làm
  lịch tệ hơn (ví dụ trễ giờ đóng cửa hay qua nửa đêm thì giữ giờ AI). Ngày được
  dời có thêm một dòng trong `assumptions`. Hàm không sửa plan đầu vào. Nó chạy khi
  đổi một điểm (`place_replacement.py`, `stop_change.py`); lịch AI vừa sinh thì M3 sửa giờ
  bằng `repair_schedule` riêng. `/evaluate` không dời giờ plan người dùng gửi.
- `VISIT_DURATION`, `TRAVEL_LIMIT`, `OPENING_HOURS`, `UNSUPPORTED_LEG`: nêu số đo
  hoặc dữ liệu đang thiếu.

Mã chưa có câu riêng dùng câu mặc định trong
`backend/app/algorithms/user_messages.py`. Đầu vào sai schema trả `UNVERIFIED`/`INVALID_INPUT`, chưa có
`components`; tầng HTTP cần trả lỗi 422 khi gặp trường hợp này.

## Điểm dừng lặp lại — M4-13

- Cùng một địa điểm (cùng `type` và `placeId`) ở hai hoạt động **liền nhau**
  trong một ngày (A → A) là vi phạm xác nhận: `INFEASIBLE`, code
  `REPEATED_STOP`, `path` trỏ tới lần ghé thứ hai. `userMessage`: "X is visited
  twice in a row on day N." / `fixSuggestion`: bỏ một lần ghé, gộp thành một
  lần ghé dài hơn, hoặc thay bằng điểm khác.
- Quay lại cùng địa điểm sau một điểm khác (A → B → A, kể cả khác ngày) không
  đổi trạng thái. Kết quả có `warnings: [{code: "REPEATED_PLACE", type, placeId,
  visits, activityIds, userMessage}]` ở cấp cao nhất của `evaluate_feasibility`.
- Cùng `placeId` nhưng khác `type` (ví dụ tham quan rồi ăn tại cùng khu) không
  bị tính là lặp.
## Không plan nào khả thi — M4-10

Khi **mọi** candidate đều `INFEASIBLE`, `constraint_conflict.py` trả khối
`constraintConflict` (`status: NO_FEASIBLE_PLAN`) thay vì chọn plan bị ẩn làm
plan chính. Chỉ có hai ràng buộc người dùng được hỏi để nới: `BUDGET` và
`TRAVEL_LIMIT`. Mức đề xuất lấy từ chính kết quả đánh giá: ngân sách đề xuất là
chi phí đã biết của plan, làm tròn lên 10.000 VND (ngân sách `perPerson` thì đề xuất theo
một người và có `scope: "perPerson"`); giới hạn di chuyển đề xuất là
số đo lớn nhất vượt giới hạn. Không bịa giá trị. Plan còn thiếu chi phí thì mức
ngân sách chỉ là cận dưới (`atLeast: true`). Vi phạm khác (giờ mở cửa, lịch,
điểm dừng lặp lại...) nằm trong `planIssues` và do M3 sửa plan, không hỏi
người dùng nới. Plan `UNVERIFIED` không kích hoạt khối này vì vẫn được hiển thị.
Hợp đồng API: `api_contract.md` mục 7.7.

## Chi phí — TPVA-23

Tổng tiền là VND cả nhóm cho cả chuyến. Ngân sách theo người được nhân số người.
Giá hoạt động lấy từ giá đại diện trong dataset: FIXED giữ nguyên, RANGE lấy trung bình hai đầu mút, FROM lấy min, miễn phí rõ ràng là 0. Thiếu giá hoặc không xác định được priceScope thì vẫn chưa đủ dữ liệu. `avgPricePerPersonVnd` được nhân số người. Không tự phân tích giá
văn bản, đoán mức vé trẻ em hoặc tự nhân số đêm cho một giá chưa rõ đơn vị.
Transport/accommodation lấy từ `supplemental_costs` đã xác nhận cho cả chuyến.
Chi tiết hợp đồng ở `backend/app/algorithms/README.md`.

### Giá trong dataset — cách A

Mọi khoản tiền đều lấy từ giá ghi trong dataset; code không tự đoán giá
(`backend/app/algorithms/cost_estimates.py`):

- Vé/bữa ăn: dùng `planningPriceVnd` hoặc giá đại diện từ `priceType` và `priceRangeVnd`. Không hạ KNOWN chỉ vì nhãn `ESTIMATED` cũ. RANGE có đủ min/max được dùng để tính ngân sách theo trung điểm.
- Khách sạn (`hotelId` của plan): giá/phòng/đêm × số phòng
  (`ceil(số người / capacityAdults)`, mặc định 2 người/phòng) × `durationDays - 1` đêm.
- Di chuyển: vé một chiều rẻ nhất từ nơi xuất phát tới điểm đến trong
  `transport.json` (theo phương tiện người dùng chọn nếu có) × số người × 2 chiều.
  Xuất phát ngay tại điểm đến -> 0.
- Plan không có bữa ăn nào thì chi phí ăn uống vẫn thiếu (`UNVERIFIED`). Prompt
  yêu cầu AI xếp một bữa trưa mỗi ngày khi dataset có nhà hàng.
- Giá có số là giá dùng được, không xét nhãn `ESTIMATED` hay nguồn. Khoản không có
  số là khoản thiếu và không bao giờ tính là 0.

Kết quả chi phí sử dụng giá đại diện có số. Khi tổng tại đầu trên của `costRange` vượt ngân sách nhưng tổng đại diện vẫn hợp lệ, M4 đưa `budgetWarning` mà không đổi kết luận FEASIBLE. Câu cảnh báo bằng tiếng Anh và nêu số tiền có thể vượt, ví dụ "At the highest listed prices, this trip could go over your budget by about 576,824 VND." Không có cận trên (`max` là `null`) thì không có cảnh báo, vì không tính được mức vượt.

Số tiền trong gợi ý được làm tròn theo hướng an toàn: "tăng ít nhất" làm tròn lên, "tối đa" làm tròn xuống, để làm theo đúng gợi ý là đủ.

**Ước tính tối thiểu (TPVA-95).** Tổng chi phí là cận dưới, vì ba lý do:

- vé di chuyển là vé rẻ nhất khớp điều kiện;
- giá phòng là giá "từ" (thấp nhất);
- dataset chưa có giá taxi/xe công nghệ, nên chưa tính di chuyển nội thành.

Kết quả chi phí thêm ba trường:

- `minimumEstimate: true`.
- `minimumEstimateReasons`: danh sách `{code, message}`, với code thuộc `CHEAPEST_FARE`,
  `ROOM_PRICE_FROM` hoặc `LOCAL_TRANSPORT_NOT_INCLUDED`. Hai code đầu chỉ xuất hiện khi
  giá lấy từ dataset, không xuất hiện khi giá đến từ báo giá truyền vào.
- `uncountedCosts`: `[{category: "localTransport", amountVnd: null, ...}]`.

Khoản chưa tính **không** nằm trong `missing_costs` và không đổi `status`. Nó chỉ để UI
ghi "Minimum estimate" và liệt kê khoản chưa tính; khoản này không bao giờ được tính là 0.
Khi M2 có dữ liệu giá di chuyển nội thành, có thể thay mục này bằng một khoản ước tính.

Dữ liệu Lâm Đồng, An Giang, Quảng Trị được nhóm bổ sung thẳng vào các file trong
`backend/app/data/`: mọi điểm tham quan có giá vé, giờ mở cửa và thời lượng, mỗi tỉnh
8 quán ăn, vé xe/máy bay còn thiếu; giá khách sạn, vé và điểm tham quan được ghi là
giá thường (`KNOWN`). Ở các tỉnh khác, giá còn trống được điền thẳng vào file dữ liệu
và gắn nhãn `ESTIMATED`.

### Khoảng chi phí — M4-7

Một con số tổng gộp hai trường hợp khác nhau: `0` là **miễn phí**, `null` là
**chưa biết giá**. `components.cost.costRange` (`app/algorithms/cost_range.py`)
tách hai trường hợp này:

```json
{"min": 3180952, "max": null, "currency": "VND", "complete": false,
 "free": ["d1b"], "unknown": ["transport"],
 "items": [{"name": "d1b", "category": "activities", "min": 0, "max": 0, "priceStatus": "FREE"}]}
```

- Mỗi khoản có một nhãn: `RANGE` (`priceRangeVnd`, đã nhân số người nếu theo người;
  xét trước để không mất giá cao nhất), `KNOWN` (một giá có số), `FREE` (giá dataset là
  0, ví dụ Chợ Đông Ba `priceVnd: 0`), `ESTIMATED` (số từ `projection` hoặc số mà bước
  kiểm tra chi phí không nhận), `UNKNOWN` (`min`/`max` là `null`).
- `min` cộng mọi cận dưới đã biết (khoản chưa biết tính tối thiểu 0). `max` là
  `null` ngay khi có một khoản không có cận trên: UI ghi "From X VND", không tự
  đặt trần.
- Kết luận ngân sách (`status`, `total_cost`, `missing_costs`) dùng giá trong
  dataset (xem "Giá trong dataset"); khoảng chi phí chỉ để hiển thị và so sánh.
- UI: khoảng là con số chính trên thẻ kế hoạch; tổng đã xác minh hoặc tổng đã
  biết là dòng phụ.

## Ngày và giờ — TPVA-24

- Số ngày bằng `durationDays`; `dayNumber` bắt đầu từ 1 và liên tiếp.
- Với `startDate`, ngày đầu khớp ngày yêu cầu; các ngày sau liên tiếp theo lịch.
- Với `month`, ngày đầu thuộc tháng yêu cầu; chuyến có thể kết thúc ở tháng sau.
- Hoạt động cùng ngày phải có giờ `HH:MM`, bắt đầu < kết thúc, liệt kê theo
  thứ tự bắt đầu và không giao nhau. Không hỗ trợ hoạt động đi qua nửa đêm.
- Hai hoạt động chạm nhau về giờ không trùng, nhưng vẫn phải đủ thời gian di chuyển.
- Địa điểm phải tồn tại đúng loại trong dataset. Mỗi hoạt động phải nằm trọn một
  ca mở cửa. Chấp nhận `openingHours` hoặc `opening_hours`: chuỗi `7:00 - 17:30`,
  các ca cách nhau bởi `;`, list cặp giờ hoặc dict `{open, close}`.
- `24/7` là mở cả ngày; cửa sổ mở qua đêm được tách thành hai khoảng. `tự do`,
  `không cố định`, nguồn `UNVERIFIED` hoặc định dạng chưa hiểu -> `UNVERIFIED`.
- Giờ mở cửa ước tính (`openingHoursEvidence.status = "ESTIMATED"`, ví dụ ước tính
  theo loại địa điểm) được kiểm tra như giờ đã biết: nằm trong ca -> đạt, ngoài ca ->
  `INFEASIBLE` `OUTSIDE_OPENING_HOURS`. Không gắn `UNVERIFIED` chỉ vì giờ là ước tính,
  kể cả khi `unverifiedFields` có `openingHours`. Đây cũng là giờ bước sinh lịch đã dùng.
  Giờ có bằng chứng `UNVERIFIED`/`PENDING`, hoặc nằm trong `unverifiedFields` mà không
  có bằng chứng `ESTIMATED`, vẫn là `UNVERIFIED` (`OPENING_HOURS`).
- Nếu dataset có `minVisitMinutes`, phải đạt thời lượng tối thiểu này. Không
  biến thời lượng khuyến nghị thành ràng buộc bắt buộc.

## Chặng và giới hạn — TPVA-24

Chỉ dùng bảng chuẩn dạng list `travelMatrix` hoặc `travel_matrix`, mỗi dòng:

```json
{"from": "PLACE_A", "to": "PLACE_B", "durationMin": 20, "distanceKm": 5}
```

- Dữ liệu có hướng: không suy chặng ngược hoặc đường đi qua điểm khác.
- Chặng phải nối từng cặp hoạt động liên tiếp, không thừa/lặp/đảo thứ tự.
  Thiếu chặng -> `UNVERIFIED`; chặng sai điểm hoặc thừa -> `INFEASIBLE`.
- Giá trị số AI khác số đã xác minh trong dataset -> `INFEASIBLE`. Không có
  dòng dùng được, số đo thiếu/sai hoặc cặp có nhiều dòng -> `UNVERIFIED`.
- Khoảng trống giữa hoạt động phải >= `durationMin` từ dataset (đã xác minh hoặc
  ước lượng, xem mục dưới).
- `betweenActivities`: kiểm tra từng chặng với giới hạn đã chọn.
- `daily`: tổng các chặng giữa hoạt động được biểu diễn trong mỗi ngày của
  CandidatePlan. Tổng đã biết vượt giới hạn vẫn là lỗi dù chặng khác thiếu dữ liệu.
- `fromDeparture`: tra đúng `from=departureLocation`, `to=destinationId` trong
  bảng chuẩn; thiếu số đo cần thiết -> `UNVERIFIED`. Không có thông tin để suy
  hành trình từ nơi ở tới điểm đầu hoặc chặng quay về ngoài những phạm vi này.
- Mức bằng đúng giới hạn được chấp nhận; chỉ kiểm tra giới hạn được cung cấp.

## Chặng ước lượng — M4-1

Quyết định thay đổi quy tắc (12/2026): toàn bộ `travel_matrix.json` hiện là số
ước lượng (`verificationStatus: "estimated"`, tốc độ giả định 20 km/h). Quy tắc
cũ loại mọi chặng ước lượng nên hầu hết kế hoạch thành `UNVERIFIED` dù không có
vi phạm. Quy tắc mới:

- Thứ tự lấy số đo (`route_estimate`): chặng đã xác minh, rồi dòng chỉ mang dấu
  `estimated`, rồi ước lượng từ toạ độ (M4-2). Dòng có dấu `unverified`,
  `provisional`, `review`, `unknown` hoặc `no_data`, hoặc cặp có nhiều dòng, không
  được dùng và cũng không bị thay bằng ước lượng từ toạ độ.
- M4-2, `estimate_leg`: khi matrix không có cặp điểm, khoảng cách = đường chim
  bay (haversine) x 1,3 (bù đường vòng), làm tròn 0,1 km; thời gian =
  `ceil(km / 20 km/h x 60)`, cùng giả định xe máy với `travel_matrix.json`. Cần
  `latitude`/`longitude` của cả hai điểm (attractions, dining hoặc hotels); thiếu
  toạ độ -> không ước lượng. Nhà hàng và khách sạn còn thiếu toạ độ ở nhiều tỉnh
  (chờ M2-1), nên các chặng đó vẫn có thể `UNVERIFIED`. Ước lượng từ toạ độ không
  gửi cho AI và không dùng ở bước grounding.
- Số ước lượng được dùng cho khoảng trống giữa hoạt động (`TRANSFER_GAP`), giới
  hạn di chuyển (`TRAVEL_LIMIT`) và tổng theo ngày. Check dựa trên số ước lượng
  có `estimated: true`; vượt giới hạn hoặc thiếu thời gian vẫn là `INFEASIBLE`.
- Mỗi chặng ước lượng thêm check `ESTIMATED_LEG` (`FEASIBLE`). Kết quả tổng có
  `estimated: true` và `notes` chứa `ESTIMATED_TRAVEL` để UI ghi chú
  "thời gian di chuyển là ước lượng".
- Chỉ khi hoàn toàn không có số liệu cho chặng mới trả `UNVERIFIED`
  (`UNSUPPORTED_LEG`, `TRAVEL_DATA`).
- `TRAVEL_MISMATCH` chỉ so với chặng đã xác minh. Ở bước grounding (M3), AI được
  để `null` hoặc ghi đúng số ước lượng, không được tự đặt số khác.
- Ngữ cảnh gửi cho AI chứa số ước lượng để AI chừa đủ thời gian di chuyển.

Dataset cũ có bảng lồng theo thành phố với số đo từ **trung tâm thành phố**. Đây
không phải bảng chặng giữa các cặp id nên không được dùng.

## Hiển thị kế hoạch không khả thi — M4-5

Phối hợp với M3 (repair) và M5 (UI). Kế hoạch `INFEASIBLE` không bao giờ được hiện
cạnh các kế hoạch đã đạt; bỏ hẳn kiểu "không khả thi nhưng cứ thử".

- Mỗi candidate trong `/itineraries/pipeline` (và stream) có `presentation`
  (`app/algorithms/presentation.py`):
  - `FEASIBLE` và `UNVERIFIED`: `{"display": "MAIN"}`. `UNVERIFIED` vẫn hiện, kèm
    lý do chưa xác nhận được.
  - `INFEASIBLE`: `{"display": "HIDDEN", "hiddenReason": "INFEASIBLE",
    "repairable": bool, "fixes": [{code, path, userMessage, fixSuggestion?, fixOptions?}]}`.
    `repairable` là `true` khi ít nhất một vi phạm có `fixSuggestion`.
- M3 sửa bằng feedback từ `select_repair_feedback`, nay kèm `userMessage` và
  `fixSuggestion` (M4-3). Kế hoạch vẫn `INFEASIBLE` sau số lần sửa tối đa thì bị ẩn.
- `plan`/`status`/`evaluation` chính của pipeline lấy candidate đầu tiên không bị
  ẩn; chỉ khi mọi candidate đều bị ẩn mới dùng candidate đầu tiên.
- UI chỉ đưa candidate `MAIN` vào bảng so sánh. Candidate `HIDDEN` nằm trong ghi
  chú thu gọn "N plans were hidden…", liệt kê `userMessage` và `fixSuggestion`.
  Response cũ không có `presentation` thì UI ẩn theo `status === "INFEASIBLE"`.

## Chỉnh sửa và kiểm thử

Mỗi lần chỉnh sửa phải gọi lại `evaluate_feasibility()` với kế hoạch mới và
dataset hiện hành. Hàm không lưu cache trạng thái của lần đánh giá trước.
Test bao gồm kế hoạch ban đầu đạt, sau đó thay ngân sách/giờ/giới hạn và phải
nhận `INFEASIBLE`. Chức năng nhận revision từ AI và lưu kế hoạch thuộc M3/M6.

Từ thư mục `backend`:

```powershell
..\.venv\Scripts\python.exe -m pytest -q -p no:cacheprovider tests/test_feasibility.py tests/test_schedule_validator.py tests/test_travel_validator.py tests/test_cost_validator.py
```
