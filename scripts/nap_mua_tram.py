# -*- coding: utf-8 -*-
"""Nạp mưa trạm thời đoạn 3 giờ vào trang.

Đọc mọi tệp trong thư mục mua_tram/:
  - *.json: kết quả của dịch vụ vrain (kttv) dạng {"ids":[mã trạm], "names":[tên trạm], "rows":[["YYYY-MM-DDTHH:MM:SS",[mm, ...]], ...]}
  - *.xlsx: tệp "Lượng mưa chi tiết" tải từ vrain với tần suất 3 giờ (cần thư viện openpyxl)
rồi cập nhật docs/st3h.json (chuỗi 3 giờ), docs/hist.json (mưa ngày, mốc 19 giờ) và docs/gauges_latest.json
(mưa 24 giờ và mưa 15 ngày trước tính đến thời đoạn 3 giờ đủ số liệu gần nhất). Sau đó chạy scripts/update.py để tính cấp cảnh báo.
Chỉ dùng các mốc giờ tròn 3 giờ (01, 04, ..., 22 giờ); mốc lẻ (số liệu chưa đủ thời đoạn) bị bỏ qua.
"""
import os, re, json, glob, sys, datetime as dt

GOC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = os.path.join(GOC, 'docs'); VAO = os.path.join(GOC, 'mua_tram')
BUOC = dt.timedelta(hours=3)


def doc_json(p):
    js = json.load(open(p, encoding='utf-8'))
    ten = js.get('names') or [None] * len(js['ids'])
    out = []
    for ts, v in js['rows']:
        t = dt.datetime.strptime(ts[:16], '%Y-%m-%dT%H:%M')
        out.append((t, v))
    return [str(i) for i in js['ids']], ten, out


def doc_xlsx(p):
    import openpyxl
    ws = openpyxl.load_workbook(p, read_only=True).active
    rows = list(ws.iter_rows(values_only=True))
    m = re.search(r'(\d{4})', str(rows[0][0])); nam = int(m.group(1)) if m else dt.date.today().year
    hdr = rows[3]; cot = []; ts = []
    for i, h in enumerate(hdr):
        if isinstance(h, str) and re.match(r'\d\d:\d\d \d\d/\d\d$', h):
            cot.append(i); ts.append(dt.datetime(nam, int(h[9:11]), int(h[6:8]), int(h[:2]), int(h[3:5])))
    ten = [str(r[0]).strip() for r in rows[4:] if r[0]]
    gt = [[r[i] for i in cot] for r in rows[4:] if r[0]]
    out = [(t, [g[k] for g in gt]) for k, t in enumerate(ts)]
    return [None] * len(ten), ten, out


def khoi_gee(g, base):
    """Khối TRAM để dán vào mã GEE App (gee/GEE_App_CanhBao_LBD_DaNang.js), giữa hai dòng '// >>> TRAM' và '// <<< TRAM'."""
    d = [[round(x['lon'], 4), round(x['lat'], 4)] + (g['gauges'][x['id']] + [None])[:3] for x in base['gauges'] if x['id'] in g['gauges']]
    t = '%s %s/%s/%s' % (g['time'], g['date'][8:], g['date'][5:7], g['date'][:4])
    return ("// >>> TRAM: mưa trạm 3 giờ. Mỗi trạm: [kinh độ, vĩ độ, mưa 24 giờ (mm), mưa 15 ngày trước đó (mm), mưa 60 ngày (mm)]\n"
            "var TRAM = {t: '%s', d: %s};\n// <<< TRAM\n" % (t, json.dumps(d, separators=(',', ':'))))


