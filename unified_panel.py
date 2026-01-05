#!/usr/bin/env python3
"""GGateShop Panel v3.9 - Manual Refresh + Kick Devices"""

import json, os, time, hashlib, requests, asyncio, threading, websockets, uuid, ssl, re
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs
from datetime import datetime
import secrets
import string

# Config
MARZBAN_URL = "https://panel.irspd.ir:8000"
MARZBAN_USER = "root"
MARZBAN_PASS = "toor"
DATA_FILE = "/home/ip_limiter/unified_data.json"
PORT = 8080
BAN_DURATION = 60

# Global data
panel_data = {"users": {"owner": "87a136ee18b9dedb078a70a3427659e7", "admin": hashlib.md5("admin".encode()).hexdigest()}, "resellers": {}, "clients": {}}
user_settings = {}
marzban_token = None
sessions = {}
ip_logs = []
device_logs = {}
banned_users = {}

def log(msg): print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}")

def gen_password(length=16):
    chars = string.ascii_letters + string.digits
    return ''.join(secrets.choice(chars) for _ in range(length))

def load_data():
    global panel_data, user_settings
    try:
        if os.path.exists(DATA_FILE):
            with open(DATA_FILE) as f:
                d = json.load(f)
                panel_data = d.get("panel_data", panel_data)
                user_settings = d.get("user_settings", {})
    except: pass

def save_data():
    try:
        with open(DATA_FILE, "w") as f:
            json.dump({"panel_data": panel_data, "user_settings": user_settings}, f)
    except: pass

def get_token():
    global marzban_token
    try:
        r = requests.post(f"{MARZBAN_URL}/api/admin/token", data={"username": MARZBAN_USER, "password": MARZBAN_PASS}, verify=False, timeout=10)
        if r.status_code == 200:
            marzban_token = r.json().get("access_token")
            return marzban_token
    except Exception as e:
        log(f"Token error: {e}")
    return None

def api(endpoint):
    global marzban_token
    if not marzban_token: get_token()
    try:
        r = requests.get(f"{MARZBAN_URL}{endpoint}", headers={"Authorization": f"Bearer {marzban_token}"}, verify=False, timeout=10)
        if r.status_code == 401:
            get_token()
            r = requests.get(f"{MARZBAN_URL}{endpoint}", headers={"Authorization": f"Bearer {marzban_token}"}, verify=False, timeout=10)
        return r.json() if r.status_code == 200 else None
    except: return None

def api_post(endpoint, data):
    global marzban_token
    if not marzban_token: get_token()
    try:
        r = requests.post(f"{MARZBAN_URL}{endpoint}", json=data, headers={"Authorization": f"Bearer {marzban_token}"}, verify=False, timeout=10)
        if r.status_code == 401:
            get_token()
            r = requests.post(f"{MARZBAN_URL}{endpoint}", json=data, headers={"Authorization": f"Bearer {marzban_token}"}, verify=False, timeout=10)
        return r.json() if r.status_code in [200, 201] else None
    except: return None

def api_put(endpoint, data):
    global marzban_token
    if not marzban_token: get_token()
    try:
        r = requests.put(f"{MARZBAN_URL}{endpoint}", json=data, headers={"Authorization": f"Bearer {marzban_token}"}, verify=False, timeout=10)
        if r.status_code == 401:
            get_token()
            r = requests.put(f"{MARZBAN_URL}{endpoint}", json=data, headers={"Authorization": f"Bearer {marzban_token}"}, verify=False, timeout=10)
        return r.json() if r.status_code == 200 else None
    except: return None

def api_delete(endpoint):
    global marzban_token
    if not marzban_token: get_token()
    try:
        r = requests.delete(f"{MARZBAN_URL}{endpoint}", headers={"Authorization": f"Bearer {marzban_token}"}, verify=False, timeout=10)
        if r.status_code == 401:
            get_token()
            r = requests.delete(f"{MARZBAN_URL}{endpoint}", headers={"Authorization": f"Bearer {marzban_token}"}, verify=False, timeout=10)
        return r.status_code in [200, 204]
    except: return False

def get_clean_username(log_user):
    if '.' in log_user and log_user.split('.')[0].isdigit():
        return log_user.split('.', 1)[1]
    return log_user

def ban_user(log_user):
    username = get_clean_username(log_user)
    result = api_put(f"/api/user/{username}", {"status": "disabled"})
    if result:
        banned_users[username] = {"ban_time": time.time(), "check_count": 1}
        log(f"🚫 BANNED: {username} for {BAN_DURATION}s")
        return True
    return False

def unban_user(username):
    result = api_put(f"/api/user/{username}", {"status": "active"})
    if result:
        if username in banned_users:
            del banned_users[username]
        log(f"✅ UNBANNED: {username}")
        return True
    return False

def kick_user(username):
    """Kick all connections by disable/enable cycle"""
    log(f"👢 KICKING: {username}")
    api_put(f"/api/user/{username}", {"status": "disabled"})
    time.sleep(1)
    api_put(f"/api/user/{username}", {"status": "active"})
    # Clear tracked IPs
    to_remove = []
    for log_user in device_logs:
        if get_clean_username(log_user) == username:
            to_remove.append(log_user)
    for lu in to_remove:
        device_logs[lu] = set()
    log(f"✅ KICKED: {username} - All devices disconnected")
    return True

def clear_user_ips(username):
    """Clear tracked IPs for a user"""
    to_remove = []
    for log_user in device_logs:
        if get_clean_username(log_user) == username or log_user == username:
            to_remove.append(log_user)
    for lu in to_remove:
        device_logs[lu] = set()
    log(f"🧹 Cleared IPs for: {username}")
    return True

def get_inbounds():
    data = api("/api/inbounds")
    result = []
    if data:
        for proto, inbs in data.items():
            for inb in inbs:
                result.append({"tag": inb.get("tag", ""), "protocol": proto})
    return result

def get_users():
    data = api("/api/users")
    return data.get("users", []) if data else []

def get_user_link(username):
    data = api(f"/api/user/{username}")
    if data:
        sub_url = data.get("subscription_url", "")
        if sub_url:
            if not sub_url.startswith("http"):
                sub_url = f"{MARZBAN_URL}{sub_url}"
            return sub_url
        links = data.get("links", [])
        if links:
            return links[0]
    return ""

def format_bytes(b):
    if not b: return "0"
    for u in ["B", "KB", "MB", "GB", "TB"]:
        if b < 1024: return f"{b:.1f}{u}"
        b /= 1024
    return f"{b:.1f}PB"

