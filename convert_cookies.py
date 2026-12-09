import json

with open('cookies_raw.json') as f:
    raw = json.load(f)

out = []
for c in raw:
    if 'tiktok.com' not in c.get('domain', ''):
        continue
    cookie = {
        'name': c['name'],
        'value': c['value'],
        'domain': c['domain'],
        'path': c.get('path', '/'),
    }
    if c.get('expirationDate'):
        cookie['expires'] = int(c['expirationDate'])
    if c.get('secure'):
        cookie['secure'] = True
    if c.get('httpOnly'):
        cookie['httpOnly'] = True
    ss = c.get('sameSite')
    if ss in ('Strict', 'Lax', 'None'):
        cookie['sameSite'] = ss
    out.append(cookie)

import os
os.makedirs('session', exist_ok=True)
with open('session/cookies.json', 'w') as f:
    json.dump(out, f, indent=2)
print(f"✅ {len(out)} cookies siap dipakai")
