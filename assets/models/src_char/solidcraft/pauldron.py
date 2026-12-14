# -*- coding: utf-8 -*-
"""
13 守衛左肩甲 guard13_pauldron_l —— SolidCraft 參數化建模試做（2026-12-14）

通用規則（2026-12-14 使用者規定）：能對稱就只做一半再鏡像 → mirror_half()（之後的劍、頭盔、盾、門窗五金都用）。
做法：Python 算出每一片甲片的角度、半徑、鉚釘位置，產生 SolidCraft 的
「指令腳本」（JSON，跟 MCP 的 batch 同格式），再呼叫 solidcraft-cli 建模、量測、匯出。
不需要 MCP 伺服器，也不需要開 SolidCraft 視窗。

改參數 → 重跑本檔，就會重建並重新匯出：
    C:/Users/ethan/Tools/solidcraft/venv/Scripts/python.exe -I pauldron.py
    （可加 --n 5 --R 130 這類參數臨時覆寫，見檔尾 argparse）

座標（SolidCraft 內部，單位 mm）：原點 = 肩關節中心（肩甲球心）
    +X = 往外（離開身體），+Z = 往上，+Y = 往後（遊戲裡的 +Z）
    β（beta）= 在正面投影上從「正上方」往「外側」量的角度：β=0 正上、β=90 正外側、β=120 外下方
  搬回遊戲座標（公尺、Y 朝上、角色面向 -Z）由 compare.py 做：
    遊戲 = 肩心 + (-X, Z, Y) / 1000
"""
import argparse
import json
import math
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "out")
CLI = os.environ.get(
    "SOLIDCRAFT_CLI",
    r"C:/Users/ethan/Tools/solidcraft/cli/solidcraft-cli-0.64.0-windows-x64/solidcraft-cli.exe",
)

# ───────────────────────── 參數（改這裡就能重建） ─────────────────────────
P = dict(
    n_lames=4,          # 甲片層數（真實 spaulder 常見 3～6 片；舊模型是 3 片）
    beta_start=-28.0,   # 最上片靠脖子那一邊的角度（度，負的 = 往脖子方向）
                        #   （第 1 版 -35／120／R123 套上守衛：脖子側捲邊、最下片下緣穿進 gambeson 7.4% 頂點、最深 1.3 cm
                        #    → 用 armor_fit 的量法掃 48 組參數，改 -28／114／R128 穿透 0、間隙不足 0；見 SOLIDCRAFT_TRIAL.md 9.3）
    beta_end=114.0,     # 最下片下緣的角度（度）→ 兩者決定肩甲在正面看「蓋多寬」
    overlap_deg=8.0,    # 相鄰兩片互相疊住的角度（度），上片蓋在下片外面（像屋瓦，刀往下滑）
    R_top=128.0,        # 弧度：最上片外表面的球半徑（mm），越小越鼓
    depth=160.0,        # 前後寬（mm）：甲片沿身體前後方向的長度
    wrap_lat=65.0,      # 前後包覆角（度）：甲片從肩頂往前、往後各包到球面緯度幾度。
                        #   越大，前後兩端越往手臂內收（正面看越「實」）；之後把 Y 壓扁到 depth
                        #   （等於橢球面甲片）。建議 55～75
    thickness=2.0,      # 板厚（mm）
    gap=0.8,            # 上下兩片之間的空隙（mm），每往下一片，半徑縮小 thickness+gap
    roll_r=3.0,         # 捲邊：管狀捲邊的半徑（mm），0 = 不做捲邊
    rivet_r=4.0,        # 鉚釘頭半徑（mm），0 = 不做鉚釘
    rivet_margin=14.0,  # 鉚釘離甲片前後端的距離（mm）
    rivet_sink=0.45,    # 鉚釘頭球心埋進板面多少（× rivet_r），越大越扁
    symmetric=True,     # 通用規則「能對稱就只做一半再鏡像」：肩甲前後對稱（XZ 平面，y=0）
                        #   True＝每片只建 y≥0 的一半（剖面、捲邊、鉚釘都只做一半），最後 mirror_half() 鏡像合併
                        #   False＝舊做法（整片建），留著做對照
)