def format_time(ts):
    if not ts: return "∞"
    try:
        d = datetime.fromtimestamp(ts)
        days = (d - datetime.now()).days
        return f"{days}d" if days > 0 else "Expired"
    except: return "?"

def get_user_ips(username):
    if username in device_logs:
        return device_logs[username]
    for log_user, ips in device_logs.items():
        clean = get_clean_username(log_user)
        if clean == username:
            return ips
    return set()

def get_user_ip_count(username):
    count = 0
    for log_user, ips in device_logs.items():
        clean = get_clean_username(log_user)
        if clean == username or log_user == username:
            count = max(count, len(ips))
    return count

async def check_banned_users():
    while True:
        try:
            now = time.time()
            users_to_check = []
            
            for username, info in list(banned_users.items()):
                if now - info["ban_time"] >= BAN_DURATION:
                    users_to_check.append(username)
            
            for username in users_to_check:
                to_remove = []
                for log_user in device_logs:
                    if get_clean_username(log_user) == username:
                        to_remove.append(log_user)
                for lu in to_remove:
                    device_logs[lu] = set()
                
                log(f"⏰ {username}: Ban expired, waiting 5s...")
                await asyncio.sleep(5)
                
                current_ips = get_user_ip_count(username)
                max_ips = user_settings.get(username, {}).get("max_ips", 2)
                
                if current_ips <= max_ips:
                    log(f"✅ {username}: Now {current_ips}/{max_ips} IPs - UNBANNING!")
                    unban_user(username)
                else:
                    check_count = banned_users.get(username, {}).get("check_count", 0) + 1
                    log(f"🔄 {username}: Still {current_ips}/{max_ips} IPs - Re-banning (#{check_count})")
                    banned_users[username] = {"ban_time": time.time(), "check_count": check_count}
                    
        except Exception as e:
            log(f"Check error: {e}")
        
        await asyncio.sleep(5)

