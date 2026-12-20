# 生成外壳的 3D 打印文件：一排四格的围挡，每格放一个秤和一瓶调料
# 前面装显示板，后面的夹层放 ESP32、面包板和所有的线。
#
# 运行方法（在这个文件夹里打开终端）：
#   "D:/uu/blender.exe" -b --factory-startup -P build_case.py              只生成 STL
#   "D:/uu/blender.exe" -b --factory-startup -P build_case.py -- preview   再画预览图
#
# 单位全部是毫米。x 是左右，y 是前后（负数是前面），z 是高度，每一格的正中间是 x=0、y=0。
#
# 围挡一格一格单独打印，四格完全一样（每格约 13.5 小时，白天就能打完）。
# 四格并排放，底下用蝴蝶形的小卡子连起来。前后面板和托盘每格一个。
# 盐和鸡精的盒子矮，托盘里再各放一个垫高架。

# ==================== 要量的尺寸 ====================

PLATE, PLATE_T = 100, 3           # 秤的圆盘直径（已知）、厚度（待确认）
PLATE_TOP = 50                    # 秤放在桌上时，桌面到圆盘表面的高度（估计值，打印前要量准！）
DISPLAY_W, DISPLAY_H = 50, 33     # 蓝色显示板的宽、高（已知）
HX711_L, HX711_W = 34, 20         # HX711 板的长、宽（已知），只用来画预览图
ESP32_L, ESP32_W = 70, 29         # ESP32 的长、宽（估计值，留大了一点）
BREAD_L, BREAD_W = 84, 56         # 400 孔面包板的长、宽（估计值）

# 显示板正面各元件的位置，是把商品图拉正以后量的，误差约 1 毫米，实物到了要核对。
# 原点是显示板的中心，(左, 右, 下, 上)
DIGITS = (-15, 15.3, -2.2, 12.4)                # 数码管
BUTTON_X, BUTTON_Y = (-7.5, 5.3, 18), -12       # 3 个按钮的中心，按钮约 6 x 6
JACK = (-26, -14, -17, -9)                      # 左下角的圆头插座，会伸出板子左边

# ==================== 想改大小就改这里 ====================
# 注意：前后面板打印出来以后，CELL、H、FRONT、REAR、WALL 就不要再改了，否则面板装不进围挡。

CELL = 112            # 每一格里面的长和宽
H = 134               # 围挡总高度，大约比托盘高 8 厘米，酱油瓶歪了能自己回正
RISER = 20            # 盐和鸡精的盒子矮，下面用垫高架垫这么高，不然不好拿
TRAY = 104            # 托盘的长和宽。要比 CELL 小，托盘碰到围挡，重量就不准了
FRONT = 18            # 前面夹层的深度，放显示板
REAR = 34             # 后面夹层的深度，放 ESP32、面包板和线

# ==================== 一般不用改 ====================

WALL = 1.6            # 壁厚，前后面板也是这么厚。1.6 正好是 0.4 喷嘴走 4 圈
TRAY_T = 1.6          # 托盘底的厚度
TRAY_LIP = 4          # 托盘四周的小边，挡住瓶子不滑出去
LIP = 1.6             # 面板外侧挡边的厚度
SLOT = 2.2            # 插面板的槽有多宽，比面板厚一点
FIT = 0.3             # 零件之间的配合间隙
DISPLAY_Z = 46        # 显示板中心的高度
DISPLAY_BACK = 4      # 显示板比面板退后多少，给插头和圆头插座留位置

# 相邻两格靠底下的蝴蝶形小卡子连起来，不用螺丝：每格左右两边的底下各有前后两个“半个蝴蝶”的槽，
# 两格并排时拼成一个完整的槽。卡子放进去以后，两格就左右拉不开了。卡子在格子底下，从外面看不到。
KEY_L = 14            # 卡子总长（跨过两格）
KEY_NECK = 5          # 卡子中间最窄的地方
KEY_END = 10          # 卡子两头最宽的地方
KEY_T = 3             # 卡子厚度
KEY_FIT = 0.2         # 卡子和槽之间每边留的缝
KEY_DEEP = KEY_T + 0.3  # 槽有多深，比卡子厚一点，格子才能放平
BOSS_H = 6            # 槽上面加厚的小块有多高（在前后夹层里，看不到）

