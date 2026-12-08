"""Bring the key Lam Dong, An Giang and Quang Tri records up to the Hue level of detail.

For the curated attractions, the restaurants and ten hotels per province this
adds: Vietnamese and English descriptions, address, interest tags, price
display text, Google Maps link, booking link (hotels), check-in times and
amenities (hotels), a `sources` list and an `images` list built from the
reviewed Wikimedia Commons photos (author and licence kept per photo).

Descriptions are team-written summaries (descriptionProvenance says so).
Run from backend/:  python scripts/enrich_three_provinces.py
"""

import json
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote, quote_plus

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "backend" / "app" / "data"
PUBLIC = ROOT / "frontend" / "public"
MANIFEST = ROOT / "frontend" / "src" / "services" / "placeImages.json"
FOLDERS = {"LamDong": "VN_68", "AnGiang": "VN_91", "QuangTri": "VN_44"}
WRITTEN_ON = "2026-12-08"
PROVENANCE = {"method": "team_written_summary", "writtenOn": WRITTEN_ON}

# id -> (address, addressEn, description (vi), descriptionEn, interestTags)
ATTRACTIONS = {
    # ---------------- Lam Dong (Da Lat) ----------------
    "OTM_VN_68_W263418651": ("1 Quang Trung, Phường 10, Đà Lạt", "1 Quang Trung, Ward 10, Da Lat",
        "Nhà ga xây năm 1938 theo lối Art Deco với ba mái nhọn mô phỏng đỉnh Langbiang. Có tàu cổ chạy tuyến Đà Lạt - Trại Mát.",
        "A 1938 Art Deco station whose three pointed roofs echo the Langbiang peaks. A vintage train runs to Trai Mat.",
        ["sightseeing", "culture"]),
    "OTM_VN_68_N5274759821": ("1 Triệu Việt Vương, Phường 4, Đà Lạt", "1 Trieu Viet Vuong, Ward 4, Da Lat",
        "Biệt điện mùa hè của vua Bảo Đại giữa đồi thông, còn giữ nội thất và phòng làm việc thập niên 1930.",
        "Emperor Bao Dai's summer palace among pine hills, with its 1930s furniture and study preserved.",
        ["culture", "sightseeing"]),
    "OTM_VN_68_N6861462190": ("Trung tâm TP. Đà Lạt", "Da Lat city centre",
        "Hồ hình trăng lưỡi liềm ở trung tâm Đà Lạt, có đường dạo bộ quanh hồ, xe đạp đôi và thuyền thiên nga.",
        "A crescent-shaped lake in central Da Lat with a walking loop, tandem bikes and swan boats.",
        ["sightseeing", "relaxation"]),
    "OTM_VN_68_W407704132": ("Đường Nguyễn Thị Minh Khai, Phường 1, Đà Lạt", "Nguyen Thi Minh Khai Street, Ward 1, Da Lat",
        "Chợ đêm dưới chân chợ Đà Lạt với quầy đồ len, nông sản và món nướng, đông nhất sau 18 giờ.",
        "The evening market below Da Lat Market, with wool clothes, farm produce and grilled street food after 6 pm.",
        ["sightseeing", "food"]),
    "ATTR_VN_68_LAM_VIEN_SQUARE": ("Đường Trần Quốc Toản, Phường 10, Đà Lạt", "Tran Quoc Toan Street, Ward 10, Da Lat",
        "Quảng trường bên hồ Xuân Hương với hai công trình kính hình bông dã quỳ và nụ atiso, nơi tụ họp buổi tối.",
        "A lakeside square by Xuan Huong Lake with glass buildings shaped like a wild sunflower and an artichoke bud.",
        ["sightseeing"]),
    "OTM_VN_68_N669359968": ("1 Ngô Quyền, Phường 6, Đà Lạt", "1 Ngo Quyen, Ward 6, Da Lat",
        "Nhà thờ màu hồng xây những năm 1940, kết hợp kiến trúc Pháp và mái nhà sàn Tây Nguyên, khuôn viên nhiều hoa.",
        "A pink 1940s church that blends French design with a Central Highlands roofline, set in a flower garden.",
        ["culture"]),
    "OTM_VN_68_N1492323130": ("3 Huỳnh Thúc Kháng, Phường 4, Đà Lạt", "3 Huynh Thuc Khang, Ward 4, Da Lat",
        "Công trình kiến trúc kỳ lạ mô phỏng thân cây và hang động, có lối đi uốn lượn và phòng nghỉ theo chủ đề con vật.",
        "A surreal building shaped like trees and caves, with winding walkways and animal-themed guest rooms.",
        ["culture", "sightseeing"]),
    "OTM_VN_68_N4004067949": ("120 Tự Phước, Phường 11, Đà Lạt", "120 Tu Phuoc, Ward 11, Da Lat",
        "Ngôi chùa khảm sành sứ, có rồng làm từ chai vỡ và tháp chuông nhiều tầng, cách trung tâm khoảng 8 km.",
        "A pagoda covered in mosaic from broken pottery and bottles, with a dragon sculpture and a tall bell tower.",
        ["culture"]),
    "OTM_VN_68_N1160978725": ("Đèo Prenn, Phường 3, Đà Lạt", "Prenn Pass, Ward 3, Da Lat",
        "Thiền viện lớn trên núi Phụng Hoàng nhìn xuống hồ Tuyền Lâm, có vườn hoa và cáp treo từ đồi Robin.",
        "A large Zen monastery on Phoenix Mountain above Tuyen Lam Lake, reachable by cable car from Robin Hill.",
        ["culture", "nature"]),
    "OTM_VN_68_N1152350044": ("15 Trần Phú, Phường 3, Đà Lạt", "15 Tran Phu, Ward 3, Da Lat",
        "Nhà thờ chính tòa xây năm 1931–1942, nổi tiếng với con gà đồng trên đỉnh tháp chuông.",
        "Da Lat's cathedral, built 1931–1942, known for the bronze rooster on top of its bell tower.",
        ["culture"]),
    "OTM_VN_68_N1152350875": ("4 Hùng Vương, Phường 10, Đà Lạt", "4 Hung Vuong, Ward 10, Da Lat",
        "Bảo tàng tỉnh giới thiệu văn hóa các dân tộc Tây Nguyên, cồng chiêng và lịch sử hình thành Đà Lạt.",
        "The provincial museum on Central Highlands peoples, gong culture and the history of Da Lat.",
        ["culture"]),
    "OTM_VN_68_N1152345096": ("Đường Hùng Vương, Phường 10, Đà Lạt", "Hung Vuong Street, Ward 10, Da Lat",
        "Dinh thự đầu tiên của vua Bảo Đại tại Đà Lạt, nằm trên đồi thông, trưng bày đồ dùng hoàng gia.",
        "Bao Dai's first palace in Da Lat, on a pine-covered hill, displaying royal furniture and belongings.",
        ["culture"]),
    "OTM_VN_68_N6547332885": ("Khu du lịch Hồ Tuyền Lâm, Phường 4, Đà Lạt", "Tuyen Lam Lake tourist area, Ward 4, Da Lat",
        "Đường hầm điêu khắc bằng đất đỏ kể lịch sử Đà Lạt, kết hợp hồ Vô Cực với góc chụp phản chiếu.",
        "A tunnel of red-clay sculptures telling Da Lat's history, next to the mirror-like Infinity Lake.",
        ["culture", "sightseeing"]),
    "OTM_VN_68_N669403184": ("Xã Tân Hội, Huyện Đức Trọng, Lâm Đồng", "Tan Hoi Commune, Duc Trong District, Lam Dong",
        "Thác nước nhiều tầng đá rộng, đẹp nhất mùa mưa, cách Đà Lạt khoảng 45 km.",
        "A wide, multi-tiered waterfall at its best in the rainy season, about 45 km from Da Lat.",
        ["nature"]),
    "OTM_VN_68_N4502225092": ("Đèo Prenn, Phường 3, Đà Lạt", "Prenn Pass, Ward 3, Da Lat",
        "Thác nước giữa rừng thông với máng trượt xuyên rừng xuống chân thác, gần trung tâm.",
        "A forest waterfall close to town, reached by an alpine coaster through the pines.",
        ["nature"]),
    "OTM_VN_68_N4096525696": ("Quốc lộ 20, Đèo Prenn, Đà Lạt", "Highway 20, Prenn Pass, Da Lat",
        "Thác nước ở cửa ngõ Đà Lạt, có lối đi sau màn nước và cầu treo qua suối.",
        "A waterfall at the city gateway, with a path behind the falling water and a rope bridge.",
        ["nature"]),
    "OTM_VN_68_N2688028631": ("Thị trấn Lạc Dương, Lâm Đồng", "Lac Duong Town, Lam Dong",
        "Đỉnh núi cao gần 2.170 m, có xe jeep lên đỉnh Radar ngắm toàn cảnh Đà Lạt.",
        "A peak of about 2,170 m; jeeps climb to Radar Peak for views over Da Lat.",
        ["nature"]),
    "OTM_VN_68_N1160978736": ("Phường 3 và 4, Đà Lạt", "Wards 3 and 4, Da Lat",
        "Hồ nước lớn giữa rừng thông, có thuyền dạo hồ và đường đi bộ ven hồ.",
        "A large lake among pine forests, with boat rides and lakeside trails.",
        ["nature", "relaxation"]),
    "OTM_VN_68_N5065340922": ("Xã Xuân Trường, TP. Đà Lạt", "Xuan Truong Commune, Da Lat",
        "Đồi chè trải dài từ thời Pháp, có quán cà phê nhìn ra đồi và nhà máy chè cũ.",
        "Rolling tea hills dating from the French era, with cafes overlooking the slopes and an old tea factory.",
        ["nature"]),
    "OTM_VN_68_W473771564": ("5-7 Mai Anh Đào, Phường 8, Đà Lạt", "5-7 Mai Anh Dao, Ward 8, Da Lat",
        "Khu du lịch quanh hồ Đa Thiện với vườn hoa, tiểu cảnh và thuyền đạp vịt.",
        "A park around Da Thien Lake with flower gardens, photo spots and pedal boats.",
        ["relaxation", "nature"]),
    "OTM_VN_68_Q10752061": ("2 Phù Đổng Thiên Vương, Phường 8, Đà Lạt", "2 Phu Dong Thien Vuong, Ward 8, Da Lat",
        "Vườn hoa ven hồ Xuân Hương với hàng trăm loài hoa, nhà kính lan và tiểu cảnh.",
        "A flower park by Xuan Huong Lake with hundreds of species, an orchid house and garden displays.",
        ["relaxation", "nature"]),
    "OTM_VN_68_W473551454": ("Đường Mai Anh Đào, Phường 8, Đà Lạt", "Mai Anh Dao Street, Ward 8, Da Lat",
        "Đồi cảnh quan có vườn hoa, mô hình thu nhỏ và các góc chụp ảnh.",
        "A landscaped hill with gardens, miniature models and photo spots.",
        ["relaxation"]),
    "ATTR_VN_68_FRESH_GARDEN_DA_LAT": ("Đường Vạn Thành, Phường 5, Đà Lạt", "Van Thanh Street, Ward 5, Da Lat",
        "Vườn hoa và nông trại kiểu châu Âu với nhà kính, tiểu cảnh và cối xay gió.",
        "A European-style flower farm with greenhouses, garden scenes and a windmill.",
        ["relaxation"]),
    "ATTR_VN_68_MONGO_LAND_DA_LAT": ("Thôn Đa Lộc, Xã Xuân Thọ, Đà Lạt", "Da Loc, Xuan Tho Commune, Da Lat",
        "Khu vườn theo phong cách Mông Cổ với lều tròn, đồi cỏ và cối xay gió.",
        "A Mongolian-themed garden with yurts, grassy hills and windmills.",
        ["relaxation"]),
    "ATTR_VN_68_PUPPY_FARM": ("Đường Vạn Thành, Phường 5, Đà Lạt", "Van Thanh Street, Ward 5, Da Lat",
        "Nông trại có khu chơi với cún, vườn rau và hoa, phù hợp gia đình có trẻ nhỏ.",
        "A farm where visitors play with puppies among vegetable and flower gardens, popular with families.",
        ["relaxation"]),
    # ---------------- An Giang ----------------
    "OTM_VN_91_N4303562091": ("Xã Văn Giáo, Thị xã Tịnh Biên, An Giang", "Van Giao Commune, Tinh Bien, An Giang",
        "Rừng tràm ngập nước, đi xuồng xuyên thảm bèo xanh và ngắm chim, đẹp nhất mùa nước nổi.",
        "A flooded cajuput forest explored by boat through green duckweed, best in the flood season.",
        ["nature", "sightseeing"]),
    "OTM_VN_91_N5520336324": ("Sông Hậu, Phường Châu Phú A, Châu Đốc", "Hau River, Chau Phu A Ward, Chau Doc",
        "Làng bè nuôi cá trên sông Hậu, đi đò ghé nhà bè và làng Chăm bên kia sông.",
        "Floating fish-farm houses on the Hau River, visited by boat together with the Cham village opposite.",
        ["sightseeing", "culture"]),
    "ATTR_VN_91_CHAU_DOC_MARKET": ("Đường Bạch Đằng, Phường Châu Phú A, Châu Đốc", "Bach Dang Street, Chau Phu A Ward, Chau Doc",
        "Chợ trung tâm Châu Đốc nổi tiếng với các loại mắm, khô cá và đặc sản biên giới.",
        "Chau Doc's central market, famous for fermented fish, dried fish and border specialities.",
        ["sightseeing", "food"]),
    "ATTR_VN_91_TINH_BIEN_MARKET": ("Thị xã Tịnh Biên, An Giang", "Tinh Bien Town, An Giang",
        "Chợ biên giới bán hàng Thái Lan, Campuchia và đường thốt nốt.",
        "A border market selling Thai and Cambodian goods and palm sugar.",
        ["sightseeing"]),
    "OTM_VN_91_N6717760888": ("Xã An Tức, Huyện Tri Tôn, An Giang", "An Tuc Commune, Tri Ton District, An Giang",
        "Di tích kháng chiến trên đồi đá với hang động và lối đi lên đỉnh ngắm đồng lúa.",
        "A wartime resistance site on a rocky hill, with caves and a trail to a viewpoint over rice fields.",
        ["culture", "history"]),
    "OTM_VN_91_N1812082284": ("Xã Núi Tô, Huyện Tri Tôn, An Giang", "Nui To Commune, Tri Ton District, An Giang",
        "Chùa Khmer trên núi Tô với kiến trúc đá và tầm nhìn ra cánh đồng thốt nốt.",
        "A Khmer pagoda on To Mountain with stone architecture and views over the palm fields.",
        ["culture"]),
    "OTM_VN_91_N6542793085": ("Núi Cấm, Thị xã Tịnh Biên, An Giang", "Cam Mountain, Tinh Bien, An Giang",
        "Hồ nước trên núi Cấm cạnh chùa Vạn Linh với bảo tháp và tượng Phật Di Lặc lớn.",
        "A lake on Cam Mountain next to Van Linh Pagoda, its stupa and the giant Maitreya Buddha.",
        ["culture", "nature"]),
    "OTM_VN_91_W680976906": ("Xã Thới Sơn, Thị xã Tịnh Biên, An Giang", "Thoi Son Commune, Tinh Bien, An Giang",
        "Ngôi chùa nhiều tầng mái cổ kính ở chân núi, kiến trúc Hoa - Việt.",
        "A multi-storey pagoda at the foot of the hills, in a Chinese-Vietnamese style.",
        ["culture"]),
    "OTM_VN_91_N4991925425": ("Xã An Hảo, Thị xã Tịnh Biên, An Giang", "An Hao Commune, Tinh Bien, An Giang",
        "Ngọn núi cao nhất miền Tây với cáp treo, tượng Phật Di Lặc và khí hậu mát mẻ.",
        "The highest mountain in the Mekong Delta, with a cable car, the Maitreya Buddha and a cool climate.",
        ["nature", "culture"]),
    "OTM_VN_91_N3913935263": ("Ấp Phũm Soài, Xã Châu Phong, Tân Châu", "Phum Soai, Chau Phong Commune, Tan Chau",
        "Thánh đường Hồi giáo của cộng đồng Chăm với mái vòm trắng, đi đò từ Châu Đốc.",
        "A white-domed mosque of the Cham community, reached by boat from Chau Doc.",
        ["culture"]),
    "OTM_VN_91_N4375003791": ("Núi Sam, Phường Núi Sam, Châu Đốc", "Sam Mountain, Nui Sam Ward, Chau Doc",
        "Lăng mộ Thoại Ngọc Hầu, người có công đào kênh Vĩnh Tế, kiến trúc đá ong cổ.",
        "The laterite tomb of Thoai Ngoc Hau, who dug the Vinh Te Canal.",
        ["culture", "history"]),
    "OTM_VN_91_N6518773230": ("Núi Sam, Phường Núi Sam, Châu Đốc", "Sam Mountain, Nui Sam Ward, Chau Doc",
        "Chùa ở sườn núi Sam với tượng Phật lớn và lối lên núi.",
        "A hillside pagoda on Sam Mountain with a large Buddha statue and a path up the hill.",
        ["culture"]),
    "OTM_VN_91_W170294233": ("Núi Sam, Phường Núi Sam, Châu Đốc", "Sam Mountain, Nui Sam Ward, Chau Doc",
        "Miếu thờ Bà Chúa Xứ, nơi hành hương lớn nhất miền Tây, lễ hội vía Bà tháng 4 âm lịch.",
        "The Lady of the Realm Temple, the Mekong Delta's largest pilgrimage site, with a festival in the fourth lunar month.",
        ["culture"]),
    "OTM_VN_91_N1814474832": ("Núi Sam, Phường Núi Sam, Châu Đốc", "Sam Mountain, Nui Sam Ward, Chau Doc",
        "Ngôi chùa có kiến trúc pha trộn Ấn Độ và Việt Nam, xây từ thế kỷ 19.",
        "A 19th-century pagoda mixing Indian and Vietnamese architecture.",
        ["culture"]),
    "OTM_VN_91_W696698299": ("Núi Sam, Phường Núi Sam, Châu Đốc", "Sam Mountain, Nui Sam Ward, Chau Doc",
        "Chùa trên sườn núi Sam, có hang đá và đàn chim quanh chùa.",
        "A cliffside pagoda on Sam Mountain with a rock cave and resident birds.",
        ["culture", "nature"]),
    "ATTR_VN_91_HUYNH_DAO_PAGODA": ("Phường Núi Sam, Châu Đốc", "Nui Sam Ward, Chau Doc",
        "Chùa có tượng Quan Âm lớn và khuôn viên rộng gần núi Sam.",
        "A pagoda with a large Guanyin statue and spacious grounds near Sam Mountain.",
        ["culture"]),
    "OTM_VN_91_N4293357289": ("Phường Núi Sam, Châu Đốc", "Nui Sam Ward, Chau Doc",
        "Ngọn núi nhiều đền chùa, đường lên đỉnh nhìn ra đồng lúa và biên giới Campuchia.",
        "A temple-dotted hill whose summit looks over rice fields to the Cambodian border.",
        ["nature", "culture"]),
    "ATTR_VN_91_TA_PA_LAKE": ("Xã Núi Tô, Huyện Tri Tôn, An Giang", "Nui To Commune, Tri Ton District, An Giang",
        "Hồ nước xanh trong lòng mỏ đá cũ dưới chân núi Tà Pạ.",
        "A turquoise lake in a former quarry below Ta Pa Mountain.",
        ["nature"]),
    "ATTR_VN_91_TRI_TON_PALM_FIELDS_SKY_GATE": ("Huyện Tri Tôn, An Giang", "Tri Ton District, An Giang",
        "Cánh đồng thốt nốt và cổng trời, góc chụp ảnh đặc trưng vùng Bảy Núi.",
        "Sugar palm fields and a 'sky gate' frame, the signature view of the Seven Mountains area.",
        ["nature", "sightseeing"]),
    "ATTR_VN_91_SOAI_SO_LAKE": ("Xã Núi Tô, Huyện Tri Tôn, An Giang", "Nui To Commune, Tri Ton District, An Giang",
        "Hồ chứa nước dưới chân núi Cô Tô, mặt nước phẳng phản chiếu núi.",
        "A reservoir at the foot of Co To Mountain whose still water reflects the hills.",
        ["nature"]),
    "ATTR_VN_91_O_THUM_LAKE": ("Xã Ô Lâm, Huyện Tri Tôn, An Giang", "O Lam Commune, Tri Ton District, An Giang",
        "Hồ nước giữa núi và cánh đồng, gần nơi bán gà đốt lá chúc nổi tiếng.",
        "A lake between hills and fields, near the famous leaf-roasted chicken stalls.",
        ["nature"]),
    "ATTR_VN_91_BUNG_BINH_THIEN_LAKE": ("Xã Nhơn Hội, Huyện An Phú, An Giang", "Nhon Hoi Commune, An Phu District, An Giang",
        "Hồ nước ngọt lớn gần biên giới, nước trong quanh năm, đi xuồng ngắm cảnh.",
        "A large freshwater lake near the border with clear water all year, explored by boat.",
        ["nature"]),
    "ATTR_VN_91_30_4_PARK_CHAU_DOC_RIVER_JUNCTION": ("Đường Lê Lợi, Phường Châu Phú B, Châu Đốc", "Le Loi Street, Chau Phu B Ward, Chau Doc",
        "Công viên ven sông nhìn ra ngã ba sông Hậu và sông Châu Đốc, đẹp lúc hoàng hôn.",
        "A riverside park facing the junction of the Hau and Chau Doc rivers, best at sunset.",
        ["relaxation"]),
    "ATTR_VN_91_THANH_LONG_WATER_PARK_CAM_MOUNTAIN": ("Núi Cấm, Thị xã Tịnh Biên, An Giang", "Cam Mountain, Tinh Bien, An Giang",
        "Công viên nước trên núi Cấm với hồ bơi và cầu trượt.",
        "A water park on Cam Mountain with pools and slides.",
        ["relaxation"]),
    # ---------------- Quang Tri (incl. former Quang Binh) ----------------
    "OTM_VN_44_N4801183023": ("Xã Phúc Trạch, Huyện Bố Trạch, Quảng Trị", "Phuc Trach Commune, Bo Trach District, Quang Tri",
        "Vườn thực vật trong vùng Phong Nha có đường mòn xuyên rừng và thác Mơ.",
        "A botanic garden in the Phong Nha area with forest trails and Mo Waterfall.",
        ["nature", "sightseeing"]),
    "OTM_VN_44_N5538133321": ("Xã Cảnh Dương, Huyện Quảng Trạch, Quảng Trị", "Canh Duong Commune, Quang Trach District, Quang Tri",
        "Làng chài với những bức tường bích họa về đời sống biển.",
        "A fishing village whose walls are painted with scenes of life at sea.",
        ["sightseeing", "culture"]),
    "OTM_VN_44_N8250669293": ("Đèo Ngang, Huyện Quảng Trạch, Quảng Trị", "Ngang Pass, Quang Trach District, Quang Tri",
        "Con đèo nổi tiếng với cửa ải Hoành Sơn Quan, nhìn ra biển và dãy Hoành Sơn.",
        "The famous pass with the Hoanh Son gate, overlooking the sea and the Hoanh Son range.",
        ["sightseeing", "history"]),
    "OTM_VN_44_N5063396623": ("Xã Phúc Trạch, Huyện Bố Trạch, Quảng Trị", "Phuc Trach Commune, Bo Trach District, Quang Tri",
        "Tour chèo kayak trên sông Chày, tắm bùn trong Hang Tối và đu dây zipline.",
        "Kayaking on the Chay River, mud bathing in Dark Cave and a zipline.",
        ["sightseeing", "nature"]),
    "ATTR_VN_44_DONG_HOI_MARKET": ("Đường Quách Xuân Kỳ, Phường Hải Đình, Đồng Hới", "Quach Xuan Ky Street, Hai Dinh Ward, Dong Hoi",
        "Chợ lớn ven sông Nhật Lệ, nhiều hải sản tươi và món ăn sáng địa phương.",
        "A large market by the Nhat Le River with fresh seafood and local breakfasts.",
        ["sightseeing", "food"]),
    "OTM_VN_44_N4387487189": ("Xã Sơn Trạch, Huyện Bố Trạch, Quảng Trị", "Son Trach Commune, Bo Trach District, Quang Tri",
        "Suối nước trong giữa rừng nguyên sinh, đi kayak và tắm suối.",
        "A clear stream in primary forest for kayaking and swimming.",
        ["nature"]),
    "OTM_VN_44_N4409318889": ("Xã Tân Trạch, Huyện Bố Trạch, Quảng Trị", "Tan Trach Commune, Bo Trach District, Quang Tri",
        "Hang đá tưởng niệm tám thanh niên xung phong hy sinh năm 1972 trên đường 20 Quyết Thắng.",
        "A cave memorial to eight young volunteers killed in 1972 on Road 20.",
        ["culture", "history"]),
    "OTM_VN_44_N2495002567": ("Xã Quảng Đông, Huyện Quảng Trạch, Quảng Trị", "Quang Dong Commune, Quang Trach District, Quang Tri",
        "Nơi an nghỉ của Đại tướng Võ Nguyên Giáp, nhìn ra biển và đảo Yến.",
        "The resting place of General Vo Nguyen Giap, facing the sea and Yen Island.",
        ["culture", "history"]),
    "OTM_VN_44_Q20025373": ("Xã Quảng Thạch, Huyện Quảng Ninh, Quảng Trị", "Quang Thach Commune, Quang Ninh District, Quang Tri",
        "Ngôi chùa cổ hơn 700 năm bên sông Kiến Giang, được xây dựng lại sau chiến tranh.",
        "A pagoda over 700 years old by the Kien Giang River, rebuilt after the war.",
        ["culture"]),
    "OTM_VN_44_N8706712863": ("Đường Quang Trung, Phường Đồng Hải, Đồng Hới", "Quang Trung Street, Dong Hai Ward, Dong Hoi",
        "Cổng thành cổ thế kỷ 17 của lũy Thầy, biểu tượng của Đồng Hới.",
        "A 17th-century gate of the old defensive wall, a symbol of Dong Hoi.",
        ["culture", "history"]),
    "OTM_VN_44_N8716478190": ("Bờ sông Nhật Lệ, Phường Hải Đình, Đồng Hới", "Nhat Le riverbank, Hai Dinh Ward, Dong Hoi",
        "Tượng đài người mẹ chèo đò đưa bộ đội qua sông Nhật Lệ trong chiến tranh.",
        "A monument to the boatwoman who ferried soldiers across the Nhat Le River during the war.",
        ["culture", "history"]),
    "OTM_VN_44_W975348817": ("Quảng trường 3 tháng 2, Đồng Hới", "3 February Square, Dong Hoi",
        "Bảo tàng tỉnh về lịch sử, văn hóa và hệ thống hang động Quảng Bình.",
        "The provincial museum on Quang Binh's history, culture and caves.",
        ["culture"]),
    "OTM_VN_44_W343077412": ("Phường Đồng Phú, Đồng Hới", "Dong Phu Ward, Dong Hoi",
        "Tháp chuông còn lại của nhà thờ bị bom phá hủy năm 1965, chứng tích chiến tranh.",
        "The surviving bell tower of a church bombed in 1965, kept as a war relic.",
        ["culture", "history"]),
    "OTM_VN_44_N4323130591": ("Phường Đồng Hải, Đồng Hới", "Dong Hai Ward, Dong Hoi",
        "Thành cổ xây đầu thế kỷ 19, còn cổng thành và đoạn tường gạch.",
        "An early-19th-century citadel with its gate and brick walls remaining.",
        ["culture", "history"]),
    "ATTR_VN_44_GENERAL_VO_NGUYEN_GIAP_MEMORIAL_HOUSE": ("Xã Lộc Thủy, Huyện Lệ Thủy, Quảng Trị", "Loc Thuy Commune, Le Thuy District, Quang Tri",
        "Ngôi nhà nơi Đại tướng Võ Nguyên Giáp sinh ra và lớn lên, trưng bày kỷ vật gia đình.",
        "The house where General Vo Nguyen Giap was born and grew up, with family memorabilia.",
        ["culture", "history"]),
    "OTM_VN_44_N3093700681": ("Xã Sơn Trạch, Huyện Bố Trạch, Quảng Trị", "Son Trach Commune, Bo Trach District, Quang Tri",
        "Hang động có sông ngầm, đi thuyền trên sông Son vào lòng hang, di sản UNESCO.",
        "A river cave entered by boat along the Son River, in a UNESCO World Heritage park.",
        ["nature"]),
    "OTM_VN_44_N2733843565": ("Xã Sơn Trạch, Huyện Bố Trạch, Quảng Trị", "Son Trach Commune, Bo Trach District, Quang Tri",
        "Hang khô dài hơn 31 km với nhũ đá lớn, có lối đi gỗ dài khoảng 1 km.",
        "A dry cave over 31 km long with huge stalactites and a 1 km boardwalk.",
        ["nature"]),
    "OTM_VN_44_N3499399985": ("Xã Sơn Trạch, Huyện Bố Trạch, Quảng Trị", "Son Trach Commune, Bo Trach District, Quang Tri",
        "Hang khô nằm cạnh động Phong Nha, có nhũ đá ngân vang khi gõ.",
        "A dry cave next to Phong Nha Cave, with formations that ring when tapped.",
        ["nature"]),
    "ATTR_VN_44_QUANG_PHU_SAND_DUNES": ("Xã Quang Phú, Đồng Hới", "Quang Phu Commune, Dong Hoi",
        "Đồi cát trắng ven biển, trượt cát và ngắm bình minh.",
        "White coastal sand dunes for sandboarding and sunrise views.",
        ["nature"]),
    "OTM_VN_44_Q1320876": ("Xã Hải Trạch, Huyện Bố Trạch, Quảng Trị", "Hai Trach Commune, Bo Trach District, Quang Tri",
        "Bãi đá dưới chân núi Thần Đinh, sóng vỗ vào ghềnh đá.",
        "A rocky beach below Than Dinh Mountain where waves break on the boulders.",
        ["nature"]),
    "ATTR_VN_44_HAVA_VALLEY": ("Xã Sơn Trạch, Huyện Bố Trạch, Quảng Trị", "Son Trach Commune, Bo Trach District, Quang Tri",
        "Thung lũng suối xanh với các trò chơi mạo hiểm và cắm trại.",
        "A valley with a green stream, adventure games and camping.",
        ["nature"]),
    "OTM_VN_44_Q1960947": ("Phường Hải Thành, Đồng Hới", "Hai Thanh Ward, Dong Hoi",
        "Bãi biển chính của Đồng Hới, cát trắng mịn và nhiều quán hải sản.",
        "Dong Hoi's main beach, with fine white sand and seafood restaurants.",
        ["relaxation", "nature"]),
    "ATTR_VN_44_BAO_NINH_BEACH": ("Xã Bảo Ninh, Đồng Hới", "Bao Ninh Commune, Dong Hoi",
        "Bãi biển dài trên bán đảo Bảo Ninh, yên tĩnh, có nhiều khu nghỉ dưỡng.",
        "A long, quiet beach on the Bao Ninh peninsula lined with resorts.",
        ["relaxation"]),
    "ATTR_VN_44_OZO_PARK": ("Xã Sơn Trạch, Huyện Bố Trạch, Quảng Trị", "Son Trach Commune, Bo Trach District, Quang Tri",
        "Khu vui chơi sinh thái với zipline, tắm bùn và suối.",
        "An eco-park with ziplines, mud baths and stream swimming.",
        ["relaxation"]),
    "ATTR_VN_44_BANG_HOT_SPRING": ("Xã Kim Thủy, Huyện Lệ Thủy, Quảng Trị", "Kim Thuy Commune, Le Thuy District, Quang Tri",
        "Suối khoáng nóng tự nhiên trên 100°C, có khu tắm onsen.",
        "A natural hot spring over 100°C with onsen-style bathing.",
        ["relaxation"]),
}

