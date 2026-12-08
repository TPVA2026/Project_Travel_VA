import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COORDS = {
    'REST_H_05': ('16.47521311345907', '107.58866771349076'),
    'ATTR_H_03': ('16.469732756945657', '107.57738907937481'),
    'ATTR_H_08': ('16.435666231330973', '107.56214866403045'),
    'ATTR_H_01': ('16.399231378333848', '107.59024185053673'),
    'ATTR_H_05': ('16.472907895929062', '107.58838180635912'),
    'REST_H_10': ('16.46543021683536', '107.58914043519472'),
}
ACCESS_REPORTS = {
    'REST_H_05': ('https://maps.app.goo.gl/QGGNLdgNPqGo1B3e7',
                  'Quán nằm ngoài đường lớn, có chỗ đỗ ô tô.',
                  'Chưa xác định tọa độ chỗ đỗ; tọa độ đang lưu là ghim địa điểm.'),
    'ATTR_H_03': ('https://maps.app.goo.gl/4CmYruGYt4LMAnMU9',
                  'Có bãi đỗ ở các cổng khác nhau, tùy loại ô tô.',
                  'Cần chọn loại xe, cổng và bãi cụ thể; chưa có tọa độ bãi đỗ.'),
    'ATTR_H_08': ('https://maps.app.goo.gl/aG7DpyQf9atYK3t97',
                  'Không có bãi đỗ chính thức; liên hệ hộ làm hương hoặc quán ăn để gửi xe.',
                  'Chưa chọn hộ/quán hoặc xác nhận được phép gửi xe; chưa có tọa độ điểm tiếp cận.'),
    'ATTR_H_01': ('https://maps.app.goo.gl/LoJRg49Sxx9JhV2i9',
                  'Có bãi đỗ sát cạnh lăng, diện tích gần 5.000 m², phục vụ ô tô và phương tiện lớn nhỏ.',
                  'Diện tích và khả năng tiếp nhận là thông tin người dùng cung cấp; chưa xác minh độc lập hoặc xác định tọa độ bãi đỗ.'),
    'ATTR_H_05': ('https://maps.app.goo.gl/sWjDPqcFDs5ttHiy9',
                  'Theo người dùng: trước mặt và sát cổng chợ trên Trần Hưng Đạo có biển cấm ô tô dừng/đỗ. Có thể tìm bãi của chợ hoặc quanh khu vực.',
                  'Chưa kiểm tra biển báo, vị trí bãi và điểm được phép dừng/đỗ. Phí khoảng 20.000 VND chỉ là tham khảo do người dùng cung cấp; không đưa vào tổng chi phí. Không coi đường đối diện là nơi được phép đỗ khi chưa kiểm tra.'),
    'REST_H_10': ('https://maps.app.goo.gl/Gu6XNZxv1oLZjzAw6',
                  'Không có bãi đỗ ô tô riêng; đường Phạm Hồng Thái nhỏ, đông, không có chỗ đỗ trước cửa theo người dùng.',
                  'Cần hỏi quán hoặc tìm bãi được phép gần đó rồi đi bộ vào; chưa có điểm cụ thể hoặc khoảng cách/thời gian đi bộ.'),
}


