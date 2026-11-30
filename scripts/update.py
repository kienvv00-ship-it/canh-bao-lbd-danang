# -*- coding: utf-8 -*-
"""Cập nhật mưa, tính cấp cảnh báo lũ bùn đá cho 9.238 khe suối Đà Nẵng và soạn tin nhắn.

Nguồn mưa theo thứ tự ưu tiên:
  1. Tệp docs/gauges_latest.json (mưa trạm, nếu có và chưa quá 6 giờ) – do NCS hoặc công cụ khác ghi vào.
  2. GSMaP v8 hiệu chỉnh trạm trên Google Earth Engine (cần secret EE_SERVICE_ACCOUNT_KEY). Nhân hệ số theo cao độ.
  3. Open-Meteo (mô hình thời tiết, không cần khóa). Không nhân hệ số. Chưa được kiểm định trong chuyên đề.
Kết quả: docs/rain.json (trang web đọc), docs/status.json, out/message.txt, out/alert.json.
"""
import json, os, sys, math, datetime as dt, urllib.request, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(ROOT, 'docs')
OUT = os.path.join(ROOT, 'out')
TZ = dt.timezone(dt.timedelta(hours=7))
WM = [[0, 0, 0, 0], [0, 0, 0, 1], [0, 0, 1, 2], [0, 1, 2, 3], [0, 1, 3, 4], [0, 2, 3, 4]]
TEN = ['Không cảnh báo', 'Theo dõi', 'Cảnh báo', 'Nguy hiểm', 'Rất nguy hiểm']
HANH_DONG = ['', 'Cập nhật mưa, thông tin cho thôn bản', 'Kiểm tra khe, sẵn sàng sơ tán',
             'Sơ tán dân trong vùng ảnh hưởng', 'Sơ tán bắt buộc, cấm lưu thông qua vùng ảnh hưởng']
GRID = dict(x0=107.2, y0=16.3, d=0.1, nx=16, ny=14)   # lưới 0,1° phủ thành phố


def so(v, d=0):
    s = ('%.' + str(d) + 'f') % v
    a, _, b = s.partition('.')
    a = '{:,}'.format(int(a)).replace(',', '.')
    return a + (',' + b if b else '')


def ngay_vn(s):
    y, m, d = s.split('-')
    return d + '/' + m + '/' + y


# ---------------------------------------------------------------- nguồn mưa
def _open_meteo_gio():
    """Mưa giờ của mô hình thời tiết (Open-Meteo) trên lưới 0,1°: 17 ngày trước và 6 ngày tới. Trả về (danh sách thời điểm, danh sách chuỗi mưa theo ô)."""
    lats, lons = [], []
    for j in range(GRID['ny']):
        for i in range(GRID['nx']):
            lats.append(round(GRID['y0'] - (j + 0.5) * GRID['d'], 3))
            lons.append(round(GRID['x0'] + (i + 0.5) * GRID['d'], 3))
    times, chuoi = None, []
    for k in range(0, len(lats), 112):
        q = urllib.parse.urlencode({
            'latitude': ','.join(map(str, lats[k:k + 112])), 'longitude': ','.join(map(str, lons[k:k + 112])),
            'hourly': 'precipitation', 'past_days': 17, 'forecast_days': 6, 'timezone': 'Asia/Bangkok'})
        with urllib.request.urlopen('https://api.open-meteo.com/v1/forecast?' + q, timeout=90) as r:
            js = json.loads(r.read().decode('utf-8'))
        if isinstance(js, dict):
            js = [js]
        for loc in js:
            times = loc['hourly']['time']; chuoi.append(loc['hourly']['precipitation'])
    if len(chuoi) != len(lats):
        raise RuntimeError('Open-Meteo trả về %d điểm, cần %d' % (len(chuoi), len(lats)))
    return times, chuoi