# id -> description (vi); the English description is already on the record.
RESTAURANTS_VI = {
    "REST_VN_68_NHA_CHUNG_BANH_CAN": "Quán bánh căn lâu năm gần nhà thờ Con Gà, bánh nướng khuôn đất ăn với xíu mại và nước chấm.",
    "REST_VN_68_TAO_NGO_LAU_GA": "Quán lẩu gà lá é đặc sản Đà Lạt, nước dùng chua cay và lá é thơm.",
    "REST_VN_68_BA_HUNG_NEM_NUONG": "Quán nem nướng cuốn rau rừng và bánh tráng, nước chấm sệt đặc trưng.",
    "REST_VN_68_XIU_MAI_HOANG_DIEU": "Bánh mì chấm xíu mại nước sốt cà chua, món ăn sáng quen thuộc của Đà Lạt.",
    "REST_VN_68_LAU_BO_BA_TOA": "Quán lẩu bò trong nhà gỗ, đông khách vào buổi tối se lạnh.",
    "REST_VN_68_KEM_BO_THANH_THAO": "Quán kem bơ dằm với kem dừa, món tráng miệng nổi tiếng ở Đà Lạt.",
    "REST_VN_68_BANH_TRANG_DI_DINH": "Bánh tráng nướng trứng và hành phi, món ăn vặt đường phố Đà Lạt.",
    "REST_VN_68_MI_QUANG_1A_HAI_THUONG": "Mì Quảng tôm thịt với đậu phộng và bánh tráng mè.",
    "REST_VN_91_BUN_CA_CO_THANH": "Bún cá Châu Đốc nước lèo nghệ vàng, ăn kèm bông điên điển.",
    "REST_VN_91_BAY_BONG": "Nhà hàng gia đình với cá sông, canh chua và lẩu.",
    "REST_VN_91_MEKONG_CHAU_DOC": "Nhà hàng ven sông với món ăn miền Tây trong khuôn viên nhà cổ.",
    "REST_VN_91_LAU_MAM_CHAU_DOC": "Lẩu mắm nấu từ mắm Châu Đốc, ăn với nhiều loại rau đồng.",
    "REST_VN_91_GA_DOT_O_THUM": "Gà đốt lá chúc ở Ô Thum, món đặc sản vùng Bảy Núi.",
    "REST_VN_91_BANH_XEO_NUI_SAM": "Bánh xèo giòn kiểu miền Tây với rau rừng núi Sam.",
    "REST_VN_91_COM_TAM_LONG_XUYEN": "Cơm tấm Long Xuyên với sườn nướng và lạp xưởng.",
    "REST_VN_91_BUN_KEN_RACH_GIA": "Bún kèn nước cốt dừa và cá, món ăn sáng miền biển.",
    "REST_VN_44_BAMBOO_CAFE_PHONG_NHA": "Quán cà phê và nhà hàng cho du khách ở Phong Nha, món Việt và Âu.",
    "REST_VN_44_HEO_DEN_PHONG_NHA": "Thịt heo đen nướng, đặc sản vùng Phong Nha.",
    "REST_VN_44_CHAO_CANH_DONG_HOI": "Cháo canh cá lóc, món ăn sáng quen thuộc của người Quảng Bình.",
    "REST_VN_44_HAI_SAN_BAO_NINH": "Nhà hàng hải sản ven cửa sông Nhật Lệ.",
    "REST_VN_44_BANH_BOT_LOC_DONG_HOI": "Bánh bột lọc nhân tôm thịt, ăn với nước mắm ớt.",
    "REST_VN_44_BANH_CANH_DONG_HA": "Bánh canh sợi bột gạo, món ăn sáng ở Đông Hà.",
    "REST_VN_44_BANH_BOT_LOC_THANH_CO": "Bánh bột lọc gần Thành cổ Quảng Trị.",
    "REST_VN_44_HAI_SAN_CUA_TUNG": "Nhà hàng hải sản cạnh bãi biển Cửa Tùng.",
}
CUISINE_TAGS = ["food", "local"]

