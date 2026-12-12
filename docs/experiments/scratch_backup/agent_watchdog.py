# 背景 agent 看門狗：每 5 分鐘檢查一次正在跑的 agent 紀錄（只印摘要，不印內容）
# 警報條件：最近 40 次工具呼叫裡同一個呼叫（相同輸入）出現 >= 5 次；或同一個錯誤訊息出現 >= 5 次；
#           或 10 分鐘內工具呼叫 > 80 次；或累計輸出 token 超過上限。每 30 分鐘印一次心跳（每個 agent 的工具次數、token）。
import os, sys, json, time, hashlib, collections
D = sys.argv[1]
TOKEN_CAP = int(sys.argv[2]) if len(sys.argv) > 2 else 900000
state = {}
last_beat = 0
alerted = set()
def scan(path):
    calls, errs, tok = [], [], 0
    with open(path, encoding='utf-8', errors='ignore') as f:
        for line in f:
            try: j = json.loads(line)
            except Exception: continue
            if not isinstance(j, dict): continue
            m = j.get('message')
            if not isinstance(m, dict): continue
            u = m.get('usage') if isinstance(m.get('usage'), dict) else {}
            tok += (u.get('output_tokens') or 0) + (u.get('input_tokens') or 0) + (u.get('cache_creation_input_tokens') or 0)
            c = m.get('content')
            if isinstance(c, list):
                for b in c:
                    if not isinstance(b, dict): continue
                    if b.get('type') == 'tool_use':
                        calls.append(hashlib.md5(json.dumps(b.get('input'), sort_keys=True).encode()).hexdigest()[:8] + ':' + str(b.get('name')))
                    elif b.get('type') == 'tool_result' and b.get('is_error'):
                        t = b.get('content'); t = json.dumps(t)[:200] if not isinstance(t, str) else t[:200]
                        errs.append(hashlib.md5(t.encode()).hexdigest()[:8])
    return calls, errs, tok
while True:
    now = time.time()
    beat = now - last_beat > 1800
    for fn in os.listdir(D):
        if not (fn.startswith('agent-') and fn.endswith('.jsonl')): continue
        p = os.path.join(D, fn)
        if now - os.path.getmtime(p) > 600: continue   # 10 分鐘沒動＝沒在跑
        aid = fn[:-6][-6:]
        calls, errs, tok = scan(p)
        hist = state.setdefault(aid, [])
        hist.append((now, len(calls)))
        hist[:] = [h for h in hist if now - h[0] <= 660]
        rate = len(calls) - hist[0][1] if len(hist) > 1 else 0
        rep = collections.Counter(calls[-40:]).most_common(1)
        erep = collections.Counter(errs[-40:]).most_common(1)
        msgs = []
        if rep and rep[0][1] >= 5: msgs.append(f'同一個工具呼叫重複 {rep[0][1]} 次（{rep[0][0].split(":")[1]}）')
        if erep and erep[0][1] >= 5: msgs.append(f'同一個錯誤重複 {erep[0][1]} 次')
        if rate > 80: msgs.append(f'10 分鐘內工具呼叫 {rate} 次')
        if tok > TOKEN_CAP: msgs.append(f'累計 token {tok//1000}k 超過上限 {TOKEN_CAP//1000}k')
        for mm in msgs:
            key = (aid, mm.split(' ')[0], len(calls) // 40)
            if key in alerted: continue
            alerted.add(key)
            print(f'⚠ agent …{aid}：{mm}（工具呼叫共 {len(calls)} 次）', flush=True)
        if beat: print(f'心跳 agent …{aid}：工具呼叫 {len(calls)} 次、約 {tok//1000}k token、10 分鐘內 {rate} 次', flush=True)
    if beat: last_beat = now
    time.sleep(300)
