# WebGIS cảnh báo lũ bùn đá theo khe suối, thành phố Đà Nẵng

Sản phẩm nghiên cứu thử nghiệm của luận án (NCS Vũ Văn Kiên, chuyên đề 3). Không thay bản tin dự báo, cảnh báo chính thức.

Kho này tự chạy bằng GitHub Actions: mỗi giờ lấy mưa, tính cấp cảnh báo cho 9.238 khe suối, cập nhật trang bản đồ (GitHub Pages) và gửi tin Zalo khi có khe đạt mức gửi.

## Cấu trúc

- `docs/`: trang bản đồ. `index.html` (giao diện và phép tính), `base.json` (khe suối, trạm, xã phường), `ids.png` (lưới mã khe), `events.json` (các ngày tái hiện), `rain.json` (mưa mới nhất, do Actions ghi), `status.json` (kết quả lần chạy gần nhất).
- `scripts/update.py`: lấy mưa, tính cấp cảnh báo, soạn tin.
- `scripts/send_zalo.py`: gửi tin qua Zalo Bot Platform.
- `.github/workflows/canhbao.yml`: lịch chạy. `.github/workflows/zalo_chat_id.yml`: lấy mã người nhận.

## Nguồn mưa (theo thứ tự ưu tiên)

1. Mưa trạm: tệp `docs/gauges_latest.json` dạng `{"date":"2026-11-25","time":"19:00","gauges":{"<mã trạm>":[R24, A15]}}`, chỉ dùng khi chưa quá 6 giờ. Hiện chưa có bước tự lấy mưa trạm vrain; tệp này phải do người hoặc công cụ khác ghi vào.
2. GSMaP v8 hiệu chỉnh trạm trên Google Earth Engine, nhân hệ số theo cao độ. Chỉ chạy khi có secret `EE_SERVICE_ACCOUNT_KEY`. Đoạn mã này chưa được chạy thử.
3. Open-Meteo (mô hình thời tiết, không cần khóa). Đây là nguồn mặc định khi chưa cấu hình gì. Số liệu là kết quả mô hình, chưa được kiểm định với trạm trong chuyên đề; không nhân hệ số hiệu chỉnh.

## Mưa trạm thời đoạn 3 giờ

Mưa trạm là nguồn ưu tiên số một. Số liệu lấy từ hệ thống vrain (86 trạm trên địa bàn thành phố), thời đoạn 3 giờ, các mốc 01, 04, 07, 10, 13, 16, 19 và 22 giờ.

Cách nạp: đặt tệp vào thư mục `mua_tram/` rồi đẩy lên nhánh `main`. Quy trình `canhbao.yml` tự chạy `scripts/nap_mua_tram.py`, cập nhật `docs/st3h.json` (chuỗi 3 giờ), `docs/hist.json` (mưa ngày mốc 19 giờ), `docs/gauges_latest.json` (mưa 24 giờ và mưa 15 ngày trước tại thời đoạn mới nhất), sau đó tính lại cấp cảnh báo. Tệp nạp nhiều lần không gây trùng số liệu. Hai dạng tệp được nhận:

- `*.xlsx`: tệp "Lượng mưa chi tiết" tải từ vrain với tần suất 3 giờ.
- `*.json`: `{"ids":[mã trạm], "names":[tên trạm], "rows":[["2026-11-29T19:00:00",[mm, ...]], ...]}`.

Dịch vụ số liệu của vrain chỉ trả kết quả cho phiên đã đăng nhập, nên máy chủ GitHub không tự gọi được. Kho này không lưu tài khoản hay khóa của vrain. Khi `gauges_latest.json` cũ hơn 6 giờ (đổi bằng biến `GAUGE_MAX_AGE_H`), trang tự chuyển sang mưa vệ tinh và ghi rõ nguồn đang dùng.

Lưu ý quyền dữ liệu: số liệu trạm thuộc đơn vị quản lý mạng lưới đo. Nếu để kho ở chế độ công khai thì chuỗi mưa trạm cũng công khai theo.

## Mã Earth Engine App

`gee/GEE_App_CanhBao_LBD_DaNang.js` dùng cùng ngưỡng với trang (ba điều kiện: mưa 60 ngày ≥ 1.400 mm; R24 + 0,5 × A15 ≥ 515 mm với khe suối cấp nguy cơ 4, 5 hoặc ≥ 620 mm với cấp 1 đến 3; R24 ≥ 170 mm). Mưa vệ tinh GSMaP được ứng dụng tự lấy mỗi lần mở. Mưa trạm nằm trong khối `TRAM` ở đầu tệp; `nap_mua_tram.py` thay khối này mỗi lần chạy và ghi thêm bản rời ở `gee/tram_moi_nhat.js`. Earth Engine App không tự đọc tệp từ GitHub, nên sau mỗi lần cập nhật cần dán lại mã vào Code Editor và bấm cập nhật ứng dụng.

## Dự báo 5 ngày và dữ liệu mở