def _open_meteo_60(now):
    """Mưa ngày của 61 ngày trước trên lưới 0,1°, dùng cho mưa tích lũy 60 ngày. Chỉ gọi dịch vụ mỗi ngày một lần và lưu ở docs/om60.json
    để không vượt hạn mức gọi miễn phí. Trả về {ngày: [mưa từng ô]} hoặc None khi không lấy được."""
    p = os.path.join(DOCS, 'om60.json'); hom_nay = now.strftime('%Y-%m-%d')
    try:
        js = json.load(open(p, encoding='utf-8'))
        if js.get('made') == hom_nay:
            return js['days']
    except Exception:
        pass
    try:
        lats, lons = [], []
        for j in range(GRID['ny']):
            for i in range(GRID['nx']):
                lats.append(round(GRID['y0'] - (j + 0.5) * GRID['d'], 3)); lons.append(round(GRID['x0'] + (i + 0.5) * GRID['d'], 3))
        days = {}
        for k in range(0, len(lats), 112):
            q = urllib.parse.urlencode({
                'latitude': ','.join(map(str, lats[k:k + 112])), 'longitude': ','.join(map(str, lons[k:k + 112])),
                'daily': 'precipitation_sum', 'past_days': 61, 'forecast_days': 1, 'timezone': 'Asia/Bangkok'})
            with urllib.request.urlopen('https://api.open-meteo.com/v1/forecast?' + q, timeout=90) as r:
                js = json.loads(r.read().decode('utf-8'))
            if isinstance(js, dict):
                js = [js]
            for loc in js:
                for d, v in zip(loc['daily']['time'], loc['daily']['precipitation_sum']):
                    days.setdefault(d, []).append(0 if v is None else round(v, 1))
        if any(len(v) != len(lats) for v in days.values()):
            return None
        json.dump(dict(made=hom_nay, days=days), open(p, 'w', encoding='utf-8'), separators=(',', ':'))
        return days
    except Exception:
        return None


def mua_open_meteo(now):
    """Trả về (r24, a15) của 24 giờ vừa qua và ghi docs/forecast.json cho 5 ngày (hôm nay và 4 ngày tới, mỗi ngày kết thúc 19:00)."""
    times, chuoi = _open_meteo_gio()
    d60 = _open_meteo_60(now); t_dau = times[0][:10]
    def them(q, end):      # mưa các ngày trước chuỗi giờ, trong phạm vi 60 ngày tính đến end
        lo = (end - dt.timedelta(days=60)).strftime('%Y-%m-%d')
        return sum(v[q] for d, v in d60.items() if lo < d < t_dau)
    r24 = []; a15 = []; a60 = []
    for q, v in enumerate(chuoi):
        a, b, c = tong_theo_gio(times, v, now); c = round(c + them(q, now), 1) if d60 else None; r24.append(a); a15.append(b); a60.append(c)
    days = []
    for k in range(5):
        end = (now + dt.timedelta(days=k)).replace(hour=19, minute=0, second=0, microsecond=0)
        rr = []; aa = []; cc = []
        for q, v in enumerate(chuoi):
            a, b, c = tong_theo_gio(times, v, end); c = round(c + them(q, end), 1) if d60 else None; rr.append(a); aa.append(b); cc.append(c)
        days.append(dict(date=end.strftime('%Y-%m-%d'), offset=k, r24=rr, a15=aa, a60=cc))
    # mưa từng giờ (phần mười mm) từ 20:00 hôm qua đến 19:00 ngày dự báo cuối, cho khung dự báo theo giờ trên trang
    tt = [dt.datetime.strptime(x, '%Y-%m-%dT%H:%M') for x in times]
    h0 = (now - dt.timedelta(days=2)).replace(hour=20, minute=0, second=0, microsecond=0, tzinfo=None)
    h1 = (now + dt.timedelta(days=4)).replace(hour=19, minute=0, second=0, microsecond=0, tzinfo=None)
    idx = [i for i, x in enumerate(tt) if h0 <= x <= h1]
    gio = dict(t0=tt[idx[0]].strftime('%Y-%m-%dT%H:%M'), n=len(idx),
               r=[[0 if v[i] is None else int(round(v[i] * 10)) for v in chuoi] for i in idx]) if idx else None
    json.dump(dict(GRID, made=now.strftime('%Y-%m-%d %H:%M'), model='Open-Meteo best_match', days=days, hours=gio),
              open(os.path.join(DOCS, 'forecast.json'), 'w', encoding='utf-8'), separators=(',', ':'))
    return r24, a15, (a60 if d60 else None)


