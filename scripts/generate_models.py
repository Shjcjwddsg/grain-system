# -*- coding: utf-8 -*-
"""
粮仓输送装卸设备简化三维模型生成脚本
使用 trimesh 程序化构建皮带输送机、斗式提升机、卸料装置，导出 glb 格式。
模型约定：单位为米，X 轴为设备长度方向，Y 轴竖直向上，原点位于设备底部中心。
运行：py -3 scripts/generate_models.py
"""
import os
import numpy as np
import trimesh

OUT_DIR = os.path.join(os.path.dirname(__file__), "..", "app", "static", "models")
OUT_DIR = os.path.abspath(OUT_DIR)

# 颜色（RGBA, 0-255）
C_FRAME = [74, 85, 104, 255]      # 机架：深蓝灰
C_BELT = [26, 26, 26, 255]        # 皮带/履带：黑色
C_ROLLER = [176, 183, 195, 255]   # 滚筒：银灰
C_BLUE = [43, 108, 176, 255]      # 工业蓝箱体
C_ORANGE = [221, 107, 32, 255]    # 安全橙（料斗/护罩）
C_GRAIN = [214, 158, 46, 255]     # 粮食物料：黄褐
C_YELLOW = [236, 201, 75, 255]    # 安全黄
C_DARK = [45, 55, 72, 255]        # 深色基座
C_GLASS = [144, 205, 244, 200]    # 观察窗：淡蓝半透明


def paint(m, color):
    """直接赋顶点颜色（每顶点同色），避免 face_colors 转换时依赖 scipy"""
    m.visual = trimesh.visual.ColorVisuals(
        mesh=m,
        vertex_colors=np.tile(np.array(color, dtype=np.uint8), (len(m.vertices), 1)))
    return m


def box(name, extents, xyz, color):
    """创建一个长方体并平移到位"""
    m = trimesh.creation.box(extents=extents)
    m.apply_translation(np.array(xyz, dtype=float))
    paint(m, color)
    m.metadata["name"] = name
    return m


def cylinder(name, radius, height, xyz, color, axis="z", sections=24):
    """创建圆柱体；trimesh 默认轴向为 Z，可旋转换向"""
    m = trimesh.creation.cylinder(radius=radius, height=height, sections=sections)
    if axis == "x":
        m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [0, 1, 0]))
    elif axis == "y":
        m.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 2, [1, 0, 0]))
    m.apply_translation(np.array(xyz, dtype=float))
    paint(m, color)
    m.metadata["name"] = name
    return m


def sphere(name, radius, xyz, color, subdivisions=2):
    m = trimesh.creation.icosphere(subdivisions=subdivisions, radius=radius)
    m.apply_translation(np.array(xyz, dtype=float))
    paint(m, color)
    return m


def export_glb(meshes, filename):
    scene = trimesh.Scene()
    for i, m in enumerate(meshes):
        scene.add_geometry(m, node_name=m.metadata.get("name", f"part_{i}"),
                           geom_name=m.metadata.get("name", f"part_{i}"))
    path = os.path.join(OUT_DIR, filename)
    scene.export(path)
    print("已生成:", path, "几何数:", len(meshes))