def main():
    rows = []
    for filename in ('attractions.json', 'restaurants.json'):
        source = ROOT / 'backend/app/data/Hue' / filename
        for place in json.loads(source.read_text(encoding='utf-8')):
            if not place['id'].startswith(('ATTR_H_', 'REST_H_')):
                continue
            pid = place['id']
            lat, lon = COORDS.get(pid, ('', ''))
            access = 'Chưa xác định điểm ô tô tiếp cận.'
            note = 'Cần tọa độ điểm tiếp cận và bằng chứng review.'
            provenance = f'backend/app/data/Hue/{filename}'
            if pid in COORDS:
                note = 'Tọa độ do người dùng cung cấp theo thứ tự 1–6; chưa xác nhận lối ô tô tiếp cận. Link tọa độ được tạo để đối chiếu, không phải bằng chứng review.'
                provenance += '; tọa độ do người dùng cung cấp trong hội thoại'
            if pid in {'REST_H_01', 'REST_H_02', 'REST_H_04'}:
                access = 'Ngoài hẻm; đỗ ô tô tại nơi được phép rồi đi bộ vào quán. Chưa xác định vị trí cụ thể.'
                note = 'Người dùng cung cấp: quán nằm trong hẻm nhỏ, ô tô phải đỗ phía ngoài. Cần chọn tọa độ ngoài hẻm và xác nhận được phép dừng/đỗ; chưa có khoảng cách/thời gian đi bộ.'
                provenance += '; thông tin tiếp cận do người dùng cung cấp'
            if pid == 'ATTR_H_10':
                access = 'Cần chọn điểm tiếp cận ngoài cầu tại một đầu cầu; chưa xác định vị trí dừng/đỗ hợp lệ.'
                note = 'Người dùng cung cấp: cấm ô tô vào giờ cao điểm. Chưa có khung giờ, chiều lưu thông hoặc nguồn quy định; chưa xác minh độc lập. Cần kiểm tra theo giờ đi thực tế.'
                provenance += '; hạn chế giao thông do người dùng cung cấp'
            if pid in ACCESS_REPORTS:
                _, access, missing = ACCESS_REPORTS[pid]
                note += ' ' + missing + ' Thông tin tiếp cận do người dùng cung cấp, chưa xác minh độc lập.'
                provenance += '; mô tả tiếp cận và link Maps do người dùng cung cấp'
            rows.append({
                'ID': pid, 'Địa điểm': place['name'],
                'Địa chỉ theo dataset (chưa đối chiếu lại)': place.get('address', ''),
                'Latitude': lat, 'Longitude': lon,
                'Điểm tiếp cận (cổng/bãi đỗ/điểm trả khách)': access,
                'Profile': 'driving', 'Link Maps': place.get('googlemapid', ''),
                'Link Maps do người dùng cung cấp': ACCESS_REPORTS[pid][0] if pid in ACCESS_REPORTS else '',
                'Loại tọa độ': 'POI — ghim địa điểm, chưa review routing' if lat else 'Chưa có',
                'Link tọa độ được cung cấp': f'https://www.google.com/maps/search/?api=1&query={lat},{lon}' if lat else '',
                'Đã review?': 'Chưa', 'Ưu tiên': 'Có' if pid in COORDS else '',
                'Nguồn thông tin': provenance, 'Ghi chú / Còn thiếu': note,
            })
    target = ROOT / 'docs/tpva-52-routing-inventory.csv'
    with target.open('w', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    lines = [
        '# TPVA-52 — Inventory điểm tiếp cận Huế', '',
        'Gồm 10 attractions và 10 restaurants từ dataset canonical. Sáu tọa độ ưu tiên do người dùng cung cấp trong hội thoại; 14 địa điểm còn thiếu tọa độ.', '',
        'Địa chỉ và link địa điểm được chép từ dataset, chưa đối chiếu lại. Các link tọa độ được tạo từ số người dùng cung cấp để kiểm tra. Chưa xác minh lối ô tô tiếp cận, chưa chạy OSRM; cả 20 điểm giữ trạng thái Chưa review. Không cập nhật routing_points.json khi chưa có bằng chứng review.', '',
        'Profile driving là mục tiêu kiểm tra. Thông tin hẻm nhỏ và hạn chế ô tô cầu Trường Tiền do người dùng cung cấp, chưa xác minh độc lập. CSV dùng UTF-8 BOM; khi nhập Excel/Sheets nên đặt hai cột tọa độ thành văn bản để giữ nguyên số.', '',
        '| ID | Địa điểm | Latitude | Longitude | Link người dùng | Điểm tiếp cận / Còn thiếu |',
        '| --- | --- | --- | --- | --- | --- |',
    ]
    for row in rows:
        lines.append('| ' + ' | '.join([row['ID'], row['Địa điểm'], row['Latitude'], row['Longitude'], row['Link Maps do người dùng cung cấp'], row['Điểm tiếp cận (cổng/bãi đỗ/điểm trả khách)'] + ' ' + row['Ghi chú / Còn thiếu']]) + ' |')
    (ROOT / 'docs/tpva-52-routing-inventory.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    with target.open(encoding='utf-8-sig', newline='') as handle:
        saved = list(csv.DictReader(handle))
    assert len(saved) == len({row['ID'] for row in saved}) == 20
    assert sum(bool(row['Latitude']) for row in saved) == 6
    assert sum(bool(row['Link Maps do người dùng cung cấp']) for row in saved) == 6
    for row in saved:
        if row['Latitude']:
            assert -90 <= float(row['Latitude']) <= 90
            assert -180 <= float(row['Longitude']) <= 180
        assert row['Đã review?'] == 'Chưa'
    print('Validated: 20 unique IDs, 6 coordinate pairs, all pending review.')


if __name__ == '__main__':
    main()