# 肩心在遊戲裡的位置（公尺）：從 13-guard.glb 舊肩甲量出來（見 SOLIDCRAFT_TRIAL.md）
SHOULDER_GAME = (-0.220, 1.378, -0.011)


def lame_layout(p):
    """每片甲片的 (中心角 β_mid, 角寬 w, 外半徑 Ro, 內半徑 Ri)。"""
    n = p["n_lames"]
    total = p["beta_end"] - p["beta_start"]
    # n*w - (n-1)*overlap = total
    w = (total + (n - 1) * p["overlap_deg"]) / n
    out = []
    for i in range(n):
        b0 = p["beta_start"] + i * (w - p["overlap_deg"])
        Ro = p["R_top"] - i * (p["thickness"] + p["gap"])
        out.append(dict(i=i, beta_mid=b0 + w / 2, w=w, Ro=Ro, Ri=Ro - p["thickness"]))
    return out


def scale_y(p):
    """Y 壓扁比例：讓最上片前後端剛好落在 ±depth/2。"""
    return (p["depth"] / 2) / (p["R_top"] * math.sin(math.radians(p["wrap_lat"])))


def rivet_center(p, Ro, sgn):
    """鉚釘球心（標準位置、已壓扁）：橢球面上 y=±(depth/2-margin) 那點，沿法線往內埋 sink×r。"""
    sy = scale_y(p)
    yu = (p["depth"] / 2 - p["rivet_margin"]) / sy * sgn      # 壓扁前的 y
    x = math.sqrt(Ro**2 - yu**2)
    px, py = x, yu * sy                                      # 壓扁後的點
    a2, b2 = Ro**2, (Ro * sy) ** 2                           # 橢圓 x²/a² + y²/b² = 1 的法線
    nx, ny = px / a2, py / b2
    nn = math.hypot(nx, ny)
    d = p["rivet_sink"] * p["rivet_r"]
    return (px - nx / nn * d, py - ny / nn * d, 0.0)


def mirror_half(add, bodies, plane="XZ", join=True, copy_names=None, name="鏡像"):
    """通用規則：能對稱的外形只建一半，再用 solid.mirror 產生另一半（之後的劍、頭盔、盾、門窗五金都用這個）。

    add        ：產生指令的函式 add(command, **params)（見 build_commands）
    bodies     ：已經建好的「一半」實體名稱
    plane      ："XY"／"XZ"／"YZ"，或 {"origin":[...], "normal":[...]}（對稱面）
    join=True  ：鏡像跟原本那一半合併成一個實體（甲片、劍身、盾面這類跨過對稱面的件）。
                 一半的剖面要剛好切在對稱面上（不能有縫、不能重疊），合併後面數跟整片建一樣（實測 6 面 → 6 面、體積誤差 0）
    join=False ：鏡像成另一個獨立實體（鉚釘、螺絲、成對的耳片這類不跨對稱面的小零件）；
                 SolidCraft 把複本命名為「原名 (2)」，copy_names 給了就改名成想要的名字
    回傳：鏡像出來的實體名稱（join=True 時是空清單）

    注意（實測）：
      - solid.mirror 不能再鏡像「鏡像或陣列 feature」，但 bodies= 可以鏡像它做出來的實體
      - 對稱面要在「最後位置」也成立：例如肩甲先轉到自己的角度才鏡像，轉軸（Y）在對稱面 XZ 上，所以轉完還是對稱
      - 本來就不對稱的部分（捲邊只在最上、最下片；每片半徑不同）不要硬拆，照舊整個建
    """
    add("solid.mirror", bodies=list(bodies), plane=plane, combine=bool(join), name=name)
    if join:
        return []
    out = []
    for b, nn in zip(bodies, copy_names or [None] * len(bodies)):
        src = f"{b} (2)"
        if nn:
            add("body.rename", body=src, name=nn)
        out.append(nn or src)
    return out


def rivet_names(p):
    """所有鉚釘實體名稱（對稱版：建的那顆＋鏡像出來的「(2)」）。"""
    if p["rivet_r"] <= 0:
        return []
    L = [f"Lame{i + 1}" for i in range(p["n_lames"])]
    if p.get("symmetric", False):
        return [f"{l}_鉚釘2" for l in L] + [f"{l}_鉚釘2 (2)" for l in L]
    return [f"{l}_鉚釘{k}" for l in L for k in (1, 2)]


