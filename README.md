# 🛒 GGateShop Panel v4

یک پنل مدیریت کاربران VPN با رابط کاربری مدرن و قابلیت‌های پیشرفته.

![Panel Screenshot](screenshots/panel.png)

## ✨ ویژگی‌ها

- 🎨 رابط کاربری مدرن با Sidebar
- 👥 مدیریت کاربران (ایجاد، ویرایش، حذف)
- 📱 مانیتورینگ دستگاه‌ها و IP های آنلاین
- 🚫 محدودیت IP و دستگاه برای هر کاربر
- 👨‍💼 سیستم Reseller با دسترسی‌های مختلف
- 🔐 پنل Owner برای تغییر پسورد admin و reseller ها
- 📊 نمایش آمار سیستم (CPU, Memory)
- 🌐 اتصال به API مرزبان
- ⚡ WebSocket برای نمایش لاگ‌های آنلاین

## 📋 پیش‌نیازها

- Python 3.8+
- pip
- مرزبان نصب شده با دسترسی API

## 🚀 نصب

### 1. نصب خودکار (توصیه شده)

```bash
bash install.sh
```

### 2. نصب دستی

```bash
# نصب پیش‌نیازها
apt update && apt install -y python3 python3-pip

# نصب کتابخانه‌های پایتون
pip3 install requests websockets psutil

# ایجاد دایرکتوری
mkdir -p /home/ip_limiter

# کپی فایل پنل
cp unified_panel.py /home/ip_limiter/

# ایجاد سرویس systemd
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

# فعال‌سازی و شروع سرویس
systemctl daemon-reload
systemctl enable ggateshop
systemctl start ggateshop
```

## ⚙️ پیکربندی

فایل `unified_panel.py` را ویرایش کنید و تنظیمات زیر را تغییر دهید:

```python
MARZBAN_URL = "https://your-panel.com:8000"  # آدرس پنل مرزبان
MARZBAN_USER = "admin"                        # یوزرنیم ادمین مرزبان
MARZBAN_PASS = "password"                     # پسورد ادمین مرزبان
PORT = 8080                                   # پورت پنل
```

## 👤 کاربران پیش‌فرض

| نقش | یوزرنیم | پسورد پیش‌فرض |
|-----|---------|---------------|
| Owner | owner | (هش شده در کد) |
| Admin | admin | admin |

⚠️ **مهم:** پسورد پیش‌فرض را بعد از نصب تغییر دهید!

## 🔑 سطوح دسترسی

### Owner (مالک)
- تغییر پسورد admin و reseller ها
- اضافه/حذف reseller
- تمام دسترسی‌های admin

### Admin (ادمین)
- مدیریت کاربران VPN
- مشاهده تمام کاربران
- اضافه/حذف reseller
- مشاهده لاگ‌ها

### Reseller (نمایندگی)
- مدیریت کاربران خود
- فقط مشاهده کاربران متعلق به خود

## 🌐 استفاده با PM2

```bash
# نصب PM2
npm install -g pm2

# اجرای پنل با PM2
pm2 start /home/ip_limiter/unified_panel.py --name ggateshop --interpreter python3

# ذخیره تنظیمات
pm2 save

# راه‌اندازی خودکار
pm2 startup
```

## 🔧 API Endpoints

| Method | Endpoint | توضیحات |
|--------|----------|---------|
| POST | /login | ورود به پنل |
| GET | /logout | خروج از پنل |
| POST | /api/user | ایجاد کاربر جدید |
| PUT | /api/edit-user/{username} | ویرایش کاربر |
| DELETE | /api/user/{username} | حذف کاربر |
| POST | /api/reseller | اضافه کردن reseller |
| DELETE | /api/reseller/{username} | حذف reseller |
| POST | /api/change-password | تغییر پسورد (فقط owner) |
| POST | /api/kick/{username} | قطع اتصال کاربر |
| POST | /api/clear-ips/{username} | پاک کردن IP های کاربر |

## 📊 تنظیمات محدودیت

برای هر کاربر می‌توانید تنظیم کنید:
- **Max IPs:** حداکثر تعداد IP همزمان
- **Max Devices:** حداکثر تعداد دستگاه

## 🛠️ عیب‌یابی

### پورت در حال استفاده است
```bash
fuser -k 8080/tcp
systemctl restart ggateshop
```

### لاگ‌های سرویس
```bash
journalctl -u ggateshop -f
```

### با PM2
```bash
pm2 logs ggateshop
```

## 📝 تغییرات نسخه 4

- ✅ رابط کاربری جدید با Sidebar
- ✅ نمایش آمار CPU و Memory
- ✅ بخش Owner برای مدیریت پسوردها
- ✅ فیلتر کاربران بر اساس owner
- ✅ نمایش کاربران آنلاین
- ✅ دکمه GO PRO (برای نسخه‌های آینده)

## 📄 لایسنس

MIT License

## 🤝 مشارکت

Pull Request ها خوش‌آمدید!

---

ساخته شده با ❤️ برای جامعه ایرانی
