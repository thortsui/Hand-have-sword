# 在「開著的 Blender」（使用者電腦上的 Blender 4.3.2＋MPFB 2.0.18，Blender MCP port 9876）裡跑建模管線的單一步驟
#   2026-12-14 起使用者規定 Blender 工作都改用本機 Blender MCP、不再開 DGX 的 Blender。
#   原本：blender -b [work/<檔>.blend] --python src/<腳本>.py -- <參數>（run_all.py 每步開一個新的 Blender）
#   現在：MCP 的 execute_blender_code 裡，每一步分兩次呼叫（同一次呼叫裡開完檔 bpy.context 會失效）：
#       第 1 次：import sys; sys.path.insert(0, r"<chars>\src"); import face_sketch_mcp as M; print(M.load("src/work/01-hero_props.blend"))   （body、check 用 M.load(None)）
#       第 2 次：import face_sketch_mcp as M; print(M.step("hero01_rig.py", "src/work/01-hero_props.blend", [], env={...}, log="logs/mcp_rig.log"))
#       env 例（主角新臉）：{"FACE_VARIANT": "new", "SKETCH_DIR": "face_sketch/hero_new", "SKETCH_UPTO": "6", "SKETCH_SAVE_STEPS": "1"}；export／export_m／check 另加 "NEW_FILE": "01-hero_new"
#       超過 180 秒的步驟（hero01_tex.py 約 200 秒）MCP 會回逾時，但 Blender 會跑完：看 log 檔最後一行「MCP 步驟結束」。
#   腳本裡的 common.clean_scene()／bpy.ops.wm.read_homefile(use_empty=True) 會換成「刪光場景資料」（不重讀檔，外掛與 context 保留）。
#   輸出路徑要用絕對路徑（相對路徑的算圖輸出在 MCP 裡會寫不到專案資料夾）。
#   做的事：①清掉 src 底下已經 import 過的模組（cfg、common、face_sketch* 每步重新讀，環境變數才會生效）
#           ②開那一步的輸入 .blend（沒有就 read_homefile(use_empty=True)，保留外掛：MPFB、MCP）
#           ③設 sys.argv＝[blender, -b, …, --python, 腳本, --, 參數…]、工作目錄＝assets/models/chars、環境變數
#           ④exec 腳本（__name__="__main__"），stdout／stderr 寫進 log 檔（腳本 sys.exit 也接住），回傳 log 最後幾行
#   run_all 的步驟對照（主角 01）：body（無輸入）→ clothes（body）hero01_clothes.py → props（clothes）hero01_props.py → rig（props）hero01_rig.py
#       → tex（rigged）hero01_tex.py → anim（mat）animate.py → export（anim）export.py -- desktop → export_m（anim）export.py -- mobile → check（無）check_glb.py
#   長的步驟一次一步呼叫（避免 MCP 逾時、介面卡死）；全部跑完開一個空場景（M.load(None)）。run01() 只能在不需要開檔的情況用（已停用）。
import sys, os, io, time, traceback

SRC = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.dirname(SRC)
STEPS_01 = [("body", None, "build_body.py", []), ("clothes", "body", "hero01_clothes.py", []), ("props", "clothes", "hero01_props.py", []),
            ("rig", "props", "hero01_rig.py", []), ("tex", "rigged", "hero01_tex.py", []), ("anim", "mat", "animate.py", []),
            ("export", "anim", "export.py", ["--", "desktop"]), ("export_m", "anim", "export.py", ["--", "mobile"]), ("check", None, "check_glb.py", [])]


def _purge():
    for k, m in list(sys.modules.items()):
        f = getattr(m, "__file__", None) or ""
        if f and os.path.abspath(f).startswith(SRC + os.sep) and not f.endswith("face_sketch_mcp.py"):
            del sys.modules[k]