def build_commands(p):
    """產生 SolidCraft 指令腳本。

    每片甲片先在「標準位置」做（中心在 +X 方向、繞 Y 軸左右對稱），
    再整組（甲片＋捲邊＋鉚釘）繞 Y 軸轉到自己的 β。
    solid.move 繞 +Y 轉 ψ 度：(1,0,0) → (cosψ, 0, -sinψ)（右手定則，已實測）。
    """
    hy = p["depth"] / 2
    cmds = []
    add = lambda c, **kw: cmds.append({"command": c, "params": kw})

    for L in lame_layout(p):
        i, w, Ro, Ri = L["i"], L["w"], L["Ro"], L["Ri"]
        name = f"Lame{i + 1}"
        group = [name]

        lat = math.radians(p["wrap_lat"])
        sy = scale_y(p)

        half = p.get("symmetric", False)
        # 1) 剖面：XY 平面上，內外兩段同心圓弧（緯度 ±wrap_lat）+ 兩端各一條徑向線
        #    對稱版只畫 y≥0 的一半（緯度 0～wrap_lat），下端是 y=0 上的一條線（＝對稱面）
        add("sketch.create", plane="XY", name=f"{name}_剖面")
        co, si = math.cos(lat), math.sin(lat)
        so, si_ = (Ro, 0.0) if half else (Ro * co, -Ro * si), (Ri, 0.0) if half else (Ri * co, -Ri * si)
        add("sketch.arc.center_point", center=[0, 0], start=list(so), end=[Ro * co, Ro * si])
        add("sketch.arc.center_point", center=[0, 0], start=list(si_), end=[Ri * co, Ri * si])
        add("sketch.line", points=[list(si_), list(so)])
        add("sketch.line", points=[[Ri * co, Ri * si], [Ro * co, Ro * si]])
        add("sketch.finish")
        # 2) 繞 Y 軸對稱旋轉 w 度 → 一片球面帶狀甲片（前後兩端往手臂內收、變窄，像真的甲片）
        add("solid.revolve", sketch=f"{name}_剖面", axis={"type": "world", "axis": "Y"},
            angle=round(w, 6), direction="symmetric", body_name=name, name=f"{name}_旋轉",
            operation="new")

        # 3) 捲邊：最上片的脖子側（θ=+w/2）、最下片的下緣（θ=-w/2）
        edges = []
        if p["roll_r"] > 0:
            if i == 0:
                edges.append(+w / 2)
            if i == p["n_lames"] - 1:
                edges.append(-w / 2)
        for k, th in enumerate(edges):
            r = p["roll_r"]
            Rb = Ri + r                      # 管子內側跟板子內面齊平，往外鼓
            amax = p["wrap_lat"] - math.degrees(math.asin(r / Rb))   # 管子端點不超出甲片前後端
            bead = f"{name}_捲邊{k + 1}"
            add("sketch.create", plane="XZ", name=f"{bead}_剖面")
            add("sketch.circle.center", center=[Rb, 0], radius=r)
            add("sketch.finish")
            if half:   # 只轉 0～amax（往 +Y，已實測），另一半最後鏡像
                add("solid.revolve", sketch=f"{bead}_剖面", axis={"type": "world", "axis": "Z"},
                    angle=round(amax, 6), body_name=bead, name=f"{bead}_旋轉", operation="new")
            else:
                add("solid.revolve", sketch=f"{bead}_剖面", axis={"type": "world", "axis": "Z"},
                    angle=round(2 * amax, 6), direction="symmetric", body_name=bead,
                    name=f"{bead}_旋轉", operation="new")
            # 標準位置 θ 的方向 (cosθ,0,sinθ) = 繞 Y 轉 ψ=-θ
            add("solid.move", bodies=[bead], axis=[0, 1, 0], origin=[0, 0, 0], angle=round(-th, 6),
                name=f"{bead}_定位")
            add("solid.combine", target=name, tools=[bead], operation="join", name=f"{bead}_合併")

        # 4) Y 方向壓扁到前後寬 depth（球面 → 橢球面）。所有片用同一個比例，疊層才對得上
        add("solid.scale", bodies=[name], factors=[1, round(sy, 9), 1], origin=[0, 0, 0],
            name=f"{name}_壓扁")

        # 5) 鉚釘：每片中間（θ=0）前後各一顆，半球頭；壓扁之後才放，鉚釘才是圓的
        if p["rivet_r"] > 0:
            for k, sgn in enumerate((-1, 1)):
                if half and sgn < 0:
                    continue          # 對稱版只放後面（+Y）那顆，前面那顆最後鏡像
                rv = f"{name}_鉚釘{k + 1}"
                c = rivet_center(p, Ro, sgn)
                add("solid.sphere", center=[round(v, 6) for v in c],
                    radius=p["rivet_r"], body_name=rv, name=rv, operation="new")
                group.append(rv)

        # 6) 整組轉到自己的角度：標準 +X → (sinβ,0,cosβ)，ψ = β - 90
        add("solid.move", bodies=group, axis=[0, 1, 0], origin=[0, 0, 0],
            angle=round(L["beta_mid"] - 90, 6), name=f"{name}_定位")

    lames = [f"Lame{i + 1}" for i in range(p["n_lames"])]
    # 7) 對稱版：甲片（含捲邊）鏡像合併；鉚釘鏡像成另一顆（Lame{i}_鉚釘2 → 鏡像改名 鉚釘1）
    if p.get("symmetric", False):
        mirror_half(add, lames, plane="XZ", join=True, name="甲片_前後鏡像")
        if p["rivet_r"] > 0:   # 不改名（省 4 個 body.rename）：前面那顆叫「Lame{i}_鉚釘2 (2)」
            mirror_half(add, [f"{l}_鉚釘2" for l in lames], plane="XZ", join=False, name="鉚釘_前後鏡像")

    # 8) 材質（glb 會帶出去；遊戲裡還是用 M_steel / M_brass 換掉）
    add("appearance.assign", bodies=lames, color="#8c9198",
        pbr={"metallic": 1, "roughness": 0.45, "dielectric_ior": 1.5})
    if p["rivet_r"] > 0:
        rivets = rivet_names(p)
        add("appearance.assign", bodies=rivets, color="#b08d57",
            pbr={"metallic": 1, "roughness": 0.35, "dielectric_ior": 1.5})
    return {"commands": cmds}