# id -> (propertyType, description (vi), descriptionEn, amenities)
HOTELS = {
    # Lam Dong
    "HOTEL_VN_68_SLEEP_BOX_DALAT": ("hostel", "Nhà nghỉ kiểu giường hộp giá rẻ ở trung tâm Đà Lạt, phù hợp khách đi một mình.",
        "Budget capsule-style hostel in central Da Lat, suited to solo travellers.", ["WiFi", "Shared lounge", "Luggage storage"]),
    "HOTEL_VN_68_KEN_S_HOUSE_BACKPACKERS": ("hostel", "Hostel cho khách balo gần hồ Xuân Hương, có bữa tối chung.",
        "Backpacker hostel near Xuan Huong Lake with family-style dinners.", ["WiFi", "Shared kitchen", "Tour desk"]),
    "HOTEL_VN_68_TAM_AN_HOTEL_DA_LAT": ("hotel", "Khách sạn nhỏ yên tĩnh, phòng sạch, gần chợ Đà Lạt.",
        "A small, quiet hotel with clean rooms near Da Lat Market.", ["WiFi", "Parking", "24-hour front desk"]),
    "HOTEL_VN_68_IRIS_DALAT_HOTEL": ("hotel", "Khách sạn tầm trung ở khu trung tâm, đi bộ ra hồ Xuân Hương.",
        "Mid-range hotel in the centre, within walking distance of Xuan Huong Lake.", ["WiFi", "Elevator", "Restaurant"]),
    "HOTEL_VN_68_BEST_WESTERN_DALAT_PLAZA_HOTEL": ("hotel", "Khách sạn chuỗi quốc tế ngay trung tâm, có nhà hàng và quầy bar.",
        "International chain hotel in the centre with a restaurant and bar.", ["WiFi", "Elevator", "Restaurant", "Bar"]),
    "HOTEL_VN_68_DU_PARC_HOTEL_DALAT": ("hotel", "Khách sạn cổ thời Pháp đối diện Dalat Palace, nội thất cổ điển.",
        "A French-era hotel opposite the Dalat Palace with classic interiors.", ["WiFi", "Elevator", "Restaurant"]),
    "HOTEL_VN_68_SAPHIR_DALAT_HOTEL": ("hotel", "Khách sạn bốn sao gần chợ, có hồ bơi trong nhà và spa.",
        "Four-star hotel near the market with an indoor pool and spa.", ["WiFi", "Indoor pool", "Spa", "Restaurant"]),
    "HOTEL_VN_68_SWISS_BELRESORT_TUYEN_LAM": ("resort", "Khu nghỉ dưỡng bên hồ Tuyền Lâm, cạnh sân golf và rừng thông.",
        "Resort by Tuyen Lam Lake next to a golf course and pine forest.", ["WiFi", "Pool", "Spa", "Restaurant", "Golf"]),
    "HOTEL_VN_68_DALAT_PALACE_HERITAGE_HOTEL": ("hotel", "Khách sạn di sản xây năm 1922, nhìn ra hồ Xuân Hương.",
        "A heritage hotel built in 1922 overlooking Xuan Huong Lake.", ["WiFi", "Restaurant", "Bar", "Garden"]),
    "HOTEL_VN_68_ANA_MANDARA_VILLAS_DALAT_RESORT_SPA": ("resort", "Quần thể biệt thự Pháp cổ trên đồi thông, có spa và hồ bơi.",
        "French colonial villas on a pine hill with a spa and heated pool.", ["WiFi", "Heated pool", "Spa", "Restaurant"]),
    # An Giang
    "HOTEL_VN_91_NHA_NGHI_THANH_MAI_CHAU_DOC": ("guesthouse", "Nhà nghỉ bình dân ở trung tâm Châu Đốc, gần chợ.",
        "Simple guesthouse in central Chau Doc, close to the market.", ["WiFi", "Air conditioning"]),
    "HOTEL_VN_91_CK": ("hotel", "Khách sạn nhỏ ven sông Hậu, gần công viên 30/4.",
        "Small hotel on the Hau River near 30/4 Park.", ["WiFi", "Elevator", "Air conditioning"]),
    "HOTEL_VN_91_PARIS": ("hotel", "Khách sạn tầm trung trên đường lên núi Sam.",
        "Mid-range hotel on the road to Sam Mountain.", ["WiFi", "Parking", "Restaurant"]),
    "HOTEL_VN_91_MURRAY_GUESTHOUSE_CHAU_DOC": ("guesthouse", "Nhà khách được khách nước ngoài ưa chuộng, có bữa sáng tự làm.",
        "A guesthouse popular with foreign visitors, with home-made breakfast.", ["WiFi", "Breakfast", "Bicycle rental"]),
    "HOTEL_VN_91_DONG_BAO": ("hotel", "Khách sạn ở trung tâm Châu Đốc, gần bến tàu đi làng bè.",
        "Central Chau Doc hotel near the boat pier for the floating village.", ["WiFi", "Elevator", "Restaurant"]),
    "HOTEL_VN_91_CHAU_PHO": ("hotel", "Khách sạn ba sao có hồ bơi và nhà hàng.",
        "Three-star hotel with a pool and restaurant.", ["WiFi", "Pool", "Restaurant"]),
    "HOTEL_VN_91_VICTORIA_NUI_SAM_LODGE_HANG_TIEU_CHUAN": ("resort", "Khu nghỉ trên sườn núi Sam, nhìn ra đồng lúa và biên giới.",
        "Lodge on the slope of Sam Mountain overlooking rice fields and the border.", ["WiFi", "Pool", "Restaurant"]),
    "HOTEL_VN_91_VICTORIA": ("hotel", "Khách sạn kiểu Pháp ở ngã ba sông, có hồ bơi và tàu riêng.",
        "French-style hotel at the river junction with a pool and its own boats.", ["WiFi", "Pool", "Spa", "Restaurant", "Boat tours"]),
    "HOTEL_VN_91_MEKONG_RIVER_VIEW_HOTEL_CHAU_DOC": ("hotel", "Khách sạn ven sông với phòng nhìn ra sông Hậu.",
        "Riverside hotel with rooms facing the Hau River.", ["WiFi", "Elevator", "Restaurant"]),
    "HOTEL_VN_91_MERPERLE_NUI_SAM_RESORT": ("resort", "Khu nghỉ dưỡng dưới chân núi Sam, có hồ bơi và vườn.",
        "Resort at the foot of Sam Mountain with a pool and gardens.", ["WiFi", "Pool", "Restaurant", "Garden"]),
    # Quang Tri
    "HOTEL_VN_44_EASY_TIGER_HOSTEL_PHONG_NHA": ("hostel", "Hostel nổi tiếng ở Phong Nha, có quầy tour và hồ bơi.",
        "Well-known Phong Nha hostel with a tour desk and pool.", ["WiFi", "Pool", "Bar", "Tour desk"]),
    "HOTEL_VN_44_CENTRAL_BACKPACKERS_HOSTEL_PHONG_NHA": ("hostel", "Hostel giá rẻ ở trung tâm thị trấn Phong Nha.",
        "Budget hostel in the centre of Phong Nha town.", ["WiFi", "Bar", "Bicycle rental"]),
    "HOTEL_VN_44_NAM_ANH_HOTEL_DONG_HOI": ("hotel", "Khách sạn bình dân ở trung tâm Đồng Hới.",
        "Simple hotel in central Dong Hoi.", ["WiFi", "Air conditioning"]),
    "HOTEL_VN_44_PHONG_NHA_FARMSTAY": ("farmstay", "Farmstay giữa đồng lúa gần Phong Nha, có hồ bơi.",
        "Farmstay among rice fields near Phong Nha, with a pool.", ["WiFi", "Pool", "Restaurant", "Tour desk"]),
    "HOTEL_VN_44_MUONG_THANH_HOLIDAY_QUANG_BINH": ("hotel", "Khách sạn ven biển Nhật Lệ, có hồ bơi.",
        "Hotel on Nhat Le Beach with a pool.", ["WiFi", "Pool", "Restaurant", "Elevator"]),
    "HOTEL_VN_44_SAI_GON_QUANG_BINH_HOTEL": ("hotel", "Khách sạn bên sông Nhật Lệ, gần trung tâm Đồng Hới.",
        "Hotel on the Nhat Le River near central Dong Hoi.", ["WiFi", "Pool", "Restaurant", "Elevator"]),
    "HOTEL_VN_44_VICTORY_ROAD_VILLAS_PHONG_NHA": ("villa", "Biệt thự nhỏ ven sông Son, nhìn ra núi đá vôi.",
        "Small villas by the Son River with limestone mountain views.", ["WiFi", "Pool", "Restaurant"]),
    "HOTEL_VN_44_CHAY_LAP_FARMSTAY": ("farmstay", "Farmstay ven sông Chày, gần các tour hang động.",
        "Farmstay by the Chay River, close to cave tours.", ["WiFi", "Pool", "Restaurant", "Kayak"]),
    "HOTEL_VN_44_MELIA_VINPEARL_QUANG_BINH": ("hotel", "Khách sạn năm sao cao tầng bên sông Nhật Lệ.",
        "Five-star high-rise hotel by the Nhat Le River.", ["WiFi", "Pool", "Spa", "Restaurant", "Gym"]),
    "HOTEL_VN_44_GOLD_COAST_HOTEL_RESORT_SPA": ("resort", "Khu nghỉ dưỡng ven biển Bảo Ninh, có hồ bơi và spa.",
        "Beach resort on Bao Ninh with a pool and spa.", ["WiFi", "Pool", "Spa", "Restaurant", "Beach access"]),
}


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _write(path, rows):
    text = json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    path.write_bytes(text.replace("\n", "\r\n").encode("utf-8"))


