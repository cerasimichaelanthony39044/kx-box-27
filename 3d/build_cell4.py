# 生成第四格（蚝油，最右边那格）的打印文件：一个骨架，加上四块都能往上抽出来的面板。
# 讲解结构时把面板抽掉，里面的秤就露出来；显示板装在骨架的横梁上，不会跟着面板走。
#
# 运行方法（在这个文件夹里打开终端）：
#   "D:/uu/blender.exe" -b --factory-startup -P build_cell4.py              只生成 STL
#   "D:/uu/blender.exe" -b --factory-startup -P build_cell4.py -- preview   再画预览图
#
# 大小和其他三格配套，都从 build_case.py 里取。后面板、托盘、卡子和其他三格一样，不用另外做。
# 单位是毫米。x 是左右，y 是前后（负数是前面），z 是高度。

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import bpy
from mathutils import Matrix

import build_case as case
from build_case import C, CELL, FIT, H, SIDES, W, WALL, add, box, cut, overlap, side_box

# ==================== 想改就改这里 ====================

SCREEN_Z = 108        # 显示板中心的高度。比其他三格高，这样下面整个秤都露出来
POST = 49.5           # 四根柱子的里侧到中心的距离，越大越不挡视线，柱子也越细
SIDE_T = 1.2          # 左右面板的厚度
GROOVE = 1.6          # 左右面板的槽有多宽

# ==================== 一般不用改 ====================

FRONT, REAR = SIDES["front"], SIDES["rear"]
Q = C - 0.2                                   # 柱子朝格子的一面，离托盘 3.8 毫米
IN = 4                                        # 左右面板两边插进柱子多深
LEFT = (-W / 2 + 0.8, -W / 2 + 0.8 + GROOVE)  # 左面板的槽（外面紧挨着第三格，只留 0.8 毫米的边）
RIGHT = (C, C + GROOVE)                       # 右面板的槽
OUT = RIGHT[1] + 1.6                          # 右边最外面。右边没有别的格子，多伸出 1.6 毫米
LID = H - WALL                                # 前后面板的顶盖搭在这个高度
BEAM_T, BEAM_X = 3, 53                        # 横梁的厚度、一半长度
BEAM_LOW = {"front": SCREEN_Z - 20, "rear": 108}   # 横梁底边的高度
BEAM_Y = C + 1.8                              # 横梁朝格子的一面到中心的距离
BACK = 4.2                                    # 显示板背面离横梁多远，给焊点留位置
BOARD_T = 1.6                                 # 显示板的厚度
HW, HH = case.DISPLAY_W / 2, case.DISPLAY_H / 2
GAPS = [(a + b) / 2 for a, b in zip(case.BUTTON_X, case.BUTTON_X[1:])]   # 按钮之间的空当
BOARD_FACE = BEAM_Y + BEAM_T + BACK + BOARD_T # 显示板正面到中心的距离


# ---------- 骨架：底板和四根柱子，立着打印，不用支撑 ----------

def build_frame():
    body = case.round_box(-W / 2, OUT, -FRONT["out"], REAR["out"], 0, H, 2)
    cut(body, box(-POST, POST, -FRONT["lip"], REAR["lip"], WALL, 300))                    # 中间全部打通
    for side in (FRONT, REAR):
        cut(body, side_box(side, -C, C, side["slot"], side["lip"], WALL, 300))            # 插前后面板的槽
        cut(body, side_box(side, -C + 3, C - 3, side["lip"] - 1, side["out"] + 5, WALL + 3, 300))
        cut(body, side_box(side, -C, C, Q - 1, side["slot"] + 1, LID, 300))               # 顶盖搭在这里
    cut(body, side_box(REAR, -C, C, C + 10, REAR["slot"] - 2, WALL, 300))                 # 后面夹层，走线
    cut(body, side_box(REAR, -C + 2, C - 2, REAR["slot"] - 3, REAR["slot"] + 1, WALL, 300))
    for y in case.KEY_Y:                                                                  # 左边底下的卡子槽，要先做，再挖面板的槽
        reach = case.KEY_L / 2 + case.KEY_FIT + 2.4
        add(body, box(-W / 2, -W / 2 + reach, y - case.KEY_END / 2 - 2.6, y + case.KEY_END / 2 + 2.6, 0, case.BOSS_H))
        cut(body, case.extrude_up([(-W / 2 + a, y + b) for a, b in case.key_shape(case.KEY_FIT)], -1, case.KEY_DEEP))
    for (x0, x1), sign in ((LEFT, -1), (RIGHT, 1)):
        outer, inner = (x0, x1) if sign < 0 else (x1, x0)
        cut(body, box(min(sign * (POST - 1), outer), max(sign * (POST - 1), outer), -Q, Q, WALL, 300))   # 侧面打通
        cut(body, box(min(outer - sign, sign * 99), max(outer - sign, sign * 99), -Q, Q, WALL + 3, 300))  # 底下留一道矮边
        cut(body, box(x0, x1, -Q - IN, Q + IN, WALL, 300))                                # 插左右面板的槽
    for side, low in ((FRONT, BEAM_LOW["front"]), (REAR, BEAM_LOW["rear"])):              # 横梁从上面插进来
        cut(body, side_box(side, -BEAM_X - FIT, BEAM_X + FIT, BEAM_Y - FIT, BEAM_Y + BEAM_T + FIT, low, 300))
    edge = -W / 2 + WALL / 2                                                              # 线从左边的窗口去第三格
    cut(body, case.hole_along_x(edge - WALL, edge + WALL, C + 13, REAR["slot"] - 4, 14, H - 28, 9))
    return body


