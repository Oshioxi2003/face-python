# Hướng dẫn rebuild và restart Docker

## Khi nào cần rebuild?

Sau khi sửa code trong `app.py` hoặc các file Python, bạn cần rebuild Docker container để áp dụng thay đổi.

## Các bước rebuild:

### 1. Dừng container hiện tại:
```bash
cd face-python
docker-compose down
```

### 2. Rebuild image (với thay đổi code):
```bash
docker-compose build --no-cache
```

Hoặc nếu muốn rebuild nhanh hơn (có cache):
```bash
docker-compose build
```

### 3. Khởi động lại container:
```bash
docker-compose up -d
```

### 4. Xem log để kiểm tra:
```bash
docker-compose logs -f face-python
```

## Hoặc làm tất cả trong 1 lệnh:

```bash
cd face-python
docker-compose down && docker-compose build && docker-compose up -d
```

## Kiểm tra container đang chạy:

```bash
docker ps | grep face-python
```

Phải thấy container `face-python` với status `Up`.

## Test sau khi restart:

1. Kiểm tra API có hoạt động:
   ```bash
   curl http://localhost:5000/
   ```

2. Kiểm tra log xem có lỗi không:
   ```bash
   docker-compose logs face-python | tail -20
   ```

## Lưu ý:

- `--no-cache`: Rebuild hoàn toàn từ đầu (chậm hơn nhưng chắc chắn)
- Không có `--no-cache`: Rebuild nhanh hơn nhưng có thể dùng cache cũ

Nếu code không chạy đúng, thử rebuild với `--no-cache`.