def _maps(name, address):
    return "https://www.google.com/maps/search/?api=1&query=" + quote(f"{name} {address}".strip())


ALT = {"signature_dish": "Signature dish served at {}", "area": "Area around {}", "place": "{}"}


def _photos(place_id, name, manifest, credits):
    out = []
    for url in manifest.get(place_id, []):
        credit = credits.get(url, {})
        web = credit.get("sourceType") == "web"
        out.append({"url": url, "alt": ALT[credit.get("subject", "place")].format(name), "subject": credit.get("subject", "place"),
                    "sourceUrl": credit.get("page"), "sourceType": credit.get("sourceType", "wikimedia_commons"),
                    "authorName": credit.get("author"), "license": credit.get("license"),
                    "credit": credit.get("publisher") if web else credit.get("author"),
                    "verificationStatus": "reviewed"})
    return out


def _credits():
    """url -> {page, author, license, subject} from the Commons sources.json files under public/images."""
    found = {}
    for path in PUBLIC.glob("images/*/sources.json"):
        data = _read(path)
        if not isinstance(data, dict):
            continue
        for place in data.get("images", []):
            for row in place.get("files", []) if isinstance(place, dict) else []:
                if not isinstance(row, dict):
                    continue
                found[f"/images/{path.parent.name}/{row['file']}"] = {
                    "page": row.get("sourceUrl"), "author": row.get("authorName"),
                    "license": row.get("license"), "subject": row.get("subject", "place"),
                    "sourceType": row.get("sourceType", "wikimedia_commons"), "publisher": row.get("publisher")}
    return found