# ---------- 横梁：从上面插进柱子，把柱子拉住，也挡住瓶子不往前后倒 ----------

def build_beam(name):
    side, low = SIDES[name], BEAM_LOW[name]
    beam = side_box(side, -BEAM_X, BEAM_X, BEAM_Y, BEAM_Y + BEAM_T, low + FIT, LID - FIT)
    if name == "rear":
        return beam

    def on_beam(x0, x1, v0, v1, w0, w1):      # v 是离显示板中心的上下，w 是离横梁表面多远
        return side_box(side, x0, x1, BEAM_Y + BEAM_T + w0, BEAM_Y + BEAM_T + w1, SCREEN_Z + v0, SCREEN_Z + v1)

    face = BACK + BOARD_T
    add(beam, on_beam(-HW, HW, -HH - FIT - 1.6, -HH + 0.9, -0.5, BACK))                  # 下面的托条
    add(beam, on_beam(-HW, HW, -HH - FIT - 1.6, -HH - FIT, -0.5, face))
    for x in GAPS:                                                                       # 两个小齿，从按钮之间压住板子
        add(beam, on_beam(x - 1.5, x + 1.5, -HH - FIT - 1.6, -HH - FIT, face - 1, face + 2))
        add(beam, on_beam(x - 1.5, x + 1.5, -HH - FIT - 1.6, -HH + 1.2, face + 0.4, face + 2))
    add(beam, on_beam(-HW - FIT - 1.6, -HW - FIT, 0, HH + 1.5, -0.5, face))              # 左右各一道边
    add(beam, on_beam(HW + FIT, HW + FIT + 1.6, 10, HH + 1.5, -0.5, face))
    add(beam, on_beam(-HW - FIT - 1.6, HW + FIT + 1.6, HH - 2, HH + 1.5, -0.5, BACK))    # 上面的托条
    add(beam, on_beam(-HW - FIT - 1.6, HW + FIT + 1.6, HH + FIT, HH + 1.5, -0.5, face))
    add(beam, on_beam(-HW - FIT - 1.6, HW + FIT + 1.6, HH + 3.8, HH + 5.4, -0.5, face + 4.1))   # 压条的滑槽
    add(beam, on_beam(-HW - FIT - 1.6, HW + FIT + 1.6, HH + 2.2, HH + 5.4, face + 2.6, face + 4.1))
    add(beam, on_beam(-HW - FIT - 1.6, -HW - FIT, HH - 1, HH + 5.4, -0.5, face + 4.1))   # 滑槽左边封住，压条推到这里为止
    for x in (34, 42):                                                                   # 扎线的小孔，把显示板的线固定在横梁上
        cut(beam, on_beam(x - 1.2, x + 1.2, -14, -9, -9, 9))
    return beam