def expected(p):
    """自己算的驗收數字（不靠 SolidCraft）：每片甲片體積、鉚釘體積、外框。"""
    hy = p["depth"] / 2
    exp = {"lame_vol": [], "rivet_vol": 0.0}
    for L in lame_layout(p):
        # 剖面（r∈[Ri,Ro]、緯度 ±lat）繞 Y 轉 w：V = w·∫∫ r·cosφ·r dφ dr = w·(Ro³-Ri³)/3·2·sin(lat)
        # 再乘上 Y 壓扁比例 sy
        lat = math.radians(p["wrap_lat"])
        exp["lame_vol"].append(math.radians(L["w"]) * (L["Ro"] ** 3 - L["Ri"] ** 3) / 3
                               * 2 * math.sin(lat) * scale_y(p))
    if p["rivet_r"] > 0:
        exp["rivet_vol"] = 4 / 3 * math.pi * p["rivet_r"] ** 3
    # 外框：取樣每片外表面
    xs, zs = [], []
    for L in lame_layout(p):
        for t in range(0, 101):
            b = math.radians(L["beta_mid"] - L["w"] / 2 + L["w"] * t / 100)
            xs.append(L["Ro"] * math.sin(b)); zs.append(L["Ro"] * math.cos(b))
    exp["bbox_xz"] = (min(xs), max(xs), min(zs), max(zs))
    return exp


# 網格化精度（弦差 mm）：SolidCraft 預設 standard 會切出 22 萬面，遊戲不能用，一定要指定
CHORD = dict(lames=1.0, rivets=5.0)        # 主檔
CHORD_LO = dict(lames=2.0, rivets=5.0)     # 省面版（_lo）


