# 画外壳的预览图。由 build_case.py 调用，不影响打印文件。
# 秤、瓶子、ESP32 等都是示意模型，只用来看效果。
import math
import os

import bpy
from mathutils import Matrix, Vector

import build_case as case

K = 0.01          # 毫米换成场景单位
FONT = None


def material(name, color, rough=0.5, metal=0.0, alpha=1.0, glow=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    rgb = [((int(color[i:i + 2], 16) / 255 + 0.055) / 1.055) ** 2.4 for i in (1, 3, 5)]
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Alpha"].default_value = alpha
    if glow:
        b.inputs["Emission Color"].default_value = (*rgb, 1)
        b.inputs["Emission Strength"].default_value = glow
    if alpha < 1:
        m.surface_render_method = "BLENDED"
    return m


class Scene:
    def __init__(self):
        self.items = []
        self.m = {
            "case": material("case", "#e9e6df", 0.6), "panel": material("panel", "#2f3a45", 0.5),
            "acrylic": material("acrylic", "#bcd9ea", 0.1, alpha=0.45), "metal": material("metal", "#c4c8cc", 0.35, 1.0),
            "blue": material("blue", "#1f5fae", 0.5), "dark": material("dark", "#101820", 0.5),
            "digit": material("digit", "#5db8ff", 0.5, glow=2.5), "white": material("white", "#f5f5f2", 0.5),
            "ink": material("ink", "#20262c", 0.7), "gold": material("gold", "#d9a520", 0.35, 1.0),
            "salt": material("salt", "#f4f4f4", 0.3), "msg": material("msg", "#f2c14e", 0.4),
            "soy": material("soy", "#4a2413", 0.2), "oyster": material("oyster", "#7a3a1d", 0.3),
            "pcb": material("pcb", "#1f8a4c", 0.5), "cap": material("cap", "#c0392b", 0.4), "floor": material("floor", "#dfe5ea", 0.9),
            "left": material("left", "#6fa3dc", 0.6), "right": material("right", "#f0a860", 0.6),
            "VCC": material("w1", "#d62f2f", 0.5), "DT": material("w2", "#2370cd", 0.5),
            "SCK": material("w3", "#e07a00", 0.5), "GND": material("w4", "#222222", 0.5),
        }

    def put(self, obj, mat, at=Matrix.Identity(4), copy=False):
        if copy:
            obj = obj.copy()
            bpy.context.scene.collection.objects.link(obj)
        obj.data.materials.clear()
        obj.data.materials.append(self.m[mat])
        obj.matrix_world = Matrix.Scale(K, 4) @ at
        self.items.append(obj)
        return obj

    def box(self, x0, x1, y0, y1, z0, z1, mat, at=Matrix.Identity(4)):
        return self.put(case.box(x0, x1, y0, y1, z0, z1), mat, at)

    def cylinder(self, r, z0, z1, mat, at=Matrix.Identity(4)):
        pts = [(r * math.cos(a * math.pi / 24), r * math.sin(a * math.pi / 24)) for a in range(48)]
        obj = self.put(case.extrude_up(pts, z0, z1), mat, at)
        for p in obj.data.polygons:
            p.use_smooth = len(p.vertices) == 4
        return obj

    def text(self, body, size, mat, at):
        curve = bpy.data.curves.new("t", "FONT")
        curve.body, curve.size, curve.align_x, curve.align_y, curve.font = body, size, "CENTER", "CENTER", FONT
        curve.extrude = 0.2
        obj = bpy.data.objects.new("t", curve)
        bpy.context.scene.collection.objects.link(obj)
        return self.put(obj, mat, at)

    def wire(self, points, mat, r=0.8):
        curve = bpy.data.curves.new("w", "CURVE")
        curve.dimensions, curve.bevel_depth = "3D", r
        spline = curve.splines.new("NURBS")
        spline.points.add(len(points) - 1)
        for p, co in zip(spline.points, points):
            p.co = (*co, 1)
        spline.use_endpoint_u, spline.order_u = True, 3
        obj = bpy.data.objects.new("w", curve)
        bpy.context.scene.collection.objects.link(obj)
        return self.put(obj, mat)

    def clear(self):
        for obj in self.items:
            bpy.data.objects.remove(obj)
        self.items = []


def move(x=0, y=0, z=0): return Matrix.Translation((x, y, z))


def draw_scale(sc, at):
    """示意的秤：底盘、压力传感器、上面的圆盘、HX711 板。"""
    r, top, t = case.PLATE / 2, case.PLATE_TOP, case.PLATE_T
    sc.cylinder(r, 0, t, "acrylic", at)
    mid = top / 2
    sc.box(-40, 40, -6.35, 6.35, mid - 6.35, mid + 6.35, "metal", at)
    sc.box(-38, -20, -6, 6, t, mid - 6.35, "metal", at)
    sc.box(20, 38, -6, 6, mid + 6.35, top - t, "metal", at)
    sc.cylinder(r, top - t, top, "acrylic", at)
    l, w = case.HX711_L / 2, case.HX711_W / 2
    sc.box(-l, l, 24 - w, 24 + w, t + 2, t + 3.6, "pcb", at)
    sc.box(-5, 5, 20, 28, t + 3.6, t + 5.4, "dark", at)


def draw_display(sc, at, number):
    """按商品图画的显示板：左边圆头插座，下面 3 个按钮，右边 4 根针。"""
    side = case.SIDES["front"]
    face = -(side["lip"] - case.FIT - case.WALL - case.DISPLAY_BACK)
    board = at @ move(0, face, case.DISPLAY_Z) @ Matrix.Rotation(math.pi / 2, 4, "X")
    w, h = case.DISPLAY_W / 2, case.DISPLAY_H / 2
    sc.box(-w, w, -h, h, -1.6, 0, "blue", board)
    x0, x1, y0, y1 = case.DIGITS
    sc.box(x0, x1, y0, y1, 0, 7.5, "dark", board)
    sc.text(str(number), 12, "digit", board @ move((x0 + x1) / 2, (y0 + y1) / 2, 7.6))
    x0, x1, y0, y1 = case.JACK
    sc.box(x0, x1, y0, y1, 0, 7, "ink", board)
    for x in case.BUTTON_X:
        sc.box(x - 3, x + 3, case.BUTTON_Y - 3, case.BUTTON_Y + 3, 0, 3.5, "metal", board)
        sc.cylinder(1.8, 3.5, 5, "dark", board @ move(x, case.BUTTON_Y))
    for i, mat in enumerate(("VCC", "SCK", "DT", "GND")):
        y = 5.7 - i * 2.54
        sc.box(w - 3.5, w - 1, y - 1.25, y + 1.25, 0, 2.5, "ink", board)
        sc.box(w - 1, w + 6, y - 0.3, y + 0.3, 1, 1.6, "gold", board)
        sc.box(w + 1, w + 15, y - 1.2, y + 1.2, 0.1, 2.5, "dark", board)
        sc.wire([tuple(board @ Vector(p)) for p in ((w + 14, y, 1.3), (w + 21, y, 0), (w + 21, -20, -8), (w - 10, -38, -12))], mat)


def draw_bottle(sc, kind, at, name):
    """示意的瓶子，底面在 at 的原点。"""
    if kind in ("salt", "msg"):
        sc.box(-34, 34, -34, 34, 0, 78, kind, at)
        sc.box(-36, 36, -36, 36, 78, 90, "cap", at)
        return                                        # 盒子矮，名字看面板上的就行
    else:
        sc.cylinder(36, 0, 135, kind, at)
        sc.cylinder(15, 135, 165, kind, at)
        sc.cylinder(17, 165, 185, "cap", at)
    sign = at @ move(0, -36.4, 98) @ Matrix.Rotation(math.pi / 2, 4, "X")
    sc.box(-26, 26, -13, 13, -0.5, 0.3, "white", sign)
    sc.text(name, 19, "ink", sign @ move(0, 0, 0.4))


def draw_electronics(sc):
    """后面夹层里的 ESP32 和面包板，都竖着贴在格子的后墙上。返回接线用的位置。"""
    wall = case.SIDES["rear"]["wall"]
    # u 左右（从后面看是反的），v 向上，w 从墙面往后
    stand = Matrix(((1, 0, 0, 0), (0, 0, 1, wall), (0, 1, 0, 0), (0, 0, 0, 1)))
    e = stand @ move(-42, 62)
    sc.box(-35, 35, -14, 14, 4, 5.6, "ink", e)
    sc.box(5, 30, -9, 9, 1, 4, "metal", e)
    for v in (-7, 7):
        sc.box(-36, -28, v - 4.5, v + 4.5, 0.6, 4, "metal", e)
    for side in (-1, 1):
        sc.box(-28, 28, side * 11.43 - 1.2, side * 11.43 + 1.2, 5.6, 8.1, "dark", e)
        for i in range(22):
            x = (i - 10.5) * 2.54
            sc.box(x - 0.3, x + 0.3, side * 11.43 - 0.3, side * 11.43 + 0.3, 8.1, 14, "gold", e)
    b = stand @ move(48, 62)
    sc.box(-42, 42, -27.5, 27.5, 0, 9, "white", b)
    for v, mat in ((-25.5, "GND"), (-19.5, "VCC"), (19.5, "GND"), (25.5, "VCC")):
        sc.box(-39, 39, v - 0.35, v + 0.35, 9, 9.15, mat, b)
    for i in range(30):
        for j in list(range(-6, -1)) + list(range(2, 7)):
            x, v = (i - 14.5) * 2.54, j * 2.54 + (1.3 if j < 0 else -1.3)
            sc.box(x - 0.5, x + 0.5, v - 0.5, v + 0.5, 9, 9.1, "dark", b)
    return e, b


def shoot(path, eye, target, lens, size, flat=0):
    """flat 不是 0 时，画没有近大远小的平面图，数值是画面的宽度（毫米）。"""
    scene = bpy.context.scene
    cam = scene.camera
    cam.location = Vector(eye) * K
    cam.rotation_euler = (Vector(target) * K - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam.data.type = "ORTHO" if flat else "PERSP"
    cam.data.ortho_scale = flat * K if flat else 1
    cam.data.lens = lens
    scene.render.resolution_x, scene.render.resolution_y = size
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)
    print("IMAGE", os.path.basename(path))


def render(parts, here):
    global FONT
    out = case.ARGS[case.ARGS.index("preview") + 1] if len(case.ARGS) > 1 else here
    FONT = bpy.data.fonts.load("C:/Windows/Fonts/msyhbd.ttc")
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 48
    scene.eevee.use_raytracing = True
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.media_type = "IMAGE"
    scene.render.image_settings.file_format = "PNG"
    world = bpy.data.worlds.new("w")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.82, 0.9, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.55
    for loc, power, width in (((-5, -6, 8), 520, 5), ((6, -3, 6), 220, 6), ((0, 7, 7), 200, 6)):
        light = bpy.data.objects.new("l", bpy.data.lights.new("l", "AREA"))
        light.data.energy, light.data.size = power, width
        light.location = loc
        light.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(light)
    scene.camera = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    scene.collection.objects.link(scene.camera)
    sc = Scene()
    floor = sc.box(-3000, 3000, -3000, 3000, -2, -0.2, "floor")
    sc.items.remove(floor)
    for obj in parts.values():
        obj.hide_render = True
    front, rear = case.SIDES["front"], case.SIDES["rear"]
    seats = [("salt", "盐", 580), ("msg", "鸡精", 440), ("soy", "生抽", 1500), ("oyster", "蚝油", 1250)]
    tray_z = case.TRAY_Z

    def show(name, mat, at):
        sc.put(parts[name], mat, at, copy=True).hide_render = False

    def show_walls():
        for x in case.CENTERS:
            show("围挡_单格", "case", move(x))
        for x in case.CENTERS[:3]:                        # 相邻两格之间，底下前后各一个卡子
            for y in case.KEY_Y:
                show("卡子", "panel", move(x + case.W / 2, y))

    def label(name, at):                                  # 贴在面板上的名字
        face = -(front["lip"] - case.FIT)
        sc.text(name, 19, "white", at @ move(0, face, case.H - 34) @ Matrix.Rotation(math.pi / 2, 4, "X"))

    # ---------- 图 1 到图 3：整体、从上面看、从正面看 ----------
    show_walls()
    for x, (kind, name, number) in zip(case.CENTERS, seats):
        at = move(x)
        show("前面板", "panel", at)
        show("后面板", "panel", at)
        show("托盘", "panel", at @ move(0, 0, tray_z))
        draw_scale(sc, at @ move(0, 0, case.WALL))
        draw_display(sc, at, number)
        label(name, at)
        seat = tray_z + case.TRAY_T
        if kind in ("salt", "msg"):                       # 盒子矮，下面放垫高架
            show("垫高架", "case", at @ move(0, 0, seat))
            seat += case.RISER
        draw_bottle(sc, kind, at @ move(0, 0, seat), name)
    shoot(os.path.join(out, "view1.png"), (-330, -760, 560), (0, 0, 88), 43, (1600, 900))
    shoot(os.path.join(out, "view2.png"), (0, 8, 2000), (0, 8.01, 0), 50, (1000, 440), flat=500)
    shoot(os.path.join(out, "view3.png"), (0, -2000, 118), (0, 0, 118), 50, (1000, 560), flat=500)
    sc.clear()

    # ---------- 图 4：拆开看 ----------
    show("围挡_单格", "case", move())
    x = 0
    draw_scale(sc, move(x, 0, 165))
    show("托盘", "panel", move(x, 0, 235))
    show("垫高架", "case", move(x, 0, 262))
    show("前面板", "panel", move(x, -95))
    label("盐", move(x, -95))
    draw_display(sc, move(x, -95), 580)
    show("后面板", "panel", move(x, 95))
    shoot(os.path.join(out, "view4.png"), (-470, -610, 610), (10, -12, 118), 50, (1000, 800))
    sc.clear()

    # ---------- 图 5：从后面看，后面板拿掉 ----------
    show_walls()
    for x, (kind, name, number) in zip(case.CENTERS, seats):
        at = move(x)
        show("托盘", "panel", at @ move(0, 0, tray_z))
        draw_scale(sc, at @ move(0, 0, case.WALL))
    e, b = draw_electronics(sc)
    lengths = {}
    for i, (x, (_, name, _)) in enumerate(zip(case.CENTERS, seats)):
        start = Vector((x, 34, 8))                        # HX711 的针
        for j, mat in enumerate(("DT", "SCK", "VCC", "GND")):
            if j < 2:                                     # DT、SCK 去 ESP32，从 4 号针往后排
                p = e @ Vector(((18 - 2 * i - j - 10.5) * 2.54, 11.43, 14))
            else:                                         # VCC、GND 去面包板
                p = b @ Vector((-34 + i * 19 + (j - 2) * 5, 25.5 if j == 2 else 19.5, 14))
            end = Vector(p)
            sc.box(end.x - 1.2, end.x + 1.2, end.y - 5, end.y + 9, end.z - 1.2, end.z + 1.2, "dark")
            low = 10 + 4 * i + 2 * j
            route = [start, Vector((x - 6 + 4 * j, rear["wall"] + 2, 8)), Vector((x - 6 + 4 * j, rear["wall"] + 14, low + 8)),
                     Vector((end.x, rear["wall"] + 26, low + 12)), Vector((end.x, rear["wall"] + 31, end.z - 8)), Vector((end.x, rear["wall"] + 31, end.z)), end + Vector((0, 8, 0))]
            if x * end.x < 0:                             # 要到另一半去的，从中间的窗口穿过
                route.insert(3, Vector((0, rear["wall"] + 16, 42 + low * 0.4)))
            sc.wire([tuple(p) for p in route], mat)
            lengths[name, "ESP32" if j < 2 else "面包板"] = sum((q - p).length for p, q in zip(route, route[1:]))
    # 面包板到 ESP32 的两根线，和 USB 线
    for pin, hole, row, mat in ((21, -39, 25.5, "VCC"), (0, -36, 19.5, "GND")):
        p, q = e @ Vector(((pin - 10.5) * 2.54, 11.43, 14)), b @ Vector((hole, row, 14))
        for end in (p, q):
            sc.box(end.x - 1.2, end.x + 1.2, end.y - 5, end.y + 9, end.z - 1.2, end.z + 1.2, "dark")
        sc.wire([tuple(v) for v in (p + Vector((0, 8, 0)), p + Vector((0, 12, 12)), q + Vector((0, 12, 8)), q + Vector((0, 8, 0)))], mat)
    u = e @ Vector((-36, -7, 2.5))
    sc.box(u.x - 24, u.x, u.y - 3, u.y + 3.5, u.z - 5.5, u.z + 5.5, "ink")
    sc.wire([tuple(u + Vector(v)) for v in ((-22, 0, 0), (-34, 4, -4), (-30, 24, -46), (0, 60, -53), (-30, 170, -53))], "GND", 1.8)
    for k in (0, 3):                                      # 两头的后面板装着，中间两块拿掉
        show("后面板", "panel", move(case.CENTERS[k]))
    shoot(os.path.join(out, "view5.png"), (150, 720, 400), (0, 60, 48), 50, (1000, 800))
    for (name, where), mm in lengths.items():
        print(f"WIRE {name} 到 {where}: {mm:.0f} mm")
    sc.clear()

    # ---------- 拼装步骤：左边一格蓝色，右边一格橙色，卡子深色 ----------
    floor.hide_render = True
    right = case.W / 2                                    # 两格之间的缝

    def show(name, mat, at):                              # 每次复制一份网格，两格才能涂不同的颜色
        obj = parts[name].copy()
        obj.data = parts[name].data.copy()
        bpy.context.scene.collection.objects.link(obj)
        sc.put(obj, mat, at).hide_render = False

    # 1：从底下看一格的边，卡子正要放进半个蝴蝶形的槽
    show("围挡_单格", "left", move())
    show("卡子", "panel", move(right + 3, case.KEY_Y[0], -14))
    show("卡子", "panel", move(right, case.KEY_Y[1]))
    shoot(os.path.join(out, "join1.png"), (right + 75, -150, -95), (right - 6, -62, 0), 50, (800, 800))
    sc.clear()
    # 2：卡子在左边一格里，露出一半；右边一格从上面对准往下放
    floor.hide_render = False
    show("围挡_单格", "left", move())
    show("围挡_单格", "right", move(case.W, 0, 70))
    for y in case.KEY_Y:
        show("卡子", "panel", move(right, y))
    shoot(os.path.join(out, "join2.png"), (right + 230, -420, 95), (right, -20, 38), 50, (800, 800))
    sc.clear()
    # 3：放平以后从底下看，卡子把两格连住
    floor.hide_render = True
    show("围挡_单格", "left", move())
    show("围挡_单格", "right", move(case.W))
    for y in case.KEY_Y:
        show("卡子", "panel", move(right, y))
    shoot(os.path.join(out, "join3.png"), (right, 8.01, -2000), (right, 8, 0), 50, (800, 800), flat=260)   # 像把它往后翻过来看底面，前面在上
    sc.clear()
    floor.hide_render = False
