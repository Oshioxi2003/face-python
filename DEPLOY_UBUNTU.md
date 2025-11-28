# Hướng dẫn Deploy Face-Python lên Ubuntu 24.04 LTS

## 📋 Yêu cầu hệ thống

- Ubuntu 24.04 LTS
- RAM tối thiểu: 2GB (khuyến nghị: 4GB+)
- Disk space: ít nhất 5GB trống
- Quyền root hoặc sudo

---

## 🐳 Phương pháp 1: Deploy với Docker (Khuyến nghị)

### Bước 1: Cài đặt Docker và Docker Compose

```bash
# Cập nhật hệ thống
sudo apt update && sudo apt upgrade -y

# Cài đặt các package cần thiết
sudo apt install -y curl ca-certificates gnupg lsb-release

# Thêm Docker repository
sudo mkdir -p /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(lsb_release -cs) stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

# Cài đặt Docker Engine và Docker Compose
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

# Kiểm tra cài đặt
docker --version
docker compose version

# Thêm user hiện tại vào group docker (không cần sudo để chạy docker)
sudo usermod -aG docker $USER
# Đăng xuất và đăng nhập lại để áp dụng thay đổi
```

### Bước 2: Upload code lên server

#### Cách 1: Sử dụng Git (nếu có repository)

```bash
# Cài đặt Git
sudo apt install -y git

# Clone repository
cd /opt  # hoặc thư mục bạn muốn
sudo git clone <your-repo-url> face-python
cd face-python
```

#### Cách 2: Upload trực tiếp bằng SCP

Trên máy Windows (PowerShell hoặc CMD):

```powershell
# Từ thư mục chứa face-python
scp -r face-python/ user@your-server-ip:/opt/
```

Hoặc sử dụng FileZilla, WinSCP để upload thư mục `face-python`.

### Bước 3: Cấu hình và khởi chạy

```bash
# Di chuyển vào thư mục dự án
cd /opt/face-python  # hoặc đường dẫn bạn đã đặt

# Tạo thư mục violations nếu chưa có
mkdir -p violations

# Tạo file .gitkeep trong violations để giữ thư mục
touch violations/.gitkeep

# Phân quyền cho thư mục violations
sudo chmod -R 777 violations

# Kiểm tra file cần thiết
ls -la
# Cần có: app.py, detector.py, Dockerfile, docker-compose.yml, requirements.txt, yolov8n.pt
```

### Bước 4: Chỉnh sửa docker-compose.yml cho production

Tạo file `docker-compose.prod.yml`:

```bash
nano docker-compose.prod.yml
```

Nội dung:

```yaml
services:
  face-python:
    build:
      context: .
      dockerfile: Dockerfile
    container_name: face-python-app
    ports:
      - "5000:5000"
    volumes:
      - ./violations:/app/violations
      - ./yolov8n.pt:/app/yolov8n.pt
      - ./templates:/app/templates
    environment:
      - FLASK_ENV=production
      - PYTHONUNBUFFERED=1
      - FLASK_APP=app.py
    networks:
      - smarttest-network
    restart: unless-stopped
    extra_hosts:
      - "host.docker.internal:host-gateway"
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:5000/"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 40s

networks:
  smarttest-network:
    driver: bridge
```

### Bước 5: Build và chạy container

```bash
# Build Docker image
docker compose -f docker-compose.prod.yml build

# Chạy container
docker compose -f docker-compose.prod.yml up -d

# Xem logs
docker compose -f docker-compose.prod.yml logs -f

# Kiểm tra container đang chạy
docker ps
```

### Bước 6: Cấu hình Firewall

```bash
# Cho phép port 5000 (nếu cần truy cập từ ngoài)
sudo ufw allow 5000/tcp
sudo ufw reload

# Kiểm tra trạng thái firewall
sudo ufw status
```

### Bước 7: Kiểm tra ứng dụng

