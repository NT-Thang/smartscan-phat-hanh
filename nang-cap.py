#!/usr/bin/env python3
"""Thử đúng tệp cài sẽ phát hành, theo đường cập nhật thật của người dùng: bản cũ 1 (0.9.17, chụp là lỗi) để lại trang chưa xử lý, lên bản cũ 2 (0.9.18, không mở được), rồi lên bản mới.
Bản phát hành không cho gỡ lỗi nên đọc chữ và bấm trên màn hình như người dùng. python3 nang-cap.py <số hiệu mới>; cần cu1.apk cu2.apk moi.apk"""
import re, subprocess, sys, time
PKG = 'org.smartscan.offline'; so = sys.argv[1]; bad = 0
def adb(*a, t=240): r = subprocess.run(['adb', *a], capture_output=True, timeout=t); return (r.stdout + r.stderr).decode('utf-8', 'replace').strip()
def nut():
    adb('shell', 'uiautomator', 'dump', '/sdcard/u.xml'); o = []
    for n in re.findall(r'<node [^>]*>', adb('shell', 'cat', '/sdcard/u.xml')):
        g = lambda k: (re.search(k + r'="([^"]*)"', n) or [0, ''])[1]; t = g('text') or g('content-desc'); b = re.search(r'bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', n)
        if t and b: o.append((t, [int(v) for v in b.groups()]))
    return o
def chu(): return ' | '.join(t for t, _ in nut())
def doi(mau, giay):
    e = time.time() + giay; t = ''
    while time.time() < e:
        t = chu()
        if re.search(mau, t): return t
        time.sleep(3)
    return t
def cham(mau, giay=40, cuoi=False):
    e = time.time() + giay
    while time.time() < e:
        l = [b for t, b in nut() if re.fullmatch(mau, t)]
        if l: b = l[-1 if cuoi else 0]; adb('shell', 'input', 'tap', str((b[0] + b[2]) // 2), str((b[1] + b[3]) // 2)); return True
        time.sleep(2)
    return False
def mo(): adb('shell', 'am', 'start', '-W', '-n', f'{PKG}/.MainActivity'); time.sleep(10)
def anh(n): open(f'ket-qua/{n}.png', 'wb').write(subprocess.run(['adb', 'exec-out', 'screencap', '-p'], capture_output=True).stdout)
def kq(ten, ok, them=''):
    global bad; bad += not ok; print(('ĐẠT  ' if ok else 'HỎNG ') + ten, str(them)[:500], flush=True)
# tắt mạng: có mạng thì bản cũ thấy bản mới hơn trên kho, dải nhắc cập nhật hiện ra làm lệch chỗ bấm
adb('shell', 'cmd', 'connectivity', 'airplane-mode', 'enable'); adb('shell', 'svc', 'wifi', 'disable'); adb('shell', 'svc', 'data', 'disable')
adb('uninstall', PKG); r = adb('install', '-g', 'cu1.apk'); print('cài bản cũ:', r[-80:])
if 'NO_MATCHING_ABIS' in r: print('BỎ QUA: máy ảo này không chạy được thư viện của điện thoại'); sys.exit(0)
mo(); doi('Quét tài liệu', 60); ok = cham('Quét tài liệu') or cham('Quét'); time.sleep(12); ok = ok and cham('Chụp', 90); time.sleep(15); a = chu(); print('bản cũ 1 sau khi chụp:', a[:400]); anh('nc-1'); kq('Bản cũ 1: chụp được một ảnh bằng tay', ok); cham('Xong', 20); time.sleep(5); b = chu(); print('bản cũ 1, tài liệu:', b[:300])
adb('shell', 'input', 'keyevent', 'HOME'); time.sleep(4); adb('shell', 'am', 'force-stop', PKG); r = adb('install', '-r', '-g', 'cu2.apk'); print('lên bản cũ 2:', r[-60:]); mo(); c = doi('SmartScan Offline|Thư viện|ERR_|không khả dụng|not available|not be loaded|Bắt đầu dùng', 90); print('bản cũ 2:', c[:300]); anh('nc-2'); print('  bản cũ 2:', 'KHÔNG MỞ ĐƯỢC, hiện trang lỗi như máy người dùng' if re.search('ERR_|không khả dụng|not available|not be loaded', c) else 'mở được' if re.search('Thư viện|Bắt đầu dùng', c) else 'không đọc được màn hình')
adb('shell', 'am', 'force-stop', PKG); adb('logcat', '-c'); r = adb('install', '-r', '-g', 'moi.apk'); print('lên bản mới:', r[-60:]); kq('Cài đè bản mới', 'Success' in r); mo(); d = doi('Máy này chạy tốt|chưa chạy được', 180); anh('nc-3'); kq('Bản mới mở được, tự kiểm tra đạt', 'Máy này chạy tốt' in d, d[-400:])
cham('Bắt đầu dùng|Đóng|Để sau', 15); time.sleep(3); e = doi(r'1 trang|\d+ trang', 40); anh('nc-4'); print('thư viện:', e[:400]); t = [x for x, _ in nut() if re.search(r'\d+ trang', x)]; kq('Tài liệu chụp ở bản cũ còn trong thư viện', bool(t), t)
if t: w, c = map(int, re.findall(r'(\d+)x(\d+)', adb('shell', 'wm', 'size'))[-1]); adb('shell', 'input', 'swipe', str(w // 2), str(c * 6 // 10), str(w // 2), str(c * 35 // 100), '600'); time.sleep(2); cham(re.escape(t[0]), 10); time.sleep(4); f = doi(r'Trang 1\b', 90); anh('nc-5'); kq('Trang lỗi ở bản cũ đã được xử lý lại', 'Trang 1' in f and not re.search('Chưa xử lý|lỗi', f), f[:300])
adb('shell', 'input', 'keyevent', 'HOME'); time.sleep(3); adb('shell', 'am', 'force-stop', PKG); mo(); g = doi('Thư viện', 40); kq('Tắt hẳn, mở lại lần nữa vẫn vào được', 'Thư viện' in g and 'ERR_' not in g, g[:200])
v = re.search(r'versionName=(\S+)', adb('shell', 'dumpsys', 'package', PKG)); l = [x for x in adb('logcat', '-d').split('\n') if re.search(r'FATAL EXCEPTION|Fatal signal|ANR in org\.smartscan', x) and 'FATAL EXCEPTION: UiAutomation' not in x]  # UiAutomation là luồng của công cụ bấm màn hình, không phải ứng dụng
kq('Đúng số hiệu, không sập', bool(v) and v[1] == so and not l, [v and v[1], l[:3]])
print('KẾT QUẢ cập nhật:', 'đạt' if not bad else f'{bad} hỏng'); sys.exit(1 if bad else 0)
