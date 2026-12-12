# 筆電總保險（2026-12-12，使用者：「千萬不要讓我電腦閃退」）：每 5 秒看一次整台筆電
#   可用記憶體 < 2.5 GB → 砍掉 blender.exe（agent 開的算圖），印一行警報
#   Blender 同時超過 2 個 → 砍掉最新開的那個，印一行警報
#   每 10 分鐘印一行心跳（可用記憶體、Blender 個數）
import ctypes, subprocess, time, csv, io
def free_gb():
    class M(ctypes.Structure):
        _fields_ = [('l', ctypes.c_ulong), ('load', ctypes.c_ulong), ('tot', ctypes.c_ulonglong), ('avail', ctypes.c_ulonglong),
                    ('a', ctypes.c_ulonglong), ('b', ctypes.c_ulonglong), ('c', ctypes.c_ulonglong), ('d', ctypes.c_ulonglong), ('e', ctypes.c_ulonglong)]
    m = M(); m.l = ctypes.sizeof(M); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)); return m.avail / 2**30
def blenders():
    out = subprocess.run(['powershell', '-NoProfile', '-Command', "Get-Process blender -ErrorAction SilentlyContinue | Sort-Object StartTime | ForEach-Object { $_.Id }"], capture_output=True, text=True).stdout
    return [int(x) for x in out.split() if x.strip().isdigit()]
last = 0
while True:
    f, B = free_gb(), blenders()
    if f < 2.5 and B:
        for p in B: subprocess.run(['taskkill', '/PID', str(p), '/T', '/F'], capture_output=True)
        print(f'警報：筆電可用記憶體只剩 {f:.1f} GB，已中止 {len(B)} 個 Blender', flush=True)
    elif len(B) > 2:
        for p in B[2:]: subprocess.run(['taskkill', '/PID', str(p), '/T', '/F'], capture_output=True)
        print(f'警報：筆電同時開了 {len(B)} 個 Blender，已中止較晚開的 {len(B) - 2} 個', flush=True)
    if time.time() - last > 600: last = time.time(); print(f'心跳：可用記憶體 {f:.1f} GB，Blender {len(B)} 個', flush=True)
    time.sleep(5)