def _cli(args):
    r = subprocess.run([CLI] + args, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(r.stdout[-3000:], r.stderr[-3000:])
        sys.exit("SolidCraft 指令失敗：" + " ".join(args[:2]))
    return r


def run(p, tag="guard13_pauldron_l"):
    os.makedirs(OUT, exist_ok=True)
    script = os.path.join(OUT, f"{tag}_script.json")
    with open(script, "w", encoding="utf-8") as f:
        json.dump(build_commands(p), f, ensure_ascii=False, indent=1)
    sc_file = os.path.join(OUT, f"{tag}.sc")
    if os.path.exists(sc_file):          # 不刪的話 CLI 會留一個 .sc.bak
        os.remove(sc_file)
    # 1) 建模 → STEP（精確 B-rep，mm）＋ .sc（SolidCraft 自己的檔，可再開來改）
    _cli(["run", script, "--quiet", "--out", os.path.join(OUT, f"{tag}.step"), "--save", sc_file])
    # 2) 量測驗收（eval 不寫檔）
    meas = os.path.join(OUT, f"{tag}_measure.json")
    _cli(["eval", script, "--quiet", "--json-out", meas])
    m = json.load(open(meas, encoding="utf-8"))
    check(p, m)
    # 3) 網格匯出：甲片和鉚釘分開給不同弦差（鉚釘是 4mm 小球，弦差小會切到 224 面一顆）
    lames = [f"Lame{i + 1}" for i in range(p["n_lames"])]
    rivets = rivet_names(p)
    for suffix, ch in (("", CHORD), ("_lo", CHORD_LO)):
        ex = {"commands": [
            {"command": "file.export", "params": {"path": os.path.join(OUT, f"_raw{suffix}_lames.glb"),
                                                  "bodies": lames, "chord": ch["lames"]}}]}
        if rivets:
            ex["commands"].append({"command": "file.export", "params": {
                "path": os.path.join(OUT, f"_raw{suffix}_rivets.glb"), "bodies": rivets, "chord": ch["rivets"]}})
        ex_file = os.path.join(OUT, "_export_script.json")
        json.dump(ex, open(ex_file, "w", encoding="utf-8"), ensure_ascii=False)
        _cli(["run", ex_file, "--in", sc_file, "--quiet"])
        to_game_glb(os.path.join(OUT, f"_raw{suffix}_lames.glb"),
                    os.path.join(OUT, f"_raw{suffix}_rivets.glb") if rivets else None,
                    os.path.join(OUT, f"{tag}{suffix}.glb"))
        os.remove(ex_file)
    return m


def to_game_glb(lames_glb, rivets_glb, out_glb):
    """SolidCraft 的 glb（Y 朝上、公尺、+X 外側）→ 遊戲座標，依材質合成 2 個網格。

    SolidCraft glb 的根節點已經把 Z-up mm 轉成 Y-up m：g = (X, Z, -Y)/1000
    遊戲要 = 肩心 + (-X, Z, Y)/1000 = 肩心 + (-g.x, g.y, -g.z)  → 繞 Y 轉 180°（不是鏡像，法線不用翻）
    右肩甲：把 x 取負再把三角形繞序反過來即可（之後在 Blender 做鏡像也行）。
    """
    import numpy as np
    import trimesh

    T = np.eye(4)
    T[0, 0], T[2, 2] = -1, -1
    T[:3, 3] = SHOULDER_GAME
    parts = []
    for path, mat_name, color in ((lames_glb, "M_steel", (140, 145, 152, 255)),
                                  (rivets_glb, "M_brass", (176, 141, 87, 255))):
        if not path:
            continue
        sc_ = trimesh.load(path, force="scene", process=False)
        meshes = []
        for node in sc_.graph.nodes_geometry:
            M, g = sc_.graph[node]
            mesh = sc_.geometry[g].copy()
            n = np.asarray(mesh.vertex_normals).copy()      # 保留 SolidCraft 給的法線（硬邊）
            mesh.apply_transform(T @ M)
            mesh.vertex_normals = n @ (T @ M)[:3, :3].T / np.linalg.norm(n @ (T @ M)[:3, :3].T, axis=1)[:, None]
            meshes.append(mesh)
        merged = trimesh.util.concatenate(meshes)
        merged.visual = trimesh.visual.TextureVisuals(material=trimesh.visual.material.PBRMaterial(
            name=mat_name, baseColorFactor=color, metallicFactor=1.0, roughnessFactor=0.45))
        parts.append((mat_name, merged))
    scene = trimesh.Scene()
    for mat_name, mesh in parts:
        nm = "guard13_pauldron_l" if mat_name == "M_steel" else "guard13_pauldron_l_rivets"
        scene.add_geometry(mesh, node_name=nm, geom_name=nm)
    scene.export(out_glb)


def check(p, m):
    """用數字驗收：體積、外框、失敗的 feature。"""
    exp = expected(p)
    bodies = {b["name"]: b for b in m["bodies"]}
    bad = [t for t in m.get("timeline", []) if t.get("error")]
    ok = True
    print(f"bodies {len(bodies)}  失敗 feature {len(bad)}")
    for i, v in enumerate(exp["lame_vol"]):
        b = bodies[f"Lame{i + 1}"]
        # 有捲邊的片會多一點體積（管子扣掉跟板子重疊的部分）
        has_roll = p["roll_r"] > 0 and i in (0, p["n_lames"] - 1)
        ratio = b["volume_mm3"] / v
        good = (0.9999 < ratio < 1.0001) if not has_roll else (1.0 < ratio < 1.5)
        ok &= good and b["closed"]
        print(f"  Lame{i + 1}: 體積 {b['volume_mm3']:.1f} / 預期 {v:.1f}（比 {ratio:.4f}{'，含捲邊' if has_roll else ''}）"
              f" closed={b['closed']} faces={b['faces']} {'OK' if good else '不符'}")
    if p["rivet_r"] > 0:
        rv = [b for n, b in bodies.items() if "鉚釘" in n]
        dv = max(abs(b["volume_mm3"] - exp["rivet_vol"]) / exp["rivet_vol"] for b in rv)
        ok &= dv < 1e-4 and len(rv) == 2 * p["n_lames"]
        print(f"  鉚釘 {len(rv)} 顆，體積誤差最大 {dv:.2e}")
    # 外框（只看甲片外表面；捲邊與鉚釘會再往外幾 mm）
    lo = [min(b["bbox"]["min"][0] for n, b in bodies.items() if n.startswith("Lame") and "鉚釘" not in n),
          max(b["bbox"]["max"][0] for n, b in bodies.items() if n.startswith("Lame") and "鉚釘" not in n),
          min(b["bbox"]["min"][2] for n, b in bodies.items() if n.startswith("Lame") and "鉚釘" not in n),
          max(b["bbox"]["max"][2] for n, b in bodies.items() if n.startswith("Lame") and "鉚釘" not in n)]
    ex = exp["bbox_xz"]
    print("  外框 X %.1f..%.1f（預期 %.1f..%.1f）  Z %.1f..%.1f（預期 %.1f..%.1f）"
          % (lo[0], lo[1], ex[0], ex[1], lo[2], lo[3], ex[2], ex[3]))
    tol = p["roll_r"] * 2 + 1
    ok &= all(abs(a - b) <= tol for a, b in zip(lo, ex))
    ok &= not bad
    print("驗收：", "全部通過" if ok else "有不符，請看上面")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="SolidCraft 參數化肩甲")
    ap.add_argument("--n", type=int, help="甲片層數")
    ap.add_argument("--R", type=float, help="最上片球半徑 mm")
    ap.add_argument("--t", type=float, help="板厚 mm")
    ap.add_argument("--roll", type=float, help="捲邊半徑 mm")
    ap.add_argument("--depth", type=float, help="前後寬 mm")
    ap.add_argument("--tag", default="guard13_pauldron_l", help="輸出檔名前綴")
    a = ap.parse_args()
    for k, key in (("n", "n_lames"), ("R", "R_top"), ("t", "thickness"), ("roll", "roll_r"), ("depth", "depth")):
        if getattr(a, k) is not None:
            P[key] = getattr(a, k)
    for L in lame_layout(P):
        print("  甲片 %d：β 中心 %.1f°  角寬 %.1f°  外半徑 %.1f" % (L["i"] + 1, L["beta_mid"], L["w"], L["Ro"]))
    run(P, a.tag)