def build_bar():
    """小压条：显示板放好以后，从右边推进滑槽，压住板子的上边。"""
    face, x0, x1 = BACK + BOARD_T, -HW - FIT + 0.2, HW + FIT + 3.5

    def on_beam(v0, v1, w0, w1):
        return side_box(FRONT, x0, x1, BEAM_Y + BEAM_T + w0, BEAM_Y + BEAM_T + w1, SCREEN_Z + v0, SCREEN_Z + v1)

    bar = on_beam(HH - 1.9, HH + 3.6, face + 0.2, face + 2.2)
    return add(bar, on_beam(HH + 1.7, HH + 3.6, face - 1.5, face + 0.5))


# ---------- 面板 ----------

def build_front():
    """前面板：只有窗口，不装显示板，可以单独抽走。"""
    x, outer = C - FIT, FRONT["lip"] - FIT
    panel = side_box(FRONT, -x, x, outer - WALL, outer, WALL + FIT, H)
    add(panel, side_box(FRONT, -x + 0.8, x - 0.8, C, outer, LID, H))                     # 顶盖
    add(panel, side_box(FRONT, -16, 16, C - 6, C + 1, LID, H))                           # 往里伸一点，手指从这里往上提
    for x0, x1, v0, v1 in (
        (case.DIGITS[0] - 2.5, case.DIGITS[1] + 2.5, case.BUTTON_Y, case.DIGITS[3] + 2),
        (case.BUTTON_X[0] - 5, case.BUTTON_X[2] + 5, case.BUTTON_Y - 4, case.BUTTON_Y + 4),
    ):
        cut(panel, side_box(FRONT, x0, x1, outer - WALL - 1, outer + 1, SCREEN_Z + v0, SCREEN_Z + v1))
    return panel


def build_side():
    """左右面板，两块一样。画在右边的位置。"""
    x = RIGHT[0] + (GROOVE - SIDE_T) / 2
    y = Q + IN - FIT
    panel = box(x, x + SIDE_T, -y, y, WALL + FIT, H)
    for sign in (-1, 1):                                                                 # 上面两个角让开前后面板的顶盖
        cut(panel, box(x - 5, x + 5, min(sign * (C - 0.6), sign * 99), max(sign * (C - 0.6), sign * 99), LID - 0.5, 300))
    circle = case.circle(13, -5, 5)                                                      # 上边的半圆缺口，手指从这里提
    circle.data.transform(Matrix.Translation((x, 0, H)) @ Matrix.Rotation(1.5707963, 4, "Y"))
    return cut(panel, circle)


TO_LEFT = -(RIGHT[0] + RIGHT[1]) / 2 + (LEFT[0] + LEFT[1]) / 2                           # 右面板挪到左边要移多远


# ---------- 检查和导出 ----------

def flat(obj, axis, angle):
    """转成平放的样子，用来打印。"""
    copy = obj.copy()
    copy.data = obj.data.copy()
    bpy.context.scene.collection.objects.link(copy)
    copy.data.transform(Matrix.Rotation(angle, 4, axis))
    low = [min(v.co[i] for v in copy.data.vertices) for i in range(3)]
    high = [max(v.co[i] for v in copy.data.vertices) for i in range(3)]
    copy.data.transform(Matrix.Translation((-(low[0] + high[0]) / 2, -(low[1] + high[1]) / 2, -low[2])))
    return copy


def solid_parts():
    """显示板上凸出来的元件，用来检查会不会碰到面板。"""
    def part(x0, x1, v0, v1, height):
        return side_box(FRONT, x0, x1, BOARD_FACE, BOARD_FACE + height, SCREEN_Z + v0, SCREEN_Z + v1)
    board = side_box(FRONT, -HW, HW, BOARD_FACE - BOARD_T, BOARD_FACE, SCREEN_Z - HH, SCREEN_Z + HH)
    add(board, part(*case.DIGITS, 7.5))
    add(board, part(*case.JACK, 7))
    for x in case.BUTTON_X:
        add(board, part(x - 3, x + 3, case.BUTTON_Y - 3, case.BUTTON_Y + 3, 5))
    return board


