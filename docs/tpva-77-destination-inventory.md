# TPVA-77 — Kiểm kê dữ liệu điểm đến MVP

## Phạm vi

TPVA-2 và TPVA-12 đặt phạm vi MVP ở 2–3 điểm đến. Danh sách gốc trong repo gồm Huế, Nha Trang và TP.HCM. Manifest hiện tại dùng ID `NT` cho Khánh Hòa và giữ Nha Trang làm tên tra cứu. Dùng ba điểm đến gốc làm phạm vi tạm tính cho bảng vì TPVA-77 và TPVA-75 chưa ghi tên các tỉnh được chốt cho tuần 23–29/11/2026. Backend hiện có 34 điểm đến trong danh mục tra cứu. [TPVA-2](https://zotonguyen1810.atlassian.net/browse/TPVA-2) · [TPVA-12](https://zotonguyen1810.atlassian.net/browse/TPVA-12) · [Danh sách gốc](https://github.com/TPVA2026/Project_Travel_VA/blob/a9a5aea/backend/app/data/destinations.json) · [Manifest hiện tại](../backend/app/data/destinations.json) · [TPVA-77](https://zotonguyen1810.atlassian.net/browse/TPVA-77) · [TPVA-75](https://zotonguyen1810.atlassian.net/browse/TPVA-75)

## Bảng kiểm kê

Số liệu lấy từ các file đang được backend nạp theo `dataFolder`. Tham quan tính theo bản ghi và ghi riêng số mục nhóm đã biên tập. Lưu trú tính theo bản ghi khách sạn hoặc hạng phòng. Số 0 nghĩa là tập dữ liệu hiện trống. Trường chưa biết giữ `null`. [Cấu trúc dataset](../backend/app/data/README.md) · [Loader](../backend/app/services/data_service.py)

| Tỉnh/điểm đến | `destinationId` | Tham quan | Ăn uống | Lưu trú | Nguồn hiện có trong dataset | Phần còn thiếu | Mức sẵn sàng |
| --- | --- | ---: | ---: | ---: | --- | --- | --- |
| [Huế](../backend/app/data/Hue/) | `H` | 602 (10 biên tập, 592 OpenTripMap) | 10 | 13 | OpenTripMap cho dữ liệu nhập; Vinpearl, Klook, Traveloka, MIA và các nguồn khác cho các mục biên tập; website ÊMM và tham chiếu Booking.com cho một số mục lưu trú. | Bộ 10 điểm tham quan và 10 quán thiếu tọa độ và thời lượng ở các trường chuẩn của loader. Cần xác minh khung giờ theo ngày, giá đúng đơn vị, báo giá phòng theo ngày đi và chặng có bằng chứng OSRM cho lịch cụ thể. 9 giá vận chuyển hiện là giá tham khảo. | Có dữ liệu biên tập để tạo lịch trình mẫu. Kết quả feasibility phụ thuộc bằng chứng của từng lịch. |
| [Khánh Hòa (Nha Trang)](../backend/app/data/NhaTrang/) | `NT` | 268 (29 có thông tin sightseeing từ Klook, 239 chỉ có OpenTripMap) | 14 | 5 | Klook và OpenTripMap cho tham quan, Vinpearl, Klook và ZaloPay cho quán ăn, Booking.com và website khách sạn cho lưu trú. | Phần lớn mục tham quan còn thiếu giờ, giá và thời lượng. Sáu mục sightseeing còn thiếu tọa độ. Tọa độ từ Plus Code của quán ăn chờ đối chiếu. Giá phòng đang ước tính. | Có danh mục sightseeing, ăn uống và lưu trú. Cần bổ sung bằng chứng cho các điểm và chặng trong lịch mẫu. |
| [TP. Hồ Chí Minh](../backend/app/data/HoChiMinh/) | `HCM` | 1.984 (0 biên tập, 1.984 OpenTripMap) | 0 | 0 | OpenTripMap có ID nguồn, link và tọa độ cho 1.984 mục tham quan. | Toàn bộ mục tham quan thiếu giờ mở cửa, thời lượng, giá và đơn vị. Cần bổ sung quán ăn, lưu trú, chi phí và chặng có bằng chứng cho lịch mẫu. | Có dữ liệu khám phá. Chưa đủ đầu vào để kiểm tra lịch trình. |

## Đối chiếu với bộ kiểm tra lịch trình

- Bộ tạo lịch ở Huế dùng 10 điểm tham quan biên tập và 10 quán. Với điểm đến chỉ có dữ liệu OpenTripMap, backend có thể đưa tối đa 30 điểm tham quan nhập vào ngữ cảnh. Số bản ghi trong bảng là số trong dataset. [Context builder](../backend/app/services/ai/context_builder.py)
- Overlay Huế có hai tọa độ đường tiếp cận đã review gắn với ID OpenTripMap. Bộ 20 ID biên tập cần kiểm tra riêng. Ma trận hiện có 180 chặng ước tính. [Overlay tọa độ](../backend/app/data/routing_points.json) · [Ma trận](../backend/app/data/travel_matrix.json) · [TPVA-52](https://zotonguyen1810.atlassian.net/browse/TPVA-52)
- Để bàn giao cho Sand theo TPVA-75, cần chốt một điểm đến ngoài Huế và một lịch mẫu có ID khớp manifest, thời lượng và giờ mở cửa, giá có đơn vị và nguồn, cùng bằng chứng di chuyển cho các chặng của lịch. Bảng kiểm kê là đầu vào cho bước chọn điểm đến và làm PR dataset của TPVA-77. [Quy tắc feasibility](feasibility_rules.md) · [TPVA-75](https://zotonguyen1810.atlassian.net/browse/TPVA-75)