def step(script, blend=None, args=(), env=None, log=None, char="01"):
    import bpy
    t0 = time.time()
    os.chdir(CHARS)
    for k, v in (env or {}).items():
        if v is None: os.environ.pop(k, None)
        else: os.environ[k] = str(v)
    os.environ["CHAR"] = char
    _purge()
    if SRC not in sys.path: sys.path.insert(0, SRC)
    # 開檔要在「上一次」MCP 呼叫做（load），同一次呼叫裡開完檔 bpy.context 會失效（沒有 object／view_layer，MPFB create_human 會壞）
    # common.clean_scene() 原本是 read_homefile（重讀檔）→ 在 MCP 同一次呼叫裡會讓 context 失效 → 換成「刪光場景資料」
    import common
    def _clean():
        for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.armatures, bpy.data.materials, bpy.data.images, bpy.data.curves,
                     bpy.data.collections, bpy.data.actions, bpy.data.textures, bpy.data.node_groups, bpy.data.lights, bpy.data.cameras):
            for d in list(coll):
                try: coll.remove(d)
                except Exception: pass
        bpy.ops.outliner.orphans_purge(do_recursive=True) if hasattr(bpy.ops.outliner, "orphans_purge") else None
    common.clean_scene = _clean
    _rh = None
    sp = os.path.join(SRC, script)
    old_argv = sys.argv
    sys.argv = [bpy.app.binary_path, "-b"] + ([blend] if blend else []) + ["--python", sp] + (["--"] if args and args[0] != "--" else []) + list(args)
    logp = os.path.join(CHARS, log or ("logs/mcp_%s.log" % os.path.splitext(script)[0]))
    os.makedirs(os.path.dirname(logp), exist_ok=True)
    buf = open(logp, "w", encoding="utf-8")
    so, se = sys.stdout, sys.stderr
    sys.stdout = sys.stderr = buf
    rc = 0
    try:
        g = {"__name__": "__main__", "__file__": sp}
        # MCP 的程式在計時器裡跑，bpy.context 沒有 window／object（MPFB create_human 會讀 context.object）→ 用第一個視窗＋3D 視圖覆蓋
        win = bpy.context.window_manager.windows[0]
        area = next((a for a in win.screen.areas if a.type == "VIEW_3D"), win.screen.areas[0])
        with bpy.context.temp_override(window=win, screen=win.screen, area=area):
            # 腳本裡直接呼叫 bpy.ops.wm.read_homefile（例：check_glb.py）也換成刪光場景（bpy.ops.wm 每次取都是新物件，不能直接替換函式 → 改原始碼字串）
            code = open(sp, encoding="utf-8").read().replace("bpy.ops.wm.read_homefile(use_empty=True)", "__mcp_clean()")
            g["__mcp_clean"] = _clean
            exec(compile(code, sp, "exec"), g)
    except SystemExit as e:
        rc = e.code or 0
    except Exception:
        traceback.print_exc(); rc = 1
    finally:
        sys.stdout, sys.stderr = so, se
        sys.argv = old_argv
        if _rh is not None:
            try: bpy.ops.wm.read_homefile = _rh
            except Exception: pass
        buf.write("\n== MCP 步驟結束 rc=%s 耗時 %.1fs\n" % (rc, time.time() - t0)); buf.close()
    tail = open(logp, encoding="utf-8").read().splitlines()
    return "rc=%s %.1fs %s\n" % (rc, time.time() - t0, logp) + "\n".join(tail[-12:])


def load(blend=None):
    """第一次 MCP 呼叫：開這一步的輸入 .blend（None＝空場景）；第二次呼叫才 step()"""
    import bpy
    os.chdir(CHARS)
    if blend:
        bpy.ops.wm.open_mainfile(filepath=os.path.join(CHARS, blend) if not os.path.isabs(blend) else blend)
    else:
        bpy.ops.wm.read_homefile(use_empty=True)
    return "loaded %s" % blend


def step_of(name):
    """run_all 步驟名 → (輸入 blend, 腳本, 參數)"""
    for n, b, sc, ex in STEPS_01:
        if n == name: return (("src/work/01-hero_%s.blend" % b) if b else None), sc, ex


def run01(start, end, env, logdir="logs"):
    """依序跑 run_all 的步驟（start～end）；每步回傳一行摘要。一次 MCP 呼叫最好只跑一兩步。"""
    names = [s[0] for s in STEPS_01]
    out = []
    for name, blend, script, extra in STEPS_01[names.index(start): names.index(end) + 1]:
        r = step(script, ("src/work/01-hero_%s.blend" % blend) if blend else None, extra, env, "%s/mcp_%s.log" % (logdir, name))
        out.append("== %s %s" % (name, r.splitlines()[0]))
        if not r.startswith("rc=0"):
            out.append(r); break
    return "\n".join(out)


def step_done():
    import bpy
    bpy.ops.wm.read_homefile(use_empty=True)