def build_html(session_id, filter_owner=None):
    sess = sessions.get(session_id, {})
    username = sess.get("user", "admin")
    is_owner = username == "owner"
    is_admin = username in ["admin", "owner"]
    
    users = get_users()
    inbounds = get_inbounds()
    
    if not is_admin:
        users = [u for u in users if panel_data.get("clients", {}).get(u.get("username")) == username]
    elif filter_owner and filter_owner != "all":
        users = [u for u in users if panel_data.get("clients", {}).get(u.get("username"), "admin") == filter_owner]
    
    total = len(users)
    active = len([u for u in users if u.get("status") == "active"])
    disabled = len([u for u in users if u.get("status") == "disabled"])
    expired = total - active - disabled
    
    user_rows = ""
    for u in users:
        uname = u.get("username", "")
        status = u.get("status", "unknown")
        used = format_bytes(u.get("used_traffic", 0))
        limit = format_bytes(u.get("data_limit") or 0) if u.get("data_limit") else "∞"
        expire = format_time(u.get("expire"))
        owner = panel_data.get("clients", {}).get(uname, "admin")
        status_class = "active" if status == "active" else ("disabled" if status == "disabled" else "expired")
        
        settings = user_settings.get(uname, {})
        max_ips = settings.get("max_ips", 2)
        max_devices = settings.get("max_devices", 3)
        
        user_ips = get_user_ips(uname)
        current_ips = len(user_ips)
        ip_status = "expired" if current_ips > max_ips else "active"
        
        ban_info = ""
        if uname in banned_users:
            remaining = int(BAN_DURATION - (time.time() - banned_users[uname]["ban_time"]))
            if remaining > 0:
                ban_info = f" (⏱️{remaining}s)"
        
        user_rows += f'''<tr>
<td>{uname}</td>
<td><span class="status {status_class}">{status}{ban_info}</span></td>
<td>{used}/{limit}</td>
<td>{expire}</td>
<td><span class="status {ip_status}">{current_ips}/{max_ips}</span></td>
<td>{owner}</td>
<td>
<button onclick="editUser('{uname}', {max_ips}, {max_devices})" title="Edit">✏️</button>
<button onclick="copyLink('{uname}')" title="Copy Link">🔗</button>
<button onclick="kickUser('{uname}')" title="Kick All Devices">👢</button>
<button onclick="banUser('{uname}')" title="Ban">⛔</button>
<button onclick="deleteUser('{uname}')" title="Delete">🗑️</button>
</td></tr>'''

    ip_rows = ""
    for log_entry in reversed(ip_logs[-100:]):
        ip_rows += f'''<tr><td>{log_entry.get("time","")}</td><td>{log_entry.get("user","")}</td><td>{log_entry.get("ip","")}</td><td><span class="status active">{log_entry.get("type","")}</span></td></tr>'''
    
    if not ip_rows:
        ip_rows = "<tr><td colspan='4' style='text-align:center;padding:20px'>⏳ Waiting for connections...</td></tr>"

    device_rows = ""
    for user, ips in sorted(device_logs.items(), key=lambda x: len(x[1]), reverse=True)[:50]:
        if len(ips) == 0:
            continue
        clean_user = get_clean_username(user)
        settings = user_settings.get(clean_user, user_settings.get(user, {}))
        max_ip = settings.get("max_ips", 2)
        ip_count = len(ips)
        status_class = "expired" if ip_count > max_ip else "active"
        
        ban_status = ""
        if clean_user in banned_users:
            remaining = int(BAN_DURATION - (time.time() - banned_users[clean_user]["ban_time"]))
            if remaining > 0:
                ban_status = f" 🚫{remaining}s"
        
        ip_list = ", ".join(list(ips)[:5])
        if len(ips) > 5:
            ip_list += f" +{len(ips)-5} more"
        
        device_rows += f'''<tr>
<td>{clean_user}{ban_status}</td>
<td><span class="status {status_class}">{ip_count}/{max_ip}</span></td>
<td style="font-size:0.8em;color:#888">{ip_list}</td>
<td>
<button onclick="kickUser('{clean_user}')" title="Kick All">👢</button>
<button onclick="clearIPs('{clean_user}')" title="Clear IPs">🧹</button>
<button onclick="setLimit('{clean_user}', {max_ip}, 3)">⚙️</button>
</td></tr>'''
    
    if not device_rows:
        device_rows = "<tr><td colspan='4' style='text-align:center;padding:20px'>⏳ No active connections...</td></tr>"

    reseller_rows = ""
    if is_admin:
        for reseller in panel_data.get("resellers", {}):
            client_count = len([c for c, o in panel_data.get("clients", {}).items() if o == reseller])
            reseller_rows += f'''<tr><td>{reseller}</td><td>{client_count}</td><td><span class="status active">Active</span></td><td>
<button onclick="deleteReseller('{reseller}')">🗑️</button></td></tr>'''

    inbound_checks = ""
    for inb in inbounds:
        inbound_checks += f'''<label style="display:block;margin:5px 0"><input type="checkbox" name="inbound" value="{inb['tag']}" checked> {inb['tag']} ({inb['protocol']})</label>'''

    if is_admin:
        owner_opts = '<option value="admin">admin</option>'
        for r in panel_data.get("resellers", {}):
            owner_opts += f'<option value="{r}">{r}</option>'
    else:
        owner_opts = f'<option value="{username}">{username}</option>'

    filter_html = ""
    if is_owner:
        filter_opts = '<option value="all">همه</option><option value="admin">admin</option>'
        for r in panel_data.get("resellers", {}):
            sel = "selected" if filter_owner == r else ""
            filter_opts += f'<option value="{r}" {sel}>{r}</option>'
        filter_html = f'''<select id="ownerFilter" onchange="filterByOwner()" style="padding:12px 20px;border-radius:12px;background:#252238;color:#fff;border:2px solid #252238;margin-left:10px;font-size:14px;cursor:pointer">
{filter_opts}
</select>'''

    resellers_icon = '<div class="sidebar-icon" data-tab="resellers" onclick="showTab(null,\'resellers\')" title="Resellers">🏪</div>' if is_admin else ""
    owner_icon = '<div class="sidebar-icon" data-tab="owner" onclick="showTab(null,\'owner\')" title="Owner Panel">🔐</div>' if is_owner else ""

    resellers_section = ""
    if is_admin:
        resellers_section = f'''
<div id="resellers" class="content">
<h2>Reseller Management</h2>
<button class="btn" onclick="document.getElementById('addResellerModal').style.display='flex'">➕ Add Reseller</button>
<table><tr><th>Username</th><th>Clients</th><th>Status</th><th>Actions</th></tr>
{reseller_rows}
</table>
</div>'''

    add_reseller_modal = ""
    if is_admin:
        add_reseller_modal = '''
<div id="addResellerModal" class="modal">
<div class="modal-content">
<h3>➕ Add Reseller</h3>
<form onsubmit="addReseller(event)">
<input name="username" placeholder="Username" required><br><br>
<input name="password" type="password" placeholder="Password" required><br><br>
<button type="submit" class="btn">Create</button>
<button type="button" class="btn" onclick="document.getElementById('addResellerModal').style.display='none'">Cancel</button>
</form>
</div></div>'''

    # Owner section for password management
    reseller_options = ''.join([f'<option value="{r}">{r}</option>' for r in panel_data.get("resellers", {}).keys()])
    owner_section = ""
    if is_owner:
        owner_section = f'''
<div id="owner" class="content">
<h2>Owner Panel - Password Management</h2>
<div style="max-width:500px;background:#16213e;padding:25px;border-radius:15px;margin:20px 0">
<h3 style="margin-bottom:20px;color:#e94560">Change Admin Password</h3>
<form onsubmit="changePassword(event, 'admin')">
<input type="password" id="admin_new_pass" placeholder="New Password for admin" required style="width:100%;padding:12px;margin-bottom:15px;border-radius:8px;border:none;background:#0f3460;color:#fff">
<button type="submit" class="btn" style="width:100%">🔑 Change Admin Password</button>
</form>
</div>
<div style="max-width:500px;background:#16213e;padding:25px;border-radius:15px;margin:20px 0">
<h3 style="margin-bottom:20px;color:#e94560">Change Reseller Password</h3>
<form onsubmit="changeResellerPassword(event)">
<select id="reseller_select" required style="width:100%;padding:12px;margin-bottom:15px;border-radius:8px;border:none;background:#0f3460;color:#fff">
<option value="">Select Reseller</option>
{reseller_options}
</select>
<input type="password" id="reseller_new_pass" placeholder="New Password" required style="width:100%;padding:12px;margin-bottom:15px;border-radius:8px;border:none;background:#0f3460;color:#fff">
<button type="submit" class="btn" style="width:100%">🔑 Change Reseller Password</button>
</form>
</div>
</div>'''

    total_connections = len(ip_logs)
    unique_users = len([u for u, ips in device_logs.items() if len(ips) > 0])
    temp_banned = len([u for u, i in banned_users.items() if time.time() - i["ban_time"] < BAN_DURATION])
    suspicious = 0
    for u, ips in device_logs.items():
        clean = get_clean_username(u)
        max_ip = user_settings.get(clean, user_settings.get(u, {})).get("max_ips", 2)
        if len(ips) > max_ip:
            suspicious += 1

    # Get online users list (only for filtered users)
    online_user_list = []
    user_set = set([u.get("username") for u in users])
    for user, ips in device_logs.items():
        if len(ips) > 0:
            clean_user = get_clean_username(user)
            if clean_user in user_set and clean_user not in online_user_list:
                online_user_list.append(clean_user)
    online_users_count = len(online_user_list)
    online_users_text = ", ".join(online_user_list[:10])
    if len(online_user_list) > 10:
        online_users_text += f" +{len(online_user_list) - 10} more"
    
    # Get system stats
    cpu_usage = 0.0
    mem_usage = 0.0
    try:
        import psutil
        cpu_usage = psutil.cpu_percent(interval=0.1)
        mem_usage = psutil.virtual_memory().percent
    except:
        pass

    html = f'''<!DOCTYPE html>
<html><head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>GGateShop Panel v3.9</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}
body{{font-family:'Segoe UI',-apple-system,BlinkMacSystemFont,Roboto,sans-serif;background:#0f0c29;color:#fff;min-height:100vh;display:flex}}
.sidebar{{width:80px;background:#1a1625;height:100vh;position:fixed;left:0;top:0;display:flex;flex-direction:column;align-items:center;padding:20px 0;z-index:1000;box-shadow:2px 0 10px rgba(0,0,0,0.3)}}
.sidebar-logo{{width:50px;height:50px;background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);border-radius:12px;display:flex;align-items:center;justify-content:center;font-weight:bold;font-size:20px;margin-bottom:30px;color:#fff}}
.sidebar-icon{{width:50px;height:50px;display:flex;align-items:center;justify-content:center;color:#8b8b9f;margin:10px 0;border-radius:12px;cursor:pointer;transition:all 0.3s;font-size:24px}}
.sidebar-icon:hover{{background:#252238;color:#fff}}
.sidebar-icon.active{{background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);color:#fff}}
.main-container{{margin-left:80px;flex:1;display:flex;flex-direction:column;min-height:100vh}}
.topbar{{background:#1a1625;padding:20px 40px;display:flex;justify-content:space-between;align-items:center;box-shadow:0 2px 10px rgba(0,0,0,0.2)}}
.topbar-left{{display:flex;align-items:center;gap:20px}}
.search-box{{background:#252238;border:none;padding:12px 20px;border-radius:25px;color:#fff;width:300px;font-size:14px}}
.search-box::placeholder{{color:#8b8b9f}}
.topbar-right{{display:flex;align-items:center;gap:15px}}
.btn-pro{{background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);color:#fff;border:none;padding:10px 20px;border-radius:20px;cursor:pointer;font-weight:600;font-size:14px}}
.content-area{{padding:40px;flex:1;background:#0f0c29}}
.content{{display:none}}
.content.active{{display:block}}
.content h2{{font-size:32px;font-weight:700;margin-bottom:30px;color:#fff}}
.stats-grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:25px;margin-bottom:40px}}
.stat-card{{background:linear-gradient(135deg,#1a1625 0%,#252238 100%);padding:30px;border-radius:20px;box-shadow:0 4px 20px rgba(0,0,0,0.3)}}
.stat-card h3{{font-size:36px;font-weight:700;margin-bottom:10px}}
.stat-card p{{color:#8b8b9f;font-size:14px;font-weight:500}}
.stat-card.total h3{{color:#667eea}}
.stat-card.active h3{{color:#28a745}}
.stat-card.disabled h3{{color:#dc3545}}
.stat-card.expired h3{{color:#ffc107}}
.stat-card.cpu h3{{color:#ffc107}}
.stat-card.memory h3{{color:#e94560}}
.filter-bar{{display:flex;align-items:center;gap:15px;margin-bottom:30px;flex-wrap:wrap}}
.btn{{background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);color:#fff;border:none;padding:12px 24px;border-radius:12px;cursor:pointer;font-weight:600;font-size:14px;transition:all 0.3s}}
.btn:hover{{transform:translateY(-2px);box-shadow:0 6px 20px rgba(102,126,234,0.4)}}
.btn-refresh{{background:linear-gradient(135deg,#28a745 0%,#1e7e34 100%)}}
.btn-refresh:hover{{box-shadow:0 6px 20px rgba(40,167,69,0.4)}}
table{{width:100%;border-collapse:collapse;background:#1a1625;border-radius:20px;overflow:hidden;box-shadow:0 4px 20px rgba(0,0,0,0.3)}}
th,td{{padding:18px;text-align:left;border-bottom:1px solid #252238;font-size:14px}}
th{{background:#252238;font-weight:600;color:#8b8b9f;text-transform:uppercase;font-size:12px;letter-spacing:1px}}
tr:hover{{background:#252238}}
button{{background:#252238;color:#fff;border:none;padding:8px 12px;border-radius:8px;cursor:pointer;margin:2px;font-size:14px;transition:all 0.3s}}
button:hover{{background:linear-gradient(135deg,#667eea 0%,#764ba2 100%)}}
.status{{padding:6px 12px;border-radius:20px;font-size:12px;font-weight:600;display:inline-block}}
.status.active{{background:#28a745;color:#fff}}
.status.disabled{{background:#dc3545;color:#fff}}
.status.expired{{background:#ffc107;color:#000}}
.modal{{display:none;position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.85);backdrop-filter:blur(5px);justify-content:center;align-items:center;z-index:2000}}
.modal-content{{background:linear-gradient(135deg,#1a1625 0%,#252238 100%);padding:40px;border-radius:20px;min-width:450px;max-width:90%;max-height:90vh;overflow-y:auto;box-shadow:0 10px 40px rgba(0,0,0,0.5)}}
.modal-content h3{{margin-bottom:30px;color:#667eea;font-size:24px;font-weight:700}}
.modal-content input,.modal-content select{{width:100%;padding:14px;margin:8px 0;border:2px solid #252238;border-radius:12px;background:#0f0c29;color:#fff;font-size:14px}}
.modal-content input:focus,.modal-content select:focus{{outline:none;border-color:#667eea}}
.modal-content label{{display:block;margin-top:15px;color:#8b8b9f;font-size:13px;font-weight:500}}
.inbound-list{{max-height:200px;overflow-y:auto;background:#0f0c29;padding:15px;border-radius:12px;border:1px solid #252238}}
.limit-group{{display:grid;grid-template-columns:1fr 1fr;gap:20px}}
#toast{{position:fixed;bottom:30px;right:30px;background:#28a745;color:#fff;padding:16px 28px;border-radius:12px;display:none;z-index:9999;font-weight:600;box-shadow:0 6px 20px rgba(40,167,69,0.4)}}
.live-status{{background:linear-gradient(135deg,#1a1625 0%,#252238 100%);padding:30px;border-radius:20px;margin-bottom:30px;box-shadow:0 4px 20px rgba(0,0,0,0.3)}}
.live-status h2{{font-size:28px;font-weight:700;margin-bottom:15px;color:#28a745}}
.live-status .online-clients{{color:#8b8b9f;font-size:14px}}
.info-box{{background:#252238;padding:20px;border-radius:15px;margin-bottom:25px}}
.info-box p{{margin:8px 0;color:#8b8b9f;font-size:14px}}
.info-box strong{{color:#667eea}}
select{{background:#252238;color:#fff;border:2px solid #252238;padding:12px 20px;border-radius:12px;font-size:14px;cursor:pointer}}
select:focus{{outline:none;border-color:#667eea}}
.user-name{{font-size:24px;font-weight:700;margin-bottom:10px}}
.user-desc{{color:#8b8b9f;font-size:14px;line-height:1.6}}
</style>
</head><body>
<div class="sidebar">
<div class="sidebar-logo">GG</div>
<div class="sidebar-icon active" data-tab="users" onclick="showTab(null,'users')" title="Users">👥</div>
<div class="sidebar-icon" data-tab="devices" onclick="showTab(null,'devices')" title="Devices">📱</div>
<div class="sidebar-icon" data-tab="iplimit" onclick="showTab(null,'iplimit')" title="IP Logs">🌐</div>
{resellers_icon}
{owner_icon}
<div class="sidebar-icon" onclick="location.href='/logout'" title="Logout" style="margin-top:auto">🚪</div>
</div>

<div class="main-container">
<div class="topbar">
<div class="topbar-left">
<input type="text" class="search-box" placeholder="Search...">
</div>
<div class="topbar-right">
<button class="btn-pro">GO PRO</button>
<span style="color:#8b8b9f;margin-right:15px">Welcome, {username}</span>
<a href="/logout" style="color:#8b8b9f;text-decoration:none;padding:8px 15px;border-radius:8px;transition:all 0.3s" onmouseover="this.style.background='#252238';this.style.color='#fff'" onmouseout="this.style.background='transparent';this.style.color='#8b8b9f'">Logout</a>
</div>
</div>

<div class="content-area">

<div id="users" class="content active">
<h2>User Management</h2>
<div class="live-status">
<h2>{online_users_count} Online Now</h2>
<div class="online-clients">{online_users_count} Client(s) Online: {online_users_text if online_users_text else 'None'}</div>
</div>
<div class="stats-grid">
<div class="stat-card total"><h3>{total}</h3><p>Total Users</p></div>
<div class="stat-card cpu"><h3>{cpu_usage:.1f}%</h3><p>CPU Usage</p></div>
<div class="stat-card memory"><h3>{mem_usage:.1f}%</h3><p>Memory</p></div>
<div class="stat-card active"><h3>{active}</h3><p>Active</p></div>
<div class="stat-card disabled"><h3>{disabled}</h3><p>Disabled</p></div>
<div class="stat-card expired"><h3>{expired}</h3><p>Expired</p></div>
</div>
<div class="filter-bar">
<button class="btn" onclick="document.getElementById('addUserModal').style.display='flex'">➕ Add User</button>
<button class="btn btn-refresh" onclick="location.reload()">🔄 Refresh</button>
{filter_html}
</div>
<div style="overflow-x:auto">
<table><tr><th>Username</th><th>Status</th><th>Traffic</th><th>Expire</th><th>IPs</th><th>Owner</th><th>Actions</th></tr>
{user_rows}
</table>
</div>
</div>

<div id="devices" class="content">
<h2>Active Devices</h2>
<div class="stats">
<div class="stat"><h3>{unique_users}</h3><p>Online Users</p></div>
<div class="stat warning"><h3>{temp_banned}</h3><p>Temp Banned</p></div>
<div class="stat {'danger' if suspicious > 0 else ''}"><h3>{suspicious}</h3><p>Over Limit</p></div>
</div>
<div class="filter-bar">
<button class="btn btn-refresh" onclick="location.reload()">🔄 Refresh</button>
<button class="btn" style="background:#dc3545" onclick="if(confirm('Clear all IP logs?')){{xhr('POST','/api/clear-all',{{}},function(){{location.reload()}})}}">🗑️ Clear All</button>
</div>
<table><tr><th>User</th><th>IPs</th><th>Connected From</th><th>Actions</th></tr>
{device_rows}
</table>
</div>

<div id="iplimit" class="content">
<h2>IP Connection Logs (Live)</h2>
<div class="info-box">
<p>🔄 <strong>Smart Temp Ban:</strong> Over limit → Ban {BAN_DURATION}s → Check → Unban if OK</p>
<p>👢 <strong>Kick:</strong> Disconnects all devices and clears tracked IPs</p>
</div>
<div class="stats">
<div class="stat"><h3>{total_connections}</h3><p>Total Logs</p></div>
<div class="stat"><h3>{unique_users}</h3><p>Active Users</p></div>
</div>
<div class="filter-bar">
<button class="btn btn-refresh" onclick="location.reload()">🔄 Refresh</button>
</div>
<table><tr><th>Time</th><th>User</th><th>IP Address</th><th>Type</th></tr>
{ip_rows}
</table>
</div>

{resellers_section}

{owner_section}

</div></div>

<!-- Add User Modal -->
<div id="addUserModal" class="modal">
<div class="modal-content">
<h3>➕ Add New User</h3>
<form onsubmit="addUser(event)">
<label>Username:</label>
<input name="username" placeholder="Username" required>

<label>Data Limit (GB):</label>
<input name="data_limit" type="number" placeholder="Empty = Unlimited">

<label>Expire Days:</label>
<input name="expire_days" type="number" placeholder="Empty = Unlimited">

<div class="limit-group">
<div>
<label>Max IPs:</label>
<input name="max_ips" type="number" value="2" min="1" max="20">
</div>
<div>
<label>Max Devices:</label>
<input name="max_devices" type="number" value="3" min="1" max="20">
</div>
</div>

<label>Owner:</label>
<select name="owner">{owner_opts}</select>

<label>Inbounds:</label>
<div class="inbound-list">{inbound_checks}</div>

<div style="margin-top:20px">
<button type="submit" class="btn">✅ Create</button>
<button type="button" class="btn" style="background:#666" onclick="document.getElementById('addUserModal').style.display='none'">❌ Cancel</button>
</div>
</form>
</div></div>

<!-- Edit User Modal -->
<div id="editUserModal" class="modal">
<div class="modal-content">
<h3>✏️ Edit: <span id="editUserDisplay"></span></h3>
<form onsubmit="saveUser(event)">
<input name="username" id="editUsername" type="hidden">

<label>Data Limit (GB):</label>
<input name="data_limit" id="editDataLimit" type="number">

<label>Expire Days:</label>
<input name="expire_days" id="editExpireDays" type="number">

<div class="limit-group">
<div>
<label>Max IPs:</label>
<input name="max_ips" id="editMaxIps" type="number" value="2" min="1" max="20">
</div>
<div>
<label>Max Devices:</label>
<input name="max_devices" id="editMaxDevices" type="number" value="3" min="1" max="20">
</div>
</div>

<div style="margin-top:20px">
<button type="submit" class="btn">✅ Save</button>
<button type="button" class="btn" style="background:#666" onclick="document.getElementById('editUserModal').style.display='none'">❌ Cancel</button>
</div>
</form>
</div></div>

<!-- Set Limit Modal -->
<div id="setLimitModal" class="modal">
<div class="modal-content">
<h3>⚙️ Set Limits: <span id="limitUserDisplay"></span></h3>
<form onsubmit="saveLimits(event)">
<input name="username" id="limitUsername" type="hidden">
<div class="limit-group">
<div>
<label>Max IPs:</label>
<input name="max_ips" id="maxIps" type="number" value="2" min="1" max="20">
</div>
<div>
<label>Max Devices:</label>
<input name="max_devices" id="maxDevices" type="number" value="3" min="1" max="20">
</div>
</div>
<div style="margin-top:20px">
<button type="submit" class="btn">✅ Save</button>
<button type="button" class="btn" style="background:#666" onclick="document.getElementById('setLimitModal').style.display='none'">❌ Cancel</button>
</div>
</form>
</div></div>

{add_reseller_modal}

<div id="toast"></div>

<script>
function showTab(btn, id) {{
    document.querySelectorAll('.sidebar-icon').forEach(function(i) {{ i.classList.remove('active'); }});
    document.querySelectorAll('.content').forEach(function(c) {{ c.classList.remove('active'); }});
    if (id) {{
    document.getElementById(id).classList.add('active');
        var activeIcon = document.querySelector('.sidebar-icon[data-tab="' + id + '"]');
        if (activeIcon) activeIcon.classList.add('active');
    }}
}}

function toast(msg, isError) {{
    var t = document.getElementById('toast');
    t.textContent = msg;
    t.style.background = isError ? '#dc3545' : '#28a745';
    t.style.display = 'block';
    setTimeout(function() {{ t.style.display = 'none'; }}, 3000);
}}

function xhr(method, url, data, callback) {{
    var x = new XMLHttpRequest();
    x.open(method, url, true);
    x.setRequestHeader('Content-Type', 'application/json');
    x.onreadystatechange = function() {{
        if (x.readyState === 4) {{
            try {{
                var resp = x.responseText ? JSON.parse(x.responseText) : {{}};
                if (x.status >= 200 && x.status < 300 && !resp.error) {{
                    callback(null, resp);
                }} else {{
                    callback(resp.error || x.statusText || 'Error');
                }}
            }} catch(e) {{
                callback('Parse error');
            }}
        }}
    }};
    x.send(data ? JSON.stringify(data) : null);
}}

function filterByOwner() {{
    var owner = document.getElementById('ownerFilter').value;
    window.location.href = '/?filter=' + owner;
}}

function addUser(e) {{
    e.preventDefault();
    var f = e.target;
    var inbounds = [];
    f.querySelectorAll('input[name="inbound"]:checked').forEach(function(c) {{ inbounds.push(c.value); }});
    
    if (inbounds.length === 0) {{
        toast('Select at least one inbound!', true);
        return;
    }}
    
    xhr('POST', '/api/user', {{
        username: f.username.value,
        data_limit: f.data_limit.value ? parseInt(f.data_limit.value) * 1024 * 1024 * 1024 : null,
        expire_days: f.expire_days.value ? parseInt(f.expire_days.value) : null,
        max_ips: parseInt(f.max_ips.value) || 2,
        max_devices: parseInt(f.max_devices.value) || 3,
        owner: f.owner.value,
        inbounds: inbounds
    }}, function(err) {{
        if (err) {{ toast('Error: ' + err, true); }}
        else {{ toast('User created!'); setTimeout(function(){{ location.reload(); }}, 1000); }}
    }});
}}

function editUser(username, maxIps, maxDevices) {{
    document.getElementById('editUsername').value = username;
    document.getElementById('editUserDisplay').textContent = username;
    document.getElementById('editMaxIps').value = maxIps || 2;
    document.getElementById('editMaxDevices').value = maxDevices || 3;
    document.getElementById('editUserModal').style.display = 'flex';
}}

function saveUser(e) {{
    e.preventDefault();
    var f = e.target;
    xhr('PUT', '/api/edit-user/' + f.username.value, {{
        data_limit: f.data_limit.value ? parseInt(f.data_limit.value) * 1024 * 1024 * 1024 : null,
        expire_days: f.expire_days.value ? parseInt(f.expire_days.value) : null,
        max_ips: parseInt(f.max_ips.value) || 2,
        max_devices: parseInt(f.max_devices.value) || 3
    }}, function(err) {{
        if (err) {{ toast('Error', true); }}
        else {{ toast('User updated!'); location.reload(); }}
    }});
}}

function copyLink(username) {{
    xhr('GET', '/api/link/' + username, null, function(err, data) {{
        if (err || !data.link) {{ toast('Link not available', true); return; }}
        if (navigator.clipboard) {{
            navigator.clipboard.writeText(data.link).then(function() {{ toast('Link copied!'); }});
        }} else {{
            prompt('Copy:', data.link);
        }}
    }});
}}

function kickUser(username) {{
    if (!confirm('Kick all devices for ' + username + '?')) return;
    xhr('POST', '/api/kick/' + username, {{}}, function(err) {{
        if (err) {{ toast('Error', true); }} else {{ toast('All devices kicked!'); location.reload(); }}
    }});
}}

function clearIPs(username) {{
    if (!confirm('Clear tracked IPs for ' + username + '?')) return;
    xhr('POST', '/api/clear-ips/' + username, {{}}, function(err) {{
        if (err) {{ toast('Error', true); }} else {{ toast('IPs cleared!'); location.reload(); }}
    }});
}}

function banUser(username) {{
    if (!confirm('Ban ' + username + '?')) return;
    xhr('POST', '/api/ban/' + username, {{}}, function(err) {{
        if (err) {{ toast('Error', true); }} else {{ toast('User banned!'); location.reload(); }}
    }});
}}

function deleteUser(username) {{
    if (!confirm('DELETE ' + username + '?')) return;
    xhr('DELETE', '/api/user/' + username, null, function(err) {{
        if (err) {{ toast('Error', true); }} else {{ toast('Deleted!'); location.reload(); }}
    }});
}}

function setLimit(username, maxIps, maxDevices) {{
    document.getElementById('limitUsername').value = username;
    document.getElementById('limitUserDisplay').textContent = username;
    document.getElementById('maxIps').value = maxIps || 2;
    document.getElementById('maxDevices').value = maxDevices || 3;
    document.getElementById('setLimitModal').style.display = 'flex';
}}

function saveLimits(e) {{
    e.preventDefault();
    var f = e.target;
    xhr('POST', '/api/settings/' + f.username.value, {{
        max_ips: parseInt(f.max_ips.value) || 2,
        max_devices: parseInt(f.max_devices.value) || 3
    }}, function(err) {{
        if (err) {{ toast('Error', true); }} else {{ toast('Saved!'); location.reload(); }}
    }});
}}

function addReseller(e) {{
    e.preventDefault();
    var f = e.target;
    xhr('POST', '/api/reseller', {{ username: f.username.value, password: f.password.value }}, function(err) {{
        if (err) {{ toast('Error', true); }} else {{ toast('Reseller created!'); location.reload(); }}
    }});
}}

function deleteReseller(username) {{
    if (!confirm('Delete reseller ' + username + '?')) return;
    xhr('DELETE', '/api/reseller/' + username, null, function(err) {{
        if (err) {{ toast('Error', true); }} else {{ toast('Deleted!'); location.reload(); }}
    }});
}}

function changePassword(e, targetUser) {{
    e.preventDefault();
    var newPass = document.getElementById('admin_new_pass').value;
    xhr('POST', '/api/change-password', {{ username: targetUser, password: newPass }}, function(err) {{
        if (err) {{ toast('Error: Owner only!', true); }} else {{ toast('Password changed for ' + targetUser + '!'); document.getElementById('admin_new_pass').value = ''; }}
    }});
}}

function changeResellerPassword(e) {{
    e.preventDefault();
    var targetUser = document.getElementById('reseller_select').value;
    var newPass = document.getElementById('reseller_new_pass').value;
    if (!targetUser) {{ toast('Select a reseller!', true); return; }}
    xhr('POST', '/api/change-password', {{ username: targetUser, password: newPass }}, function(err) {{
        if (err) {{ toast('Error: Owner only!', true); }} else {{ toast('Password changed for ' + targetUser + '!'); document.getElementById('reseller_new_pass').value = ''; }}
    }});
}}
</script>
</body></html>'''
    return html