def build_belt_conveyor():
    """皮带输送机：长6m × 宽1m，支腿落地，两端滚筒，皮带上有粮食物料"""
    parts = []
    # 两侧机架纵梁
    parts.append(box("side_beam_l", [6.0, 0.18, 0.18], [0, 0.95, 0.46], C_FRAME))
    parts.append(box("side_beam_r", [6.0, 0.18, 0.18], [0, 0.95, -0.46], C_FRAME))
    # 横向托辊（沿 Z 轴，共7根）
    for i, x in enumerate(np.linspace(-2.5, 2.5, 7)):
        parts.append(cylinder(f"idler_{i}", 0.07, 0.9, [x, 0.86, 0], C_ROLLER, axis="z"))
    # 两端传动滚筒
    parts.append(cylinder("head_pulley", 0.22, 0.92, [-2.9, 0.9, 0], C_ROLLER, axis="z"))
    parts.append(cylinder("tail_pulley", 0.22, 0.92, [2.9, 0.9, 0], C_ROLLER, axis="z"))
    # 上下皮带（薄长板）
    parts.append(box("belt_top", [5.8, 0.05, 0.72], [0, 1.02, 0], C_BELT))
    parts.append(box("belt_bottom", [5.8, 0.05, 0.72], [0, 0.62, 0], C_BELT))
    # 驱动电机+减速机（头部橙色方块+圆柱）
    parts.append(box("motor", [0.6, 0.45, 0.45], [-3.2, 0.55, 0.62], C_ORANGE))
    parts.append(cylinder("reducer", 0.18, 0.3, [-2.85, 0.9, 0.62], C_DARK, axis="z"))
    # 4 组支腿（H 形简化为立柱+横撑）
    for x in (-2.4, 2.4):
        parts.append(box("leg_l", [0.14, 0.85, 0.14], [x, 0.42, 0.46], C_FRAME))
        parts.append(box("leg_r", [0.14, 0.85, 0.14], [x, 0.42, -0.46], C_FRAME))
        parts.append(box("cross_bar", [0.14, 0.1, 0.9], [x, 0.12, 0], C_FRAME))
    # 头部卸料罩与导料槽
    parts.append(box("discharge_hood", [0.7, 0.35, 0.8], [-2.9, 1.25, 0], C_YELLOW))
    parts.append(box("feed_chute", [0.9, 0.3, 0.7], [2.2, 1.22, 0], C_ORANGE))
    # 皮带上的粮食物料（若干椭球近似，用小球）
    for i, x in enumerate(np.linspace(0.2, 2.0, 6)):
        s = sphere(f"grain_{i}", 0.12, [x, 1.14, ((-1) ** i) * 0.18], C_GRAIN, subdivisions=2)
        s.apply_scale([1.4, 0.7, 1.0])
        parts.append(s)
    export_glb(parts, "belt_conveyor.glb")


def build_bucket_elevator():
    """斗式提升机：立式高塔 1.2m × 1.2m × 8m，顶部机头、底部进料、出料溜管"""
    parts = []
    # 机座
    parts.append(box("base", [1.4, 0.8, 1.4], [0, 0.4, 0], C_DARK))
    # 立式机筒（正面/背面/两侧板，中间留观察窗带）
    parts.append(box("shell_back", [1.0, 6.2, 0.12], [0, 4.2, -0.44], C_BLUE))
    parts.append(box("shell_front_l", [0.42, 6.2, 0.12], [-0.29, 4.2, 0.44], C_BLUE))
    parts.append(box("shell_front_r", [0.42, 6.2, 0.12], [0.29, 4.2, 0.44], C_BLUE))
    parts.append(box("shell_side_l", [0.12, 6.2, 0.9], [-0.5, 4.2, 0], C_BLUE))
    parts.append(box("shell_side_r", [0.12, 6.2, 0.9], [0.5, 4.2, 0], C_BLUE))
    # 正面观察窗（半透明）
    parts.append(box("window", [0.16, 5.4, 0.04], [0, 4.2, 0.50], C_GLASS))
    # 内部料斗示意（橙色小块沿高度排列，透过观察窗可见）
    for i, y in enumerate(np.linspace(1.6, 6.8, 8)):
        parts.append(box(f"bucket_{i}", [0.22, 0.16, 0.3], [0, y, 0.28], C_ORANGE))
    # 顶部机头罩
    parts.append(box("head_box", [1.3, 1.1, 1.3], [0, 7.85, 0], C_BLUE))
    parts.append(box("head_cap", [1.0, 0.25, 1.0], [0, 8.5, 0], C_DARK))
    parts.append(cylinder("head_pulley", 0.3, 0.9, [0, 7.9, 0], C_ROLLER, axis="z"))
    # 出料溜管（机头侧向斜槽）
    parts.append(box("outlet_pipe", [0.5, 0.5, 1.1], [0, 7.3, 0.95], C_YELLOW))
    parts.append(box("outlet_spout", [0.5, 0.4, 0.8], [0, 6.9, 1.6], C_YELLOW))
    # 机座进料口
    parts.append(box("inlet_hopper", [0.9, 0.5, 0.9], [0, 1.0, 0.95], C_ORANGE))
    # 检修平台与护栏
    parts.append(box("platform", [1.8, 0.08, 1.8], [0, 6.9, 0], C_FRAME))
    for sx in (-0.85, 0.85):
        for sz in (-0.85, 0.85):
            parts.append(box("rail_post", [0.05, 0.7, 0.05], [sx, 7.25, sz], C_YELLOW))
    parts.append(box("rail_top_f", [1.7, 0.05, 0.05], [0, 7.6, 0.85], C_YELLOW))
    parts.append(box("rail_top_b", [1.7, 0.05, 0.05], [0, 7.6, -0.85], C_YELLOW))
    parts.append(box("rail_top_l", [0.05, 0.05, 1.7], [-0.85, 7.6, 0], C_YELLOW))
    parts.append(box("rail_top_r", [0.05, 0.05, 1.7], [0.85, 7.6, 0], C_YELLOW))
    # 爬梯
    for y in np.linspace(1.0, 6.4, 12):
        parts.append(box("ladder_rung", [0.3, 0.04, 0.05], [-0.62, y, 0.52], C_YELLOW))
    parts.append(box("ladder_side_a", [0.05, 5.6, 0.05], [-0.76, 3.7, 0.52], C_YELLOW))
    parts.append(box("ladder_side_b", [0.05, 5.6, 0.05], [-0.48, 3.7, 0.52], C_YELLOW))
    export_glb(parts, "bucket_elevator.glb")


