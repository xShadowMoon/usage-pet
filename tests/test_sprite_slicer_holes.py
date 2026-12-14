# -*- coding: utf-8 -*-
"""绿幕切图器：被角色围住、碰不到图片边缘的底色（马尾和脑袋、手臂和身体之间的缝）也要抠掉。

回归场景：AI 生成的动漫角色精灵表里，马尾/叉腰/举手等姿势会围出封闭的绿底，
旧版只从四边洪泛填充，导入后桌宠身上残留一块块亮绿色。
"""

import unittest

from petapp import sprite_slicer as S

GREEN = (0, 254, 0, 255)
MAGENTA = (255, 0, 255, 255)
OUTLINE = (20, 20, 20, 255)
HAIR = (240, 160, 180, 255)
DARK_GREEN = (50, 120, 50, 255)      # 角色本身的深绿衣服，不能被误删
NEAR_GREEN = (3, 251, 2, 255)        # JPEG 压缩后的绿底，和纯绿差一点点


def _make_character(bg, hole_color, size=60):
    """在纯色底上画一个方块角色：上半粉头发、下半深绿衣服，头发里围出一块 10x7 的底色缝，
    右上角放一个 2 像素的底色小点（太小，应当保留）。返回 (img, 坐标字典)。"""
    w = h = size
    data = bytearray(w * h * 4)

    def px(x, y, c):
        i = (y * w + x) * 4
        data[i:i + 4] = bytes(c)

    for y in range(h):
        for x in range(w):
            px(x, y, bg)
    for y in range(10, 50):
        for x in range(10, 50):
            if x in (10, 49) or y in (10, 49):
                px(x, y, OUTLINE)
            elif y > 30:
                px(x, y, DARK_GREEN)
            else:
                px(x, y, HAIR)
    for y in range(15, 22):
        for x in range(15, 25):
            px(x, y, hole_color)
    px(40, 15, hole_color)
    px(41, 15, hole_color)
    spots = {"bg": (0, 0), "hole": (18, 18), "hole_corner": (24, 21), "clothes": (30, 40),
             "tiny": (40, 15), "hair": (35, 20), "outline": (10, 30)}
    return S.RgbaImage(w, h, data), spots


def _alpha(img, xy):
    x, y = xy
    return img.data[(y * img.width + x) * 4 + 3]


class EnclosedChromaHoleTests(unittest.TestCase):
    def test_enclosed_green_hole_is_removed(self):
        img, p = _make_character(GREEN, NEAR_GREEN)
        out = S.remove_chroma_bg(img)
        self.assertEqual(_alpha(out, p["bg"]), 0, "外圈绿幕应被抠掉")
        self.assertEqual(_alpha(out, p["hole"]), 0, "被头发围住的绿底缝应被抠掉")
        self.assertEqual(_alpha(out, p["hole_corner"]), 0, "缝的角落也应被抠干净")

    def test_character_pixels_are_kept(self):
        img, p = _make_character(GREEN, NEAR_GREEN)
        out = S.remove_chroma_bg(img)
        self.assertEqual(_alpha(out, p["clothes"]), 255, "深绿衣服不是绿幕，不能被删")
        self.assertEqual(_alpha(out, p["hair"]), 255)
        self.assertEqual(_alpha(out, p["outline"]), 255)

    def test_tiny_patch_below_threshold_is_kept(self):
        img, p = _make_character(GREEN, NEAR_GREEN)
        out = S.remove_chroma_bg(img)
        self.assertEqual(_alpha(out, p["tiny"]), 255, "小于 min_hole_px 的连片可能是细节，保留")
        out2 = S.remove_chroma_bg(_make_character(GREEN, NEAR_GREEN)[0], min_hole_px=2)
        self.assertEqual(_alpha(out2, p["tiny"]), 0, "调低阈值后 2 像素的小点也会被抠掉")

    def test_fill_holes_can_be_disabled(self):
        img, p = _make_character(GREEN, NEAR_GREEN)
        out = S.remove_chroma_bg(img, fill_holes=False)
        self.assertEqual(_alpha(out, p["bg"]), 0)
        self.assertEqual(_alpha(out, p["hole"]), 255, "关闭后保持旧行为：只抠和边缘连通的底色")

    def test_magenta_background_hole_is_removed(self):
        img, p = _make_character(MAGENTA, MAGENTA)
        out = S.remove_chroma_bg(img)
        self.assertEqual(_alpha(out, p["bg"]), 0)
        self.assertEqual(_alpha(out, p["hole"]), 0, "品红底同样适用")
        self.assertEqual(_alpha(out, p["clothes"]), 255)

    def test_slice_grid_leaves_no_chroma_green(self):
        # 3x3 九宫格，每格都有一个封闭的绿底缝；切完后不应留下任何接近绿幕的不透明像素
        cell = 60
        w = h = cell * 3
        sheet = S.RgbaImage(w, h, bytearray(w * h * 4))
        for r in range(3):
            for c in range(3):
                one, _ = _make_character(GREEN, NEAR_GREEN, size=cell)
                for y in range(cell):
                    src = y * cell * 4
                    dst = ((r * cell + y) * w + c * cell) * 4
                    sheet.data[dst:dst + cell * 4] = one.data[src:src + cell * 4]
        cells = S.slice_grid(sheet, 3, 3)
        self.assertEqual(len(cells), 9)
        for cut in cells:
            d = cut.data
            leftover = 0
            for i in range(0, len(d), 4):
                if d[i + 3] and d[i + 1] >= 200 and d[i] < 60 and d[i + 2] < 60:
                    leftover += 1
            # 只允许那个故意保留的 2 像素小点
            self.assertLessEqual(leftover, 2)


if __name__ == "__main__":
    unittest.main()
