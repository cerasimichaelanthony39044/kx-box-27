# 画第四格的预览图。由 build_cell4.py 调用，不影响打印文件。
# 秤、瓶子、电路板都是示意模型，只用来看效果。
import math
import os

import bpy
from mathutils import Matrix, Vector

import build_case as case
import build_cell4 as cell4
import preview
from preview import Scene, draw_bottle, draw_display, draw_scale, move, shoot


def setup():
    preview.FONT = bpy.data.fonts.load("C:/Windows/Fonts/msyhbd.ttc")
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.eevee.taa_render_samples = 32
    scene.eevee.use_raytracing = True
    scene.view_settings.view_transform = "Standard"
    scene.render.image_settings.media_type = "IMAGE"
    scene.render.image_settings.file_format = "PNG"
    world = bpy.data.worlds.new("w")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.82, 0.9, 1)
    world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
    for loc, power, width in (((5, -6, 7), 520, 5), ((-5, -4, 6), 220, 6), ((0, 7, 7), 200, 6)):
        light = bpy.data.objects.new("l", bpy.data.lights.new("l", "AREA"))
        light.data.energy, light.data.size = power, width
        light.location = loc
        light.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(light)
    scene.camera = bpy.data.objects.new("c", bpy.data.cameras.new("c"))
    scene.collection.objects.link(scene.camera)


def render(parts, here):
    out = case.ARGS[case.ARGS.index("preview") + 1] if len(case.ARGS) > 1 else here
    setup()
    sc = Scene()
    floor = sc.box(-3000, 3000, -3000, 3000, -2, -0.2, "floor")
    sc.items.remove(floor)
    for obj in parts.values():
        obj.hide_render = True
    x4 = case.CENTERS[3]

    def show(name, mat, at):
        sc.put(parts[name], mat, at, copy=True).hide_render = False

    def display(at, number):
        """第四格的显示板：比其他三格高，也往里退一点。"""
        keep = [o for o in sc.items if o.type == "CURVE"]
        old = case.SIDES["front"]["lip"] - case.FIT - case.WALL - case.DISPLAY_BACK
        draw_display(sc, at @ move(0, old - cell4.BOARD_FACE, cell4.SCREEN_Z - case.DISPLAY_Z), number)
        for obj in [o for o in sc.items if o.type == "CURVE"]:       # 示意板自带的短线不要，另外画
            if len(obj.data.splines) and obj not in keep:
                sc.items.remove(obj)
                bpy.data.objects.remove(obj)

    def name_on_front(at, z):
        sc.text("蚝油", 19, "white", at @ move(0, -(cell4.FRONT["lip"] - case.FIT), z) @ Matrix.Rotation(math.pi / 2, 4, "X"))

    def wires(at):
        """显示板到 HX711 的四根线，从右边柱子旁边走下来。"""
        for i, mat in enumerate(("VCC", "SCK", "DT", "GND")):
            y, z = -cell4.BOARD_FACE, cell4.SCREEN_Z + 5.7 - i * 2.54
            points = [(39, y - 1, z), (45, y, z - 4), (44 - i, y + 6, 84), (43 - i, y + 12, 40), (40 - i * 2, -44, 12), (22, -8, 5), (17, 20 + i * 2.5, 7)]
            sc.wire([tuple(at @ Vector(p)) for p in points], mat)

    def short_wires():
        for i, mat in enumerate(("VCC", "SCK", "DT", "GND")):
            y, z = -cell4.BOARD_FACE, cell4.SCREEN_Z + 5.7 - i * 2.54
            sc.wire([(39, y - 1, z), (45, y, z - 2), (45 - i, y + 1, 94), (44 - i, y + 1, 84), (44 - i, y + 1, 76)], mat)

    def frame(at):
        show("骨架", "case", at)
        show("前横梁", "case", at)
        show("后横梁", "case", at)
        show("压条", "panel", at)

    def inside(at, bottle=True):
        draw_scale(sc, at @ move(0, 0, case.WALL))
        show("托盘", "panel", at @ move(0, 0, case.TRAY_Z))
        if bottle:
            draw_bottle(sc, "oyster", at @ move(0, 0, case.TRAY_Z + case.TRAY_T), "蚝油")

    def row():
        for x, (kind, name, number) in zip(case.CENTERS[:3], (("salt", "盐", 580), ("msg", "鸡精", 440), ("soy", "生抽", 1500))):
            at = move(x)
            show("围挡_单格", "case", at)
            show("旧前面板", "panel", at)
            show("后面板", "panel", at)
            show("托盘", "panel", at @ move(0, 0, case.TRAY_Z))
            draw_display(sc, at, number)
            face = -(case.SIDES["front"]["lip"] - case.FIT)
            sc.text(name, 19, "white", at @ move(0, face, case.H - 34) @ Matrix.Rotation(math.pi / 2, 4, "X"))
            seat = case.TRAY_Z + case.TRAY_T + (case.RISER if kind != "soy" else 0)
            draw_bottle(sc, kind, at @ move(0, 0, seat), name)

    parts["旧前面板"] = case.build_front()
    parts["旧前面板"].hide_render = True
    at = move(x4)
    left = move(cell4.TO_LEFT)

    # 1：平时，四块面板都装着
    row(), frame(at), inside(at), display(at, 1250), wires(at)
    show("前面板", "panel", at), show("后面板", "panel", at), show("侧面板", "panel", at), show("侧面板", "panel", at @ left)
    name_on_front(at, 45)
    shoot(os.path.join(out, "c1.png"), (620, -700, 430), (12, 0, 72), 62, (1200, 800))
    sc.clear()
    # 2：讲解时，前面板和右面板抽掉，平放在旁边
    row(), frame(at), inside(at), display(at, 1250), wires(at)
    show("后面板", "panel", at), show("侧面板", "panel", at @ left)
    shoot(os.path.join(out, "c2.png"), (790, -400, 330), (140, -6, 92), 62, (1200, 800))
    # 3：正面看
    shoot(os.path.join(out, "c3.png"), (x4 + 40, -900, 190), (x4 - 8, 0, 88), 130, (800, 800))
    sc.clear()
    # 4：拆开看
    at = move()
    show("骨架", "case", at)
    draw_scale(sc, at @ move(0, 0, case.WALL))
    show("前横梁", "case", move(0, 0, 75)), show("压条", "panel", move(38, 0, 75)), display(move(0, -45, 75), 1250)
    show("后横梁", "case", move(0, 0, 75))
    show("前面板", "panel", move(0, -150)), show("后面板", "panel", move(0, 105))
    show("侧面板", "panel", move(95)), show("侧面板", "panel", left @ move(-95))
    shoot(os.path.join(out, "c4.png"), (470, -640, 560), (2, -30, 78), 54, (1200, 900))
    sc.clear()
    # 5：显示板怎么固定
    show("前横梁", "case", at), show("压条", "panel", move(26)), display(at, 1250), short_wires()
    floor.hide_render = True
    shoot(os.path.join(out, "c5.png"), (110, -330, 250), (4, -66, 108), 92, (800, 800))
    sc.clear()
