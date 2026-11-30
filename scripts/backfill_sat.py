# -*- coding: utf-8 -*-
"""Lấy mưa vệ tinh GSMaP theo ngày cho một khoảng thời gian trong quá khứ và ghi vào docs/sat/.
Dùng: python scripts/backfill_sat.py 2021-01-01 2026-11-25   (cần secret EE_SERVICE_ACCOUNT_KEY)"""
import sys, os, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import update as u

d0 = dt.date.fromisoformat(sys.argv[1]); d1 = dt.date.fromisoformat(sys.argv[2])
ee = u.ee_init()
if ee is None:
    print('Chưa có secret EE_SERVICE_ACCOUNT_KEY.'); sys.exit(1)
thieu = u.ngay_thieu(d0, d1)
print('Cần lấy %d ngày' % len(thieu))
tong = 0
for k in range(0, len(thieu), 31):
    lo = thieu[k:k + 31]
    try:
        n = u.luu_sat(u.gee_ngay(ee, lo)); tong += n
        print(lo[0], '->', lo[-1], ':', n, 'ngày')
    except Exception as e:
        print(lo[0], '->', lo[-1], 'LỖI:', e)
print('Đã thêm %d ngày' % tong)