def _sources(record, extra):
    urls = []
    for url in [record.get("sourceUrl"), record.get("priceSourceUrl"), *(record.get("introSources") or []), *extra]:
        if isinstance(url, str) and url.startswith("http") and url not in urls:
            urls.append(url)
    return [{"url": u, "publisher": _publisher(u)} for u in urls]


def _publisher(url):
    host = url.split("/")[2].removeprefix("www.")
    return {"google.com": "Google Maps", "commons.wikimedia.org": "Wikimedia Commons",
            "booking.com": "Booking.com", "opentripmap.com": "OpenTripMap"}.get(host, host)


def enrich(folder, manifest, credits):
    counts = {"attractions": 0, "dining": 0, "hotels": 0}
    for path in sorted((DATA / folder / "attractions").glob("*.json")):
        rows = _read(path)
        for row in rows:
            if row["id"] not in ATTRACTIONS:
                continue
            address, address_en, desc_vi, desc_en, tags = ATTRACTIONS[row["id"]]
            row["address"], row["addressEn"] = row.get("address") or address, address_en
            row["description"], row["descriptionEn"], row["descriptionVi"] = desc_en, desc_en, desc_vi
            row["intro"], row["introEvidence"] = desc_en, "team_written_summary"
            row["descriptionProvenance"], row["descriptionReviewStatus"] = PROVENANCE, "team_reviewed"
            row["interestTags"] = tags
            row["interestTagProvenance"] = {"method": "team_assigned", "assignedOn": WRITTEN_ON}
            row["googlemapid"] = row.get("googlemapid") or _maps(row["name"], address)
            row["priceDisplay"] = "Free" if row["priceVnd"] == 0 else f'{round(row["priceVnd"]):,} VND per person'
            row["openingHoursEn"] = row.get("openingHours")
            row["images"] = _photos(row["id"], row.get("nameEn") or row["name"], manifest, credits)
            row["sources"] = _sources(row, [row["googlemapid"], *(i["sourceUrl"] for i in row["images"] if i["sourceUrl"])])
            row["preferredSourceUrl"] = row.get("sourceUrl") or row["googlemapid"]
            counts["attractions"] += 1
        _write(path, rows)
    path = DATA / folder / "restaurants.json"
    rows = _read(path)
    for row in rows:
        if row["id"] not in RESTAURANTS_VI:
            continue
        english = DESCRIPTION_EN.get(row["id"]) or row.get("descriptionEn") or row["description"]
        row["description"], row["descriptionEn"], row["descriptionVi"] = english, english, RESTAURANTS_VI[row["id"]]
        row["addressEn"] = row["address"]
        row["googlemapid"] = _maps(row["nameVi"], row["address"])
        row["priceDisplay"] = f'About {round(row["avgPricePerPersonVnd"]):,} VND per person'
        row["priceDisplayEn"] = row["priceDisplay"]
        row["openingHoursEn"] = row["openingHours"]
        row["interestTags"] = CUISINE_TAGS
        row["descriptionProvenance"], row["descriptionReviewStatus"] = PROVENANCE, "team_reviewed"
        row["images"] = _photos(row["id"], row.get("nameEn") or row["name"], manifest, credits)
        row["sources"] = _sources(row, [row["googlemapid"], *(i["sourceUrl"] for i in row["images"] if i["sourceUrl"])])
        row["preferredSourceUrl"] = row["googlemapid"]
        counts["dining"] += 1
    _write(path, rows)
    path = DATA / folder / "accomodation.json"
    rows = _read(path)
    for row in rows:
        if row["id"] not in HOTELS:
            continue
        kind, desc_vi, desc_en, amenities = HOTELS[row["id"]]
        row["propertyType"] = row.get("propertyType") or kind
        row["description"], row["descriptionEn"], row["descriptionVi"] = desc_en, desc_en, desc_vi
        row["descriptionProvenance"], row["descriptionReviewStatus"] = PROVENANCE, "team_reviewed"
        row["addressEn"] = row["address"]
        row["amenities"] = amenities
        row["checkInFrom"], row["checkOutBy"] = row.get("checkInFrom") or "14:00", row.get("checkOutBy") or "12:00"
        row["bookingUrl"] = "https://www.booking.com/searchresults.html?ss=" + quote_plus(f'{row["name"]} {row.get("cityEn") or row.get("city")}')
        row["googlemapid"] = row.get("googlemapid") or _maps(row["name"], row["address"])
        row["priceScope"] = "perRoomNight"
        row["images"] = _photos(row["id"], row.get("nameEn") or row["name"], manifest, credits)
        row["sources"] = _sources(row, [row["googlemapid"], row["bookingUrl"], *(i["sourceUrl"] for i in row["images"] if i["sourceUrl"])])
        row["preferredSourceUrl"] = row["bookingUrl"]
        counts["hotels"] += 1
    _write(path, rows)
    return counts