class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args): pass
    
    def send_html(self, html, code=200):
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(html.encode())
    
    def send_json(self, data, code=200):
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode())
    
    def get_session(self):
        cookie = self.headers.get("Cookie", "")
        for c in cookie.split(";"):
            if "session=" in c:
                return c.split("=")[1].strip()
        return None
    
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)
        session_id = self.get_session()
        
        if path == "/logout":
            if session_id in sessions: del sessions[session_id]
            self.send_response(302)
            self.send_header("Location", "/")
            self.send_header("Set-Cookie", "session=; Max-Age=0")
            self.end_headers()
            return
        
        if path.startswith("/api/link/"):
            username = path.split("/")[-1]
            link = get_user_link(username)
            self.send_json({"link": link})
            return
        
        if path == "/api/inbounds":
            self.send_json(get_inbounds())
            return
        
        if not session_id or session_id not in sessions:
            self.send_html(self.login_page())
            return
        
        filter_owner = query.get("filter", [None])[0]
        self.send_html(build_html(session_id, filter_owner))
    
    def do_POST(self):
        global ip_logs, device_logs
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode() if length else ""
        path = urlparse(self.path).path
        session_id = self.get_session()
        
        if path == "/login":
            try:
                params = parse_qs(body)
                username = params.get("username", [""])[0]
                password = params.get("password", [""])[0]
                pwd_hash = hashlib.md5(password.encode()).hexdigest()
                
                if panel_data["users"].get(username) == pwd_hash or panel_data.get("resellers", {}).get(username) == pwd_hash:
                    session_id = hashlib.md5(f"{username}{time.time()}".encode()).hexdigest()
                    sessions[session_id] = {"user": username}
                    log(f"Login: {username}")
                    self.send_response(302)
                    self.send_header("Location", "/")
                    self.send_header("Set-Cookie", f"session={session_id}; Path=/; HttpOnly")
                    self.end_headers()
                    return
            except: pass
            self.send_html(self.login_page("Invalid credentials"), 401)
            return
        
        if not session_id or session_id not in sessions:
            self.send_json({"error": "Unauthorized"}, 401)
            return
        
        current_user = sessions[session_id].get("user", "admin")
        
        try:
            data = json.loads(body) if body and body.startswith("{") else {}
        except:
            data = {}
        
        if path == "/api/user":
            username = data.get("username")
            inbounds_list = data.get("inbounds", [])
            if not username:
                self.send_json({"error": "Username required"}, 400)
                return
            if not inbounds_list:
                self.send_json({"error": "Select inbound"}, 400)
                return
            
            owner = data.get("owner", current_user) if current_user == "admin" else current_user
            max_ips = data.get("max_ips", 2)
            max_devices = data.get("max_devices", 3)
            
            inbound_data = get_inbounds()
            proxies = {}
            inbounds_by_proto = {}
            
            for inb in inbound_data:
                if inb["tag"] in inbounds_list:
                    proto = inb["protocol"]
                    if proto not in inbounds_by_proto:
                        inbounds_by_proto[proto] = []
                    inbounds_by_proto[proto].append(inb["tag"])
                    if proto == "vless":
                        proxies["vless"] = {"id": str(uuid.uuid4())}
                    elif proto == "vmess":
                        proxies["vmess"] = {"id": str(uuid.uuid4())}
                    elif proto == "trojan":
                        proxies["trojan"] = {"password": gen_password()}
            
            if not proxies:
                proxies = {"vless": {"id": str(uuid.uuid4())}}
                inbounds_by_proto = {"vless": inbounds_list}
            
            payload = {"username": username, "proxies": proxies, "inbounds": inbounds_by_proto, "status": "active"}
            if data.get("data_limit"): payload["data_limit"] = data["data_limit"]
            if data.get("expire_days"): payload["expire"] = int(time.time()) + (data["expire_days"] * 86400)
            
            result = api_post("/api/user", payload)
            
            if result and "username" in result:
                panel_data.setdefault("clients", {})[username] = owner
                user_settings[username] = {"max_ips": max_ips, "max_devices": max_devices}
                save_data()
                self.send_json({"ok": True})
            else:
                self.send_json({"error": "Failed"}, 400)
            return
        
        if path.startswith("/api/kick/"):
            username = path.split("/")[-1]
            kick_user(username)
            self.send_json({"ok": True})
            return
        
        if path.startswith("/api/clear-ips/"):
            username = path.split("/")[-1]
            clear_user_ips(username)
            self.send_json({"ok": True})
            return
        
        if path == "/api/clear-all":
            ip_logs = []
            device_logs = {}
            log("🧹 Cleared all logs")
            self.send_json({"ok": True})
            return
        
        if path.startswith("/api/reset/"):
            username = path.split("/")[-1]
            api_post(f"/api/user/{username}/reset", {})
            self.send_json({"ok": True})
            return
        
        if path.startswith("/api/ban/"):
            username = path.split("/")[-1]
            api_put(f"/api/user/{username}", {"status": "disabled"})
            self.send_json({"ok": True})
            return
        
        if path == "/api/reseller":
            if current_user not in ["admin", "owner"]:
                self.send_json({"error": "Admin only"}, 403)
                return
            username = data.get("username")
            password = data.get("password")
            if username and password:
                panel_data.setdefault("resellers", {})[username] = hashlib.md5(password.encode()).hexdigest()
                save_data()
                self.send_json({"ok": True})
            else:
                self.send_json({"error": "Missing data"}, 400)
            return
        if path == "/api/change-password":
            if current_user != "owner":
                self.send_json({"error": "Owner only"}, 403)
                return
            target_user = data.get("username")
            new_password = data.get("password")
            if target_user and new_password:
                pwd_hash = hashlib.md5(new_password.encode()).hexdigest()
                if target_user == "admin":
                    panel_data["users"]["admin"] = pwd_hash
                elif target_user in panel_data.get("resellers", {}):
                    panel_data["resellers"][target_user] = pwd_hash
                else:
                    self.send_json({"error": "User not found"}, 404)
                    return
                save_data()
                log(f"Owner changed password for: {target_user}")
                self.send_json({"ok": True})
            else:
                self.send_json({"error": "Missing data"}, 400)
            return

        
        if path.startswith("/api/settings/"):
            username = path.split("/")[-1]
            user_settings[username] = {"max_ips": data.get("max_ips", 2), "max_devices": data.get("max_devices", 3)}
            save_data()
            self.send_json({"ok": True})
            return
        
        self.send_json({"error": "Not found"}, 404)
    
    def do_PUT(self):
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode() if length else ""
        path = urlparse(self.path).path
        data = json.loads(body) if body else {}
        
        if path.startswith("/api/edit-user/"):
            username = path.split("/")[-1]
            payload = {}
            if data.get("data_limit"): payload["data_limit"] = data["data_limit"]
            if data.get("expire_days"): payload["expire"] = int(time.time()) + (data["expire_days"] * 86400)
            if payload: api_put(f"/api/user/{username}", payload)
            
            if username not in user_settings: user_settings[username] = {}
            user_settings[username]["max_ips"] = data.get("max_ips", 2)
            user_settings[username]["max_devices"] = data.get("max_devices", 3)
            save_data()
            self.send_json({"ok": True})
            return
        
        self.send_json({"error": "Not found"}, 404)
    
    def do_DELETE(self):
        path = urlparse(self.path).path
        session_id = self.get_session()
        current_user = sessions.get(session_id, {}).get("user", "admin")
        
        if path.startswith("/api/user/"):
            username = path.split("/")[-1]
            result = api_delete(f"/api/user/{username}")
            if result:
                panel_data.get("clients", {}).pop(username, None)
                user_settings.pop(username, None)
                save_data()
            self.send_json({"ok": result})
            return
        
        if path.startswith("/api/reseller/"):
            if current_user not in ["admin", "owner"]:
                self.send_json({"error": "Admin only"}, 403)
                return
            username = path.split("/")[-1]
            panel_data.get("resellers", {}).pop(username, None)
            save_data()
            self.send_json({"ok": True})
            return
        
        self.send_json({"error": "Not found"}, 404)
    
    def login_page(self, error=""):
        err_html = f'<p style="color:#dc3545">{error}</p>' if error else ""
        return f'''<!DOCTYPE html>
<html><head><title>GGateShop Panel</title>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<style>
body{{font-family:Arial;background:#1a1a2e;color:#fff;display:flex;justify-content:center;align-items:center;min-height:100vh;margin:0}}
.login{{background:#16213e;padding:40px;border-radius:10px;text-align:center;min-width:300px}}
h1{{color:#e94560;margin-bottom:30px}}
input{{width:100%;padding:12px;margin:10px 0;border:1px solid #0f3460;border-radius:5px;background:#1a1a2e;color:#fff;box-sizing:border-box}}
button{{width:100%;padding:12px;background:#e94560;color:#fff;border:none;border-radius:5px;cursor:pointer;font-size:16px;margin-top:10px}}
</style></head><body>
<div class="login">
<h1>🛒 GGateShop</h1>
{err_html}
<form method="POST" action="/login">
<input name="username" placeholder="Username" required>
<input name="password" type="password" placeholder="Password" required>
<button type="submit">Login</button>
</form>
<p style="margin-top:20px;color:#888">v3.9</p>
</div></body></html>'''