- Mỗi lần chạy, `update.py` lấy mưa giờ của Open-Meteo (17 ngày trước, 6 ngày tới) và ghi `docs/forecast.json` cho hôm nay và 4 ngày tới. Trang dùng tệp này cho bảng "Dự báo cấp cảnh báo 5 ngày theo xã, phường". Mưa mô hình chưa được kiểm định với trạm.
- `docs/data/canhbao.geojson`: các khe từ cấp 2 trở lên của lần chạy gần nhất.
- `docs/data/lich_su.csv`: mỗi lần chạy thêm một dòng (dùng để tính tỷ lệ cảnh báo về sau).
- `docs/data/cap.xml`: bản tin theo chuẩn CAP 1.2, trạng thái `Test` vì đây là sản phẩm nghiên cứu.
- `docs/zone.png`: vùng ảnh hưởng dự báo ở hạ lưu cửa khe; `docs/layers.json`: vị trí lũ bùn đá kiểm định và sạt lở huấn luyện.

## Mưa vệ tinh theo ngày (quá khứ và hiện tại)

- `docs/sat/<năm>.json` lưu tổng mưa GSMaP 24 giờ kết thúc 19:00 của từng ngày trên lưới 0,1°. Ô "Xem ngày trong quá khứ" của trang đọc các tệp này.
- Kho có sẵn toàn bộ các ngày từ 01/09/2020 đến 17/11/2026, lấy từ GEE ngày 25/11/2026.
- Ngày 25/11/2026, GSMaP trên GEE chậm khoảng 7 ngày, IMERG V07 chậm khoảng 27 giờ. Khi GSMaP chậm quá 36 giờ, `update.py` chuyển sang IMERG nhân hệ số 1,22.
- Lấy các ngày còn lại: chạy workflow "Lấy mưa vệ tinh quá khứ" (nhập ngày bắt đầu và kết thúc). Cần secret `EE_SERVICE_ACCOUNT_KEY`.
- Khi đã có secret này, mỗi lần chạy hằng giờ cũng tự bổ sung các ngày mới vào `docs/sat`.
- Tạo khóa: Google Cloud Console > IAM > Service Accounts > tạo tài khoản trong dự án Earth Engine, cấp vai trò Earth Engine Resource Viewer, đăng ký tài khoản đó dùng Earth Engine, tạo khóa JSON và dán toàn bộ nội dung vào secret. Không gửi khóa cho ai.

## Cài đặt

1. Tạo kho mới trên GitHub và tải toàn bộ thư mục này lên nhánh `main`. Trang GitHub Pages miễn phí yêu cầu kho công khai.
2. Settings > Pages: Source = Deploy from a branch, Branch = `main`, thư mục `/docs`.
3. Settings > Actions > General > Workflow permissions: chọn Read and write permissions.
4. Settings > Secrets and variables > Actions, thẻ Variables:
   - `MAP_URL`: địa chỉ trang Pages (ví dụ `https://<tài khoản>.github.io/<tên kho>/`).
   - `ALERT_MIN_LEVEL`: cấp cảnh báo thấp nhất thì gửi Zalo (mặc định 3).
   - `A15_THRESHOLD`: để trống thì dùng ngưỡng mưa lũ bùn đá (ba điều kiện: mưa 60 ngày ≥ 1.400 mm; R24 + 0,5 × A15 ≥ 515 mm với khe suối cấp nguy cơ 4, 5 hoặc ≥ 620 mm với cấp 1 đến 3; R24 ≥ 170 mm); đặt 0, 500 hoặc 700 để dùng cấp mưa theo Quyết định 18/2021.
   - `EE_PROJECT`: mã dự án Earth Engine (nếu dùng GEE).
5. Zalo (tự làm, không đưa mã cho người khác):
   - Tạo bot tại Zalo Bot Platform, lấy Bot Token, thêm vào thẻ Secrets với tên `ZALO_BOT_TOKEN`.
   - Dùng Zalo nhắn một câu bất kỳ cho bot, rồi vào Actions chạy workflow "Lấy chat_id Zalo"; mã hiện trong nhật ký.
   - Thêm secret `ZALO_CHAT_ID` (nhiều mã cách nhau bằng dấu phẩy).
6. Muốn duyệt tay trước khi gửi: Settings > Environments > tạo môi trường `zalo` > bật Required reviewers và chọn chính mình. Khi đó mỗi lần gửi sẽ chờ bạn bấm Approve.
7. Actions > "Cập nhật cảnh báo lũ bùn đá" > Run workflow để chạy thử.

## Quy tắc gửi tin

Tin chỉ gửi khi cấp cảnh báo cao nhất đạt `ALERT_MIN_LEVEL` và số khe ở cấp 3, cấp 4 đã thay đổi so với lần gửi trước trong ngày. Tin dài hơn 2.000 ký tự được rút gọn.

## Giới hạn

- Lịch của GitHub Actions có thể trễ vài phút đến hàng chục phút và tự tắt nếu kho không có hoạt động trong 60 ngày.
- Chưa xác nhận được bot Zalo có gửi vào nhóm hay không; cách chắc chắn là gửi tới từng người đã nhắn cho bot.
- Bản đồ nguy cơ kiểm định với 20 vị trí lũ bùn đá (AUC 0,83; khoảng tin cậy 95 %: 0,72 – 0,92). Hai trong năm sự kiện gần đây xảy ra ở khe cấp nguy cơ thấp.
