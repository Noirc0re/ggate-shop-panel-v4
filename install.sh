#!/bin/bash

# GGateShop Panel v4 - Auto Installer
# ====================================

set -e

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

echo -e "${BLUE}"
echo "╔═══════════════════════════════════════════════════╗"
echo "║       🛒 GGateShop Panel v4 - Installer           ║"
echo "╚═══════════════════════════════════════════════════╝"
echo -e "${NC}"

# Check root
if [ "$EUID" -ne 0 ]; then
    echo -e "${RED}❌ Please run as root${NC}"
    exit 1
fi

echo -e "${YELLOW}📦 Installing dependencies...${NC}"
apt update
apt install -y python3 python3-pip curl

echo -e "${YELLOW}📦 Installing Python packages...${NC}"
pip3 install requests websockets psutil

echo -e "${YELLOW}📁 Creating directories...${NC}"
mkdir -p /home/ip_limiter

echo -e "${YELLOW}📄 Copying panel file...${NC}"
cp unified_panel.py /home/ip_limiter/

# Configuration
echo ""
echo -e "${BLUE}⚙️ Configuration${NC}"
echo ""

read -p "🌐 Enter Marzban Panel URL (e.g., https://panel.example.com:8000): " MARZBAN_URL
read -p "👤 Enter Marzban Admin Username: " MARZBAN_USER
read -sp "🔐 Enter Marzban Admin Password: " MARZBAN_PASS
echo ""
read -p "🔌 Enter Panel Port (default: 8080): " PORT
PORT=${PORT:-8080}

echo -e "${YELLOW}⚙️ Applying configuration...${NC}"
sed -i "s|MARZBAN_URL = .*|MARZBAN_URL = \"$MARZBAN_URL\"|" /home/ip_limiter/unified_panel.py
sed -i "s|MARZBAN_USER = .*|MARZBAN_USER = \"$MARZBAN_USER\"|" /home/ip_limiter/unified_panel.py
sed -i "s|MARZBAN_PASS = .*|MARZBAN_PASS = \"$MARZBAN_PASS\"|" /home/ip_limiter/unified_panel.py
sed -i "s|PORT = .*|PORT = $PORT|" /home/ip_limiter/unified_panel.py

echo -e "${YELLOW}🔧 Creating systemd service...${NC}"
cat > /etc/systemd/system/ggateshop.service << EOF
[Unit]
Description=GGateShop Panel
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/home/ip_limiter
ExecStart=/usr/bin/python3 /home/ip_limiter/unified_panel.py
Restart=always
RestartSec=5
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF

echo -e "${YELLOW}🚀 Starting service...${NC}"
systemctl daemon-reload
systemctl enable ggateshop
systemctl start ggateshop

sleep 2

# Check status
if systemctl is-active --quiet ggateshop; then
    echo ""
    echo -e "${GREEN}╔═══════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║       ✅ Installation Completed Successfully!     ║${NC}"
    echo -e "${GREEN}╚═══════════════════════════════════════════════════╝${NC}"
    echo ""
    echo -e "${GREEN}🌐 Panel URL: http://YOUR_SERVER_IP:$PORT${NC}"
    echo ""
    echo -e "${YELLOW}👤 Default Users:${NC}"
    echo -e "   Owner:  owner (change password in code)"
    echo -e "   Admin:  admin / admin"
    echo ""
    echo -e "${RED}⚠️  Please change default passwords!${NC}"
    echo ""
    echo -e "${BLUE}📝 Commands:${NC}"
    echo -e "   Status:  systemctl status ggateshop"
    echo -e "   Logs:    journalctl -u ggateshop -f"
    echo -e "   Restart: systemctl restart ggateshop"
else
    echo -e "${RED}❌ Service failed to start. Check logs:${NC}"
    echo "journalctl -u ggateshop -n 50"
fi
