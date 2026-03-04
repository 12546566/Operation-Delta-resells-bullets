"""配置加载器"""
import json
import os
from pathlib import Path

from pydantic import ValidationError

from .models import ItemsConfig, SysConfig, AppConfig


class ConfigLoadError(Exception):
    """配置加载错误"""
    pass


class ConfigLoader:
    """配置加载器"""

    def __init__(self, config_dir: str = "config"):
        self.config_dir = Path(config_dir)
        self._items_config: ItemsConfig | None = None
        self._sys_config: SysConfig | None = None
        self._app_config: AppConfig | None = None

    def _load_json(self, filename: str) -> dict:
        """加载 JSON 文件"""
        filepath = self.config_dir / filename
        if not filepath.exists():
            raise ConfigLoadError(f"配置文件不存在: {filepath}")

        try:
            with open(filepath, "r", encoding="utf-8") as f:
                return json.load(f)
        except json.JSONDecodeError as e:
            raise ConfigLoadError(f"JSON 格式错误 ({filename}): {e}")
        except Exception as e:
            raise ConfigLoadError(f"读取配置文件失败 ({filename}): {e}")

    def load_sys_config(self) -> SysConfig:
        """加载系统配置"""
        if self._sys_config is None:
            data = self._load_json("sys_info.json")
            try:
                self._sys_config = SysConfig.model_validate(data)
            except ValidationError as e:
                raise ConfigLoadError(f"系统配置格式错误:\n{e}")
        return self._sys_config

    def load_items_config(self) -> ItemsConfig:
        """加载物品配置"""
        if self._items_config is None:
            data = self._load_json("buy_items_info.json")
            try:
                self._items_config = ItemsConfig.model_validate(data)
            except ValidationError as e:
                raise ConfigLoadError(f"物品配置格式错误:\n{e}")
        return self._items_config

    def load_app_config(self) -> AppConfig:
        """加载应用配置（支持环境变量）"""
        if self._app_config is None:
            # 从环境变量读取配置
            tesseract_path = os.getenv("TESSERACT_PATH")
            self._app_config = AppConfig(
                ocr={"tesseract_path": tesseract_path}
            )
        return self._app_config

    def save_items_config(self, config: ItemsConfig) -> None:
        """保存物品配置（用于更新购买次数等）"""
        filepath = self.config_dir / "buy_items_info.json"
        try:
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(config.model_dump(), f, ensure_ascii=False, indent=2)
        except Exception as e:
            raise ConfigLoadError(f"保存物品配置失败: {e}")

    def reload(self) -> None:
        """重新加载所有配置"""
        self._items_config = None
        self._sys_config = None
        self._app_config = None


# 全局配置加载器实例
_config_loader: ConfigLoader | None = None


def get_config_loader(config_dir: str = "config") -> ConfigLoader:
    """获取配置加载器单例"""
    global _config_loader
    if _config_loader is None:
        _config_loader = ConfigLoader(config_dir)
    return _config_loader


def reset_config_loader() -> None:
    """重置配置加载器（用于测试）"""
    global _config_loader
    _config_loader = None
