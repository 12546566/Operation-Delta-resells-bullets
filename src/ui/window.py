"""窗口管理模块"""
import logging
import time
from typing import Optional

import pyautogui
import pygetwindow as gw
from PIL import Image

from ..config.models import WindowConfig

logger = logging.getLogger(__name__)


class WindowError(Exception):
    """窗口错误"""
    pass


class WindowManager:
    """游戏窗口管理器"""

    WINDOW_TITLE = "三角洲行动"

    def __init__(self, config: WindowConfig):
        self.config = config
        self._window: gw.Window | None = None
        self._window_type: str = "window"  # "window" 或 "borderless_window"

    @property
    def window(self) -> gw.Window:
        """获取窗口对象"""
        if self._window is None:
            raise WindowError("窗口未初始化，请先调用 find_and_resize()")
        return self._window

    @property
    def window_type(self) -> str:
        """获取窗口类型"""
        return self._window_type

    @property
    def region(self) -> tuple[int, int, int, int]:
        """获取窗口区域 (left, top, width, height)"""
        w = self.window
        return (w.left, w.top, w.width, w.height)

    @property
    def width(self) -> int:
        """窗口宽度"""
        return self.window.width

    @property
    def height(self) -> int:
        """窗口高度"""
        return self.window.height

    def find_and_resize(self) -> "WindowManager":
        """
        查找游戏窗口并调整大小
        
        Returns:
            self 支持链式调用
        """
        try:
            windows = gw.getWindowsWithTitle(self.WINDOW_TITLE)
            if not windows:
                raise WindowError(f"未找到游戏窗口: {self.WINDOW_TITLE}")

            self._window = windows[0]
            logger.info(f"找到游戏窗口: {self._window.title}")

            # 调整窗口大小和位置
            self._window.resizeTo(self.config.width, self.config.height)
            self._window.moveTo(0, 0)
            time.sleep(0.5)  # 等待窗口调整完成

            logger.info(
                f"窗口已调整: {self._window.width}x{self._window.height} "
                f"at ({self._window.left}, {self._window.top})"
            )

            return self

        except Exception as e:
            raise WindowError(f"窗口初始化失败: {e}") from e

    def detect_window_type(self, check_image_path: str = "img/sanjiaozhou.png") -> str:
        """
        检测窗口类型（窗口模式或无窗口模式）
        
        Args:
            check_image_path: 用于检测的锚点图片路径
            
        Returns:
            "window" 或 "borderless_window"
        """
        try:
            import os
            if not os.path.exists(check_image_path):
                logger.warning(f"检测图片不存在: {check_image_path}，默认使用 window 模式")
                self._window_type = "window"
                return self._window_type

            # 尝试在屏幕上查找图片
            location = pyautogui.locateOnScreen(
                check_image_path,
                confidence=0.8,
                region=self.region
            )

            if location:
                self._window_type = "window"
                logger.info("检测到窗口模式")
            else:
                self._window_type = "borderless_window"
                logger.info("检测到无窗口模式")

            return self._window_type

        except Exception as e:
            logger.warning(f"窗口类型检测失败: {e}，默认使用 window 模式")
            self._window_type = "window"
            return self._window_type

    def screenshot(self) -> Image.Image:
        """截取窗口区域截图"""
        return pyautogui.screenshot(region=self.region)

    def is_foreground(self) -> bool:
        """检查窗口是否在前台"""
        try:
            return self.window.isActive
        except Exception:
            return False

    def activate(self) -> None:
        """激活窗口"""
        try:
            self.window.activate()
            time.sleep(0.2)
        except Exception as e:
            logger.warning(f"激活窗口失败: {e}")

    def __enter__(self) -> "WindowManager":
        """上下文管理器入口"""
        self.find_and_resize()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        """上下文管理器出口"""
        pass