def tong_theo_gio(times, vals, now):
    """times: 'YYYY-MM-DDTHH:MM' giờ Việt Nam; giá trị là tổng mưa của giờ trước đó. Lấy 24 giờ kết thúc tại giờ hiện tại."""
    end = now.replace(minute=0, second=0, microsecond=0, tzinfo=None)
    s24 = end - dt.timedelta(hours=24)
    s15 = s24 - dt.timedelta(days=15)
    s60 = end - dt.timedelta(days=60)      # mưa 60 ngày tính cả 24 giờ cuối
    r24 = a15 = a60 = 0.0
    for t, v in zip(times, vals):
        if v is None:
            continue
        tt = dt.datetime.strptime(t, '%Y-%m-%dT%H:%M')
        if s60 < tt <= end:
            a60 += v
        if s24 < tt <= end:
            r24 += v
        elif s15 < tt <= s24:
            a15 += v
    return round(r24, 1), round(a15, 1), round(a60, 1)


def ee_init():
    """Khởi tạo Earth Engine bằng tài khoản dịch vụ. Trả về mô-đun ee, hoặc None nếu chưa có secret EE_SERVICE_ACCOUNT_KEY."""
    key = os.environ.get('EE_SERVICE_ACCOUNT_KEY', '').strip()
    if not key:
        return None
    import ee
    info = json.loads(key)
    ee.Initialize(ee.ServiceAccountCredentials(info['client_email'], key_data=key), project=os.environ.get('EE_PROJECT') or info.get('project_id'))
    return ee


def _khung(ee):
    g = GRID; e = 0.001   # thu vào một chút để không lấy thừa hàng, cột ở biên
    rect = ee.Geometry.Rectangle([g['x0'] + e, g['y0'] - g['ny'] * g['d'] + e, g['x0'] + g['nx'] * g['d'] - e, g['y0'] - e], None, False)
    return rect, [g['d'], 0, g['x0'], 0, -g['d'], g['y0']]


def _doc_luoi(ee, img, ten):
    rect, tr = _khung(ee)
    p = img.unmask(0).reproject(crs='EPSG:4326', crsTransform=tr).sampleRectangle(region=rect, defaultValue=0).getInfo()['properties']
    out = {}
    for k in ten:
        v = [float(x) for row in p[k] for x in row]
        if len(v) != GRID['nx'] * GRID['ny']:
            raise RuntimeError('GEE trả về %d ô cho %s, cần %d' % (len(v), k, GRID['nx'] * GRID['ny']))
        out[k] = v
    return out


