# -*- coding: utf-8 -*-
"""In mã chat_id của những người vừa nhắn cho bot (chạy bằng workflow 'Lấy chat_id Zalo')."""
import json, os, urllib.request
token = os.environ['ZALO_BOT_TOKEN'].strip()
req = urllib.request.Request('https://bot-api.zaloplatforms.com/bot%s/getUpdates' % token, data=json.dumps({'timeout': 20}).encode(), headers={'Content-Type': 'application/json'})
js = json.loads(urllib.request.urlopen(req, timeout=40).read().decode('utf-8'))
res = js.get('result') or []
if isinstance(res, dict): res = [res]
seen = set()
for u in res:
    m = (u.get('message') or {}); c = (m.get('chat') or {})
    if c.get('id') and c['id'] not in seen:
        seen.add(c['id']); print('chat_id:', c['id'], '| loại:', c.get('chat_type'), '| người gửi:', (m.get('from') or {}).get('display_name', ''))
if not seen: print('Chưa có tin nhắn nào. Hãy nhắn một câu bất kỳ cho bot trên Zalo rồi chạy lại.')
