# Wireframes TPVA-27

Figma: [www.figma.com/design/SJh6yYx4ykw60Po0Z2w0LM/TPVA---Travel-Planning-Wireframes?node-id=0-1&amp;t=s7ojNt2oeKLhi1uw-1](https://www.figma.com/design/SJh6yYx4ykw60Po0Z2w0LM/TPVA---Travel-Planning-Wireframes?node-id=0-1&t=s7ojNt2oeKLhi1uw-1)

| Frame Figma | Route         | Trang            |
| ----------- | ------------- | ---------------- |
| Input       | `/`           | HomePage         |
| Selection   | `/results`    | ResultsPage      |
| Result      | `/selected`   | SelectedPlanPage |
| —           | `/welcome`    | WelcomePage      |
| —           | `/my-trips`   | MyTripsPage      |
| —           | `/signin`     | SignInPage       |

Ba route cuối chưa có frame Figma; giao diện lấy theo code trong `frontend/src/pages/`.

- `/welcome`: trang giới thiệu. Nút chính tiếp tục chuyến đang làm dở hoặc bắt đầu chuyến mới.
- `/my-trips`: danh sách chuyến đã lưu (trong trình duyệt, hoặc trên server khi đã đăng nhập Google).
- `/signin`: đăng nhập Google, xong thì quay lại trang trước đó.

Route chuyển hướng: `/result` → `/results`; `/describe`, `/describe/*` và route lạ → `/`.
Danh sách route nằm ở `frontend/src/App.jsx`.

Shell chung: Navbar (đầu trang) + nội dung + footer.
