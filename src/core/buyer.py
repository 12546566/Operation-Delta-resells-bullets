"""购买逻辑模块"""
import logging
import time
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal, Optional

import numpy as np
import pyautogui

from ..config.models import (
    BuyItemConfig,
    BuyButtonsConfig,
    OneTimeBuyNumMapping,
    WindowRegionConfig,
)
from ..core.state import StateManager
from ..ocr.engine import OCREngine, ScreenOCR
from ..ui.locator import UIController, ImageLocator

logger = logging.getLogger(__name__)


@dataclass
class BuyResult:
    """购买结果"""
    success: bool
    item_name: str
    bought_name: str | None = None
    price: int | None = None
    quantity: int = 0
    message: str = ""


class ItemBuyer:
    """物品购买器"""

    def __init__(
        self,
        state_manager: StateManager,
        ocr_engine: OCREngine,
        screen_ocr: ScreenOCR,
        ui_controller: UIController,
        image_locator: ImageLocator,
        buy_button_positions: BuyButtonsConfig,
        quantity_mapping: OneTimeBuyNumMapping,
        name_region: WindowRegionConfig,
        price_region: WindowRegionConfig,
        window_type: str,
        max_premium: float = 0.1,
        menu_button_paths: dict[str, str] | None = None,
    ):
        self.state = state_manager
        self.ocr_engine = ocr_engine
        self.screen_ocr = screen_ocr
        self.ui = ui_controller
        self.locator = image_locator
        self.buy_buttons = buy_button_positions
        self.quantity_mapping = quantity_mapping
        self.name_region = name_region
        self.price_region = price_region
        self.window_type = window_type
        self.max_premium = max_premium
        self.menu_button_paths = menu_button_paths or {}

    def _calculate_position_coords(
        self,
        position: str,
        screen_width: int,
        screen_height: int
    ) -> tuple[float, float]:
        """计算物品位置坐标"""
        # position 格式为 "行-列"，如 "1-2"
        from ..config.loader import get_config_loader

        sys_config = get_config_loader().load_sys_config()
        pos_map = sys_config.position_mapping

        if position not in pos_map:
            raise ValueError(f"未知的位置: {position}")

        coords = pos_map[position]
        x = coords[0] * screen_width
        y = coords[1] * screen_height
        return (x, y)

    def _check_name_similarity(self, name1: str, name2: str) -> float:
        """检查两个名称的相似度"""
        # 清理名称（去掉空格和引号）
        clean1 = name1.replace("'", "").replace('"', "").replace(" ", "")
        clean2 = name2.replace("'", "").replace('"', "").replace(" ", "")
        return SequenceMatcher(None, clean1, clean2).ratio()

    def _get_buy_button_coords(
        self,
        item_type: Literal["key_card", "bullet"],
        quantity_level: str
    ) -> tuple[float, float]:
        """获取购买按钮坐标"""
        buttons = self.buy_buttons.key_card if item_type == "key_card" else self.buy_buttons.bullet
        window_buttons = buttons.window if self.window_type == "window" else buttons.borderless_window

        coords = getattr(window_buttons, quantity_level)
        return (coords[0], coords[1])

    def _get_buy_confirm_coords(
        self,
        item_type: Literal["key_card", "bullet"]
    ) -> tuple[float, float]:
        """获取确认购买按钮坐标"""
        buttons = self.buy_buttons.key_card if item_type == "key_card" else self.buy_buttons.bullet
        window_buttons = buttons.window if self.window_type == "window" else buttons.borderless_window

        return (window_buttons.buy[0], window_buttons.buy[1])

    def buy_item(
        self,
        item_config: BuyItemConfig,
        item_type: Literal["key_card", "bullet"],
        screen_width: int,
        screen_height: int
    ) -> BuyResult:
        """
        购买单个物品
        
        Args:
            item_config: 物品配置
            item_type: 物品类型
            screen_width: 屏幕宽度
            screen_height: 屏幕高度
            
        Returns:
            购买结果
        """
        self.state.record_attempt()

        # 检查是否已到达购买上限
        if item_config.buyed_times >= item_config.buy_times_limit:
            msg = f"{item_config.name} 已达到购买上限 ({item_config.buyed_times}/{item_config.buy_times_limit})"
            logger.info(msg)
            self.state.record_skip()
            return BuyResult(success=False, item_name=item_config.name, message=msg)

        try:
            # 1. 点击物品位置
            x, y = self._calculate_position_coords(
                item_config.position, screen_width, screen_height
            )
            self.ui.click_at(x, y, delay=0.2)

            # 2. 截图并识别
            screenshot = np.array(pyautogui.screenshot())
            screenshot = screenshot[:, :, ::-1].copy()  # RGB -> BGR

            # 3. 识别物品名称和价格
            item_name = self.screen_ocr.recognize_item_name(
                screenshot, self.name_region, self.window_type
            )
            current_price = self.screen_ocr.recognize_item_price(
                screenshot, self.price_region, self.window_type
            )

            if item_name is None:
                msg = "无法识别物品名称"
                logger.warning(msg)
                self.ui.press_esc()
                return BuyResult(success=False, item_name=item_config.name, message=msg)

            if current_price is None:
                msg = "无法识别物品价格"
                logger.warning(msg)
                self.ui.press_esc()
                return BuyResult(success=False, item_name=item_config.name, message=msg)

            # 4. 检查名称相似度
            similarity = self._check_name_similarity(item_name, item_config.name)
            logger.info(
                f"物品: {item_name} vs {item_config.name}, 相似度: {similarity:.2%}"
            )

            if similarity < 0.8:
                msg = f"名称相似度不足 ({similarity:.2%} < 80%)"
                logger.info(msg)
                self.ui.press_esc()
                self.state.record_skip()
                return BuyResult(success=False, item_name=item_config.name, message=msg)

            # 5. 计算价格信息
            ideal_price = item_config.ideal_price
            max_price = ideal_price * (1 + self.max_premium)
            premium = (current_price / ideal_price) - 1

            logger.info(
                f"价格: 理想={ideal_price}, 当前={current_price}, "
                f"溢价={premium*100:.2f}%, 最高溢价={self.max_premium*100:.1f}%"
            )

            # 6. 判断是否购买
            if current_price > max_price:
                msg = f"价格过高 ({current_price} > {max_price:.0f})"
                logger.info(msg)
                self.ui.press_esc()
                self.state.record_skip()
                return BuyResult(
                    success=False,
                    item_name=item_config.name,
                    price=current_price,
                    message=msg
                )

            # 7. 执行购买
            quantity_level = item_config.one_time_buy_num
            quantity = getattr(
                self.quantity_mapping.key_card if item_type == "key_card" else self.quantity_mapping.bullet,
                quantity_level
            )

            # 点击数量按钮
            btn_x, btn_y = self._get_buy_button_coords(item_type, quantity_level)
            self.ui.click_at(
                btn_x * screen_width,
                btn_y * screen_height
            )

            # 点击确认按钮
            confirm_x, confirm_y = self._get_buy_confirm_coords(item_type)
            self.ui.click_at(
                confirm_x * screen_width,
                confirm_y * screen_height,
                delay=0.1
            )

            # 8. 检查购买结果
            if self.locator.exists(self.menu_button_paths.get("buy_failed", "")):
                msg = "购买失败，最低价格已售罄"
                logger.info(msg)
                self.ui.press_esc()
                self.state.record_failure()
                return BuyResult(
                    success=False,
                    item_name=item_config.name,
                    price=current_price,
                    message=msg
                )

            # 购买成功
            msg = f"成功购买 {item_name}，价格: {current_price}"
            logger.info(msg)
            self.state.record_success()

            self.ui.press_esc()
            return BuyResult(
                success=True,
                item_name=item_config.name,
                bought_name=item_name,
                price=current_price,
                quantity=quantity,
                message=msg
            )

        except InterruptedError:
            raise
        except Exception as e:
            msg = f"购买过程出错: {e}"
            logger.error(msg)
            self.state.record_failure()
            try:
                self.ui.press_esc()
            except Exception:
                pass
            return BuyResult(success=False, item_name=item_config.name, message=msg)


