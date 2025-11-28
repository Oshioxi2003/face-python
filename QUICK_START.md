# 🚀 Quick Start - Deploy Face-Python lên Ubuntu 24.04 LTS

## Phương pháp nhanh nhất (Docker)

### 1. Upload code lên server

```bash
# Trên máy Windows, dùng SCP hoặc FileZilla để upload thư mục face-python
# Lên thư mục /opt/face-python trên server Ubuntu
```

### 2. Chạy script deploy tự động

```bash
# SSH vào server Ubuntu
ssh user@your-server-ip

# Di chuyển vào thư mục dự án
cd /opt/face-python

# Cấp quyền chạy script
chmod +x deploy.sh

# Chạy script deploy (yêu cầu sudo)
sudo ./deploy.sh
```

Script sẽ tự động:
- ✅ Cài đặt Docker nếu chưa có
- ✅ Kiểm tra các file cần thiết
- ✅ Tạo cấu hình production
- ✅ Build và chạy container
- ✅ Cấu hình firewall

### 3. Kiểm tra

```bash
# Test từ server
curl http://localhost:5000/

# Hoặc từ trình duyệt
http://your-server-ip:5000
```

---

## Deploy thủ công (từng bước)

### Bước 1: Cài đặt Docker

```bash
sudo apt update
sudo apt install -y curl ca-certificates gnupg lsb-release
sudo mkdir -p /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

### Bước 2: Upload code

Upload thư mục `face-python` lên `/opt/face-python` trên server.

### Bước 3: Build và chạy

```bash
cd /opt/face-python
mkdir -p violations
chmod -R 777 violations
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml up -d
```

### Bước 4: Xem logs

```bash
docker compose -f docker-compose.prod.yml logs -f
```

---

## Các lệnh thường dùng

```bash
cd /opt/face-python

# Xem logs
docker compose -f docker-compose.prod.yml logs -f

# Dừng ứng dụng
docker compose -f docker-compose.prod.yml down

# Khởi động lại
docker compose -f docker-compose.prod.yml restart

# Rebuild (sau khi cập nhật code)
docker compose -f docker-compose.prod.yml down
docker compose -f docker-compose.prod.yml build --no-cache
docker compose -f docker-compose.prod.yml up -d

# Xem trạng thái
docker ps | grep face-python

# Vào trong container
docker exec -it face-python-app bash
```

---

## Cấu hình quan trọng

### Thay đổi IP Laravel backend

Nếu Laravel backend chạy trên server khác, chỉnh sửa file `app.py`:

```python
# Dòng 61-64 và 207-212
laravel_urls = [
    "http://your-laravel-ip:8000/api/ai/violations",
    # ... thêm các URL khác
]
```

Sau đó rebuild:
```bash
docker compose -f docker-compose.prod.yml down
docker compose -f docker-compose.prod.yml build --no-cache
docker compose -f docker-compose.prod.yml up -d
```

### Thay đổi port

Chỉnh sửa `docker-compose.prod.yml`:

```yaml
ports:
  - "8080:5000"  # Thay 5000 thành port bạn muốn
```

---

## Troubleshooting

### Container không chạy

```bash
# Xem logs chi tiết
docker compose -f docker-compose.prod.yml logs

# Xem logs của container
docker logs face-python-app -f

# Kiểm tra trạng thái
docker ps -a | grep face-python
```

### Port đã được sử dụng

```bash
# Tìm process đang dùng port 5000
sudo netstat -tlnp | grep 5000

# Hoặc dừng container cũ
docker compose -f docker-compose.prod.yml down
```

### Lỗi quyền truy cập

```bash
# Phân quyền cho thư mục violations
sudo chmod -R 777 /opt/face-python/violations
```

### Kiểm tra kết nối Laravel

```bash
# Từ trong container
docker exec -it face-python-app bash
curl http://host.docker.internal:8000/api/ai/violations

# Hoặc test từ server
curl http://localhost:8000/api/ai/violations
```

---

Xem file `DEPLOY_UBUNTU.md` để biết hướng dẫn chi tiết hơn.

