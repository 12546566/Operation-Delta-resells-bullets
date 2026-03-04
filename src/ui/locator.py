"""图像定位模块"""
import logging
import time
from typing import Optional

import pyautogui
from PIL import Image
from pyautogui import ImageNotFoundException

logger = logging.getLogger(__name__)


class LocatorError(Exception):
    """定位错误"""
    pass


class ImageLocator:
    """图像定位器"""

    def __init__(
        self,
        screen_region: tuple[int, int, int, int],
        default_confidence: float = 0.95,
        min_confidence: float = 0.8
    ):
        """
        初始化定位器
        
        Args:
            screen_region: 搜索区域 (left, top, width, height)
            default_confidence: 默认匹配度
            min_confidence: 最低匹配度
        """
        self.screen_region = screen_region
        self.default_confidence = default_confidence
        self.min_confidence = min_confidence

    def locate(
        self,
        image_path: str,
        confidence: float | None = None,
        min_confidence: float | None = None
    ) -> pyautogui.Point:
        """
        查找图片中心坐标，自动降低匹配度重试
        
        Args:
            image_path: 图片路径
            confidence: 初始匹配度，None 使用默认值
            min_confidence: 最低匹配度，None 使用默认值
            
        Returns:
            图片中心坐标
            
        Raises:
            ImageNotFoundException: 未找到图片
        """
        conf = confidence or self.default_confidence
        min_conf = min_confidence or self.min_confidence

        original_image = Image.open(image_path)

        current_conf = conf
        while current_conf >= min_conf:
            try:
                center = pyautogui.locateCenterOnScreen(
                    original_image,
                    confidence=current_conf,
                    region=self.screen_region
                )
                if center is not None:
                    return center
            except ImageNotFoundException:
                pass
            current_conf -= 0.01

        raise ImageNotFoundException(
            f"未能找到图片 {image_path}，已尝试最低匹配度 {min_conf}"
        )

    def exists(
        self,
        image_path: str,
        confidence: float | None = None
    ) -> bool:
        """检查图片是否在屏幕上"""
        try:
            self.locate(image_path, confidence=confidence)
            return True
        except ImageNotFoundException:
            return False

    def find_with_scroll(
        self,
        image_path: str,
        scroll_direction: int = -100,
        timeout: float = 10.0,
        confidence: float | None = None,
        check_interval: float = 0.5
    ) -> Optional[pyautogui.Point]:
        """
        通过滚动查找图片
        
        Args:
            image_path: 图片路径
            scroll_direction: 滚动方向和幅度（负数向下）
            timeout: 超时时间（秒）
            confidence: 匹配度
            check_interval: 检查间隔
            
        Returns:
            找到返回坐标，超时返回 None
        """
        start_time = time.time()

        while time.time() - start_time < timeout:
            try:
                return self.locate(image_path, confidence=confidence)
            except ImageNotFoundException:
                # 滚动后继续查找
                pyautogui.scroll(scroll_direction)
                time.sleep(check_interval)

        return None


class UIController:
    """UI 控制器（鼠标点击等操作）"""

    def __init__(self, click_delay: float = 0.1):
        self.click_delay = click_delay

    def move_to(self, x: float, y: float) -> None:
        """移动鼠标到指定坐标"""
        pyautogui.moveTo(int(x), int(y))

    def click(self, delay: float | None = None) -> None:
        """点击鼠标"""
        pyautogui.click()
        time.sleep(delay or self.click_delay)

    def click_at(self, x: float, y: float, delay: float | None = None) -> None:
        """移动到指定位置并点击"""
        self.move_to(x, y)
        self.click(delay)

    def press_esc(self, delay: float | None = None) -> None:
        """按 ESC 键"""
        pyautogui.press("esc")
        time.sleep(delay or self.click_delay)

    def scroll(self, amount: int) -> None:
        """滚动鼠标滚轮"""
        pyautogui.scroll(amount)
        time.sleep(0.1)


class MenuNavigator:
    """菜单导航器"""

    def __init__(
        self,
        locator: ImageLocator,
        controller: UIController,
        menu_button_paths: dict[str, str]
    ):
        self.locator = locator
        self.controller = controller
        self.menu_button_paths = menu_button_paths

    def click_image(
        self,
        image_key: str,
        confidence: float | None = None,
        scroll: bool = False,
        scroll_direction: int = -100,
        timeout: float = 10.0
    ) -> bool:
        """
        点击菜单图片
        
        Args:
            image_key: 图片配置键名
            confidence: 匹配度
            scroll: 是否允许滚动查找
            scroll_direction: 滚动方向
            timeout: 超时时间
            
        Returns:
            是否成功点击
        """
        image_path = self.menu_button_paths.get(image_key)
        if not image_path:
            logger.error(f"未知的图片键: {image_key}")
            return False

        try:
            if scroll:
                point = self.locator.find_with_scroll(
                    image_path,
                    scroll_direction=scroll_direction,
                    timeout=timeout,
                    confidence=confidence
                )
            else:
                point = self.locator.locate(image_path, confidence=confidence)

            if point:
                self.controller.click_at(point.x, point.y)
                return True
            return False

        except ImageNotFoundException:
            logger.warning(f"未找到图片: {image_path}")
            return False

    def ensure_menu_expanded(
        self,
        menu_key: str,
        sub_menu_path: str,
        scroll_direction: int = -200
    ) -> bool:
        """
        确保左侧菜单已展开
        
        Args:
            menu_key: 菜单键名（如 "yaoshi"）
            sub_menu_path: 子菜单图片路径（用于判断是否已展开）
            scroll_direction: 滚动方向
            
        Returns:
            是否成功展开
        """
        # 先检查菜单是否可见
        if not self.locator.exists(self.menu_button_paths[menu_key]):
            # 需要滚动查找
            self.click_image(
                menu_key,
                scroll=True,
                scroll_direction=scroll_direction,
                confidence=0.75
            )

        # 检查子菜单是否存在，判断菜单是否已展开
        if not self.locator.exists(sub_menu_path):
            # 菜单未展开，点击展开
            self.click_image(menu_key, confidence=0.75)

        return True

    def navigate_to_market(self) -> bool:
        """导航到交易行购买页面"""
        # 点击交易行按钮
        if not self.click_image("jiaoyihang", scroll=True, confidence=0.75):
            logger.error("无法找到交易行按钮")
            return False

        # 确保在购买页面
        if not self.click_image("buy_menu"):
            logger.warning("无法找到购买菜单锚点")

        return True