def build_unloader():
    """移动式卸料装置（犁式卸料小车）：行走底座+四轮+机架+犁式卸料臂+溜槽+电机"""
    parts = []
    # 行走底架
    parts.append(box("chassis", [2.0, 0.25, 1.3], [0, 0.55, 0], C_DARK))
    # 四个行走轮
    for x in (-0.75, 0.75):
        for z in (-0.7, 0.7):
            parts.append(cylinder("wheel", 0.2, 0.12, [x, 0.2, z], C_BELT, axis="z"))
    # 上部机架平台
    parts.append(box("platform", [1.7, 0.15, 1.1], [0, 1.15, 0], C_FRAME))
    # 立柱
    for x in (-0.7, 0.7):
        for z in (-0.45, 0.45):
            parts.append(box("post", [0.12, 0.6, 0.12], [x, 0.85, z], C_FRAME))
    # 犁式卸料臂（V 形犁刀，用两块斜板表示）
    plow_l = box("plow_l", [0.9, 0.08, 0.35], [-0.25, 1.55, 0.28], C_YELLOW)
    plow_l.apply_transform(trimesh.transformations.rotation_matrix(np.pi / 5, [0, 1, 0]))
    plow_r = box("plow_r", [0.9, 0.08, 0.35], [-0.25, 1.55, -0.28], C_YELLOW)
    plow_r.apply_transform(trimesh.transformations.rotation_matrix(-np.pi / 5, [0, 1, 0]))
    parts.extend([plow_l, plow_r])
    # 卸料溜槽（两侧橙色斗）
    parts.append(box("chute_l", [0.5, 0.5, 0.4], [0.55, 1.2, 0.75], C_ORANGE))
    parts.append(box("chute_r", [0.5, 0.5, 0.4], [0.55, 1.2, -0.75], C_ORANGE))
    # 液压站/电机箱
    parts.append(box("power_box", [0.6, 0.5, 0.6], [-0.55, 0.9, 0], C_ORANGE))
    # 液压推杆
    parts.append(cylinder("hydraulic", 0.05, 0.6, [-0.1, 1.35, 0], C_ROLLER, axis="y"))
    # 安全护栏（端部）
    parts.append(box("guard_l", [0.08, 0.6, 1.2], [-0.9, 1.5, 0], C_YELLOW))
    parts.append(box("guard_r", [0.08, 0.6, 1.2], [0.9, 1.5, 0], C_YELLOW))
    # 物料堆（下方两小堆）
    for i, (x, z) in enumerate([(0.7, 0.75), (0.7, -0.75)]):
        s = sphere(f"grain_pile_{i}", 0.28, [x, 0.28, z], C_GRAIN, subdivisions=2)
        s.apply_scale([1.2, 0.7, 1.2])
        parts.append(s)
    export_glb(parts, "unloader.glb")


if __name__ == "__main__":
    os.makedirs(OUT_DIR, exist_ok=True)
    build_belt_conveyor()
    build_bucket_elevator()
    build_unloader()
    print("全部设备模型生成完成。")