def build_all():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    p = {"骨架": build_frame(), "前横梁": build_beam("front"), "后横梁": build_beam("rear"), "压条": build_bar(),
         "前面板": build_front(), "侧面板": build_side(), "后面板": case.build_rear(), "托盘": case.build_tray(),
         "卡子": case.build_key(), "围挡_单格": case.build_cell()}
    quarter = 1.5707963
    good = True
    for name, axis, angle in (("骨架", "X", 0), ("前横梁", "X", -quarter), ("后横梁", "X", quarter), ("压条", "X", quarter),
                              ("前面板", "X", quarter), ("侧面板", "Y", quarter)):
        copy = flat(p[name], axis, angle)
        good &= case.check_and_export(copy, "第四格_" + name)
        bpy.data.objects.remove(copy)

    def test(text, a, b, shift=(0, 0, 0), should_touch=False):
        nonlocal good
        touch = overlap(p[a], p[b], shift)
        ok = (touch > 1) == should_touch
        good &= ok
        print(f"CHECK {text}: 重叠 {touch:.1f} mm3, {'OK' if ok else 'PROBLEM'}")

    p["显示板"] = solid_parts()
    others = ("骨架", "前横梁", "后横梁", "压条", "显示板")
    for lift in (0, 25, 70):                                                             # 面板装好、抽到一半，都不能碰到别的东西
        for name in others:
            test(f"前面板抬高 {lift}，碰不碰{name}", "前面板", name, (0, 0, lift))
            test(f"右面板抬高 {lift}，碰不碰{name}", "侧面板", name, (0, 0, lift))
            test(f"左面板抬高 {lift}，碰不碰{name}", "侧面板", name, (TO_LEFT, 0, lift))
        test(f"后面板抬高 {lift}，碰不碰骨架", "后面板", "骨架", (0, 0, lift))
        test(f"后面板抬高 {lift}，碰不碰后横梁", "后面板", "后横梁", (0, 0, lift))
        test(f"前后面板都在，右面板抬高 {lift}，碰不碰前面板", "侧面板", "前面板", (0, 0, lift))
        test(f"前后面板都在，右面板抬高 {lift}，碰不碰后面板", "侧面板", "后面板", (0, 0, lift))
    test("前面板和后面板", "前面板", "后面板")
    for name in ("前横梁", "后横梁"):
        test(f"{name}放进骨架", name, "骨架")
        test(f"{name}往前推 1 毫米，要被挡住", name, "骨架", (0, -1, 0), True)
        test(f"{name}往旁边推 1 毫米，要被挡住", name, "骨架", (1, 0, 0), True)
    test("显示板放进横梁", "显示板", "前横梁")
    test("压条推进滑槽", "压条", "前横梁")
    test("压条和显示板", "压条", "显示板")
    test("显示板往前掉 1 毫米，要被压条挡住", "显示板", "压条", (0, -1, 0), True)
    test("显示板往前掉 1 毫米，要被下面的小齿挡住", "显示板", "前横梁", (0, -1, 0), True)
    test("压条往前掉 1 毫米，要被挡住", "压条", "前横梁", (0, -1, 0), True)
    test("压条往下掉 1 毫米，要被挡住", "压条", "前横梁", (0, 0, -1), True)
    test("托盘碰不碰骨架", "托盘", "骨架", (0, 0, case.TRAY_Z))
    for shift in ((3, 0), (-3, 0), (0, 3), (0, -3), (2.2, 2.2)):
        test(f"托盘歪 3 毫米（{shift}）", "托盘", "骨架", (*shift, case.TRAY_Z))
    for name, shift in (("右", 0), ("左", TO_LEFT)):
        test(f"托盘碰不碰{name}面板", "侧面板", "托盘", (shift, 0, -case.TRAY_Z))
    test("和第三格并排", "骨架", "围挡_单格", (W, 0, 0))
    for y in case.KEY_Y:
        test("卡子放进骨架", "卡子", "骨架", (-W / 2, y, 0.1))
        test("骨架被卡子拉住", "卡子", "骨架", (-W / 2 - 1, y, 0.1), True)
    print(f"SIZE 正面露出来的口子: 宽 {POST * 2:.0f}，从桌面往上 {BEAM_LOW['front']:.0f} mm（秤高 {case.TRAY_Z:.0f}）；侧面的口子: 宽 {Q * 2:.0f}，高 {H - WALL - 3:.0f} mm")
    print(f"SIZE 显示板插头到柱子的空当: {POST - HW:.1f} mm；元件离前面板背面: {FRONT['lip'] - FIT - WALL - BOARD_FACE - 7.5:.1f} mm")
    print("RESULT", "ALL OK" if good else "HAS PROBLEM")
    return p


if __name__ == "__main__":
    parts = build_all()
    if "preview" in case.ARGS:
        import preview_cell4
        preview_cell4.render(parts, HERE)
