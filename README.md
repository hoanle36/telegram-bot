# Telegram Daily News Bot

Bot tự động tổng hợp **tin trong nước** (VnExpress, Tuổi Trẻ) và **tin thế giới** (VnExpress, Tuổi Trẻ, BBC World) rồi gửi qua Telegram lúc **8:00 sáng hàng ngày** (giờ Việt Nam, UTC+7) bằng **GitHub Actions** — miễn phí 100%, không cần bật máy tính.

---

## Bước 1: Tạo Bot Telegram và lấy `TELEGRAM_BOT_TOKEN`

1. Mở Telegram, tìm `@BotFather` (có tích xanh).
2. Nhắn `/newbot`.
3. Đặt tên hiển thị cho bot (ví dụ: `Tin Tức Sáng`).
4. Đặt username cho bot, kết thúc bằng `bot` (ví dụ: `tin_tuc_sang_123_bot`).
5. `@BotFather` sẽ trả về một đoạn token dạng `123456789:ABCdefGHIjklMNO...`. Lưu lại làm **`TELEGRAM_BOT_TOKEN`**.
6. **Quan trọng:** Bấm vào link bot của bạn (hoặc tìm username bot vừa tạo) và bấm **Start** (`/start`) để bot được phép nhắn tin cho bạn.

## Bước 2: Lấy `TELEGRAM_CHAT_ID`

1. Trên Telegram, tìm `@userinfobot` (hoặc `@RawDataBot`).
2. Nhắn `/start` — bot sẽ trả về dòng `Id: 123456789`. Số đó chính là **`TELEGRAM_CHAT_ID`**.

*(Nếu muốn bot gửi vào một **Group**, hãy thêm bot vào Group, nhắn một tin bất kỳ trong Group, rồi mở trình duyệt truy cập `https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/getUpdates` để xem `"chat":{"id":-100...}`.)*

## Bước 3: Đẩy code lên GitHub và cài Secrets

1. Tạo một repository mới trên GitHub (có thể chọn **Private**).
2. Đẩy toàn bộ thư mục `telegram-daily-news-bot` lên repo đó (bao gồm cả thư mục ẩn `.github/workflows/`).
3. Trên GitHub, vào repo vừa tạo → **Settings** → **Secrets and variables** → **Actions** → **New repository secret**.
4. Thêm lần lượt các secret:
   - Name: `TELEGRAM_BOT_TOKEN` → Value: token ở Bước 1
   - Name: `TELEGRAM_CHAT_ID` → Value: ID ở Bước 2
   - Name: `GEMINI_API_KEY` *(tùy chọn, khuyên dùng để AI tóm tắt & dịch tin tiếng Anh)* → lấy miễn phí tại [Google AI Studio](https://aistudio.google.com/apikey)

> Nếu bạn không thêm `GEMINI_API_KEY`, bot vẫn hoạt động bình thường và gửi tiêu đề + mô tả ngắn trực tiếp từ RSS.

## Bước 4: Chạy thử ngay

1. Vào tab **Actions** trên GitHub.
2. Chọn workflow **Daily Telegram News** ở cột bên trái.
3. Bấm **Run workflow** → **Run workflow**.
4. Sau khoảng 15–30 giây, kiểm tra Telegram để nhận bản tin đầu tiên!

> **Lưu ý về giờ chạy của GitHub Actions:** Cron `0 1 * * *` chạy vào 01:00 UTC (tức **08:00 sáng giờ Việt Nam**). GitHub Actions miễn phí đôi khi có thể trễ vài phút vào giờ cao điểm.

---

## Chạy thử trên máy cá nhân (tùy chọn)

```bash
pip install -r requirements.txt

# Xem trước bản tin không gửi lên Telegram
python bot.py --dry-run

# Gửi thật lên Telegram (PowerShell)
$env:TELEGRAM_BOT_TOKEN="your_token"
$env:TELEGRAM_CHAT_ID="your_chat_id"
python bot.py
```

## Tùy chỉnh nguồn tin & số lượng tin

Mở file `bot.py` và chỉnh các biến ở đầu file:
- `DOMESTIC_FEEDS`: danh sách RSS tin trong nước
- `WORLD_FEEDS`: danh sách RSS tin thế giới
- `ITEMS_PER_SECTION`: số tin mỗi mục (mặc định `5`)
- `SUMMARY_MAX_LEN`: độ dài tối đa phần tóm tắt (mặc định `140` ký tự)