# ---- English pass: the project shows English only, like the Hue data. ----
DESCRIPTION_EN = {
    "REST_VN_68_NHA_CHUNG_BANH_CAN": "Long-running banh can stall near the Rooster Church. Clay-mould rice cakes with quail egg, served with meatballs and dipping sauce.",
    "REST_VN_68_TAO_NGO_LAU_GA": "Chicken hotpot with e leaves, a Da Lat speciality with a sour and spicy broth.",
    "REST_VN_91_LAU_MAM_CHAU_DOC": "Hotpot made with Chau Doc fermented fish, served with many kinds of field greens.",
}
ROOM_TYPES = {"Hạng tiêu chuẩn": "Standard", "Hạng Deluxe/Suite": "Deluxe/Suite", "Phòng Suite": "Suite",
              "Phòng Executive Suite": "Executive Suite", "Hạng Deluxe/Bungalow": "Deluxe/Bungalow",
              "Hạng Deluxe River View/Suite": "Deluxe River View/Suite", "Hạng Villa/Family Suite": "Villa/Family Suite"}
CITIES = {"Lâm Đồng": "Lam Dong", "An Giang": "An Giang", "Quảng Trị": "Quang Tri"}
NAME_PREFIX = [("Khách sạn ", "Hotel"), ("Nhà nghỉ ", "Guesthouse"), ("Homestay ", "Homestay")]
ADDRESS_PREFIX = [("Thành phố ", "City"), ("TP. ", "City"), ("TP ", "City"), ("Thị xã ", "Town"), ("Thị trấn ", "Town"),
                  ("Phường ", "Ward"), ("Xã ", "Commune"), ("Huyện ", "District"), ("Quận ", "District"),
                  ("Tỉnh ", "Province"), ("Đường ", "Street"), ("Khu phố ", "Quarter"), ("Ấp ", "Hamlet"),
                  ("Thôn ", "Village"), ("Bản ", "Village"), ("Quốc lộ ", "National Road"), ("QL", "National Road"),
                  ("Phân khu chức năng ", "Functional Zone"), ("KDL ", "Tourist Area"), ("Khu du lịch ", "Tourist Area"),
                  ("Chợ ", "Market"), ("Núi ", "Mountain"), ("Hồ ", "Lake")]
