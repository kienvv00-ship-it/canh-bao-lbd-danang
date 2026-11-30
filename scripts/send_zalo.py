# -*- coding: utf-8 -*-
"""Gửi out/message.txt qua Zalo Bot Platform. Cần ZALO_BOT_TOKEN và ZALO_CHAT_ID (nhiều mã cách nhau bằng dấu phẩy)."""
import json, os, sys, urllib.request

token = os.environ.get('ZALO_BOT_TOKEN', '').strip()
chats = [c.strip() for c in os.environ.get('ZALO_CHAT_ID', '').split(',') if c.strip()]
if not token or not chats:
    print('Chưa cấu hình ZALO_BOT_TOKEN hoặc ZALO_CHAT_ID: bỏ qua bước gửi.'); sys.exit(0)
text = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'out', 'message.txt'), encoding='utf-8').read()
if len(text) > 2000:                      # giới hạn 2.000 ký tự của sendMessage
    text = text[:1960].rsplit('\n', 1)[0] + '\n(Tin đã rút gọn, xem đầy đủ trên bản đồ.)'
loi = 0
for c in chats:
    req = urllib.request.Request('https://bot-api.zaloplatforms.com/bot%s/sendMessage' % token,
                                 data=json.dumps({'chat_id': c, 'text': text}).encode('utf-8'), headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            js = json.loads(r.read().decode('utf-8'))
        print('Đã gửi tới', c[:4] + '…', 'ok =', js.get('ok'))
        if not js.get('ok'): loi += 1
    except Exception as e:
        print('Lỗi gửi tới', c[:4] + '…', e); loi += 1
sys.exit(1 if loi else 0)
