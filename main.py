"""mxPixel - 图像编辑器"""

import sys
from PyQt5.QtWidgets import QApplication  # pylint: disable=no-name-in-module
from editor import ImageEditor


def main():
    """程序入口：创建应用和主窗口并进入事件循环"""
    app = QApplication(sys.argv)  # noqa: E0611 - PyQt5 C extension
    app.setStyle('Fusion')

    window = ImageEditor()
    window.show()

    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