import math
import os
import sys

import bmesh
import bpy
from mathutils import Matrix

HERE = os.path.dirname(os.path.abspath(__file__))
ARGS = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []


# ---------- 基本形状 ----------

def make_object(name, verts, faces):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def extrude(points, low, high, to_3d):
    """把一个平面图形拉伸成立体。to_3d 决定朝哪个方向拉。"""
    n = len(points)
    verts = [to_3d(a, b, low) for a, b in points] + [to_3d(a, b, high) for a, b in points]
    faces = [list(range(n)), list(range(n, 2 * n))]
    faces += [[i, (i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)]
    return make_object("part", verts, faces)


def extrude_up(points, z0, z1):           # 图形在水平面上，往上拉
    return extrude(points, z0, z1, lambda x, y, z: (x, y, z))


def box(x0, x1, y0, y1, z0, z1):
    return extrude_up([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1)


def round_box(x0, x1, y0, y1, z0, z1, r):
    points = []
    for cx, cy, start in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)):
        for i in range(9):
            a = math.radians(start + i * 90 / 8)
            points.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return extrude_up(points, z0, z1)


def circle(r, z0, z1):
    return extrude_up([(r * math.cos(i * math.pi / 60), r * math.sin(i * math.pi / 60)) for i in range(120)], z0, z1)