```bash
# Test từ server
curl http://localhost:5000/

# Hoặc từ máy khác
curl http://your-server-ip:5000/
```

---

## 🖥️ Phương pháp 2: Deploy Native (Không dùng Docker)

### Bước 1: Cài đặt Python và các dependencies hệ thống

```bash
# Cập nhật hệ thống
sudo apt update && sudo apt upgrade -y

# Cài đặt Python 3.9+ và các công cụ cần thiết
sudo apt install -y python3 python3-pip python3-venv

# Cài đặt các thư viện hệ thống cần thiết
sudo apt install -y \
    build-essential \
    cmake \
    g++ \
    pkg-config \
    libglib2.0-0 \
    libsm6 \
    libxrender1 \
    libxext6 \
    libgl1 \
    libgomp1 \
    libgthread-2.0-0 \
    libgtk-3-dev \
    libavcodec-dev \
    libavformat-dev \
    libswscale-dev \
    libv4l-dev \
    libxvidcore-dev \
    libx264-dev \
    libjpeg-dev \
    libpng-dev \
    libtiff-dev \
    libatlas-base-dev \
    python3-dev

# Cài đặt curl
sudo apt install -y curl
```

### Bước 2: Tạo môi trường ảo Python

```bash
# Di chuyển vào thư mục dự án
cd /opt/face-python

# Tạo virtual environment
python3 -m venv venv

# Kích hoạt virtual environment
source venv/bin/activate

# Nâng cấp pip
pip install --upgrade pip setuptools wheel
```

### Bước 3: Cài đặt Python packages

```bash
# Đảm bảo đang trong virtual environment
source venv/bin/activate

# Cài đặt các package
pip install -r requirements.txt

# Nếu gặp lỗi với face-recognition, thử:
pip install dlib --verbose
pip install face-recognition
```

### Bước 4: Tạo thư mục cần thiết

```bash
mkdir -p violations
touch violations/.gitkeep
chmod -R 777 violations
```

### Bước 5: Cấu hình ứng dụng chạy như service

Tạo file systemd service:

```bash
sudo nano /etc/systemd/system/face-python.service
```

Nội dung:

```ini
[Unit]
Description=Face Python Flask Application
After=network.target

[Service]
Type=simple
User=www-data
Group=www-data
WorkingDirectory=/opt/face-python
Environment="PATH=/opt/face-python/venv/bin"
Environment="FLASK_ENV=production"
Environment="FLASK_APP=app.py"
Environment="PYTHONUNBUFFERED=1"
ExecStart=/opt/face-python/venv/bin/python app.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Lưu và đóng file, sau đó:

```bash
# Reload systemd
sudo systemctl daemon-reload

# Bật service
sudo systemctl enable face-python

# Khởi động service
sudo systemctl start face-python

# Kiểm tra trạng thái
sudo systemctl status face-python

# Xem logs
sudo journalctl -u face-python -f
```

---

## 🔧 Cấu hình Nginx Reverse Proxy (Tùy chọn)

### Bước 1: Cài đặt Nginx

```bash
sudo apt install -y nginx
```

### Bước 2: Cấu hình Nginx

```bash
sudo nano /etc/nginx/sites-available/face-python
```

Nội dung:

```nginx
server {
    listen 80;
    server_name your-domain.com;  # Thay bằng domain của bạn hoặc IP

    location / {
        proxy_pass http://localhost:5000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # Timeout cho các request dài
        proxy_connect_timeout 300s;
        proxy_send_timeout 300s;
        proxy_read_timeout 300s;
    }
}
```

### Bước 3: Kích hoạt site

```bash
# Tạo symbolic link
sudo ln -s /etc/nginx/sites-available/face-python /etc/nginx/sites-enabled/

# Kiểm tra cấu hình
sudo nginx -t