def main():
    tram = json.load(open(os.path.join(DOCS, 'tram.json'), encoding='utf-8'))
    st = json.load(open(os.path.join(DOCS, 'st3h.json'), encoding='utf-8'))
    t0 = dt.datetime.strptime(st['t0'], '%Y-%m-%dT%H:%M'); ids = st['ids']; vt = {i: q for q, i in enumerate(ids)}
    R = st['r']; n = st['n']; moi = 0; bo = set()
    for p in sorted(glob.glob(os.path.join(VAO, '*.json')) + glob.glob(os.path.join(VAO, '*.xlsx'))):
        try:
            ma, ten, rows = doc_json(p) if p.endswith('.json') else doc_xlsx(p)
        except Exception as e:
            print('Bỏ qua %s: %s' % (os.path.basename(p), e)); continue
        cot = []
        for a, b in zip(ma, ten):
            i = tram['id'].get(a or '') or tram['ten'].get((b or '').strip())
            if i is None: bo.add(b or a)
            cot.append(vt.get(i))
        for t, v in rows:
            if t.minute or (t - t0) % BUOC: continue
            k = (t - t0) // BUOC
            if k < 0: continue
            while n <= k:
                for r in R: r.append(None)
                n += 1
            for q, x in zip(cot, v):
                if q is None or x is None: continue
                x = int(round(float(x) * 10))
                if R[q][k] != x: R[q][k] = x; moi += 1
    st['n'] = n
    json.dump(st, open(os.path.join(DOCS, 'st3h.json'), 'w', encoding='utf-8'), separators=(',', ':'))
    # mưa ngày mốc 19 giờ
    H = json.load(open(os.path.join(DOCS, 'hist.json'), encoding='utf-8'))
    d0 = dt.date.fromisoformat(H['start']); hv = {i: q for q, i in enumerate(H['ids'])}
    for i in ids:
        if i not in hv: hv[i] = len(H['ids']); H['ids'].append(i); H['r'].append([None] * H['n'])
    k = 7
    while k < n:
        t = t0 + k * BUOC
        if t.hour == 19:
            j = (t.date() - d0).days
            while H['n'] <= j:
                for r in H['r']: r.append(None)
                H['n'] += 1
            for q, i in enumerate(ids):
                w = R[q][k - 7:k + 1]
                if any(x is not None for x in w): H['r'][hv[i]][j] = sum(x or 0 for x in w)
            H['end'] = max(H.get('end', ''), t.date().isoformat())
        k += 1
    json.dump(H, open(os.path.join(DOCS, 'hist.json'), 'w', encoding='utf-8'), separators=(',', ':'))
    # thời đoạn gần nhất có ít nhất một nửa số trạm báo số liệu
    k = n - 1
    while k > 0 and sum(1 for r in R if r[k] is not None) < len(R) / 2: k -= 1
    t = t0 + k * BUOC; g = {}
    for q, i in enumerate(ids):
        w = R[q][max(k - 7, 0):k + 1]
        if all(x is None for x in w): continue
        a = R[q][max(k - 127, 0):max(k - 7, 0)]
        b60 = R[q][max(k - 479, 0):k + 1]      # mưa 60 ngày (480 thời đoạn 3 giờ) tính cả 24 giờ cuối
        g[i] = [round(sum(x or 0 for x in w) / 10.0, 1), round(sum(x or 0 for x in a) / 10.0, 1), round(sum(x or 0 for x in b60) / 10.0, 1)]
    json.dump(dict(date=t.strftime('%Y-%m-%d'), time=t.strftime('%H:%M'), gauges=g),
              open(os.path.join(DOCS, 'gauges_latest.json'), 'w', encoding='utf-8'), separators=(',', ':'))
    gl = dict(date=t.strftime('%Y-%m-%d'), time=t.strftime('%H:%M'), gauges=g)
    base = json.load(open(os.path.join(DOCS, 'base.json'), encoding='utf-8'))
    kb = khoi_gee(gl, base)
    os.makedirs(os.path.join(GOC, 'gee'), exist_ok=True)
    open(os.path.join(GOC, 'gee', 'tram_moi_nhat.js'), 'w', encoding='utf-8').write(kb)
    pa = os.path.join(GOC, 'gee', 'GEE_App_CanhBao_LBD_DaNang.js')
    if os.path.exists(pa):      # thay khối TRAM ngay trong mã GEE App
        ma = open(pa, encoding='utf-8').read()
        a = ma.find('// >>> TRAM'); b = ma.find('// <<< TRAM')
        if 0 <= a < b: open(pa, 'w', encoding='utf-8').write(ma[:a] + kb + ma[b + len('// <<< TRAM\n'):])
    print('Giá trị mới hoặc thay đổi: %d; chuỗi 3 giờ đến %s; %d trạm có số liệu ở thời đoạn cuối' % (moi, t.strftime('%H:%M %d/%m/%Y'), len(g)))
    if bo: print('Trạm chưa có trong docs/tram.json (bỏ qua):', ', '.join(sorted(str(x) for x in bo)))


if __name__ == '__main__':
    main()
