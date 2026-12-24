# Nhãn để thử quét (dữ liệu mô phỏng)

10 sản phẩm **không có trong danh mục**, dùng để thử "Quét nhãn bao bì (OCR)" và các ca trong `../documents/TEST_CASES.md`.

- `products.json`: nguồn dữ liệu, sửa ở đây rồi chạy `.venv\Scripts\python -m scripts.make_ocr_labels`.
- `qXX_front.png`, `qXX_ingredients.png`, `qXX_combined.png`: mặt trước, mặt thành phần, nhãn gộp; 8 thiết kế khác nhau; mã EAN-13 dải 2xx quét được.
- `qXX_combined_tilted.jpg`, `_blurred.jpg`, `_dim.jpg`: bản nghiêng, mờ, tối.
- `expected.json`: giá trị đúng của từng ô trong form.

## Đo

```powershell
.venv\Scripts\python -m scripts.eval_label_scan
```

Quy tắc chỉ chỉnh trên 5 sản phẩm `tune` (q01–q05), rồi đóng băng và đo **một lần** trên 5 sản phẩm `test` (q06–q10); 3 trong 5 sản phẩm
`test` dùng thiết kế chưa từng thấy khi chỉnh. Một ô đúng khi khớp đáp án, không tính chữ hoa/thường và khoảng trắng; dấu tiếng Việt và
dấu câu có tính. Nhãn sạch gồm hai cách chụp (hai ảnh rời, một ảnh gộp).

| Ô (nửa `test`) | Nhãn sạch | Nhãn xấu | Nghiêng | Mờ | Tối |
|---|---|---|---|---|---|
| Tên sản phẩm | 9/10 | 14/15 | 4/5 | 5/5 | 5/5 |
| Thương hiệu | 10/10 | 15/15 | 5/5 | 5/5 | 5/5 |
| Nhà sản xuất | 10/10 | 15/15 | 5/5 | 5/5 | 5/5 |
| Xuất xứ | 10/10 | 15/15 | 5/5 | 5/5 | 5/5 |
| Quy cách | 8/10 | 12/15 | 4/5 | 4/5 | 4/5 |
| Mã vạch | 10/10 | 13/15 | 5/5 | 3/5 | 5/5 |
| Loại chay | 10/10 | 15/15 | 5/5 | 5/5 | 5/5 |
| Thành phần | 8/10 | 13/15 | 4/5 | 4/5 | 5/5 |
| Cảnh báo | 10/10 | 15/15 | 5/5 | 5/5 | 5/5 |
| Bảo quản | 10/10 | 11/15 | 5/5 | 1/5 | 5/5 |
| **Các ô của form** | **95,0%** | **92,0%** | 94,0% | 84,0% | 98,0% |
| Nguyên liệu cần tránh (10 mục) | 98/100 | 150/150 | 50/50 | 50/50 | 50/50 |

Nửa `tune`: nhãn sạch 93,0%, nhãn xấu 88,7%. Mẫu nhỏ (một ô sai là 1 điểm phần trăm) và nhãn do máy vẽ, nên nhãn chụp thật có thể kém hơn.
Tesseract đôi khi đọc sai dấu mà vẫn "chắc chắn", vì vậy mọi giá trị đều được đánh dấu là gợi ý để người bán kiểm tra.