TEXT = [("Miễn phí", "free"), ("°C", " degrees C"), ("“", '"'), ("”", '"'), ("’", "'"), ("–", "-"), ("—", "-")]
NON_ASCII = re.compile(r"[^\x00-\x7f]")


def _ascii(text):
    for old, new in TEXT:
        text = text.replace(old, new)
    text = text.replace("đ", "d").replace("Đ", "D")
    return "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c))


def _en_name(name):
    for prefix, kind in NAME_PREFIX:
        if name.startswith(prefix) and kind != "Homestay":
            return _ascii(f"{name[len(prefix):]} {kind}") if kind == "Guesthouse" else _ascii(_hotel(name[len(prefix):]))
    return _ascii(name)


def _hotel(rest):
    # "Hong Duc Chau Doc" -> "Hong Duc Hotel Chau Doc" when the town is at the end.
    for town in ("Châu Đốc", "Núi Sam", "An Giang", "Long Xuyên"):
        if rest.endswith(" " + town):
            return f"{rest[: -len(town) - 1]} Hotel {town}"
    return f"{rest} Hotel"


def _en_part(part):
    part = part.strip()
    for prefix, kind in ADDRESS_PREFIX:
        if part.startswith(prefix):
            rest = part[len(prefix):].strip()
            if kind in ("Ward", "District") and rest.isdigit():
                return f"{kind} {rest}"
            if kind == "National Road":
                return f"{kind} {rest}"
            return f"{rest} {kind}"
    return part