# Khởi động lại Nginx
sudo systemctl restart nginx
```

---

## 🔒 Cấu hình SSL với Let's Encrypt (Tùy chọn)

```bash
# Cài đặt Certbot
sudo apt install -y certbot python3-certbot-nginx

# Cấu hình SSL
sudo certbot --nginx -d your-domain.com

# Auto-renewal đã được cấu hình tự động
```

---

## 🔍 Troubleshooting

### Kiểm tra logs Docker

```bash
# Xem logs container
docker compose -f docker-compose.prod.yml logs -f

# Xem logs của container cụ thể
docker logs face-python-app -f
```

### Kiểm tra logs Native

```bash
# Xem logs systemd
sudo journalctl -u face-python -f

# Xem logs Flask (nếu chạy trực tiếp)
tail -f violations/*.log
```

### Kiểm tra port đang sử dụng

```bash
# Kiểm tra port 5000
sudo netstat -tlnp | grep 5000
# hoặc
sudo ss -tlnp | grep 5000
```

### Vấn đề về quyền truy cập

```bash
# Phân quyền cho thư mục violations
sudo chown -R www-data:www-data /opt/face-python/violations
sudo chmod -R 755 /opt/face-python/violations
```

### Vấn đề về memory

Nếu ứng dụng sử dụng quá nhiều RAM:

```bash
# Kiểm tra memory
free -h

# Xem process sử dụng nhiều memory nhất
ps aux --sort=-%mem | head -10
```

### Restart service

**Với Docker:**
```bash
docker compose -f docker-compose.prod.yml restart
```

**Với Native:**
```bash
sudo systemctl restart face-python
```

---

## 📝 Scripts tiện ích

### Script khởi động nhanh (Docker)

Tạo file `deploy.sh`:

```bash
#!/bin/bash
cd /opt/face-python
docker compose -f docker-compose.prod.yml down
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml up -d
docker compose -f docker-compose.prod.yml logs -f
```

Cho phép chạy:
```bash
chmod +x deploy.sh
```

### Script backup

Tạo file `backup.sh`:

```bash
#!/bin/bash
BACKUP_DIR="/backup/face-python"
mkdir -p $BACKUP_DIR
tar -czf $BACKUP_DIR/backup-$(date +%Y%m%d-%H%M%S).tar.gz \
    /opt/face-python/violations \
    /opt/face-python/yolov8n.pt
```

---

## ✅ Checklist sau khi deploy

- [ ] Ứng dụng chạy trên port 5000
- [ ] Truy cập được `http://your-server:5000/`
- [ ] Thư mục `violations` có quyền ghi
- [ ] Service tự khởi động lại khi server reboot
- [ ] Logs hoạt động bình thường
- [ ] Firewall đã cấu hình đúng (nếu cần)
- [ ] Nginx reverse proxy hoạt động (nếu cài)
- [ ] SSL certificate hoạt động (nếu cài)

---

## 📞 Thông tin hỗ trợ

- **Port mặc định**: 5000
- **Health check endpoint**: `http://localhost:5000/`
- **API endpoint**: `http://localhost:5000/analyze` (POST)
- **Latest image**: `http://localhost:5000/violations/latest.jpg`
- **Latest JSON**: `http://localhost:5000/violations/latest.json`

---

## 🔄 Cập nhật ứng dụng

### Với Docker:

```bash
cd /opt/face-python
# Pull code mới hoặc upload file mới
docker compose -f docker-compose.prod.yml down
docker compose -f docker-compose.prod.yml build --no-cache
docker compose -f docker-compose.prod.yml up -d
```

### Với Native:

```bash
cd /opt/face-python
# Pull code mới hoặc upload file mới
source venv/bin/activate
pip install -r requirements.txt
sudo systemctl restart face-python
```

---

**Lưu ý**: Nếu ứng dụng cần kết nối với Laravel backend, đảm bảo URL trong `app.py` (dòng 61-64, 207-212) được cấu hình đúng với địa chỉ backend server của bạn.