def mua_gee(ee, now):
    """GSMaP v8 hiệu chỉnh trạm, 24 giờ gần nhất và 15 ngày trước đó. Trả về (r24, a15, thời điểm kết thúc)."""
    col = ee.ImageCollection('JAXA/GPM_L3/GSMaP/v8/operational').select('hourlyPrecipRateGC')
    t_now = ee.Date(now.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S'))
    last = ee.Date(col.filterDate(t_now.advance(-10, 'day'), t_now.advance(1, 'day')).aggregate_max('system:time_start')).advance(1, 'hour')
    r24 = col.filterDate(last.advance(-24, 'hour'), last).sum().rename('r24')
    a15 = col.filterDate(last.advance(-16, 'day'), last.advance(-1, 'day')).sum().rename('a15')
    a60 = col.filterDate(last.advance(-60, 'day'), last).sum().rename('a60')
    v = _doc_luoi(ee, r24.addBands(a15).addBands(a60), ['r24', 'a15', 'a60'])
    t_end = dt.datetime.fromtimestamp(last.millis().getInfo() / 1000, TZ)
    return [round(x, 1) for x in v['r24']], [round(x, 1) for x in v['a15']], t_end, [round(x, 1) for x in v['a60']]


def mua_imerg(ee, now):
    """IMERG V07 (cập nhật nhanh hơn GSMaP trên Earth Engine). Giá trị mm/giờ, bước 30 phút nên nhân 0,5."""
    col = ee.ImageCollection('NASA/GPM_L3/IMERG_V07').select('precipitation')
    t_now = ee.Date(now.astimezone(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S'))
    last = ee.Date(col.filterDate(t_now.advance(-10, 'day'), t_now.advance(1, 'day')).aggregate_max('system:time_start')).advance(30, 'minute')
    r24 = col.filterDate(last.advance(-24, 'hour'), last).sum().multiply(0.5).rename('r24')
    a15 = col.filterDate(last.advance(-16, 'day'), last.advance(-1, 'day')).sum().multiply(0.5).rename('a15')
    a60 = col.filterDate(last.advance(-60, 'day'), last).sum().multiply(0.5).rename('a60')
    v = _doc_luoi(ee, r24.addBands(a15).addBands(a60), ['r24', 'a15', 'a60'])
    t_end = dt.datetime.fromtimestamp(last.millis().getInfo() / 1000, TZ)
    return [round(x, 1) for x in v['r24']], [round(x, 1) for x in v['a15']], t_end, [round(x, 1) for x in v['a60']]


def gee_ngay(ee, ngay):
    """Tổng mưa 24 giờ kết thúc 19:00 giờ Việt Nam (12:00 UTC) của từng ngày trong danh sách 'YYYY-MM-DD' (tối đa 31 ngày mỗi lần).
    Chỉ trả về những ngày đã đủ 24 ảnh giờ. Giá trị là số nguyên, đơn vị 0,1 mm."""
    col = ee.ImageCollection('JAXA/GPM_L3/GSMaP/v8/operational').select('hourlyPrecipRateGC')
    def khoang(d):
        e = ee.Date(d + 'T12:00:00')
        return col.filterDate(e.advance(-1, 'day'), e)
    so_anh = ee.List([khoang(d).size() for d in ngay]).getInfo()
    du = [d for d, n in zip(ngay, so_anh) if n >= 24]
    if not du:
        return {}
    ten = ['d' + d.replace('-', '') for d in du]
    img = ee.Image.cat([khoang(d).sum().rename(k) for d, k in zip(du, ten)])
    v = _doc_luoi(ee, img, ten)
    return {d: [int(round(x * 10)) for x in v[k]] for d, k in zip(du, ten)}


def luu_sat(ngay_gt):
    """Ghi các ngày mới vào docs/sat/<năm>.json và cập nhật docs/sat/index.json."""
    if not ngay_gt:
        return 0
    thu_muc = os.path.join(DOCS, 'sat'); os.makedirs(thu_muc, exist_ok=True)
    theo_nam = {}
    for d, v in ngay_gt.items():
        theo_nam.setdefault(d[:4], {})[d] = v
    for y, days in theo_nam.items():
        p = os.path.join(thu_muc, y + '.json')
        js = json.load(open(p, encoding='utf-8')) if os.path.exists(p) else dict(GRID, product='GSMaP v8 hourlyPrecipRateGC, tong 24 gio ket thuc 19:00 gio Viet Nam, don vi 0,1 mm', days={})
        js['days'].update(days); js['days'] = dict(sorted(js['days'].items()))
        json.dump(js, open(p, 'w', encoding='utf-8'), separators=(',', ':'))
    idx = {}
    for f in sorted(os.listdir(thu_muc)):
        if f[:4].isdigit() and f.endswith('.json'):
            ks = sorted(json.load(open(os.path.join(thu_muc, f), encoding='utf-8'))['days'])
            if ks: idx[f[:4]] = [ks[0], ks[-1], len(ks)]
    json.dump(idx, open(os.path.join(thu_muc, 'index.json'), 'w'))
    return len(ngay_gt)


def ngay_thieu(d0, d1):
    """Các ngày trong [d0, d1] chưa có trong docs/sat."""
    co = set()
    thu_muc = os.path.join(DOCS, 'sat')
    for y in range(d0.year, d1.year + 1):
        p = os.path.join(thu_muc, '%d.json' % y)
        if os.path.exists(p): co |= set(json.load(open(p, encoding='utf-8'))['days'])
    out = []; d = d0
    while d <= d1:
        if d.isoformat() not in co: out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def mua_tram(now):
    """Đọc docs/gauges_latest.json nếu có: {"date":"YYYY-MM-DD","time":"HH:mm","gauges":{"<mã trạm>":[R24, A15]}}."""
    p = os.path.join(DOCS, 'gauges_latest.json')
    if not os.path.exists(p):
        return None
    js = json.load(open(p, encoding='utf-8'))
    try:
        t = dt.datetime.strptime(js['date'] + ' ' + js.get('time', '19:00'), '%Y-%m-%d %H:%M').replace(tzinfo=TZ)
    except Exception:
        return None
    if (now - t) > dt.timedelta(hours=float(os.environ.get('GAUGE_MAX_AGE_H', '6'))) or not js.get('gauges'):
        return None
    return js


# ---------------------------------------------------------------- tính cảnh báo
def tinh(base, rain, nguong):
    C = base['catch']; G = base['gauges']; n = C['n']
    gr = [rain.get('gauges', {}).get(g['id']) for g in G]
    S = rain.get('sat')
    lv = [0] * n; r24 = [0.0] * n; a15 = [0.0] * n; nsat = nod = 0
    for i in range(n):
        sw = s1 = s2 = s3 = 0.0; k = 0; a60 = None; co60 = True
        NK = C.get('nk', 8)
        for q in range(NK):
            if k >= 6:
                break
            v = gr[C['nb'][i * NK + q]]
            if not v:
                continue
            d = max(C['dn'][i * NK + q], 500); w = 1.0 / (d * d)
            sw += w; s1 += w * v[0]; s2 += w * v[1]; k += 1
            if len(v) > 2 and v[2] is not None: s3 += w * v[2]
            else: co60 = False
        if k:
            r24[i] = s1 / sw; a15[i] = s2 / sw
            if co60: a60 = s3 / sw
        elif S:
            ii = int(math.floor((C['lon'][i] - S['x0']) / S['d'])); jj = int(math.floor((S['y0'] - C['lat'][i]) / S['d']))
            if not (0 <= ii < S['nx'] and 0 <= jj < S['ny']):
                lv[i] = -1; nod += 1; continue
            z = C['z'][i]
            cf = 1.0 if S.get('cf') is False else (S['k'] if S.get('k') else (1.23 if z < 50 else (1.64 if z < 300 else 1.76)))
            ka = 1.0 if S.get('cf') is False else (S['k'] if S.get('k') else 1.15)
            r24[i] = S['r24'][jj * S['nx'] + ii] * cf; a15[i] = S['a15'][jj * S['nx'] + ii] * ka; nsat += 1
            if S.get('a60'): a60 = S['a60'][jj * S['nx'] + ii] * ka
        else:
            lv[i] = -1; nod += 1; continue
        if nguong < 0:
            # Ngưỡng lũ bùn đá (bản 30/11/2026), ba điều kiện cùng lúc:
            #   (1) mưa 60 ngày A60 >= 1400 mm; (2) R24 + 0,5 x A15 >= T, T = 515 mm (cấp nguy cơ 4, 5) hoặc 620 mm (cấp 1 đến 3); (3) R24 >= 170 mm.
            # Thiếu (3) thì cao nhất là cấp 1; thiếu (1) thì cao nhất là cấp 2. Không có số liệu A60 thì bỏ qua điều kiện (1).
            q = (r24[i] + 0.5 * a15[i]) / (515.0 if C['hz'][i] >= 4 else 620.0)
            if r24[i] < 170: q = min(q, 0.79)
            if a60 is not None and a60 < 1400: q = min(q, 0.99)
            m = 0 if q < 0.6 else (1 if q < 0.8 else (2 if q < 1 else 3))
            lv[i] = 4 if q >= 1.15 else m
            continue
        m = 0 if r24[i] < 100 else (1 if r24[i] < 200 else (2 if r24[i] < 400 else 3))
        if nguong > 0 and a15[i] >= nguong and r24[i] >= 50:
            m = min(m + 1, 3)
        lv[i] = WM[C['hz'][i]][m]
    return lv, r24, a15, nsat, nod


def tin_nhan(base, rain, lv, r24, nguong, nsat, url):
    C = base['catch']; com = base['communes']
    cnt = [sum(1 for v in lv if v == k) for k in range(5)]
    xa = {}
    for i, v in enumerate(lv):
        if v >= 2:
            xa.setdefault(C['xa'][i], [0, 0, 0])[v - 2] += 1
    ten = lambda k: com[k - 1][0] if k > 0 and com[k - 1] else 'Chưa xác định'

    def ds(idx):
        a = sorted([(v[idx], k) for k, v in xa.items() if v[idx] > 0], reverse=True)
        s = ', '.join('%s (%d)' % (ten(k), c) for c, k in a[:10])
        return s + (' và %d xã, phường khác' % (len(a) - 10) if len(a) > 10 else '')
    mx = max([r24[i] for i in range(len(lv)) if lv[i] >= 0] or [0])
    ng = len(rain.get('gauges') or {})
    nguon = ('%d trạm đo mưa' % ng) if ng else ''
    if nsat:
        nguon += (', ' if nguon else '') + '%d khe dùng mưa %s' % (nsat, (rain.get('sat') or {}).get('name', 'vệ tinh'))
    L = ['CẢNH BÁO LŨ BÙN ĐÁ THEO KHE SUỐI, TP ĐÀ NẴNG',
         'Số liệu mưa 24 giờ đến %s ngày %s (%s).' % (rain['time'], ngay_vn(rain['date']), nguon),
         'Mưa 24 giờ lớn nhất tại cửa khe: %s mm.' % so(mx)]
    if cnt[4]: L.append('Cấp 4, rất nguy hiểm (%d khe): %s. %s.' % (cnt[4], ds(2), HANH_DONG[4]))
    if cnt[3]: L.append('Cấp 3, nguy hiểm (%d khe): %s. %s.' % (cnt[3], ds(1), HANH_DONG[3]))
    if cnt[2]: L.append('Cấp 2, cảnh báo (%d khe): %s. %s.' % (cnt[2], ds(0), HANH_DONG[2]))
    if not (cnt[2] or cnt[3] or cnt[4]):
        L.append('Chưa có khe nào từ cấp 2 trở lên.' + (' Cấp 1, theo dõi: %d khe.' % cnt[1] if cnt[1] else ''))
    L.append('Quy tắc: ' + ('ngưỡng mưa lũ bùn đá: mưa 60 ngày ≥ 1.400 mm, R24 + 0,5 × A15 ≥ 515 mm (lưu vực cấp nguy cơ 4, 5) hoặc 620 mm (cấp 1 đến 3), và R24 ≥ 170 mm' if nguong < 0 else 'cấp mưa 24 giờ, nâng một cấp khi mưa 15 ngày trước từ %d mm' % nguong if nguong else 'cấp mưa 24 giờ theo Quyết định 18/2021/QĐ-TTg') + '.')
    if url: L.append('Bản đồ: ' + url)
    L.append('Thông tin thử nghiệm phục vụ nghiên cứu, không thay bản tin chính thức của cơ quan khí tượng thủy văn và phòng chống thiên tai.')
    return '\n'.join(L), cnt, mx


def du_lieu_mo(base, rain, lv, r24, a15, cnt, cap, mx, now):
    """Xuất dữ liệu mở: docs/data/canhbao.geojson (khe từ cấp 2), docs/data/lich_su.csv (mỗi lần chạy một dòng), docs/data/cap.xml (CAP 1.2)."""
    C = base['catch']; com = base['communes']
    d = os.path.join(DOCS, 'data'); os.makedirs(d, exist_ok=True)
    ten = lambda k: com[k - 1][0] if k > 0 and com[k - 1] else ''
    feats = []
    for i, v in enumerate(lv):
        if v >= 2:
            feats.append(dict(type='Feature', geometry=dict(type='Point', coordinates=[C['lon'][i], C['lat'][i]]),
                              properties=dict(ma_khe=i + 1, xa=ten(C['xa'][i]), cap_nguy_co=C['hz'][i], cap_canh_bao=v, ten_cap=TEN[v],
                                              mua_24h_mm=round(r24[i], 1), mua_15ngay_truoc_mm=round(a15[i], 1))))
    json.dump(dict(type='FeatureCollection', thoi_diem_mua=rain['date'] + ' ' + rain['time'], nguon_mua=rain['label'], features=feats),
              open(os.path.join(d, 'canhbao.geojson'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    p = os.path.join(d, 'lich_su.csv'); moi = not os.path.exists(p)
    with open(p, 'a', encoding='utf-8') as f:
        if moi: f.write('thoi_diem_chay,thoi_diem_mua,nguon_mua,cap_cao_nhat,so_khe_cap4,so_khe_cap3,so_khe_cap2,so_khe_cap1,mua_24h_lon_nhat_mm\n')
        f.write('%s,%s %s,%s,%d,%d,%d,%d,%d,%.1f\n' % (now.strftime('%Y-%m-%d %H:%M'), rain['date'], rain['time'], rain['label'], cap, cnt[4], cnt[3], cnt[2], cnt[1], mx))
    from xml.sax.saxutils import escape
    sev = ['Minor', 'Minor', 'Moderate', 'Severe', 'Extreme'][cap]
    het = (now + dt.timedelta(hours=24)).strftime('%Y-%m-%dT%H:%M:%S+07:00')
    mo_ta = 'Cấp cảnh báo cao nhất: %d (%s). Số khe cấp 4: %d; cấp 3: %d; cấp 2: %d. Mưa 24 giờ lớn nhất tại cửa khe: %.0f mm. Nguồn mưa: %s.' % (cap, TEN[cap], cnt[4], cnt[3], cnt[2], mx, rain['label'])
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<alert xmlns="urn:oasis:names:tc:emergency:cap:1.2">\n'
           '  <identifier>LBD-DaNang-%s</identifier>\n  <sender>nghien-cuu-luan-an</sender>\n  <sent>%s</sent>\n'
           '  <status>Test</status>\n  <msgType>Alert</msgType>\n  <scope>Public</scope>\n  <info>\n    <language>vi-VN</language>\n'
           '    <category>Geo</category>\n    <event>Lũ bùn đá</event>\n    <urgency>%s</urgency>\n    <severity>%s</severity>\n    <certainty>Possible</certainty>\n'
           '    <expires>%s</expires>\n    <senderName>Sản phẩm nghiên cứu thử nghiệm, không phải bản tin chính thức</senderName>\n'
           '    <headline>%s</headline>\n    <description>%s</description>\n    <instruction>%s</instruction>\n'
           '    <area>\n      <areaDesc>Thành phố Đà Nẵng</areaDesc>\n    </area>\n  </info>\n</alert>\n') % (
        now.strftime('%Y%m%d%H%M'), now.strftime('%Y-%m-%dT%H:%M:%S+07:00'), 'Expected' if cap >= 3 else 'Future', sev, het,
        escape('Cảnh báo lũ bùn đá theo khe suối, TP Đà Nẵng: cấp %d' % cap), escape(mo_ta), escape(HANH_DONG[cap] or 'Hoạt động bình thường'))
    open(os.path.join(d, 'cap.xml'), 'w', encoding='utf-8').write(xml)


def main():
    now = dt.datetime.now(TZ)
    if os.environ.get('FAKE_NOW'):
        now = dt.datetime.strptime(os.environ['FAKE_NOW'], '%Y-%m-%d %H:%M').replace(tzinfo=TZ)
    base = json.load(open(os.path.join(DOCS, 'base.json'), encoding='utf-8'))
    nguong = int(os.environ.get('A15_THRESHOLD', '') or -1)      # -1: ngưỡng lũ bùn đá hiệu chỉnh (mặc định); 0, 500, 700: theo QĐ 18/2021
    muc_gui = int(os.environ.get('ALERT_MIN_LEVEL', '3') or 3)
    url = os.environ.get('MAP_URL', '')
    rain = dict(date=now.strftime('%Y-%m-%d'), time=now.strftime('%H:00'), gauges={}, sat=None, source='', label='')
    ghi_chu = []
    g = mua_tram(now)
    if g:
        rain.update(date=g['date'], time=g.get('time', '19:00'), gauges=g['gauges'], source='gauge', label='mưa trạm 3 giờ')
    grid = None
    try:
        ee = ee_init()
        if ee:
            r = mua_gee(ee, now)
            grid = dict(GRID, r24=r[0], a15=r[1], a60=r[3], cf=True, name='vệ tinh GSMaP')
            tre = (now - r[2]).total_seconds() / 3600.0
            if tre > float(os.environ.get('GSMAP_MAX_AGE_H', '36')):
                ghi_chu.append('GSMaP trên GEE chậm %.0f giờ, chuyển sang IMERG' % tre)
                r = mua_imerg(ee, now)
                grid = dict(GRID, r24=r[0], a15=r[1], a60=r[3], cf=True, k=1.22, name='vệ tinh IMERG')
                ghi_chu.append('IMERG chậm %.0f giờ' % ((now - r[2]).total_seconds() / 3600.0))
            if not g: rain.update(date=r[2].strftime('%Y-%m-%d'), time=r[2].strftime('%H:%M'))
            try:      # bổ sung các ngày còn thiếu trong 20 ngày gần đây vào kho mưa vệ tinh theo ngày
                thieu = ngay_thieu(now.date() - dt.timedelta(days=20), now.date())
                n_moi = luu_sat(gee_ngay(ee, thieu[:31])) if thieu else 0
                if n_moi: ghi_chu.append('Thêm %d ngày mưa vệ tinh' % n_moi)
            except Exception as e:
                ghi_chu.append('Lưu mưa vệ tinh theo ngày lỗi: %s' % e)
    except Exception as e:
        ghi_chu.append('GEE lỗi: %s' % e)
    try:      # luôn làm mới tệp dự báo 5 ngày; chỉ dùng làm mưa hiện tại khi không có nguồn nào khác
        a, b, c60 = mua_open_meteo(now)
        if grid is None:
            grid = dict(GRID, r24=a, a15=b, a60=c60, cf=False, name='mô hình Open-Meteo')
            if c60 is None: ghi_chu.append('Chưa có mưa 60 ngày của mô hình, bỏ qua điều kiện mưa 60 ngày')
    except Exception as e:
        ghi_chu.append('Open-Meteo lỗi: %s' % e)
    rain['sat'] = grid
    if not g and grid:
        rain.update(source='grid', label=grid['name'])
    if not g and not grid:
        print('KHÔNG CÓ NGUỒN MƯA NÀO:', '; '.join(ghi_chu)); sys.exit(1)
    lv, r24, a15, nsat, nod = tinh(base, rain, nguong)
    msg, cnt, mx = tin_nhan(base, rain, lv, r24, nguong, nsat, url)
    os.makedirs(OUT, exist_ok=True)
    json.dump(rain, open(os.path.join(DOCS, 'rain.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    cap = max([k for k in range(5) if cnt[k]] or [0])
    # chỉ gửi khi đạt mức gửi và số khe ở mức cao nhất đổi so với lần gửi trước
    pl = os.path.join(DOCS, 'status.json')
    truoc = json.load(open(pl, encoding='utf-8')) if os.path.exists(pl) else {}
    ky = '%s|%d|%d|%d' % (rain['date'], cap, cnt[4], cnt[3])
    gui = cap >= muc_gui and ky != truoc.get('sent_key')
    status = dict(updated=now.strftime('%Y-%m-%d %H:%M'), rain_time=rain['date'] + ' ' + rain['time'], source=rain['label'], counts=cnt,
                  max_level=cap, max_r24=round(mx, 1), n_grid=nsat, n_nodata=nod, notes=ghi_chu, sent_key=(ky if gui else truoc.get('sent_key')))
    json.dump(status, open(pl, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    open(os.path.join(OUT, 'message.txt'), 'w', encoding='utf-8').write(msg)
    du_lieu_mo(base, rain, lv, r24, a15, cnt, cap, mx, now)
    json.dump(dict(send=gui, max_level=cap), open(os.path.join(OUT, 'alert.json'), 'w'))
    if os.environ.get('GITHUB_OUTPUT'):
        open(os.environ['GITHUB_OUTPUT'], 'a').write('send=%s\nmax_level=%d\n' % ('true' if gui else 'false', cap))
    print(msg); print('---'); print(json.dumps(status, ensure_ascii=False))


if __name__ == '__main__':
    main()
