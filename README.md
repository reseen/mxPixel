# mxPixel

使用 MarkDown 编写手册类文档，配图经常是从系统截图编辑然后直接粘贴进文档中，但截图过程中，如果有一些敏感信息没有及时处理，就会导致文档中出现一些敏感信息。这种情况下需要对图像进行二次处理，以消除敏感信息。

通常的处理方法是在 assets 目录中，逐张检查图片，然后通过 photoshop 等工具处理，但对于快速处理多张图片来说，这太重了，效率不高，而且容易遗漏，心智负担重。Windows 自带的画图工具足够轻量，不能够支持马赛克处理。pixpin 这类截图工具，能够快速打开图片并且二次加工，但是保存时还需要对文件重命名，效率终究还是差一些。

基于上述需求，开发此轻量级图像处理工具，基于 PyQt5 开发。支持图片浏览、区域模糊（马赛克）、水印合成等文档校对过程中使用频率最高的编辑操作。

![Python](https://img.shields.io/badge/Python-3.9+-blue)
![PyQt5](https://img.shields.io/badge/PyQt5-5.15+-green)
![Platform](https://img.shields.io/badge/Platform-Windows-lightgrey)

## 功能特性

| 功能 | 说明 |
|------|------|
| **图片浏览** | 左侧文件列表，双列显示文件名和创建时间，按时间倒序排列 |
| **区域模糊** | 框选图像区域后自动应用马赛克效果，支持调节像素大小 |
| **水印合成** | PNG 透明水印拖拽放置，支持缩放调整大小 |
| **画布交互** | 鼠标拖动平移、滚轮缩放、右键还原 |
| **文件管理** | 处理前自动备份原图，支持自动保存或手动确认 |
| **配置持久化** | 通过 `config.ini` 管理工作目录、水印路径等参数 |

## 项目结构

```
mxPixel/
├── main.py                 # 程序入口
├── editor.py               # 主窗口 (ImageEditor)
├── config.py               # 配置管理模块
├── requirements.txt        # Python 依赖
├── res/                    # 资源目录
│   ├── config.ini          # 运行时配置文件
│   ├── pixel.ico           # 应用图标
│   └── *.png               # UI 图标资源
├── widgets/                # 自定义控件
│   ├── __init__.py
│   └── image_label.py      # 图像画板控件 (ImageLabel)
└── main.spec               # PyInstaller 打包配置
```

## 快速开始

### 环境要求

- Python 3.9+
- Windows 10+

### 安装依赖

```bash
pip install -r requirements.txt
```

> **依赖列表：**
> - `PyQt5>=5.15.0` — GUI 框架
> - `opencv-python>=4.5.0` — 图像处理（模糊、水印合成）
> - `numpy>=1.21.0` — 数值计算

### 配置

首次运行前需编辑 `res/config.ini`：

```ini
[default]
# 工作目录：存放待处理图片的文件夹路径
work_dir = C:/Your/Image/Folder
# 水印图片路径：PNG 格式，支持透明通道
watermark = E:/watermark.png
# 备份目录：处理后原图的备份保存位置（如果使用相对路径，则相对于 work_dir 目录）
backup_dir = ./Backup
# 模糊像素大小：区域模糊时的马赛克块尺寸（像素）
pixel_size = 50
# 是否自动保存（如打开该项，在加载下一张图片时，会自动保存上一张图片的编辑结果）
auto_save = true
```

### 运行

```bash
python main.py
```

## 打包为可执行文件

使用 PyInstaller 打包：

```bash
pyinstaller --clean main.spec
```

打包产物位于 `dist/mxPixel/` 目录。

## 使用说明

| 操作 | 方式 |
|------|------|
| 切换图片 | 点击左侧文件列表 |
| 平移画布 | 鼠标左键拖拽 |
| 缩放画布 | 鼠标滚轮 |
| 区域模糊 | 选择「模糊」模式 → 框选区域 → 松开鼠标完成 |
| 放置水印 | 选择「水印」模式 → 点击放置 → 滚轮调整大小 → 松开确认 |
| 还原位置 | 鼠标右键菜单 |
| 调节马赛克粒度 | 拖动底部滑块 |
| 刷新文件列表 | 点击工具栏刷新按钮 |

## 功能快捷键

| 快捷键 | 功能 |
|--------|------|
| `Alt+1` | 切换到拖动模式 |
| `Alt+2` | 切换到模糊模式 |
| `Alt+3` | 切换到水印模式 |
| `Ctrl+S` | 保存当前图片 |
| `Ctrl+Z` | 撤销上一次操作 |
| `Ctrl+R` | 还原当前图片到原始状态 |
| 绘图区域鼠标左键拖拽 | 平移画布 / 框选区域 |
| 绘图区域鼠标滚轮 | 缩放画布 / 调整水印大小 |
| 绘图区域鼠标右键 | 还原画布位置 |
| 文件列表鼠标右键 | 弹出菜单 |

## 开发

```bash
# 进入虚拟环境
.\venv\Scripts\activate

# 运行程序
python main.py

# 打包发布
pyinstaller --clean main.spec
```

## License

MIT