def combine(target, other, operation):
    """布尔运算：UNION 合并，DIFFERENCE 挖掉，INTERSECT 只留重叠部分。"""
    modifier = target.modifiers.new("b", "BOOLEAN")
    modifier.operation = operation
    modifier.solver = "EXACT"
    modifier.object = other
    bpy.context.view_layer.update()
    result = bpy.data.meshes.new_from_object(target.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    target.modifiers.clear()
    target.data = result
    bpy.data.objects.remove(other)
    return target


def add(target, other): return combine(target, other, "UNION")
def cut(target, other): return combine(target, other, "DIFFERENCE")


# ---------- 由上面的尺寸算出来的位置 ----------

C = CELL / 2                                        # 格子内壁到中心的距离
W = CELL + 2 * WALL                                 # 一格的外面宽度，也是相邻两格中心的距离
CENTERS = [(i - 1.5) * W for i in range(4)]         # 装好后四格中心的 x，从左到右：盐、鸡精、生抽、蚝油
TRAY_Z = WALL + PLATE_TOP                           # 托盘底面的高度


def make_side(sign, depth):
    """前面（sign=-1）或后面（sign=1）夹层的几个 y 位置，从里往外数。"""
    wall = C + WALL                                 # 夹层靠格子的一面
    slot = wall + depth                             # 槽的里侧
    return {"sign": sign, "wall": wall, "slot": slot, "lip": slot + SLOT, "out": slot + SLOT + LIP}


SIDES = {"front": make_side(-1, FRONT), "rear": make_side(1, REAR)}


def side_box(side, x0, x1, near, far, z0, z1):
    """在前面或后面的夹层里画方块。near、far 是到格子中心的距离。"""
    y0, y1 = sorted((side["sign"] * near, side["sign"] * far))
    return box(x0, x1, y0, y1, z0, z1)


# ---------- 围挡：单独一格，四格都一样 ----------

def roof_shape(a, b, z0, z1, slope):
    """方孔上面加斜顶，斜面是 45 度。平顶悬空太长，打印时会往下垂。"""
    return [(a, z0), (b, z0), (b, z1), (b - slope, z1 + slope), (a + slope, z1 + slope), (a, z1)]


def hole_along_y(x0, x1, y0, y1, z0, z1, slope):                             # 前后方向打通的孔
    return extrude(roof_shape(x0, x1, z0, z1, slope), min(y0, y1), max(y0, y1), lambda x, z, y: (x, y, z))


def hole_along_x(x0, x1, y0, y1, z0, z1, slope):                             # 左右方向打通的孔
    return extrude(roof_shape(y0, y1, z0, z1, slope), x0, x1, lambda y, z, x: (x, y, z))


def key_shape(fit):
    """从上面看的蝴蝶形，中间窄、两头宽。原点在中间，fit 是每边多留的缝。"""
    a, n, e = KEY_L / 2 + fit, KEY_NECK / 2 + fit, KEY_END / 2 + fit
    return [(-a, -e), (0, -n), (a, -e), (a, e), (0, n), (-a, e)]


KEY_Y = (-(SIDES["front"]["wall"] + (FRONT - 2) / 2), SIDES["rear"]["wall"] + (REAR - 2) / 2)   # 卡子在前后夹层的正中间


def build_cell():
    """一格围挡。原点在格子正中间。"""
    front, rear = SIDES["front"], SIDES["rear"]
    body = round_box(-W / 2, W / 2, -front["out"], rear["out"], 0, H, 2)
    cut(body, box(-C, C, -C, C, WALL, 300))                                             # 放秤和瓶子的格子
    for side in (front, rear):
        cut(body, side_box(side, -C, C, side["wall"], side["slot"] - 2, WALL, 300))     # 夹层
        cut(body, side_box(side, -C + 2, C - 2, side["slot"] - 3, side["slot"] + 1, WALL, 300))
        cut(body, side_box(side, -C, C, side["slot"], side["lip"], WALL, 300))          # 插面板的槽
        cut(body, side_box(side, -C + 3, C - 3, side["lip"] - 1, side["out"] + 5, WALL + 3, 300))
        cut(body, side_box(side, -C, C, C - 1, side["slot"] + 1, H - WALL, 300))        # 面板的顶盖搭在这里
        sign = side["sign"]                                                             # 底部走线口
        cut(body, hole_along_y(-16, 16, sign * (C - 1), sign * (side["wall"] + 1), WALL, WALL + 16, 12))
    for s in (-1, 1):
        edge = s * (W / 2 - WALL / 2)
        # 后面夹层的两边侧墙都开窗口，线从这里穿到旁边的格子。四格一样，并排放时窗口正好对齐
        cut(body, hole_along_x(edge - WALL, edge + WALL, rear["wall"] + 3, rear["slot"] - 4, 14, H - 28, 10))
        # 底下的卡子槽：先在夹层底部加一个小厚块，再从底面挖出半个蝴蝶形
        for y in KEY_Y:
            reach = KEY_L / 2 + KEY_FIT + 2.4                                           # 厚块从侧墙往里伸多远
            add(body, box(min(s * W / 2, s * (W / 2 - reach)), max(s * W / 2, s * (W / 2 - reach)),
                          y - KEY_END / 2 - 2.6, y + KEY_END / 2 + 2.6, 0, BOSS_H))
            cut(body, extrude_up([(s * W / 2 + x, y + v) for x, v in key_shape(KEY_FIT)], -1, KEY_DEEP))
    return body


def build_key():
    """蝴蝶形小卡子，平放着打印。"""
    return extrude_up(key_shape(0), 0, KEY_T)


# ---------- 前后面板：从上面插进槽里，顶上的盖子盖住夹层 ----------

def build_panel(side):
    x = C - FIT
    outer = side["lip"] - FIT
    panel = side_box(side, -x, x, outer - WALL, outer, WALL + FIT, H)
    add(panel, side_box(side, -x, x, C, outer, H - WALL, H))
    return panel


def build_front():
    side = SIDES["front"]
    panel = build_panel(side)
    back = side["lip"] - FIT - WALL                                          # 面板背面的位置
    half = DISPLAY_H / 2

    def on_board(x0, x1, v0, v1, near, far):                                 # v 是相对显示板中心的上下位置
        return side_box(side, x0, x1, near, far, DISPLAY_Z + v0, DISPLAY_Z + v1)

    # 上面一条托架，压住板子的上边 2 毫米，外面多一圈挡边
    top = half + FIT
    add(panel, on_board(-22, 22, half - 2, top + 1.6, back - DISPLAY_BACK, back + 0.5))
    add(panel, on_board(-22, 22, top, top + 1.6, back - DISPLAY_BACK - 2, back + 0.5))
    # 下面：按钮几乎贴着板边，所以只在按钮之间的空当各留一个 3 毫米宽的小齿，板子坐在一条挡边上
    add(panel, on_board(-11.5, 22, -top - 1.6, -top, back - DISPLAY_BACK - 2, back + 0.5))
    for a, b in zip(BUTTON_X, BUTTON_X[1:]):
        middle = (a + b) / 2
        add(panel, on_board(middle - 1.5, middle + 1.5, -top - 1.6, -half + 1.3, back - DISPLAY_BACK, back + 0.5))
    # 窗口：上面露数码管，下面一条露 3 个按钮，左下角给圆头插座让位。右边的针脚和线挡住不露
    for x0, x1, v0, v1 in (
        (DIGITS[0] - 1.5, DIGITS[1] + 1.5, BUTTON_Y, DIGITS[3] + 1),
        (JACK[0] - 1.5, BUTTON_X[2] + 4.5, BUTTON_Y - 3.4, BUTTON_Y + 4),
        (JACK[0] - 1.5, JACK[1] + 1.2, JACK[2] - 1.5, JACK[3] + 1),
    ):
        cut(panel, on_board(x0, x1, v0, v1, back - 0.01, back + 9))
    return panel


def build_rear():
    side = SIDES["rear"]
    panel = build_panel(side)
    cut(panel, side_box(side, -9, 9, side["slot"] - 5, side["out"], -5, WALL + 14))     # USB 线的出口
    for i in range(6):                                                                  # 散热缝
        cx = (i - 2.5) * 10
        cut(panel, side_box(side, cx - 1.5, cx + 1.5, side["slot"] - 5, side["out"], 45, 85))
    return panel


# ---------- 托盘：用双面胶粘在圆盘上，挡住传感器 ----------

def build_tray():
    t = TRAY / 2
    tray = round_box(-t, t, -t, t, 0, TRAY_T + TRAY_LIP, 6)
    cut(tray, round_box(-t + 1.6, t - 1.6, -t + 1.6, t - 1.6, TRAY_T, 50, 4.4))
    return tray


# ---------- 垫高架：放在盐和鸡精的托盘里，盒子坐在格子条上 ----------

def build_riser():
    r = TRAY / 2 - 1.6 - 0.4                                                 # 比托盘里面每边小 0.4
    riser = round_box(-r, r, -r, r, 0, RISER + TRAY_LIP, 4)                  # 外圈高出 4 毫米，挡住盒子不滑出去
    cut(riser, round_box(-r + WALL, r - WALL, -r + WALL, r - WALL, -1, 50, 2.4))
    for p in (-25, 0, 25):                                                   # 横竖各 3 条，中间是空的，省材料
        add(riser, box(p - 0.6, p + 0.6, -r + 0.8, r - 0.8, 0, RISER))
        add(riser, box(-r + 0.8, r - 0.8, p - 0.6, p + 0.6, 0, RISER))
    return riser


# ---------- 检查和导出 ----------

def check_and_export(obj, name):
    """检查模型是不是封闭的实体（不封闭就打印不出来），然后导出 STL。"""
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.0005)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=0.0005)
    bmesh.ops.triangulate(bm, faces=bm.faces)
    open_edges = sum(1 for e in bm.edges if not e.is_manifold)
    volume = bm.calc_volume() / 1000
    bm.to_mesh(obj.data)
    bm.free()
    size = [max(v.co[i] for v in obj.data.vertices) - min(v.co[i] for v in obj.data.vertices) for i in range(3)]
    lowest = min(v.co.z for v in obj.data.vertices)
    good = open_edges == 0 and volume > 0 and abs(lowest) < 0.01
    print(f"CHECK {name}: {size[0]:.1f} x {size[1]:.1f} x {size[2]:.1f} mm, {volume:.1f} cm3, "
          f"open edges {open_edges}, {'OK' if good else 'PROBLEM'}")
    for other in bpy.context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.wm.stl_export(filepath=os.path.join(HERE, "stl", name + ".stl"), export_selected_objects=True)
    return good


