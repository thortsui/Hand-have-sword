# 主角新臉（2026-12-14）：兩個（以上）遊戲 GLB 的臉並排對照圖——正面／3/4／側面 × 灰黏土／貼皮膚
#   使用者規定人物外觀要先給使用者看圖才能上版；這支只讀 GLB、不改任何檔。
# 算圖（2026-12-14 起：本機 Blender MCP，face_sketch_mcp.step("face_sketch_glbcompare.py", None, [輸出資料夾, 列名=GLB…])，一次一列避免逾時；
#   以前在 DGX sword-chars-blender 容器，EEVEE；在 assets/models/chars 底下）：
#   blender-run -b --python src/face_sketch_glbcompare.py -- <輸出資料夾> <列名>=<GLB> [<列名>=<GLB> …]
#   → <輸出資料夾>/<列名>__<clay|skin>__<front|q34|side>.png
# 拼圖（系統 python，不用 Blender）：
#   python -X utf8 src/face_sketch_glbcompare.py compose <輸出資料夾> <compare.png> <列名>=<顯示名稱> …
#   → 每個版本兩排（灰黏土、貼皮膚），欄＝正面／3/4／側面；灰黏土排藏頭髮與衣服（看頭型），貼皮膚排照遊戲原樣（含頭髮）
# 鏡頭、燈光：以第一個 GLB 的頭部中心為準，所有版本同一套（正交 0.30 m 寬，3/4＝往角色右轉 35°）。
import sys, os, math

VIEWS = (("front", 0.0), ("q34", 35.0), ("side", 90.0))


def render(out, rows):
    import bpy
    from mathutils import Vector
    os.makedirs(out, exist_ok=True)
    ref = None
    for name, path in rows:
        # 清空場景（不用 read_factory_settings／read_homefile：在本機 Blender MCP 裡會關掉外掛、讓 context 失效）
        for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.armatures, bpy.data.materials, bpy.data.images, bpy.data.actions,
                     bpy.data.lights, bpy.data.cameras, bpy.data.worlds, bpy.data.node_groups, bpy.data.textures):
            for d in list(coll):
                try: coll.remove(d)
                except Exception: pass
        bpy.ops.import_scene.gltf(filepath=os.path.abspath(path))
        sc = bpy.context.scene
        meshes = [o for o in sc.objects if o.type == "MESH"]
        body = next(o for o in meshes if o.name.lower().endswith("_body"))
        dg = bpy.context.evaluated_depsgraph_get()
        ev = body.evaluated_get(dg)
        V = [ev.matrix_world @ v.co for v in ev.data.vertices]
        zt = max(v.z for v in V)
        head = [v for v in V if v.z > zt - 0.26]
        hc = Vector((0.0, sum(v.y for v in head) / len(head), zt - 0.125))
        if ref is None:
            ref = hc.copy()
        sc.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items] else "BLENDER_EEVEE"
        sc.render.resolution_x = sc.render.resolution_y = 900
        sc.render.film_transparent = True
        sc.view_settings.view_transform = "Standard"
        w = bpy.data.worlds.new("W"); sc.world = w; w.use_nodes = True
        bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
        bg.inputs[0].default_value = (0.55, 0.56, 0.58, 1); bg.inputs[1].default_value = 0.35
        for nm, rot, e in (("key", (math.radians(55), 0, math.radians(-35)), 3.2), ("fill", (math.radians(70), 0, math.radians(60)), 1.0),
                           ("rim", (math.radians(110), 0, math.radians(180)), 1.5)):
            L = bpy.data.lights.new(nm, "SUN"); L.energy = e; L.angle = 0.3
            lo = bpy.data.objects.new(nm, L); sc.collection.objects.link(lo); lo.rotation_euler = rot
        cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam")); sc.collection.objects.link(cam); sc.camera = cam
        cam.data.type = "ORTHO"; cam.data.ortho_scale = 0.30; cam.data.clip_start = 0.05
        clay = bpy.data.materials.new("clay"); clay.use_nodes = True
        bs = next(n for n in clay.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
        bs.inputs["Base Color"].default_value = (0.55, 0.55, 0.55, 1); bs.inputs["Roughness"].default_value = 0.6
        orig = {o.name: [s.material for s in o.material_slots] for o in meshes}
        for mode in ("clay", "skin"):
            for o in meshes:
                nm = o.name.lower()
                keep = nm.endswith(("_body", "_eyes")) or "lash" in nm
                if mode == "clay":
                    o.hide_render = not keep
                    if nm.endswith("_body"):
                        for s in o.material_slots: s.material = clay
                else:
                    o.hide_render = False
                    for s, m in zip(o.material_slots, orig[o.name]): s.material = m
            for vn, az in VIEWS:
                a = math.radians(az)
                cam.location = ref + Vector((math.sin(a), math.cos(a), 0.0)) * 1.0
                cam.rotation_euler = (ref - cam.location).to_track_quat("-Z", "Y").to_euler()
                sc.render.filepath = os.path.join(out, "%s__%s__%s.png" % (name, mode, vn))
                bpy.ops.render.render(write_still=True)
                print("RENDER", sc.render.filepath, flush=True)
    print("GC_DONE")


def compose(src, dst, rows):
    from PIL import Image, ImageDraw, ImageFont
    def font(n):
        for f in (r"C:\Windows\Fonts\msjhbd.ttc", r"C:\Windows\Fonts\msjh.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
            if os.path.exists(f): return ImageFont.truetype(f, n)
        return ImageFont.load_default()
    S, L, TOP, BG = 420, 250, 46, (186, 186, 188)
    lines = [(n, lab, m) for m in ("clay", "skin") for n, lab in rows]
    W = Image.new("RGB", (L + S * 3, TOP + S * len(lines)), BG); d = ImageDraw.Draw(W)
    for j, (vn, vl) in enumerate((("front", "正面"), ("q34", "3/4"), ("side", "側面"))):
        d.text((L + j * S + 12, 8), vl, fill=(20, 20, 20), font=font(26))
        for i, (n, lab, m) in enumerate(lines):
            im = Image.open(os.path.join(src, "%s__%s__%s.png" % (n, m, vn))).convert("RGBA").resize((S, S), Image.LANCZOS)
            b = Image.new("RGB", (S, S), BG); b.paste(im, mask=im.split()[3]); W.paste(b, (L + j * S, TOP + i * S))
    for i, (n, lab, m) in enumerate(lines):
        d.text((12, TOP + i * S + S // 2 - 30), lab, fill=(20, 20, 20), font=font(24))
        d.text((12, TOP + i * S + S // 2 + 4), "灰黏土（藏頭髮）" if m == "clay" else "貼皮膚（遊戲原樣）", fill=(60, 60, 60), font=font(20))
    W.save(dst); print("存", dst, W.size)


if __name__ == "__main__":
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    if argv and argv[0] == "compose":
        compose(argv[1], argv[2], [tuple(a.split("=", 1)) for a in argv[3:]])
    else:
        render(argv[0], [tuple(a.split("=", 1)) for a in argv[1:]])
