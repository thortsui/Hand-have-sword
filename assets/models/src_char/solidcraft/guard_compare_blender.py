# -*- coding: utf-8 -*-
"""
守衛 舊肩甲 vs 新肩甲 對照圖（Blender Eevee 算圖 → PIL 拼圖）（2026-12-14）

在 Blender MCP 裡分 4 次呼叫（匯入 glb 之後同一次呼叫的 context 可能失效）：
    import sys; sys.path.insert(0, r"<本資料夾>"); import guard_compare_blender as GC
    1) GC.clear(); GC.load("old")      # 匯入 chars/13-guard.glb
    2) GC.load("new")                  # 匯入 chars/13-guard_scpauldron.glb，往 +X 移 0.9 m
    3) GC.render()                     # 全身正面、全身 3/4（兩隻並排），左肩特寫 3 個角度（只開要拍的那隻）
    4) GC.clear()
拼圖（venv Python，不用 Blender）：python guard_compare_blender.py compose
特寫一定要只開要拍的那隻：兩隻並排、正交相機從 -X 看時，新的那隻會被前面的舊守衛擋住（第一次就踩到）。
特寫要關披風：守衛的披風蓋住肩甲，開著拍新舊只差 1～2% 像素。
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CHARS = os.path.abspath(os.path.join(HERE, "..", "..", "chars"))
SHOTS = os.path.join(HERE, "out", "_shots")
FILES = {"old": "13-guard.glb", "new": "13-guard_scpauldron.glb"}
DX = {"old": 0.0, "new": 0.9}


def clear():
    import bpy
    for c in (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.images, bpy.data.armatures,
              bpy.data.actions, bpy.data.cameras, bpy.data.lights, bpy.data.textures, bpy.data.node_groups):
        for d in list(c):
            try:
                c.remove(d)
            except Exception:
                pass
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)


def load(tag):
    import bpy
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=os.path.join(CHARS, FILES[tag]))
    for o in set(bpy.data.objects) - before:
        o["grp"] = tag
        if o.name.startswith("Icosphere"):
            o.hide_render = o.hide_viewport = True
        if o.parent is None:
            o.location.x += DX[tag]
    return len(bpy.data.objects)


def render():
    import math
    import bpy
    from mathutils import Vector
    sc = bpy.context.scene
    try:
        sc.render.engine = "BLENDER_EEVEE_NEXT"
    except TypeError:
        sc.render.engine = "BLENDER_EEVEE"
    w = bpy.data.worlds.get("World") or bpy.data.worlds.new("World")
    sc.world = w
    w.use_nodes = True
    bg = next(n for n in w.node_tree.nodes if n.type == "BACKGROUND")
    bg.inputs[0].default_value = (0.75, 0.77, 0.8, 1)
    bg.inputs[1].default_value = 0.8
    for nm, e, rot in (("key", 3.0, (50, 0, 150)), ("fill", 1.0, (60, 0, -120))):
        ld = bpy.data.lights.new(nm, "SUN")
        ld.energy = e
        lo = bpy.data.objects.new(nm, ld)
        sc.collection.objects.link(lo)
        lo.rotation_euler = tuple(math.radians(a) for a in rot)
    cd = bpy.data.cameras.new("cam")
    cd.type = "ORTHO"
    cam = bpy.data.objects.new("cam", cd)
    sc.collection.objects.link(cam)
    sc.camera = cam
    sc.view_settings.view_transform = "Standard"
    os.makedirs(SHOTS, exist_ok=True)

    def shot(name, target, direction, scale, res):
        d = Vector(direction).normalized()
        cam.location = Vector(target) + d * 5
        cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
        cd.ortho_scale = scale
        cd.clip_end = 20
        sc.render.resolution_x, sc.render.resolution_y = res
        sc.render.resolution_percentage = 100
        sc.render.filepath = os.path.join(SHOTS, name + ".png")
        bpy.ops.render.render(write_still=True)

    def only(tag, hide=()):
        for o in bpy.data.objects:
            if o.get("grp") and not o.name.startswith("Icosphere"):
                o.hide_render = (tag is not None and o.get("grp") != tag) or any(o.name.startswith(h) for h in hide)

    only(None)
    shot("full_front", (0.45, 0, 0.98), (0, 1, 0.05), 2.35, (1200, 1100))
    shot("full_34", (0.45, 0, 0.98), (-0.8, 1, 0.15), 2.6, (1200, 1100))
    # 特寫把披風關掉：守衛的披風蓋在肩甲上，開著拍新舊特寫只差 1～2% 像素（第 2 次踩到）
    for tag in ("old", "new"):
        only(tag, hide=("guard13_cloak",))
        t = (-0.24 + DX[tag], 0, 1.40)
        shot(f"sh_{tag}_34", t, (-1, 1, 0.4), 0.45, (700, 700))
        shot(f"sh_{tag}_side", t, (-1, 0, 0.1), 0.45, (700, 700))
        shot(f"sh_{tag}_back", t, (0, -1, 0.3), 0.45, (700, 700))
    only(None)
    return sorted(os.listdir(SHOTS))


def compose(notes, out=os.path.join(HERE, "out", "guard_compare.png")):
    """notes：右側文字（list of (文字, 顏色)）。"""
    from PIL import Image, ImageDraw, ImageFont
    F = lambda s: ImageFont.truetype(r"C:/Windows/Fonts/msjh.ttc", s)
    sheet = Image.new("RGB", (2100, 60 + 560 + 36 + 2 * 360 + 20), (255, 255, 255))
    d = ImageDraw.Draw(sheet)
    d.text((12, 10), "13 守衛：舊肩甲（左人）vs SolidCraft 新肩甲（右人，只做一半再鏡像）— 13-guard.glb vs 13-guard_scpauldron.glb（靜止）",
           fill=(0, 0, 0), font=F(25))
    y = 60
    for i, (n, lab) in enumerate((("full_front", "全身正面"), ("full_34", "全身 3/4"))):
        im = Image.open(os.path.join(SHOTS, n + ".png"))
        im.thumbnail((1040, 550))
        sheet.paste(im, (10 + i * 1045, y))
        d.text((20 + i * 1045, y + 5), lab, fill=(0, 0, 0), font=F(22))
    y += 560
    d.text((12, y), "左肩特寫（上排舊、下排新；特寫隱藏披風）：3/4、外側面、背面", fill=(0, 0, 0), font=F(24))
    y += 36
    for r, tag in enumerate(("old", "new")):
        for c, v in enumerate(("34", "side", "back")):
            im = Image.open(os.path.join(SHOTS, f"sh_{tag}_{v}.png")).resize((350, 350))
            sheet.paste(im, (10 + c * 360, y + r * 360))
    for k, (txt, col) in enumerate(notes):
        d.text((1100, y + 10 + k * 34), txt, fill=col, font=F(21))
    sheet.save(out)
    return out


if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] == "compose":
    import json
    notes = json.load(open(sys.argv[2], encoding="utf-8")) if len(sys.argv) > 2 else []
    print(compose([(t, tuple(c)) for t, c in notes]))