class CategoryBuyer:
    """类别批量购买器"""

    def __init__(
        self,
        item_buyer: ItemBuyer,
        state_manager: StateManager,
        ui_controller: UIController,
        image_locator: ImageLocator,
        menu_navigator,
        max_time_per_item: int = 600,
    ):
        self.item_buyer = item_buyer
        self.state = state_manager
        self.ui = ui_controller
        self.locator = image_locator
        self.navigator = menu_navigator
        self.max_time_per_item = max_time_per_item

    def buy_category(
        self,
        items_dict: dict[str, list[BuyItemConfig]],
        item_type: Literal["key_card", "bullet"],
        menu_name: Literal["yaoshi", "danyao"],
        category_name: str,
        map_name_mapping: dict[str, str] | None = None,
        screen_width: int = 1920,
        screen_height: int = 1080,
    ) -> None:
        """
        批量购买一个类别的物品
        
        Args:
            items_dict: 物品字典 {类别: [物品列表]}
            item_type: 物品类型
            menu_name: 菜单名称
            category_name: 类别显示名称
            map_name_mapping: 地图名称映射（房卡用）
            screen_width: 屏幕宽度
            screen_height: 屏幕高度
        """
        logger.info(f"<{'='*20} 开始购买 {category_name} {'='*20}>")

        # 确保菜单展开
        sub_menu_check = (
            "img/key_card/ling_hao_da_ba.png" if item_type == "key_card"
            else "img/bullet/.50 AE.png"
        )
        scroll_dir = -200 if item_type == "key_card" else 200
        self.navigator.ensure_menu_expanded(menu_name, sub_menu_check, scroll_dir)

        for type_name, items in items_dict.items():
            if not self.state.is_running:
                logger.info("Bot 已停止，中断购买")
                break

            # 显示当前类别
            if item_type == "key_card" and map_name_mapping:
                display_name = map_name_mapping.get(type_name, type_name)
                logger.info(f"当前地图: {display_name}")
            else:
                logger.info(f"当前类型: {type_name}")

            # 查找并点击类别
            type_image = f"img/{item_type}/{type_name}.png"
            if not self.locator.find_with_scroll(type_image, scroll_direction=-200):
                logger.warning(f"未找到类别图片: {type_image}")
                continue

            # 点击类别
            center = self.locator.locate(type_image)
            self.ui.click_at(center.x, center.y)

            # 逐个购买物品
            for item in items:
                if not self.state.is_running:
                    break

                logger.info(f"购买物品: {item.name}")
                start_time = time.time()

                while (
                    item.buyed_times < item.buy_times_limit
                    and self.state.is_running
                    and time.time() - start_time < self.max_time_per_item
                ):
                    result = self.item_buyer.buy_item(
                        item, item_type, screen_width, screen_height
                    )

                    if result.success:
                        item.buyed_times += 1
                        logger.info(
                            f"{item.name} 购买成功 ({item.buyed_times}/{item.buy_times_limit})"
                        )
                    elif "相似度不足" in result.message or "价格过高" in result.message:
                        # 这些错误不需要重试
                        break

                if time.time() - start_time >= self.max_time_per_item:
                    logger.warning(f"{item.name} 购买超时")

            # 返回左侧菜单
            self.ui.move_to(screen_width * 0.1, screen_height * 0.5)
            time.sleep(0.1)

        logger.info(f"<{'='*20} 购买 {category_name} 完成 {'='*20}>")