def overlap(a, b, shift):
    """把 a 挪动 shift 以后，和 b 重叠的体积（立方毫米）。"""
    copy = a.copy()
    copy.data = a.data.copy()
    bpy.context.scene.collection.objects.link(copy)
    copy.data.transform(Matrix.Translation(shift))
    other = b.copy()
    other.data = b.data.copy()
    bpy.context.scene.collection.objects.link(other)
    combine(copy, other, "INTERSECT")
    bm = bmesh.new()
    bm.from_mesh(copy.data)
    volume = abs(bm.calc_volume()) if bm.faces else 0
    bm.free()
    bpy.data.objects.remove(copy)
    return volume


def lay_flat(panel, side):
    """把面板翻成外表面朝下，平放着打印，不需要支撑。"""
    flat = panel.copy()
    flat.data = panel.data.copy()
    bpy.context.scene.collection.objects.link(flat)
    outer = side["sign"] * (side["lip"] - FIT)
    flat.data.transform(Matrix.Rotation(side["sign"] * -math.pi / 2, 4, "X") @ Matrix.Translation((0, -outer, 0)))
    return flat


def build_all():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    parts = {
        "围挡_单格": build_cell(),
        "卡子": build_key(),
        "托盘": build_tray(),
        "垫高架": build_riser(),
    }
    good = True
    for name, obj in parts.items():
        good &= check_and_export(obj, name)
    touch = overlap(parts["垫高架"], parts["托盘"], (0, 0, TRAY_T + 0.01))      # 垫高架放进托盘，不能卡住
    print(f"CHECK 垫高架放进托盘: 重叠 {touch:.1f} mm3, {'OK' if touch < 0.1 else 'PROBLEM'}")
    good &= touch < 0.1
    parts["前面板"], parts["后面板"] = build_front(), build_rear()
    for name, side in (("前面板", SIDES["front"]), ("后面板", SIDES["rear"])):
        flat = lay_flat(parts[name], side)
        good &= check_and_export(flat, name)
        bpy.data.objects.remove(flat)
    # 模拟拼装：卡子放进槽里不能碰到格子；格子往旁边或前后拉 1 毫米，要被卡子挡住
    width = max(v.co.x for v in parts["围挡_单格"].data.vertices) * 2
    print(f"CHECK 一格的宽度: {width:.2f} mm, {'OK' if abs(width - W) < 0.01 else 'PROBLEM'}")
    good &= abs(width - W) < 0.01
    for y in KEY_Y:
        for text, shift, should_touch in (
            ("放进右边的槽", (W / 2, y, 0.1), False), ("放进左边的槽", (-W / 2, y, 0.1), False),
            ("放到底，往上顶 0.2", (W / 2, y, 0.25), False),
            ("旁边那格往右拉 1 毫米", (W / 2 + 1, y, 0.1), True), ("旁边那格往前推 1 毫米", (W / 2, y - 1, 0.1), True),
        ):
            touch = overlap(parts["卡子"], parts["围挡_单格"], shift)
            ok = (touch > 1) == should_touch
            print(f"CHECK {'前面' if y < 0 else '后面'}的卡子{text}: 重叠 {touch:.1f} mm3, {'OK' if ok else 'PROBLEM'}")
            good &= ok
    # 尺寸有没有冲突
    for text, value, least in (
        ("托盘和围挡的缝", (CELL - TRAY) / 2, 3),
        ("托盘比圆盘每边大", (TRAY - PLATE) / 2, 1),
        ("围挡比托盘高", H - TRAY_Z - TRAY_T, 75),
        ("围挡比垫高架高", H - TRAY_Z - TRAY_T - RISER, 45),
        ("瓶子贴着托盘边时离围挡", (CELL - TRAY) / 2 + 1.6, 3),
        ("显示板右边留给插头的长度", C - DISPLAY_W / 2, 26),
        ("显示板后面剩下的空间", FRONT + FIT - DISPLAY_BACK - 1.6, 8),
        ("后面夹层放得下 ESP32 和插头", REAR - 31, 1),
        ("格子放得下面包板", CELL - BREAD_L, 10),
        ("卡子槽上面剩下的厚度", BOSS_H - KEY_DEEP, 2),
        ("前面夹层放得下卡子的厚块", (FRONT - 2) / 2 - KEY_END / 2 - 2.6, 0),
        ("显示板下边离厚块", DISPLAY_Z - DISPLAY_H / 2 - BOSS_H, 10),
    ):
        print(f"CHECK {text}: {value:.1f} mm, {'OK' if value >= least else 'PROBLEM'}")
        good &= value >= least
    print(f"SIZE 四格连起来: 宽 {W * 4:.0f}，深 {SIDES['front']['out'] + SIDES['rear']['out']:.0f}，高 {H} mm")
    print("RESULT", "ALL OK" if good else "HAS PROBLEM")
    return parts


if __name__ == "__main__":
    parts = build_all()
    if "preview" in ARGS:
        sys.path.insert(0, HERE)
        import preview
        preview.render(parts, HERE)