ADDRESS_FIXES = [(r"\bDuong So (\d+)", r"Street No. \1"), (r"\bDuong (\d+ Thang \d+|\d+/\d+)", r"\1 Street"),
                 (r"\bKDC ([^,]+)", r"\1 Residential Area"), (r"\bKhom (\d+)", r"Quarter \1")]


def _en_address(address):
    text = _ascii(", ".join(_en_part(p) for p in address.split(",")))
    for pattern, repl in ADDRESS_FIXES:
        text = re.sub(pattern, repl, text)
    return text


def _english(row):
    name = row.get("name") or ""
    if NON_ASCII.search(name) or NON_ASCII.search(row.get("nameEn") or ""):
        row["nameVi"] = row.get("nameVi") or name
        english = row.get("nameEn") if row.get("nameEn") and not NON_ASCII.search(row["nameEn"]) else _en_name(name)
        row["name"] = row["nameEn"] = english
    address = row.get("address")
    if isinstance(address, str) and NON_ASCII.search(address):
        row["addressVi"] = row.get("addressVi") or address
        en = row.get("addressEn")
        row["address"] = row["addressEn"] = en if en and not NON_ASCII.search(en) else _en_address(address)
    elif isinstance(row.get("addressEn"), str) and NON_ASCII.search(row["addressEn"]):
        row["addressEn"] = _en_address(row["addressEn"])
    if isinstance(row.get("roomType"), str) and row["roomType"] in ROOM_TYPES:
        row["roomTypeVi"], row["roomType"] = row["roomType"], ROOM_TYPES[row["roomType"]]
    for key in ("city", "cityEn"):
        if row.get(key) in CITIES:
            row[key] = CITIES[row[key]]
    desc = row.get("description")
    if isinstance(desc, str) and NON_ASCII.search(desc):
        english = DESCRIPTION_EN.get(row["id"]) or row.get("descriptionEn")
        if english and not NON_ASCII.search(_ascii(english)) and english != desc:
            row["descriptionVi"] = row.get("descriptionVi") or desc
            row["description"] = english
    if row["id"] in DESCRIPTION_EN:
        row["description"] = row["descriptionEn"] = DESCRIPTION_EN[row["id"]]
    for key, value in list(row.items()):
        if isinstance(value, str) and NON_ASCII.search(value) and not key.endswith("Vi") and "http" not in value:
            row[key] = _ascii(value)


def english_pass(folder):
    left = []
    for path in [*sorted((DATA / folder / "attractions").glob("*.json")), DATA / folder / "restaurants.json",
                 DATA / folder / "accomodation.json", DATA / folder / "transport.json"]:
        if not path.exists():
            continue
        rows = _read(path)
        for row in rows:
            if isinstance(row, dict):
                _english(row)
                left += [(row["id"], k) for k, v in row.items()
                         if isinstance(v, str) and NON_ASCII.search(v) and not k.endswith("Vi") and "http" not in v]
        _write(path, rows)
    return left

def main():
    manifest = _read(MANIFEST)
    credits = _credits()
    for folder in FOLDERS:
        print(folder, enrich(folder, manifest, credits), "non-English left:", english_pass(folder))
    missing = set(ATTRACTIONS) | set(RESTAURANTS_VI) | set(HOTELS)
    for folder in FOLDERS:
        for path in [*(DATA / folder / "attractions").glob("*.json"), DATA / folder / "restaurants.json",
                     DATA / folder / "accomodation.json"]:
            missing -= {row["id"] for row in _read(path)}
    if missing:
        print("not found:", sorted(missing))


if __name__ == "__main__":
    main()