async def monitor_logs():
    global ip_logs, device_logs, marzban_token
    
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE
    
    while True:
        try:
            if not marzban_token: get_token()
            
            url = f"wss://panel.irspd.ir:8000/api/core/logs?token={marzban_token}"
            log("WebSocket connecting...")
            
            async with websockets.connect(url, ssl=ssl_ctx) as ws:
                log("WebSocket connected!")
                async for msg in ws:
                    if "accepted" in msg.lower():
                        ip_match = re.search(r'from\s+(\d+\.\d+\.\d+\.\d+)', msg)
                        user_match = re.search(r'email:\s*(\S+)', msg, re.IGNORECASE)
                        
                        if ip_match and user_match:
                            ip = ip_match.group(1)
                            log_user = re.sub(r'[^a-zA-Z0-9_.-]', '', user_match.group(1))
                            clean_user = get_clean_username(log_user)
                            
                            log(f"📡 {clean_user} from {ip}")
                            
                            ip_logs.append({"time": datetime.now().strftime("%H:%M:%S"), "user": clean_user, "ip": ip, "type": "connect"})
                            ip_logs = ip_logs[-500:]
                            
                            if log_user not in device_logs:
                                device_logs[log_user] = set()
                            device_logs[log_user].add(ip)
                            
                            max_ips = user_settings.get(clean_user, {}).get("max_ips", 2)
                            
                            if len(device_logs[log_user]) > max_ips:
                                if clean_user not in banned_users:
                                    log(f"⚠️ {clean_user} OVER LIMIT: {len(device_logs[log_user])}/{max_ips} - TEMP BAN {BAN_DURATION}s")
                                    ban_user(log_user)
                        
        except Exception as e:
            log(f"WebSocket error: {e}")
            await asyncio.sleep(5)

async def main_async():
    await asyncio.gather(
        monitor_logs(),
        check_banned_users()
    )

def run_async():
    asyncio.run(main_async())

def main():
    load_data()
    get_token()
    threading.Thread(target=run_async, daemon=True).start()
    
    print("=" * 50)
    print("   GGateShop Panel v3.9 - Kick Devices")
    print("=" * 50)
    print(f"URL: http://0.0.0.0:{PORT}")
    print("Login: admin / admin")
    print("=" * 50)
    
    server = HTTPServer(("0.0.0.0", PORT), Handler)
    log(f"Server on port {PORT}")
    server.serve_forever()

if __name__ == "__main__":
    import warnings
    warnings.filterwarnings("ignore")
    import urllib3
    urllib3.disable_warnings()
    main()
