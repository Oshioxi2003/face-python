#!/bin/bash

# Script deploy Face-Python lên Ubuntu 24.04 LTS
# Sử dụng: chmod +x deploy.sh && ./deploy.sh

set -e

echo "🚀 Bắt đầu deploy Face-Python lên Ubuntu 24.04 LTS..."

# Kiểm tra quyền root/sudo
if [ "$EUID" -ne 0 ]; then 
    echo "⚠️  Vui lòng chạy với sudo: sudo ./deploy.sh"
    exit 1
fi

# Màu sắc cho output
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m' # No Color

# Biến cấu hình
PROJECT_DIR="/opt/face-python"
COMPOSE_FILE="docker-compose.prod.yml"

echo -e "${YELLOW}📦 Kiểm tra Docker...${NC}"
if ! command -v docker &> /dev/null; then
    echo -e "${RED}❌ Docker chưa được cài đặt. Đang cài đặt...${NC}"
    
    # Cài đặt Docker
    apt update
    apt install -y curl ca-certificates gnupg lsb-release
    
    mkdir -p /etc/apt/keyrings
    curl -fsSL https://download.docker.com/linux/ubuntu/gpg | gpg --dearmor -o /etc/apt/keyrings/docker.gpg
    
    echo \
      "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
      $(lsb_release -cs) stable" | tee /etc/apt/sources.list.d/docker.list > /dev/null
    
    apt update
    apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
    
    echo -e "${GREEN}✅ Docker đã được cài đặt${NC}"
else
    echo -e "${GREEN}✅ Docker đã được cài đặt${NC}"
fi

echo -e "${YELLOW}📁 Kiểm tra thư mục dự án...${NC}"
if [ ! -d "$PROJECT_DIR" ]; then
    echo -e "${RED}❌ Thư mục $PROJECT_DIR không tồn tại!${NC}"
    echo "Vui lòng upload code vào thư mục $PROJECT_DIR trước"
    exit 1
fi

cd "$PROJECT_DIR"

# Kiểm tra các file cần thiết
REQUIRED_FILES=("app.py" "detector.py" "Dockerfile" "requirements.txt" "yolov8n.pt")
for file in "${REQUIRED_FILES[@]}"; do
    if [ ! -f "$file" ]; then
        echo -e "${RED}❌ Thiếu file: $file${NC}"
        exit 1
    fi
done

echo -e "${GREEN}✅ Tất cả file cần thiết đã có${NC}"

# Tạo thư mục violations nếu chưa có
mkdir -p violations
chmod -R 777 violations
touch violations/.gitkeep

# Tạo docker-compose.prod.yml nếu chưa có
if [ ! -f "$COMPOSE_FILE" ]; then
    echo -e "${YELLOW}📝 Tạo file docker-compose.prod.yml...${NC}"
    cat > "$COMPOSE_FILE" << 'EOF'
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
EOF
    echo -e "${GREEN}✅ Đã tạo file docker-compose.prod.yml${NC}"
fi

echo -e "${YELLOW}🔨 Đang build Docker image...${NC}"
docker compose -f "$COMPOSE_FILE" build

echo -e "${YELLOW}🛑 Dừng container cũ (nếu có)...${NC}"
docker compose -f "$COMPOSE_FILE" down || true

echo -e "${YELLOW}▶️  Khởi động container...${NC}"
docker compose -f "$COMPOSE_FILE" up -d

echo -e "${YELLOW}⏳ Đợi container khởi động...${NC}"
sleep 10

# Kiểm tra container
if docker ps | grep -q face-python-app; then
    echo -e "${GREEN}✅ Container đang chạy${NC}"
else
    echo -e "${RED}❌ Container không chạy. Xem logs:${NC}"
    docker compose -f "$COMPOSE_FILE" logs
    exit 1
fi

# Kiểm tra health
echo -e "${YELLOW}🏥 Kiểm tra health check...${NC}"
sleep 5
if curl -f http://localhost:5000/ > /dev/null 2>&1; then
    echo -e "${GREEN}✅ Ứng dụng đã sẵn sàng tại http://localhost:5000${NC}"
else
    echo -e "${YELLOW}⚠️  Ứng dụng có thể chưa sẵn sàng. Xem logs:${NC}"
    echo "docker compose -f $COMPOSE_FILE logs -f"
fi

# Cấu hình firewall
echo -e "${YELLOW}🔥 Cấu hình firewall...${NC}"
if command -v ufw &> /dev/null; then
    ufw allow 5000/tcp > /dev/null 2>&1 || true
    echo -e "${GREEN}✅ Đã mở port 5000 trong firewall${NC}"
fi

echo ""
echo -e "${GREEN}════════════════════════════════════════${NC}"
echo -e "${GREEN}✅ DEPLOY THÀNH CÔNG!${NC}"
echo -e "${GREEN}════════════════════════════════════════${NC}"
echo ""
echo "📊 Thông tin:"
echo "   - URL: http://localhost:5000"
echo "   - Container: face-python-app"
echo ""
echo "📝 Lệnh hữu ích:"
echo "   - Xem logs: docker compose -f $COMPOSE_FILE logs -f"
echo "   - Dừng: docker compose -f $COMPOSE_FILE down"
echo "   - Khởi động lại: docker compose -f $COMPOSE_FILE restart"
echo "   - Rebuild: docker compose -f $COMPOSE_FILE build --no-cache"
echo ""
echo -e "${YELLOW}⚠️  Lưu ý: Nếu cần truy cập từ ngoài, cấu hình firewall và thay đổi IP trong app.py${NC}"
echo ""

