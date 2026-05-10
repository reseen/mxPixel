"""
配置管理模块 - 负责读取和写入 res/config.ini
"""

import os
import configparser


class ConfigManager:
    """管理 mxPixel 的配置文件 (res/config.ini)

    配置项:
        work_dir     - 工作目录（图片存放路径）
        backup_dir   - 备份目录（支持相对路径，相对于 work_dir）
        watermark    - 水印图片路径
        pixel_size   - 默认马赛克像素大小
        auto_save    - 是否自动保存（切换图片/关闭前）
    """

    # 配置文件名（相对于项目根目录）
    CONFIG_DIR = 'res'
    CONFIG_FILE = 'config.ini'

    def __init__(self, base_dir=None):
        """
        Args:
            base_dir: 项目根目录，默认为该文件所在目录的上级
        """
        if base_dir is None:
            base_dir = os.path.dirname(os.path.abspath(__file__))
        self._config_path = os.path.join(base_dir, self.CONFIG_DIR, self.CONFIG_FILE)
        self._work_dir_cache = None

    # ---- 读取方法 ----

    def read_work_dir(self) -> str:
        """读取工作目录路径"""
        return self._get('default', 'work_dir')

    def read_pixel_size(self) -> int:
        """读取默认马赛克像素大小"""
        return self._getint('default', 'pixel_size')

    def read_backup_dir(self, work_dir: str = None) -> str:
        """
        读取备份目录路径（相对路径会基于 work_dir 解析为绝对路径）

        Args:
            work_dir: 工作目录，用于解析相对路径。为 None 时使用配置中的 work_dir
        """
        raw = self._get('default', 'backup_dir')
        if not os.path.isabs(raw):
            base = work_dir or self.read_work_dir()
            if base:
                raw = os.path.join(base, raw)
                raw = os.path.normpath(raw)
        return raw

    def read_watermark_path(self) -> str:
        """读取水印图片路径"""
        return self._get('default', 'watermark')

    def read_auto_save(self) -> bool:
        """读取自动保存开关"""
        try:
            return self._getboolean('default', 'auto_save')
        except (configparser.NoOptionError, ValueError):
            return False

    # ---- 写入方法 ----

    def update_work_dir(self, new_dir: str):
        """更新 config.ini 中的 work_dir"""
        self._set('default', 'work_dir', new_dir)

    # ---- 内部方法 ----

    def _read_config(self) -> configparser.ConfigParser:
        """读取并返回 ConfigParser 实例"""
        config = configparser.ConfigParser()
        config.read(self._config_path, encoding='utf-8')
        return config

    def _write_config(self, config: configparser.ConfigParser):
        """将 ConfigParser 写入文件"""
        with open(self._config_path, 'w', encoding='utf-8') as f:
            config.write(f)

    def _get(self, section: str, key: str) -> str:
        """获取字符串配置值"""
        return self._read_config().get(section, key)

    def _getint(self, section: str, key: str) -> int:
        """获取整数配置值"""
        return self._read_config().getint(section, key)

    def _getboolean(self, section: str, key: str) -> bool:
        """获取布尔配置值"""
        return self._read_config().getboolean(section, key)

    def _set(self, section: str, key: str, value: str):
        """设置配置值并写入文件"""
        config = self._read_config()
        config.set(section, key, value)
        self._write_config(config)
