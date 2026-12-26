#!/usr/bin/env python3
"""Chạy thử tệp cài SmartScan trên máy ảo Android thật (adb + giao thức gỡ lỗi WebView). python3 thu.py <tệp cài> ; kết quả ở thư mục ket-qua."""
import asyncio, base64, json, os, re, subprocess, sys, time, urllib.request
import websockets
HERE = os.path.dirname(os.path.abspath(__file__)); PKG = 'org.smartscan.offline'; OUT = 'ket-qua'; os.makedirs(OUT, exist_ok=True); info = {}; bad = 0; res = []; URL = sys.argv[2] if sys.argv[1] == '--url' else None
def adb(*a, bin=False, t=120):
    if URL: return b'' if bin else ''
    r = subprocess.run(['adb', *a], capture_output=True, timeout=t); return r.stdout if bin else (r.stdout + r.stderr).decode('utf-8', 'replace').strip()
def shot(n): open(f'{OUT}/{n}.png', 'wb').write(adb('exec-out', 'screencap', '-p', bin=True))
def b64(f): return base64.b64encode(open(f'{HERE}/{f}', 'rb').read()).decode()
def ui(): adb('shell', 'uiautomator', 'dump', '/sdcard/u.xml'); return re.findall(r'(?:text|content-desc)="([^"]+)"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', adb('shell', 'cat', '/sdcard/u.xml'))
def he_thong(): # hộp "không phản hồi" của ứng dụng hệ thống trên máy ảo chậm
    for _ in range(3):
        m = [x for x in ui() if x[0] == 'Wait']
        if not m: return
        b = [int(v) for v in m[0][1:]]; adb('shell', 'input', 'tap', str((b[0] + b[2]) // 2), str((b[1] + b[3]) // 2)); time.sleep(2)
class Page:
    async def open(self):
        url = URL
        for _ in range(0 if URL else 60):
            pid = adb('shell', 'pidof', PKG).split()
            if pid:
                adb('forward', 'tcp:9333', f'localabstract:webview_devtools_remote_{pid[0]}')
                try:
                    l = [x for x in json.load(urllib.request.urlopen('http://127.0.0.1:9333/json', timeout=5)) if x.get('type') == 'page' and 'localhost' in x['url']]
                    if l: url = l[0]['webSocketDebuggerUrl']; break
                except Exception: pass
            time.sleep(2)
        if not url: raise RuntimeError('Không kết nối được WebView')
        self.ws = await websockets.connect(url, max_size=None, ping_interval=None, open_timeout=30); self.n = 0
    async def js(self, code, t=240):
        self.n += 1; me = self.n; src = '(async()=>{try{const C=(m,a)=>Bridge.call(m,a);const cho=ms=>new Promise(r=>setTimeout(r,ms));const toi=async(f,ms=60000)=>{const e=Date.now()+ms;for(;;){const v=await f();if(v)return v;if(Date.now()>e)throw new Error("Quá giờ: "+f);await cho(150)}};return JSON.stringify({v:await(async()=>{' + code + '})()})}catch(e){return JSON.stringify({e:String(e&&e.message||e)})}})()'
        await self.ws.send(json.dumps({'id': me, 'method': 'Runtime.evaluate', 'params': {'expression': src, 'awaitPromise': True, 'returnByValue': True}}))
        while True:
            m = json.loads(await asyncio.wait_for(self.ws.recv(), t))
            if m.get('id') == me: break
        r = m.get('result', {}).get('result', {})
        if 'value' not in r: raise RuntimeError(json.dumps(m)[:300])
        d = json.loads(r['value'])
        if 'e' in d: raise RuntimeError(d['e'])
        return d.get('v')
def need(c, m):
    if not c: raise AssertionError(m if isinstance(m, str) else json.dumps(m, ensure_ascii=False)[:500])
async def mo(p):
    # Máy ảo vừa khởi động có khi chưa kịp vẽ cửa sổ. Không vào được thì in rõ nguyên nhân; chỉ mở lại một lần khi ứng dụng không sập
    for lan in (1, 2):
        k = adb('shell', 'am', 'start', '-W', '-n', f'{PKG}/.MainActivity'); await asyncio.sleep(6); he_thong()
        try: await p.open(); return
        except RuntimeError as e:
            c = adb('logcat', '-b', 'crash', '-d'); print(f'KHÔNG MỞ ĐƯỢC lần {lan}: {e} | am start: {" ".join(k.split())[:300]} | tiến trình: {adb("shell", "pidof", PKG) or "không chạy"} | cửa sổ: {adb("shell", "dumpsys window | grep -E mCurrentFocus")[:200]}', flush=True)
            print('NHẬT KÝ SẬP:', c[-2500:] or 'trống', flush=True); print('NHẬT KÝ:', '\n'.join(l for l in adb('logcat', '-d').split('\n') if re.search('smartscan|ActivityManager|chromium|WebView|ANR', l))[-3500:], flush=True); shot(f'khong-mo-{lan}')
            if PKG in c or lan == 2: raise
            adb('shell', 'am', 'force-stop', PKG); time.sleep(5)
def ly_do(): # dòng hệ thống nêu lý do dừng tiến trình đứng riêng, không để bị cắt mất
    l = adb('logcat', '-d').split('\n'); return '\n'.join([y for y in l if re.search(r'Killing \d+:org\.smartscan|Process org\.smartscan\S* .*died|depends on provider|Fatal signal|FATAL EXCEPTION|am_kill|lowmemorykiller|lmkd', y)][-12:]) or 'không có dòng nào'
BUOC = os.environ.get('BUOC', '') # chỉ chạy các bước có tên khớp, để tìm lỗi cho nhanh
async def step(name, f):
    global bad; t = time.time()
    if BUOC and not re.search(BUOC, name): return
    try: r = await f(); ok = True
    except Exception as e: r = f'{type(e).__name__}: {e}'[:900]; ok = False; bad += 1; shot(f'hong-{bad}')
    if not ok and 'ConnectionClosed' in r: # máy ảo treo hay ứng dụng sập: hỏi máy, treo thì in những dòng cuối rồi thôi
        try: song = adb('shell', 'echo', 'con-song', t=25)
        except Exception as e: song = f'không trả lời ({type(e).__name__})'
        l = [x for x in open(f'{OUT}/logcat-lien.txt', encoding='utf8', errors='replace').read().split('\n') if not re.search('CompatChange|GnssLocation|WifiHAL|AppsFilter', x)]; print('MẤT NỐI, máy ảo:', song, '| dòng cuối:\n' + '\n'.join(l[-70:])[:9000], flush=True)
        if 'con-song' not in song: print(f'HỎNG {name}: máy ảo treo hẳn', flush=True); print(f'KẾT QUẢ Android SDK {info.get("sdk")}: máy ảo treo', flush=True); os._exit(3)
    res.append(('ĐẠT  ' if ok else 'HỎNG ') + f'{name} [{time.time() - t:.1f}s] {r if r is not None else ""}'); print(res[-1], flush=True)
async def main():
    p = Page(); D = {}; print(adb('root')); time.sleep(4); adb('wait-for-device'); print(adb('install', '-r', '-g', sys.argv[1], t=300)); adb('shell', 'settings', 'put', 'global', 'hide_error_dialogs', '1'); adb('shell', 'svc', 'wifi', 'disable'); adb('shell', 'svc', 'data', 'disable'); adb('logcat', '-c'); theo = subprocess.Popen(['adb', 'logcat', '-v', 'time'], stdout=open(f'{OUT}/logcat-lien.txt', 'wb'), stderr=subprocess.DEVNULL) # ghi ra máy chủ: máy ảo treo hẳn vẫn còn những dòng cuối
    await mo(p); await asyncio.sleep(6); shot('01-mo')
    try: await p.js('return 1')
    except Exception as e: # máy ảo mới bật có khi mất tiến trình vẽ của WebView: ghi rõ vì sao, chỉ cho nối lại một lần và không bỏ qua nếu chính ứng dụng sập
        c = adb('logcat', '-b', 'crash', '-d'); print(f'MẤT NỐI ngay sau khi mở: {type(e).__name__} | tiến trình: {adb("shell", "pidof", PKG) or "không chạy"}'); print('LÝ DO HỆ THỐNG GHI:', ly_do()); print('VÌ SAO:', '\n'.join(l for l in adb('logcat', '-d').split('\n') if re.search(r'smartscan|sandboxed_process|WebView|chromium|lowmemorykiller|lmkd|died|Killing', l))[-5000:]); print('SẬP:', c[-2500:] or 'trống', flush=True)
        if PKG in c: raise
        await mo(p); await asyncio.sleep(6)
    s = await p.js('return await C("state")'); info.update(s['info']); full = info.get('webview', 0) >= 105; print(f"Android SDK {info.get('sdk')}, WebView {info.get('webview')}, bản {info.get('version')}, thư viện native {info.get('nativeOcr')}", flush=True)
    async def tu():
        r = await p.js('return await C("self.test")', 300); need(r['ok'], r); return r
    await step('Tự kiểm tra: khung viền, cắt trang, nắn mép, làm sạch', tu)
    async def nhap():
        r = await p.js(f'const d=await C("doc.new",{{name:"Thử"}});const g=await C("import.page",{{doc:d.id,b64:"{b64("canh.jpg")}"}});await C("wait",{{ms:120000}});const k=await C("page.detect",{{doc:d.id,page:g.id}});await C("page.edit",{{doc:d.id,page:g.id,quad:k[0],mode:"auto",filter:"auto"}});const n=await C("wait",{{ms:120000}});const x=await C("doc",{{doc:d.id}});return {{id:d.id,n,p:x.pages[0]}}', 200); need(r['n'] == 0 and r['p'].get('img') and r['p'].get('quad'), r); D.update(id=r['id'], p=r['p']['id']); q = r['p']['quad']; need(max(abs(a - b) for a, b in zip(q, CANH)) < .03, ['khung lệch', q]); return f"trang {r['p']['w']}x{r['p']['h']}, khung {[round(v, 3) for v in q]}"
    await step('Nhập ảnh chụp trang giấy trên bàn: tự cắt đúng tờ giấy', nhap)
    I = lambda: json.dumps(D['id']); G = lambda: json.dumps(D['p'])
    async def loc():
        r = await p.js(f'''const o={{}};for(const f of ["original","lighten","boost","auto","shadow","bw","gray","eco","magic","text","super","small","pen","board","detail","photo","denoise","screen","invert"]){{const r=await C("page.preview",{{doc:{I()},page:{G()},filter:f}});const b=await(await fetch(r.url)).blob();const i=await createImageBitmap(b);const c=document.createElement("canvas");c.width=60;c.height=85;const g=c.getContext("2d");g.drawImage(i,0,0,60,85);const a=g.getImageData(0,0,60,85).data;let s=0;for(let k=0;k<a.length;k+=4)s+=a[k];o[f]=Math.round(s/(a.length/4))}}return o''', 400); need(r['auto'] > 235 and r['original'] < r['auto'] - 20 and r['invert'] < 80 and len(set(r.values())) > 10, r); return r
    await step('19 chế độ ảnh, độ sáng từng chế độ', loc)
    async def sua():
        r = await p.js(f'const a=await C("page.edit",{{doc:{I()},page:{G()},filter:"boost",faint:false}});const b=await C("page.edit",{{doc:{I()},page:{G()},filter:"auto",faint:true}});const t=await C("page.thumbs",{{doc:{I()},page:{G()}}});const d=await C("page.detect",{{doc:{I()},page:{G()}}});return [a.rev,b.rev,Object.keys(t).length,d.length]', 300); need(r[1] > r[0] and r[2] >= 8 and r[3] == 1, r); return r
    await step('Đổi chế độ, hình xem trước, dò lại mép', sua)
    if full:
        async def ocr():
            r = await p.js(f'''const x=await C("doc",{{doc:{I()}}});const o=await Ocr.page(x.id,x.pages[0],{{}});await C("ocr.set",{{doc:x.id,page:x.pages[0].id,data:o,state:1}});return o.text''', 400); need('NỘI QUY PHÒNG ĐỌC' in r and 'Giữ gìn tài liệu' in r, r[:300]); D['vb'] = D['id']; return f"{len(r)} ký tự" 
        await step('Đọc chữ tiếng Việt', ocr)
        async def xuat():
            r = await p.js(f'''const o={{}};for(const [k,m,a] of [["pdf","export.pdf",{{}}],["word-vi-tri","export.docx",{{mode:"vitri"}}],["word-anh","export.docx",{{mode:"image"}}]]){{try{{o[k]=(await C(m,{{doc:{json.dumps(D['vb'])},name:"thu "+k,to:"lib",...a}})).size}}catch(e){{o[k]="LỖI "+e.message}}}}return o''', 400); need(all(isinstance(v, int) and v > 3000 for v in r.values()), r); return r
        await step('Xuất PDF, Word, Word giữ vị trí', xuat)
    async def quet():
        await p.js('window.__e={n:0,q:0,s:0,loi:[],hint:""};Bridge.on("scan",d=>{__e.n++;if(d.quad)__e.q++;__e.hint=d.hint;__e.ms=d.ms});Bridge.on("shot",()=>__e.s++);Bridge.on("shotError",d=>__e.loi.push(d.error));Bridge.on("pageError",d=>__e.loi.push(d.error));await C("settings.set",{s:{cam:{auto:false,flash:"off"},den:1}});Object.assign(App.set,{cam:{auto:false,flash:"off"},den:1});Router.go("scan");return 1'); await asyncio.sleep(12); he_thong(); shot('02-quet')
        r = await p.js('const g=document.querySelector(".gd");return {...__e,mau:g?g.style.display!=="none":null,vien:(document.querySelector("svg.q>polygon")||{getAttribute(){return""}}).getAttribute("points")}'); need(r['n'] > 10, r); need(r['mau'] or r['vien'], ['không có khung nào trên màn quét', r]); need(not r['loi'], r); return r
    if full: await step('Màn quét: máy ảnh chạy, luôn có khung', quet)
    async def chup():
        r = await p.js('document.querySelector(".shut").click();await toi(()=>__e.s>0,30000);await toi(()=>document.querySelector(".rv"),30000);await toi(()=>/^Đã làm|Chưa xử lý/.test(document.querySelector(".rv small").textContent),120000);await cho(1500);return {st:document.querySelector(".rv small").textContent,loi:__e.loi,che:document.querySelectorAll(".rvf .ft button").length,anh:document.querySelector(".rv .zb img").naturalWidth}', 300); shot('03-xem-lai'); need(r['st'].startswith('Đã làm') and not r['loi'] and r['anh'] > 100, r); return r
    if full: await step('Bấm chụp, xem lại, xử lý xong, không báo lỗi', chup)
    async def den():
        r = await p.js('const x=document.querySelector(".rva .btn");[...document.querySelectorAll(".rva .btn")].find(b=>/Chụp tiếp/.test(b.textContent)).click();await cho(2500);const o=[];for(const f of ["auto","on","torch","off"]){App.set.cam.flash=f;await C("scan.cfg",{cam:{...App.set.cam,flash:f}});await cho(700);const n=__e.s;document.querySelector(".shut").click();await toi(()=>__e.s>n,30000);await toi(()=>document.querySelector(".rv"),30000);await toi(()=>/^Đã làm|Chưa xử lý/.test(document.querySelector(".rv small").textContent),120000);o.push(f+": "+document.querySelector(".rv small").textContent);[...document.querySelectorAll(".rva .btn")].find(b=>/Chụp tiếp/.test(b.textContent)).click();await cho(1200)}return {o,loi:__e.loi}', 400); need(not r['loi'] and all('Đã làm' in x for x in r['o']), r); return r
    if full: await step('Bốn mức đèn, mỗi mức chụp một ảnh', den)
    async def mem():
        r = await p.js('App.set.cam.flash="off";await C("scan.cfg",{cam:{...App.set.cam,flash:"off",thuMem:true,thuPhoi:33000000}});await cho(700);const n=__e.s;document.querySelector(".shut").click();await toi(()=>__e.s>n,30000);await toi(()=>document.querySelector(".rv"),30000);await toi(()=>/^Đã làm|Chưa xử lý/.test(document.querySelector(".rv small").textContent),120000);const t=document.querySelector(".rv small").textContent;await cho(1500);const m=__e.s-n;[...document.querySelectorAll(".rva .btn")].find(b=>/Chụp tiếp/.test(b.textContent)).click();await cho(1500);await C("scan.cfg",{cam:App.set.cam});const l=(await C("log.text")).text.split("\\n").filter(x=>/lấy nét|phơi sáng|độ nhạy|độ nét|chưa nét|chụp nhanh|chụp một/.test(x));return {t,m,l,loi:__e.loi}', 200)
        need('Đã làm' in r['t'] and r['m'] == 1 and any('lần hai' in x for x in r['l']) and not r['loi'], r); return r
    if full: await step('Quét: ảnh mềm nét thì lấy nét và chụp thêm một lần, chỉ lưu một trang; đặt tay thời gian phơi', mem)
    async def lien():
        # chụp lần sau đúng lúc hạn chờ 7 giây của lần trước hết: không được bị hủy
        q = []
        for i in range(3):
            v = await p.js('const w=ms=>new Promise(r=>setTimeout(r,ms));await toi(()=>!document.querySelector(".rv")||([...document.querySelectorAll(".rva .btn")].find(b=>/Chụp tiếp/.test(b.textContent))||{click(){}}).click()||true);await w(1500);let n=__e.s;const t=Date.now();await C("scan.shoot",{});await toi(()=>__e.s>n,20000);const a=Date.now()-t;[...document.querySelectorAll(".rva .btn")].filter(b=>/Chụp tiếp/.test(b.textContent)).forEach(b=>b.click());await w(Math.max(0,6900-(Date.now()-t)));n=__e.s;const k=__e.loi.length;await C("scan.shoot",{});await toi(()=>__e.s>n||__e.loi.length>k,20000);const x=__e.loi.length>k?"LỖI "+__e.loi[k]:"ảnh";[...document.querySelectorAll(".rva .btn")].filter(b=>/Chụp tiếp/.test(b.textContent)).forEach(b=>b.click());return [a,x]', 120); q.append(v)
        need(all(x[1] == 'ảnh' for x in q), q); return q
    if full: await step('Chụp nối nhau cách 6,9 giây: không lần nào bị hủy', lien)
    async def anh():
        await p.js('window.__c={canh:[],giu:[],s:0,loi:[]};Bridge.on("canh",d=>__c.canh.push(d.k));Bridge.on("giu",d=>__c.giu.push(d.n));Bridge.on("shot",()=>__c.s++);Bridge.on("shotError",d=>__c.loi.push(d.error));Bridge.on("pageError",d=>__c.loi.push(d.error));Router.reset("home");await cho(800);Router.go("scan",{mode:"photo"});return 1'); await asyncio.sleep(8); he_thong(); shot('03b-chup-anh'); k = []
        for c in ('auto', 'toi', 'nguoc'):
            # đặt cách chụp qua cài đặt rồi vào lại màn: mở bảng trượt đè lên máy ảnh làm sập chương trình giả lập Android 13, 14
            r = await p.js(f'''if("{c}"!=="auto"){{Router.reset("home");await cho(1500);App.set.chup={{...(App.set.chup||{{}}),canh:"{c}"}};Router.go("scan",{{mode:"photo"}});await cho(5000)}}const n=__c.s,t=Date.now();document.querySelector(".shut").click();await toi(()=>__c.s>n||__c.loi.length,30000);const a=Date.now()-t;await C("wait",{{ms:150000}});const b=Date.now()-t;const d=(await C("list")).docs.filter(d=>d.name.startsWith("Ảnh chụp")).sort((a,b)=>b.created-a.created)[0];const x=await C("doc",{{doc:d.id}});const q=x.pages[x.pages.length-1];return [x.pages.length,q.chup,q.w,q.h,!!q.img,a,b,__c.loi]''', 240); need(r[1] and r[4] and not r[7], [c, r]); k.append(r); print('   chụp', c, r[:7], flush=True)
        await p.js('document.querySelector(".stack").click();await toi(()=>document.querySelector(".rv .zb img")&&document.querySelector(".rv .zb img").naturalWidth>100,20000);await cho(600);return 1'); shot('03c-xem-anh'); g = await p.js('const g=[...new Set(__c.canh)],u=__c.giu.slice();Router.reset("home");await cho(1200);return [g,u]'); need(k[1][1].startswith('toi') and k[2][1].startswith('nguoc') and all(x[0] == 1 for x in k), k); return 'cảnh máy nhận ' + str(g[0]) + '; [ảnh, cảnh và số ảnh ghép, rộng, cao, xong, chụp ms, hoàn thiện ms]: ' + str([x[:7] for x in k])
    if full: await step('Màn Chụp ảnh: tự nhận cảnh, thiếu sáng, ngược sáng, ghép nhiều ảnh, xem lại', anh)
    async def ve():
        r = await p.js(f"""Router.reset("home");await cho(500);Router.go("ve",{{id:{I()},page:{G()}}});await toi(()=>document.querySelector(".giay canvas"));await cho(700);const e=document.querySelector(".ve"),g=document.querySelector(".giay").getBoundingClientRect();e.setPointerCapture=()=>{{}};const f=(t,x,y)=>e.dispatchEvent(new PointerEvent(t,{{pointerId:7,pointerType:"touch",isPrimary:true,clientX:g.left+x*g.width,clientY:g.top+y*g.height,bubbles:true,cancelable:true}}));f("pointerdown",.2,.5);for(let i=1;i<=20;i++)f("pointermove",.2+.03*i,.5);f("pointerup",.8,.5);await cho(200);const n=Router.cur.ve.L.length;[...document.querySelectorAll(".top .btn")].find(b=>/Lưu/.test(b.textContent)).click();await toi(()=>!document.querySelector(".giay"),60000);const x=await C("doc",{{doc:{I()}}}),q=x.pages.find(z=>z.id==={G()}),i=await createImageBitmap(await(await fetch(`/img/${{x.id}}/${{q.id}}/img?v=${{q.rev}}`)).blob()),c=document.createElement("canvas");c.width=400;c.height=Math.round(400*i.height/i.width);const k=c.getContext("2d");k.drawImage(i,0,0,c.width,c.height);const y=Math.round(c.height*.5),d=k.getImageData(40,y-3,320,7).data;let m=0;for(let j=0;j<d.length;j+=4)if(d[j+2]-d[j]>40)m++;await C("page.ink.set",{{doc:{I()},page:{G()},ink:[]}});return [n,!!q.ink,m]""", 200); shot('06-ve'); need(r[0] == 1 and r[1] and r[2] > 150, r); return r
    if full: await step('Viết tay lên trang, lưu, nét nằm đúng chỗ', ve)
    # Trang vẽ ngay trong ứng dụng: chữ đen, một dòng chữ nhạt in chéo. Đo độ tối trung bình ở vùng chỉ có chữ chìm và ở vùng chỉ có chữ in.
    async def chim():
        D['chim'] = await p.js("""const W=1654,H=2339,mk=wm=>{const c=document.createElement("canvas");c.width=W;c.height=H;const g=c.getContext("2d");g.fillStyle="#f8f8f8";g.fillRect(0,0,W,H);if(wm){g.save();g.translate(W/2,H/2);g.rotate(-52*Math.PI/180);g.fillStyle="#cbcbcb";g.font="84px sans-serif";g.textAlign="center";g.fillText("nguyenvana - 16/12/2026 15:56:05 - nguyenvana",0,30);g.restore()}g.fillStyle="#1a1a1e";g.font="38px serif";for(let i=0;i<26;i++)if(i<9||i>15)g.fillText((i+1)+". Văn bản số "+(120+i)+"/QĐ, phần đã duyệt, chờ ký và lưu hồ sơ theo quy định.",200,240+i*74);return c};
          const x=await C("doc.new",{name:"Chữ chìm"}),pg=await C("import.page",{doc:x.id,b64:mk(1).toDataURL("image/jpeg",.92).split(",")[1]});await C("wait");await C("page.edit",{doc:x.id,page:pg.id,quad:[0,0,1,0,1,1,0,1],flat:false,mode:"free",filter:"auto"});return {d:x.id,p:pg.id}""", 300)
        doc = """const S=%s;const do1=async f=>{const q=(await C("doc",{doc:S.d})).pages[0],i=await createImageBitmap(await(await fetch(`/img/${S.d}/${q.id}/img?v=${q.rev}`)).blob()),c=document.createElement("canvas");c.width=827;c.height=1170;const k=c.getContext("2d");k.drawImage(i,0,0,827,1170);const m=(x,y,w,h)=>{const a=k.getImageData(x,y,w,h).data;let t=0,n=0;for(let j=0;j<a.length;j+=4){if(a[j]<215)n++;if(a[j]<110)t++}return[n,t]};return{chim:m(260,520,320,150),chu:m(90,100,660,300)}};""" % json.dumps(D['chim']); D['do1'] = doc
        r = await p.js(doc + """const a=await do1();await C("page.edit",{doc:S.d,page:S.p,faint:false});const b=await do1();await C("page.edit",{doc:S.d,page:S.p,faint:true});return {bo:a,giu:b}""", 300)
        need(r['bo']['chu'][1] > 3000 and r['bo']['chim'][0] < 25 and r['giu']['chim'][0] > 200 and r['giu']['chim'][1] < r['giu']['chim'][0] * .2, r); return r
    await step('Chữ chìm in chéo: Tuyệt đỉnh bỏ hẳn, tắt công tắc thì chỉ còn nhạt, chữ in giữ nguyên', chim)
    # Trang vẽ ngay trong ứng dụng: tờ giấy ngả màu có ảnh nhiều màu, ô tô vàng; rồi chính nội dung đó hiện trên "màn hình" có vân sọc ba màu lệch nhịp; rồi ảnh ghi hướng xoay 90 độ như ảnh chụp dọc.
    async def mau():
        r = await p.js("""const W=1500,H=2100,ve=k=>{const c=document.createElement("canvas");c.width=W;c.height=H;const g=c.getContext("2d");g.fillStyle="#fff";g.fillRect(0,0,W,H);g.fillStyle="#ffe896";g.fillRect(150,150,1200,70);g.fillStyle="#1a1a1e";g.font="36px serif";for(let i=0;i<30;i++)if(i<9||i>19)g.fillText((i+1)+". Phòng đọc mở cửa từ 7 giờ 30, giữ trật tự chung.",180,196+i*62);
            const d=g.getImageData(0,0,W,H),q=d.data;for(let y=0;y<H;y++)for(let x=0;x<W;x++){const j=4*(y*W+x);if(y>760&&y<1290&&x>200&&x<1300){q[j]=120+90*Math.sin(x*.012)*Math.cos(y*.015);q[j+1]=110+60*Math.cos(x*.009+y*.004);q[j+2]=150+70*Math.sin(y*.011)}
              const n=Math.random()*5-2.5;if(k===0){const s=.9-.2*x/W;q[j]=q[j]*s+n;q[j+1]=q[j+1]*s*.97+n;q[j+2]=q[j+2]*s*.91+n}else for(let m=0;m<3;m++)q[j+m]=q[j+m]*.82*(1+.1*Math.sin((x*.996+y*.087)*.153+m*2.1)+.05*Math.sin((y*.99-x*.12)*.69+m*2.1))+n}
            g.putImageData(d,0,0);return c.toDataURL("image/jpeg",.92).split(",")[1]};const F=[0,0,1,0,1,1,0,1],goc=(()=>{const c=document.createElement("canvas");c.width=1;c.height=1;return c})(),ra={};
          const anh=async(d,p)=>{const q=(await C("doc",{doc:d})).pages.find(z=>z.id===p),i=await createImageBitmap(await(await fetch(`/img/${d}/${p}/img?v=${q.rev}`)).blob()),c=document.createElement("canvas");c.width=750;c.height=1050;const k=c.getContext("2d");k.drawImage(i,0,0,750,1050);return [k,i.width,i.height]},tb=(k,x,y,w,h)=>{const a=k.getImageData(x,y,w,h).data,t=[0,0,0];let s2=0,n=a.length/4;for(let j=0;j<a.length;j+=4){for(let m=0;m<3;m++)t[m]+=a[j+m]/n;s2+=a[j+1]*a[j+1]/n}return [...t.map(Math.round),+Math.sqrt(Math.max(0,s2-t[1]*t[1])).toFixed(1)]};
          const x=await C("doc.new",{name:"Trang nhiều màu"});for(const [k,t] of [[0,"giay"],[1,"man"]]){const pg=await C("import.page",{doc:x.id,b64:ve(k)});await C("wait");await C("page.edit",{doc:x.id,page:pg.id,quad:F,flat:false,mode:"free",filter:"auto"});await C("wait");const th=await C("page.thumbs",{doc:x.id,page:pg.id,only:["auto"]}),[g]=await anh(x.id,pg.id);ra[t]={goiy:(th.goiy||{}).id||"",giay:tb(g,300,657,300,36),vang:tb(g,640,82,30,20),hong:tb(g,307,409,40,20),lam:tb(g,176,409,40,20)}}
          const c=document.createElement("canvas");c.width=1600;c.height=1200;const g=c.getContext("2d");g.fillStyle="#fff";g.fillRect(0,0,1600,1200);g.fillStyle="#c00";g.fillRect(0,0,400,300);g.fillStyle="#00c";g.fillRect(1200,900,400,300);const b=atob(c.toDataURL("image/jpeg",.95).split(",")[1]),e="\\xff\\xe1\\x00\\x22Exif\\x00\\x00MM\\x00\\x2a\\x00\\x00\\x00\\x08\\x00\\x01\\x01\\x12\\x00\\x03\\x00\\x00\\x00\\x01\\x00\\x06\\x00\\x00\\x00\\x00\\x00\\x00",pg=await C("import.page",{doc:x.id,b64:btoa(b.slice(0,2)+e+b.slice(2))});await C("wait");await C("page.edit",{doc:x.id,page:pg.id,quad:F,flat:false,mode:"free",filter:"original"});await C("wait");const [k,w,h]=await anh(x.id,pg.id);ra.xoay={w,h,do:tb(k,640,60,60,60),xanh:tb(k,50,930,60,60)};return ra""", 400)
        for t in ('giay', 'man'): z = r[t]; need(min(z['giay'][:3]) > 244 and z['vang'][0] - z['vang'][2] > 40 and max(z['hong'][:3]) - min(z['hong'][:3]) > 40 and max(z['lam'][:3]) - min(z['lam'][:3]) > 40, r)
        need(r['man']['goiy'] == 'screen' and r['giay']['goiy'] != 'screen' and r['man']['giay'][3] < 10, r); q = r['xoay']; need(q['h'] > q['w'] and q['do'][0] > 150 and q['do'][2] < 60 and q['xanh'][2] > 150 and q['xanh'][0] < 60, r); return r
    await step('Trang nhiều màu, ảnh chụp màn hình có vân, ảnh ghi hướng xoay: giữ hình, giấy trắng, hết vân, đúng chiều', mau)
    async def xoa():
        r = await p.js(D['do1'] + """Router.reset("home");await cho(400);Router.go("ve",{id:S.d,page:S.p,t:"co"});await toi(()=>document.querySelector(".giay canvas"));await cho(700);const e=document.querySelector(".ve"),g=document.querySelector(".giay").getBoundingClientRect();e.setPointerCapture=()=>{};const f=(t,x,y)=>e.dispatchEvent(new PointerEvent(t,{pointerId:7,pointerType:"touch",isPrimary:true,clientX:g.left+x*g.width,clientY:g.top+y*g.height,bubbles:true,cancelable:true}));const keo=l=>{f("pointerdown",...l[0]);for(let i=1;i<l.length;i++)for(let j=1;j<=8;j++)f("pointermove",l[i-1][0]+(l[i][0]-l[i-1][0])*j/8,l[i-1][1]+(l[i][1]-l[i-1][1])*j/8);f("pointerup",...l[l.length-1])};
          document.querySelector('.net[aria-label="Cọ lớn"]').click();keo([[.08,.098],[.95,.098]]);[...document.querySelectorAll(".seg button")].find(b=>b.textContent==="Khoanh xóa").click();keo([[.08,.115],[.95,.115],[.95,.345],[.08,.345],[.08,.12]]);await cho(200);const n=Router.cur.ve.L.map(s=>s.d);[...document.querySelectorAll(".top .btn")].find(b=>/Lưu/.test(b.textContent)).click();await toi(()=>!document.querySelector(".giay"),60000);const a=await do1();await C("page.ink.set",{doc:S.d,page:S.p,ink:[]});const b=await do1();await C("doc.delete",{ids:[S.d]});return {n,xoa:a.chu,lai:b.chu}""", 200); shot('06-xoa')
        need(r['n'] == [2, 3] and r['xoa'][1] < 40 and r['lai'][1] > 3000, r); return r
    if full: await step('Cọ xóa trắng và khoanh xóa: chữ hết, tẩy thì lấy lại được', xoa)
    async def chen():
        # chữ chèn thêm: hình chữ do giao diện dựng, phần lõi đọc bằng bộ giải mã ảnh của Android rồi vẽ lên trang
        r = await p.js(f"""const x=await C("doc",{{doc:{I()}}}),q=x.pages.find(z=>z.id==={G()}),L=await C("page.ink",{{doc:x.id,page:q.id}}),s=Chen.khop({{d:4,t:"Đã nhận đủ hồ sơ",c:0xC81E1E,s:335,f:0,b:1,p:[1500,9300]}},q.w,q.h);s.m=Chen.mask(s,1600).toDataURL("image/png").split(",")[1];await C("page.ink.set",{{doc:x.id,page:q.id,ink:[...L,s]}});const y=(await C("doc",{{doc:x.id}})).pages.find(z=>z.id===q.id),i=await createImageBitmap(await(await fetch(`/img/${{x.id}}/${{q.id}}/img?v=${{y.rev}}`)).blob()),c=document.createElement("canvas");c.width=600;c.height=Math.round(600*i.height/i.width);const g=c.getContext("2d");g.drawImage(i,0,0,c.width,c.height);const a=g.getImageData(0,0,c.width,c.height).data;let n=0,x0=9e3,x1=0,y0=9e3,y1=0;for(let j=0;j<a.length;j+=4)if(a[j]>150&&a[j+1]<110&&a[j+2]<110){{const X=j/4%c.width,Y=Math.floor(j/4/c.width);n++;x0=Math.min(x0,X);x1=Math.max(x1,X);y0=Math.min(y0,Y);y1=Math.max(y1,Y)}}const k=[x0/c.width,y0/c.height,x1/c.width,y1/c.height].map(v=>+v.toFixed(3));await C("page.ink.set",{{doc:x.id,page:q.id,ink:L}});return {{n,k,mong:[s.p[0],s.p[1],s.p[2],s.p[5]].map(v=>v/1e4)}}""", 200)
        need(r['n'] > 300 and abs(r['k'][0] - r['mong'][0]) < .03 and abs(r['k'][2] - r['mong'][2]) < .04 and r['mong'][1] - .01 < r['k'][1] and r['k'][3] < r['mong'][3] + .01, r); return r
    if full: await step('Chèn chữ gõ vào trang: đúng màu, đúng chỗ', chen)
    async def nhanh():
        r = await p.js(f'const T=async f=>{{const t=performance.now();await f();return Math.round(performance.now()-t)}},v=o=>C("page.preview",{{doc:{I()},page:{G()},filter:"auto",...o}});return {{anhNho:await T(()=>C("page.thumbs",{{doc:{I()},page:{G()}}})),xem:await T(()=>v({{adj:[.02,0,0,0,0,0]}})),keo1:await T(()=>v({{adj:[.2,0,0,0,0,0]}})),keo2:await T(()=>v({{adj:[.3,.1,0,0,0,0]}}))}}', 300); need(max(r['keo1'], r['keo2']) < max(1500, r['xem'] * .7), r); return r
    await step('Ảnh nhỏ các chế độ, kéo thanh tinh chỉnh (mili giây)', nhanh)
    async def nam():
        x = lambda v: (adb('shell', 'settings', 'put', 'system', 'accelerometer_rotation', '0'), adb('shell', 'settings', 'put', 'system', 'user_rotation', str(v)))
        try:
            await p.js('Router.reset("home");return 1'); x(1); r = await p.js('await toi(()=>innerWidth>innerHeight,20000);await cho(1200);const n=document.querySelector("#nav").getBoundingClientRect();return {w:innerWidth,h:innerHeight,nav:[n.left,n.width,n.height],tran:document.documentElement.scrollWidth-innerWidth}', 60); shot('08-ngang'); need(r['w'] > r['h'] and r['tran'] <= 1, r)
            if r['w'] >= 600 and r['h'] <= 560: need(r['nav'][0] <= 60 and r['nav'][1] < 160 and r['nav'][2] > r['h'] * .9, r)
            q = await p.js('__e.loi=[];const n=__e.n;Router.go("scan");await toi(()=>__e.n>n+8,40000);await cho(1500);const v=document.querySelector(".view").getBoundingClientRect(),c=document.querySelector(".view .cam").getBoundingClientRect(),s=document.querySelector(".shut").getBoundingClientRect();const k=__e.s;document.querySelector(".shut").click();await toi(()=>__e.s>k,30000);await toi(()=>document.querySelector(".rv"),30000);await toi(()=>/^Đã làm|Chưa xử lý/.test(document.querySelector(".rv small").textContent),120000);return {khung:__e.n-n,view:[v.width,v.height],cam:[c.width,c.height],nut:[s.right<=innerWidth+1,s.bottom<=innerHeight+1,...[...document.querySelectorAll(".rva .btn")].map(b=>{const q=b.getBoundingClientRect();return q.right<=innerWidth+1&&q.bottom<=innerHeight+1&&q.width>40})],loi:__e.loi,st:document.querySelector(".rv small").textContent}', 260); shot('09-ngang-quet'); need(not q['loi'] and all(q['nut']) and q['st'].startswith('Đã làm') and q['cam'][1] > 100 and q['cam'][0] > q['cam'][1], q)
            x(0); g = await p.js('await cho(4000);const k=innerWidth>innerHeight;Router.reset("home");await toi(()=>innerWidth<innerHeight,20000);return k', 60); need(g, 'đang quét mà màn hình vẫn xoay theo'); return {**r, **q, 'giuChieu': g}
        finally: x(0); await p.js('await toi(()=>innerWidth<innerHeight,20000);await cho(800);Router.reset("home");return 1', 60)
    if full: await step('Xoay ngang: thanh chuyển mục sang bên, máy ảnh chạy và chụp được, xoay lại bình thường', nam)
    async def vien():
        # hai thanh của hệ thống không được che giao diện, bàn phím không được che ô nhập, nút lùi phải về màn trước rồi mới ra khỏi ứng dụng
        def khung():
            adb('shell', 'uiautomator', 'dump', '/sdcard/u.xml'); return [int(v) for v in re.search(r'class="android\.webkit\.WebView"[^>]*?bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', adb('shell', 'cat', '/sdcard/u.xml')).groups()]
        W, H = [int(v) for v in re.findall(r'(\d+)x(\d+)', adb('shell', 'wm', 'size'))[-1]]; await p.js('Router.reset("home");return 1'); time.sleep(2); k = khung(); shot('09-hai-thanh'); t = [[int(v) for v in x] for x in re.findall(r'(?:navigationBars|ITYPE_NAVIGATION_BAR)[^\n]*?[fF]rame=\[(\d+),(\d+)\]\[(\d+),(\d+)\][^\n]*?isible=true', adb('shell', 'dumpsys', 'window'))]; t = [x for x in t if x[3] == H and x[1] > H / 2]; day = min([x[1] for x in t] or [H]); need(k[1] >= 20 and k[3] <= day and k[0] == 0 and k[2] == W, [k, W, H, t[:2]])
        adb('shell', 'settings', 'put', 'secure', 'show_ime_with_hard_keyboard', '1'); r = await p.js('Router.go("search");await cho(900);const i=document.querySelector("#app input[type=search]"),b=i.getBoundingClientRect();return [b.left+b.width/3,b.top+b.height/2,innerHeight,devicePixelRatio]'); adb('shell', 'input', 'tap', str(int(k[0] + r[0] * r[3])), str(int(k[1] + r[1] * r[3]))); time.sleep(4)
        ban = 'mInputShown=true' in adb('shell', 'dumpsys', 'input_method'); cao = await p.js('return innerHeight'); shot('10-ban-phim'); need(not ban or cao < r[2] * .85, ['bàn phím che giao diện', cao, r[2]])
        # bàn phím phải đóng hẳn rồi mới thử nút lùi: nút lùi bấm lúc bàn phím đang đóng thì bàn phím nhận mất, không tới ứng dụng
        mo_ime = lambda: 'mInputShown=true' in adb('shell', 'dumpsys', 'input_method')
        if ban: adb('shell', 'input', 'keyevent', 'BACK'); time.sleep(2)
        await p.js('document.activeElement&&document.activeElement.blur();Router.reset("home");await cho(300);Router.go("settings");await cho(1200);return 1')
        for _ in range(10):
            if not mo_ime(): break
            time.sleep(1)
        time.sleep(1); im = mo_ime(); lop = re.findall(r'mCurrentFocus=.*', adb('shell', 'dumpsys', 'window')); adb('shell', 'input', 'keyevent', 'BACK'); time.sleep(2); a = await p.js('return Router.cur.name'); need(a == 'home', ['lùi từ Cài đặt không về màn đầu', a, 'bàn phím trước khi lùi', im, lop, 'có bàn phím lúc gõ', ban])
        adb('shell', 'input', 'keyevent', 'BACK'); time.sleep(2); f = ' '.join(re.findall(r'mCurrentFocus=.*', adb('shell', 'dumpsys', 'window'))); con = bool(adb('shell', 'pidof', PKG)); adb('shell', 'am', 'start', '-W', '-n', f'{PKG}/.MainActivity'); time.sleep(2); need(PKG not in f and con, ['lùi ở màn đầu phải ra ngoài mà ứng dụng còn sống', f, con])
        return {'khung': k, 'thanhDuoi': day, 'manHinh': [W, H], 'banPhim': ban, 'cao': [r[2], cao], 'dich': re.findall(r'targetSdk=(\d+)', adb('shell', 'dumpsys', 'package', PKG))[:1]}
    if full: await step('Hai thanh hệ thống, bàn phím không che giao diện; nút lùi đúng', vien)
    async def inn():
        r = await p.js(f'const r=await C("export.pdf",{{doc:{I()},to:"print",size:"a4",ocr:false}});return r.done', 120); need(r, r); f = ''
        for _ in range(20):
            time.sleep(2); f = adb('shell', 'dumpsys', 'window') ; f = ' '.join(re.findall(r'mCurrentFocus=.*', f))
            if 'print' in f.lower(): break
        time.sleep(8); shot('07-in'); t = [x[0] for x in ui()]; need('print' in f.lower(), [f, t[:12]]); adb('shell', 'input', 'keyevent', 'BACK'); time.sleep(2); adb('shell', 'am', 'start', '-W', '-n', f'{PKG}/.MainActivity'); time.sleep(2); need(await p.js('return (await C("list")).docs.length') > 0, 'ứng dụng không còn chạy'); return t[:10]
    await step('In: bảng in của Android mở với tệp PDF', inn)
    async def gui():
        r = await p.js(f'const t=await C("share.targets",{{mime:"application/pdf"}}).catch(e=>"LỖI "+e.message);return t'); need(isinstance(r, list), r); return [x.get('name') or x.get('ten') or x for x in r][:6]
    await step('Danh sách ứng dụng để chia sẻ', gui)
    async def net():
        r = await p.js(f'''const d=await C("doc.new",{{name:"Ảnh"}});const c=document.createElement("canvas");c.width=1000;c.height=640;const g=c.getContext("2d");g.fillStyle="#c9dbe4";g.fillRect(0,0,1000,640);g.filter="blur(1.6px)";g.fillStyle="#d8ac94";g.beginPath();g.ellipse(200,320,120,160,0,0,7);g.fill();g.fillStyle="#1e2240";g.font="bold 34px sans-serif";["THẺ BẠN ĐỌC","Họ tên: LÊ MINH AN","Số: 0123 4567 89","Cấp ngày 12/04/2026"].forEach((t,i)=>g.fillText(t,380,190+i*80));const b=c.toDataURL("image/jpeg",.85).split(",")[1];
          const q=await C("import.page",{{doc:d.id,b64:b}});await C("wait",{{ms:60000}});const t0=Date.now();await C("page.edit",{{doc:d.id,page:q.id,filter:"detail"}});await C("wait",{{ms:120000}});const ms=Date.now()-t0;const x=(await C("doc",{{doc:d.id}})).pages[0];const net=async u=>{{const i=await createImageBitmap(await(await fetch(u)).blob());const c=document.createElement("canvas");c.width=1000;c.height=640;const g=c.getContext("2d");g.drawImage(i,0,0,1000,640);const a=g.getImageData(370,140,560,340).data;let m=[];for(let k=4;k<a.length;k+=4)m.push(Math.abs(a[k]-a[k-4]));m.sort((p,q)=>q-p);return m[Math.floor(m.length*.02)]}};return [x.filter,x.w,ms,await net(`/img/${{d.id}}/${{x.id}}/orig`),await net(`/img/${{d.id}}/${{x.id}}/img?v=${{x.rev}}`)]''', 240); need(r[0] == 'detail' and r[1] >= 1900 and r[4] > r[3] * 1.15, r); return f'rộng {r[1]} điểm, {r[2]} mili giây, độ nét {r[3]} → {r[4]}'
    await step('Nét ảnh: chữ và mép trên thẻ rõ hơn, ảnh nhỏ được phóng', net)
    async def album():
        sdk = int(info.get('sdk')); r = await p.js(f"""const s=await C("state");const l=(await C("list")).docs.find(d=>d.name==="Ảnh");const x=await C("doc",{{doc:l.id}});const t0=Date.now(),tu=(await C("anh.tu",{{doc:l.id,page:x.pages[0].id}})).adj,t1=Date.now(),v=await C("page.preview",{{doc:l.id,page:x.pages[0].id,filter:"detail",adj:[.4,0,0,0,.3,0],mang:true,max:1600000}}),t2=Date.now();let e="";if(s.info.album)try{{await C("export.images",{{doc:l.id,ext:"jpg",to:"album"}})}}catch(q){{e=q.message}}return [s.info.album,e,tu.length,t1-t0,t2-t1,l.id]""", 240); need(r[0] == (sdk >= 29) and r[1] == '' and r[2] == 6, r)
        if sdk < 29: return 'máy cũ: dùng cách lưu thường'
        q = adb('shell', 'content', 'query', '--uri', 'content://media/external/images/media', '--projection', '_id:_display_name:relative_path:is_pending:_size'); l = [x for x in q.splitlines() if 'ScaNTT Image' in x]; need(len(l) == 1 and 'is_pending=0' in l[0] and int(re.search(r'_size=(\d+)', l[0])[1]) > 20000, q[-600:]); info['anh'] = re.search(r'_id=(\d+)', l[0])[1]; return f'{l[0][:160]}; gợi ý mức {r[3]} ms, xem trước {r[4]} ms'
    await step('Lưu ảnh vào Thư viện của máy, gợi ý mức chỉnh, xem trước khi kéo thanh', album)
    async def nhan():
        await p.js('Router.reset("home");return 1'); n0 = await p.js('return (await C("list")).docs.length'); print(adb('shell', 'am', 'start', '-W', '-a', 'android.intent.action.SEND', '-t', 'image/jpeg', '--eu', 'android.intent.extra.STREAM', f'content://media/external/images/media/{info["anh"]}', '--grant-read-uri-permission', '-n', f'{PKG}/.MainActivity')[-200:])
        r = await p.js('''await toi(()=>[...document.querySelectorAll(".mi")].some(x=>x.textContent.includes("Làm nét, chỉnh sáng ảnh")),30000);const t=document.querySelector(".sheet").textContent;[...document.querySelectorAll(".mi")].find(x=>x.textContent.includes("Làm nét")).click();await toi(()=>document.querySelector(".na-khung"),60000);await C("wait",{ms:120000});await cho(1500);return [t.slice(0,60),Router.cur.name,document.querySelector(".na-cho").hidden,document.querySelectorAll(".bar2 button").length,(await C("list")).docs.length]''', 240); shot('net-anh'); need(r[1] == 'netanh' and r[2] and r[3] == 4 and r[4] == n0 + 1, r); await p.js('Router.reset("home");return 1'); return r
    if full and int(info.get('sdk')) >= 29: await step('Ảnh gửi từ ứng dụng khác: hỏi một câu rồi vào màn làm nét', nhan)
    async def giong():
        a = await p.js('const r=await C("noi.may");return r', 120); print('   giọng sẵn của máy ảo:', a, flush=True); print(adb('install', '-r', f'{HERE}/bo-doc-thu.apk', t=120)); adb('shell', 'settings', 'put', 'secure', 'tts_default_synth', 'org.smartscan.thugiong'); await p.js('await C("noi.dung",{het:true});return 1'); time.sleep(3)
        r = await p.js('const r=await C("noi.may");return r', 120); g = [x for x in r['giong'] if x['lang'] == 'vi']; need(any(x['id'] == 'org.smartscan.thugiong|vi-thu-tren-may' for x in g) and not any('mang' in x['id'] for x in r['giong']), r); return [x['id'] for x in r['giong']]
    await step('Giọng đọc: thấy giọng trên máy, bỏ qua giọng phải nối mạng', giong); VOI = 'giong:"org.smartscan.thugiong|vi-thu-tren-may",lang:"vi"'
    async def tep():
        r = await p.js(f'''const t=["Số: 128/QĐ-UBND ngày 05/4/2026.","Điều 1. Tổ chức hội sách tại sân nhà văn hóa, kinh phí 35.500.000 đồng.","Điều 2. Các ông, bà có tên trên chịu trách nhiệm thi hành."];const q=(await C("noi.chu",{{doan:t}})).flat();const r=await C("noi.tep",{{name:"Thử",to:"mem",{VOI},cau:q.map((x,i)=>({{s:x.s,g:x.g,n:x.n,c:x.c}}))}});const b=await(await fetch(r.url)).arrayBuffer();const n=b.byteLength;const A=new (window.OfflineAudioContext||window.webkitOfflineAudioContext)(1,22050,22050);const d=await A.decodeAudioData(b);const y=d.getChannelData(0);let m=0;for(let i=0;i<y.length;i+=7)m=Math.max(m,Math.abs(y[i]));return [q.length,r.giay,n,d.duration,m]''', 240); need(r[1] > 8 and abs(r[3] - r[1]) < 1.5 and .1 < r[4] < .5, r); f = adb('shell', 'run-as', PKG, 'ls', 'cache/tam') if False else ''; return f'{r[0]} câu, {r[3]:.1f} giây, {r[2] // 1024} KB, WebView giải nén được'
    await step('Tạo tệp MP3: WebView của máy giải nén được', tep)
    async def truyen(): # tải gói giọng thật từ trang phát hành, đọc bằng mạng chạy trên máy, xuất MP3, đọc trực tiếp vài câu
        a = await p.js('const r=await C("noi.may");return r.tc'); ram = int(re.search(r'MemTotal:\s+(\d+)', adb('shell', 'cat', '/proc/meminfo'))[1]) // 1024
        if not a['chay']: need(ram < 2800, ['máy đủ bộ nhớ mà không chạy được giọng truyền cảm', ram, a]); return f'BỎ QUA: máy ảo chỉ có {ram} MB bộ nhớ'
        adb('shell', 'svc', 'wifi', 'enable'); adb('shell', 'svc', 'data', 'enable'); time.sleep(15); t0 = time.time(); x = await p.js('const t=Date.now();let x=await C("pack.start",{id:"giong-truyen-cam"});let n=0;while(Date.now()-t<400000){await cho(1000);x=(await C("pack.list")).find(g=>g.id==="giong-truyen-cam");if(x.co||x.loi)break}return [x.co,x.loi,x.pct]', 460); t1 = time.time() - t0; adb('shell', 'svc', 'wifi', 'disable'); adb('shell', 'svc', 'data', 'disable'); need(x[0], [x, adb('shell', 'dumpsys connectivity | grep -E "Active default|NetworkAgentInfo" | head -4')[:400]])
        r = await p.js('''const t=["Số: 128/QĐ-UBND ngày 05/4/2026.","Điều 1. Tổ chức hội sách tại sân nhà văn hóa, kinh phí 35.500.000 đồng.","Các ông, bà có tên trên chịu trách nhiệm thi hành."];const q=(await C("noi.chu",{doan:t})).flat();const t0=Date.now();const r=await C("noi.tep",{name:"Thử",to:"mem",giong:"tc|2",lang:"vi",cau:q.map(x=>({s:x.s,g:x.g,n:x.n,c:x.c}))});const lau=Date.now()-t0;const b=await(await fetch(r.url)).arrayBuffer();const n=b.byteLength;const A=new (window.OfflineAudioContext||window.webkitOfflineAudioContext)(1,44100,44100);const d=await A.decodeAudioData(b);const y=d.getChannelData(0);let m=0;for(let i=0;i<y.length;i+=7)m=Math.max(m,Math.abs(y[i]));return [r.giay,n,d.duration,m,lau]''', 400); need(r[0] > 8 and abs(r[2] - r[0]) < 1.5 and r[3] > .1, r)
        if not full: return f'tải và giải nén {t1:.0f} s; {r[2]:.0f} giây tiếng làm trong {r[4] / 1000:.0f} s; giao diện nghe không thử vì WebView của máy ảo quá cũ'
        v = await p.js(f'''const d=await C("import.bytes",{{name:"hoi-sach-2.txt",b64:"{T}"}});window.__v=[];Bridge.on("noi",e=>__v.push([e.k,e.i,Date.now(),e.loi||""]));await setS({{nghe:{{tocdo:1,giong:{{vi:"tc|9"}}}}}});Router.go("nghe",{{id:d.id}});await toi(()=>document.querySelector(".nghe span"),20000);await cho(1500);const t0=Date.now();document.querySelector(".nghe-n .to").click();await toi(()=>__v.filter(x=>x[0]==="start").length>=3||__v.some(x=>x[0]==="err"),120000);const l=__v.slice();const g=document.querySelectorAll(".nghe-n .chip")[1].textContent;document.querySelector(".nghe-n .to").click();await cho(800);Router.reset("home");return [g,l.filter(x=>x[0]==="start").map(x=>x[2]-t0),l.filter(x=>x[0]==="err")]''', 200); shot('08b-truyen-cam'); need(v[0] == 'Nam 1' and len(v[1]) >= 3 and not v[2], v)
        await p.js('await setS({nghe:{tocdo:1,giong:{}}});await C("noi.dung",{het:true});return 1'); return f'tải và giải nén {t1:.0f} s; {r[2]:.0f} giây tiếng làm trong {r[4] / 1000:.0f} s; nghe trực tiếp, các câu bắt đầu sau (ms) {v[1]}; bộ nhớ máy {ram} MB'
    T = base64.b64encode('Phiếu mượn sách.\nMỗi lượt mượn tối đa 5 cuốn trong 14 ngày.\nBạn đọc giữ trật tự chung.\nThư viện mở cửa từ 8h đến 17h.'.encode()).decode()
    await step('Giọng truyền cảm: tải gói thật, mạng chạy trên máy, xuất MP3, nghe trực tiếp', truyen)
    async def nghe():
        adb('logcat', '-c'); T = base64.b64encode('Hội sách mùa xuân mở cửa ngày 12/4/2026.\nMời các bạn đọc đến tham gia và mang theo thẻ.\nMỗi lượt mượn tối đa 5 cuốn trong 14 ngày.\nSách quá hạn nộp phí 2.000 đồng mỗi ngày.\nThư viện đóng cửa lúc 17h00.'.encode()).decode()
        r = await p.js(f'''const d=await C("import.bytes",{{name:"hoi-sach.txt",b64:"{T}"}});window.__n=[];Bridge.on("noi",e=>__n.push([e.k,e.i,Date.now(),e.loi||""]));await setS({{nghe:{{tocdo:1,giong:{{vi:"org.smartscan.thugiong|vi-thu-tren-may"}}}}}});Router.go("nghe",{{id:d.id}});await toi(()=>document.querySelector(".nghe span"),20000);await cho(1500);document.querySelector(".nghe-n .to").click();await toi(()=>__n.filter(x=>x[0]==="start").length>=3||__n.some(x=>x[0]==="err"),30000).catch(()=>0);if(__n.filter(x=>x[0]==="start").length<3)throw new Error("sự kiện: "+JSON.stringify(__n)+" "+document.querySelector(".nghe-tt").textContent);const on=document.querySelector(".nghe span.on").textContent;const l=__n.slice();return [on,l.map(x=>x[0]+x[1]),l.filter(x=>x[0]==="start").map((x,i,a)=>i?x[2]-a[i-1][2]:0)]''', 120); shot('08-nghe'); need('tối đa 5 cuốn' in r[0], r)
        adb('shell', 'input', 'keyevent', 'HOME'); time.sleep(3); adb('shell', 'am', 'start', '-W', '-n', f'{PKG}/.MainActivity'); time.sleep(3); q = await p.js('return [__n.slice(-1)[0][0],document.querySelector(".nghe-n .to").getAttribute("aria-label")]'); need(q == ['nghi', 'Đọc'], ['rời ứng dụng mà vẫn đọc', q]); L = adb('logcat', '-d', '-s', 'BoDocThu'); need('giong=vi-thu-tren-may' in L and 'qua-mang' not in L, L[-600:])
        await p.js('document.querySelector(".nghe-n .to").click();await toi(()=>__n.slice(-1)[0][0]==="done"&&document.querySelector(".nghe-n .to").getAttribute("aria-label")==="Đọc",60000);Router.reset("home");return 1', 90); return r[1:]
    if full: await step('Nghe đọc: đọc nối câu, tô sáng đúng câu, rời ứng dụng thì ngừng, đọc tiếp tới hết', nghe)
    async def moi():
        r = await p.js('Router.reset("home");await cho(600);const k=Moi.show("0.9.16");await toi(()=>document.querySelector(".kt.tot,.kt.xau"),120000);return document.querySelector(".kt").innerText', 200); shot('04-co-gi-moi'); need('chạy tốt' in r, r); await p.js('Moi.dong();return 1'); return r.replace('\n', ' · ')
    if full: await step('Màn Có gì mới, kết quả tự kiểm tra', moi)
    async def ngang():
        # máy tắt ngang khi còn trang chưa xử lý, kho không đặt PIN: lần mở sau phải vào được và tự xử lý nốt (lỗi của bản 0.9.15 đến 0.9.18)
        r = await p.js(f'const d=await C("doc.new",{{name:"Dở dang"}});const b="{b64("canh.jpg")}";for(let i=0;i<4;i++)await C("import.page",{{doc:d.id,b64:b}});await C("doc.set",{{doc:d.id,name:"Dở dang"}});const x=await C("doc",{{doc:d.id}});return [d.id,x.pages.filter(p=>!p.img).length]', 200); adb('shell', 'am', 'force-stop', PKG); need(r[1] > 0, ['không còn trang nào đang chờ, phép thử vô nghĩa', r]); time.sleep(2)
        adb('shell', 'am', 'start', '-W', '-n', f'{PKG}/.MainActivity'); await asyncio.sleep(4); await p.open(); await asyncio.sleep(4); shot('05-mo-do-dang'); n = await p.js(f'const s=await C("state");if(s.locked)throw new Error("đòi khóa");await C("wait",{{ms:180000}});const x=await C("doc",{{doc:"{r[0]}"}});return [x.pages.length,x.pages.filter(p=>p.img).length,document.title,!!document.querySelector("#app").children.length]', 240); need(n[0] == 4 and n[1] == 4 and n[3], n); await p.js(f'await C("doc.delete",{{ids:["{r[0]}"]}});return 1'); return f'{r[1]} trang đang chờ, mở lại xử lý đủ {n[1]}/4'
    await step('Tắt ngang khi còn trang chưa xử lý, không có PIN: mở lại chạy tiếp', ngang)
    async def pin():
        r = await p.js('await C("pin.set",{pin:"246810"});await C("lock");const l=(await C("state")).locked;await C("unlock",{pin:"246810"});return [l,(await C("state")).locked,(await C("list")).docs.length]'); need(r[0] and not r[1] and r[2] > 0, r); return r
    await step('Đặt PIN, khóa, mở khóa', pin)
    async def lai():
        adb('shell', 'am', 'force-stop', PKG); time.sleep(2); adb('shell', 'am', 'start', '-W', '-n', f'{PKG}/.MainActivity'); await asyncio.sleep(4); await p.open(); await asyncio.sleep(5); await p.js('await C("unlock",{pin:"246810"});return 1'); r = await p.js('return (await C("list")).docs.length'); need(r > 0, r); shot('05-mo-lai'); return f'{r} tài liệu còn nguyên'
    await step('Tắt hẳn rồi mở lại', lai)
    async def nhat():
        t = await p.js('return (await C("log.text")).text'); open(f'{OUT}/nhat-ky.txt', 'w').write(t); l = [x for x in t.split('\n') if 'LỖI ' in x or 'SẬP ' in x or 'GIAO DIỆN ' in x]; print('THỜI GIAN ' + t[t.find('THỜI GIAN'):t.find('LỖI')].replace(chr(10), ' | ')); need(not l, l[:8]); return 'không có lỗi nào được ghi'
    await step('Nhật ký lỗi của ứng dụng', nhat)
    async def bang(): # tìm nguyên nhân máy ảo sập ở màn máy ảnh: mỗi biến thể chạy trên một máy riêng, sống qua 90 giây là đạt
        v = os.environ.get('BIEN', '0'); m = 'scan' if v in '05' else 'photo'; print('   biến thể', v, flush=True); await p.js(f'window.__c={{s:0,loi:[]}};Bridge.on("shot",()=>__c.s++);Bridge.on("shotError",d=>__c.loi.push(d.error));Router.reset("home");await cho(800);Router.go("scan",{{mode:"{m}"}});await cho(3000);return 1')
        if v == '2': await p.js('document.querySelectorAll(".ch-luoi,.ch-net,.hint,.ch-ev,.zoom").forEach(e=>e.remove());return 1')
        if v == '5': await p.js('await setS({cam:{...(App.set.cam||{}),auto:false,flash:"off"}});return 1')
        if v == '6': await p.js('const c=document.createElement("style");c.textContent="*,*:before,*:after{animation:none!important;transition:none!important}.flashfx,.stack:after,.stack:before{display:none!important}.giu .cam{outline:none!important}";document.head.append(c);return 1')
        t0 = time.time(); n = 0
        while time.time() - t0 < 90:
            if v == '5': n += 1; await p.js('const n=__c.s;document.querySelector(".shut").click();await toi(()=>__c.s>n||__c.loi.length,30000);await toi(()=>document.querySelector(".rva .btn"),20000);await C("wait",{ms:60000});await cho(800);[...document.querySelectorAll(".rva .btn")].find(b=>b.textContent.includes("Chụp tiếp")).click();await cho(800);return 1', 90)
            if v in ('3', '4', '6', '8') or (v == '7' and n == 0): n += 1; await p.js('const n=__c.s;document.querySelector(".shut").click();await toi(()=>__c.s>n||__c.loi.length,30000);await C("wait",{ms:60000});return 1' if v != '4' else 'Router.reset("home");await cho(2500);Router.go("scan",{mode:"photo"});await cho(2500);return 1', 60)
            await p.js('await cho(3000);return __c.s', 40); print(f'   còn sống {time.time() - t0:.0f} s, lượt {n}', flush=True)
        await p.js('Router.reset("home");return 1')
    if BUOC and re.search(BUOC, 'Dò máy ảnh'): await step('Dò máy ảnh', bang)
    async def he():
        l = adb('logcat', '-d', t=180); open(f'{OUT}/logcat.txt', 'w').write(l); x = [y for y in l.split('\n') if re.search(r'FATAL EXCEPTION|NoSuchMethodError|NoClassDefFoundError|IncompatibleClassChangeError|BootstrapMethodError|VerifyError|UnsatisfiedLinkError|ANR in org\.smartscan|Fatal signal', y) and ('smartscan' in y.lower() or 'Error' in y or 'FATAL' in y)]; y = [z for z in x if 'com.google' not in z and 'Landroid/webkit/' not in z and 'Rejecting re-init' not in z] # WebView của máy tự dò tính năng mới; need(not y, y[:6]); return 'không sập, không thiếu hàm'
    await step('Nhật ký hệ thống', he)
    print(f'\nKẾT QUẢ Android SDK {info.get("sdk")}: {len(res) - bad} đạt, {bad} hỏng'); open(f'{OUT}/ket-qua.txt', 'w').write('\n'.join(res)); sys.exit(1 if bad else 0)
CANH = json.load(open(f'{HERE}/canh.json')); asyncio.run(main())
