"""Bot 主控类"""
import logging
import time
from typing import Callable

import keyboard

from ..config.loader import ConfigLoader, ConfigLoadError
from ..config.models import ItemsConfig, SysConfig, AppConfig, OCRConfig
from ..core.state import StateManager, BotState
from ..core.buyer import ItemBuyer, CategoryBuyer, BuyResult
from ..ocr.engine import OCREngine, ScreenOCR
from ..ui.window import WindowManager, WindowConfig
from ..ui.locator import ImageLocator, UIController, MenuNavigator
from ..utils.logger import get_logger

logger = get_logger(__name__)


class MarketBot:
    """市场交易 Bot 主控类"""

    def __init__(self, config_loader: ConfigLoader | None = None):
        """
        初始化 Bot
        
        Args:
            config_loader: 配置加载器，None 则创建默认实例
        """
        self.config_loader = config_loader or ConfigLoader()

        # 状态管理
        self.state = StateManager()

        # 配置（延迟加载）
        self._sys_config: SysConfig | None = None
        self._items_config: ItemsConfig | None = None
        self._app_config: AppConfig | None = None

        # 组件（延迟初始化）
        self._window_manager: WindowManager | None = None
        self._ocr_engine: OCREngine | None = None
        self._screen_ocr: ScreenOCR | None = None
        self._ui_controller: UIController | None = None
        self._image_locator: ImageLocator | None = None
        self._menu_navigator: MenuNavigator | None = None
        self._item_buyer: ItemBuyer | None = None
        self._category_buyer: CategoryBuyer | None = None

        # 热键注册状态
        self._hotkeys_registered = False

    @property
    def sys_config(self) -> SysConfig:
        """获取系统配置"""
        if self._sys_config is None:
            self._sys_config = self.config_loader.load_sys_config()
        return self._sys_config

    @property
    def items_config(self) -> ItemsConfig:
        """获取物品配置"""
        if self._items_config is None:
            self._items_config = self.config_loader.load_items_config()
        return self._items_config

    @property
    def app_config(self) -> AppConfig:
        """获取应用配置"""
        if self._app_config is None:
            self._app_config = self.config_loader.load_app_config()
        return self._app_config

    def _init_components(self) -> None:
        """初始化所有组件"""
        logger.info("初始化组件...")

        # 1. 窗口管理
        window_config = WindowConfig(
            width=self.sys_config.windows_resize[0],
            height=self.sys_config.windows_resize[1]
        )
        self._window_manager = WindowManager(window_config)
        self._window_manager.find_and_resize()
        window_type = self._window_manager.detect_window_type()

        # 2. OCR 引擎
        self._ocr_engine = OCREngine(self.app_config.ocr)
        self._screen_ocr = ScreenOCR(
            self._ocr_engine,
            self._window_manager.width,
            self._window_manager.height
        )

        # 3. UI 控制器
        self._ui_controller = UIController(click_delay=0.1)
        self._image_locator = ImageLocator(
            screen_region=self._window_manager.region,
            default_confidence=0.95,
            min_confidence=0.8
        )

        # 4. 菜单导航器
        self._menu_navigator = MenuNavigator(
            locator=self._image_locator,
            controller=self._ui_controller,
            menu_button_paths=self.sys_config.menu_button_img_path_mapping
        )

        # 5. 购买器
        self._item_buyer = ItemBuyer(
            state_manager=self.state,
            ocr_engine=self._ocr_engine,
            screen_ocr=self._screen_ocr,
            ui_controller=self._ui_controller,
            image_locator=self._image_locator,
            buy_button_positions=self.sys_config.buy_button_position,
            quantity_mapping=self.sys_config.one_time_buy_num_mapping,
            name_region=self.sys_config.item_name_region,
            price_region=self.sys_config.item_price_region,
            window_type=window_type,
            max_premium=self.sys_config.max_premium_decimal,
            menu_button_paths=self.sys_config.menu_button_img_path_mapping,
        )

        self._category_buyer = CategoryBuyer(
            item_buyer=self._item_buyer,
            state_manager=self.state,
            ui_controller=self._ui_controller,
            image_locator=self._image_locator,
            menu_navigator=self._menu_navigator,
            max_time_per_item=self.sys_config.max_time_per,
        )

        logger.info("组件初始化完成")

    def _register_hotkeys(self) -> None:
        """注册热键"""
        if self._hotkeys_registered:
            return

        keyboard.add_hotkey("f8", self._on_start_hotkey, suppress=True)
        keyboard.add_hotkey("f9", self._on_stop_hotkey, suppress=True)
        self._hotkeys_registered = True

        logger.info("热键已注册: F8=开始, F9=停止")

    def _on_start_hotkey(self) -> None:
        """F8 热键回调"""
        if self.state.start():
            print("\n>>> Bot 已启动")

    def _on_stop_hotkey(self) -> None:
        """F9 热键回调"""
        if self.state.stop():
            print("\n>>> Bot 已停止")

    def _check_all_finished(
        self,
        key_cards: dict,
        bullets: dict
    ) -> bool:
        """检查是否所有物品都已购买完成"""
        key_cards_done = all(
            card.buyed_times >= card.buy_times_limit
            for cards in key_cards.values()
            for card in cards
        ) if key_cards else True

        bullets_done = all(
            bullet.buyed_times >= bullet.buy_times_limit
            for bullets_list in bullets.values()
            for bullet in bullets_list
        ) if bullets else True

        return key_cards_done and bullets_done

    def _log_items_to_buy(
        self,
        key_cards: dict,
        bullets: dict
    ) -> None:
        """打印需要购买的物品清单"""
        if not key_cards and not bullets:
            return

        logger.info("需要购买的物品清单:")

        if key_cards:
            logger.info("=" * 20 + " 房卡 " + "=" * 20)
            for map_name, cards in key_cards.items():
                display_name = self.sys_config.name_cn_mapping.get(map_name, map_name)
                logger.info(f"【{display_name}】")
                for card in cards:
                    qty_mapping = self.sys_config.one_time_buy_num_mapping.key_card
                    qty = getattr(qty_mapping, card.one_time_buy_num)
                    total = card.buy_times_limit * qty
                    logger.info(f"  - {card.name} x{total}")

        if bullets:
            logger.info("=" * 20 + " 弹药 " + "=" * 20)
            for bullet_type, bullets_list in bullets.items():
                logger.info(f"【{bullet_type}】")
                for bullet in bullets_list:
                    qty_mapping = self.sys_config.one_time_buy_num_mapping.bullet
                    qty = getattr(qty_mapping, bullet.one_time_buy_num)
                    total = bullet.buy_times_limit * qty
                    logger.info(f"  - {bullet.name} x{total}")

    def run(self) -> None:
        """
        运行 Bot 主循环
        """
        try:
            # 加载配置
            logger.info("加载配置...")
            items_config = self.items_config
            sys_config = self.sys_config

            # 获取需要购买的物品
            key_cards_to_buy, bullets_to_buy = items_config.get_items_to_buy()

            if not key_cards_to_buy and not bullets_to_buy:
                logger.warning("没有需要购买的物品，程序退出")
                return

            # 打印购买清单
            self._log_items_to_buy(key_cards_to_buy, bullets_to_buy)

            # 初始化组件
            self._init_components()

            # 注册热键
            self._register_hotkeys()

            logger.info("准备就绪，按 F8 开始，F9 停止")

            # 主循环
            while True:
                if self.state.is_running:
                    try:
                        # 导航到交易行
                        self._menu_navigator.navigate_to_market()

                        # 购买房卡
                        if key_cards_to_buy:
                            self._category_buyer.buy_category(
                                items_dict=key_cards_to_buy,
                                item_type="key_card",
                                menu_name="yaoshi",
                                category_name="房卡",
                                map_name_mapping=sys_config.name_cn_mapping,
                                screen_width=self._window_manager.width,
                                screen_height=self._window_manager.height,
                            )

                        # 购买子弹
                        if bullets_to_buy:
                            self._category_buyer.buy_category(
                                items_dict=bullets_to_buy,
                                item_type="bullet",
                                menu_name="danyao",
                                category_name="弹药",
                                screen_width=self._window_manager.width,
                                screen_height=self._window_manager.height,
                            )

                        # 检查是否全部完成
                        if self._check_all_finished(key_cards_to_buy, bullets_to_buy):
                            logger.info("所有物品均已达到购买上限，Bot 自动停止")
                            self.state.stop()

                    except InterruptedError:
                        logger.info("操作被中断")
                        self.state.stop()
                    except Exception as e:
                        logger.error(f"购买循环出错: {e}")
                        time.sleep(1)

                elif self.state.is_paused:
                    time.sleep(0.5)
                else:
                    time.sleep(0.1)

        except ConfigLoadError as e:
            logger.error(f"配置加载失败: {e}")
        except Exception as e:
            logger.exception(f"Bot 运行出错: {e}")
        finally:
            logger.info("Bot 已退出")

    def stop(self) -> None:
        """停止 Bot"""
        self.state.stop()


# 便捷的入口函数
def run_bot(config_dir: str = "config") -> None:
    """
    便捷的运行 Bot 函数
    
    Args:
        config_dir: 配置目录路径
    """
    loader = ConfigLoader(config_dir)
    bot = MarketBot(loader)
    bot.run()
