# 筆電重任務閘門（2026-12-12 使用者：筆電最多同時 2 個重任務，含 Blender；「千萬不要讓我電腦閃退」）
# 用法：python C:/Users/ethan/AppData/Local/Temp/claude/s/815745965785/scratchpad/local_run.py <指令...>
# 防閃退：
#   - 最多 2 個位置；開跑前要：可用記憶體 >= 8 GB、CPU 使用率 < 70%
#   - 子行程用「低於標準」優先權（不搶前景程式、系統）；執行緒上限 6（Blender 自動加 -t 6；numpy/MKL/OpenMP 也限 6）
#   - 跑的時候每 3 秒看一次：可用記憶體 < 3 GB → 立刻把整個子行程樹砍掉（回傳碼 99，印出原因）
#   - 單一任務最長 60 分鐘，超過也砍掉
import sys, os, time, subprocess, msvcrt, threading, ctypes
D = os.path.dirname(os.path.abspath(__file__))
START_FREE_GB, KILL_FREE_GB, CPU_MAX, THREADS, MAX_SEC = 8, 3, 70, 6, 3600
def mem_free_gb():
    class M(ctypes.Structure):
        _fields_ = [('l', ctypes.c_ulong), ('load', ctypes.c_ulong), ('tot', ctypes.c_ulonglong), ('avail', ctypes.c_ulonglong),
                    ('a', ctypes.c_ulonglong), ('b', ctypes.c_ulonglong), ('c', ctypes.c_ulonglong), ('d', ctypes.c_ulonglong), ('e', ctypes.c_ulonglong)]
    try: m = M(); m.l = ctypes.sizeof(M); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)); return m.avail / 2**30
    except Exception: return 0
def cpu_busy():
    try:
        out = subprocess.run(['powershell', '-NoProfile', '-Command', '(Get-CimInstance Win32_Processor | Measure-Object LoadPercentage -Average).Average'], capture_output=True, text=True, timeout=20).stdout.strip()
        return float(out or 100)
    except Exception: return 100
def kill_tree(pid): subprocess.run(['taskkill', '/PID', str(pid), '/T', '/F'], capture_output=True)
def run(cmd):
    if cmd and 'blender' in os.path.basename(cmd[0]).lower() and '-t' not in cmd and '--threads' not in cmd:
        cmd = cmd[:1] + ['-t', str(THREADS)] + cmd[1:]
    env = dict(os.environ); [env.setdefault(k, str(THREADS)) for k in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'NUMEXPR_NUM_THREADS')]
    p = subprocess.Popen(cmd, env=env, creationflags=0x00004000)   # BELOW_NORMAL_PRIORITY_CLASS
    why = []
    def guard():
        t0 = time.time()
        while p.poll() is None:
            if mem_free_gb() < KILL_FREE_GB: why.append(f'可用記憶體低於 {KILL_FREE_GB} GB'); kill_tree(p.pid); return
            if time.time() - t0 > MAX_SEC: why.append('超過 60 分鐘'); kill_tree(p.pid); return
            time.sleep(3)
    threading.Thread(target=guard, daemon=True).start()
    rc = p.wait()
    if why: print(f'[local_run] 為了保護筆電已中止任務：{why[0]}。請改到 DGX 跑或把任務拆小。', file=sys.stderr); return 99
    return rc
while True:
    for s in (1, 2):
        f = open(os.path.join(D, f'local_slot{s}.lock'), 'a+')
        try: msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError: f.close(); continue
        if mem_free_gb() >= START_FREE_GB and cpu_busy() < CPU_MAX:
            rc = run(sys.argv[1:])
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1); f.close(); sys.exit(rc)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1); f.close()
    time.sleep(15)
