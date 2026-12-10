"""去除截图中的斜向浅灰半透明文字水印。

原理：水印是近中性色的浅灰笔画，叠加在白色/浅色背景上会形成
“局部背景比像素本身亮一点点”的细线结构。用局部中值滤波估计背景，
结合色度（通道差）与亮度差提取水印掩码，再用 OpenCV inpaint 修复。
"""

from pathlib import Path

import cv2
import numpy as np

BASE_DIR = Path(__file__).resolve().parent
INPUT_PATH = BASE_DIR / "test.png"
OUTPUT_PATH = BASE_DIR / "output.png"


def build_watermark_mask(image: np.ndarray) -> np.ndarray:
    """生成水印区域的二值掩码（255 表示需要修复的像素）。"""
    img = image.astype(np.float32)
    b, g, r = cv2.split(img)

    # 色度：水印是近中性灰，通道间差异很小
    chroma = np.maximum.reduce([np.abs(b - g), np.abs(g - r), np.abs(b - r)])
    gray = (b + g + r) / 3.0

    # 用大窗口中值估计局部背景：细笔画水印会被抹掉，背景保留
    bg = cv2.medianBlur(image, 21)
    bg_gray = bg.astype(np.float32).mean(axis=2)
    delta = bg_gray - gray

    mask = (
        (chroma < 21)
        & (delta > 3)
        & (delta < 50)
        & (gray > 195)
        & (bg_gray > 225)
    ).astype(np.uint8) * 255

    # 保护深色文字/图标：水印与其笔画重叠时不做修复，避免文字被误删
    dark = (gray < 160).astype(np.uint8) * 255
    dark = cv2.dilate(dark, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    mask = cv2.subtract(mask, dark)

    # 排除水平/垂直的 UI 长直线（输入框边框、分隔线）——水印是斜向笔画
    horizontal = cv2.morphologyEx(
        mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (21, 1))
    )
    vertical = cv2.morphologyEx(
        mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (1, 21))
    )
    lines = cv2.bitwise_or(horizontal, vertical)
    mask = cv2.subtract(mask, lines)

    # 闭运算连接断裂笔画，轻微膨胀覆盖抗锯齿边缘
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    mask = cv2.dilate(mask, kernel, iterations=1)
    return mask


def remove_watermark(image: np.ndarray) -> np.ndarray:
    mask = build_watermark_mask(image)
    return cv2.inpaint(image, mask, 3, cv2.INPAINT_TELEA)


def main() -> None:
    image = cv2.imread(str(INPUT_PATH))
    if image is None:
        raise FileNotFoundError(f"无法读取图片: {INPUT_PATH}")

    result = remove_watermark(image)
    cv2.imwrite(str(OUTPUT_PATH), result)
    print(f"已去除水印，结果保存至: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
