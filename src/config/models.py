"""Pydantic 配置模型定义"""
from typing import Literal
from pydantic import BaseModel, Field, field_validator


class WindowConfig(BaseModel):
    """窗口配置"""
    width: int = Field(default=1920, ge=800, le=3840)
    height: int = Field(default=1080, ge=600, le=2160)


class RegionConfig(BaseModel):
    """屏幕区域配置"""
    left: float = Field(..., ge=0.0, le=1.0)
    top: float = Field(..., ge=0.0, le=1.0)
    width: float = Field(..., ge=0.0, le=1.0)
    height: float = Field(..., ge=0.0, le=1.0)


class WindowRegionConfig(BaseModel):
    """窗口模式区域配置"""
    window: RegionConfig
    borderless_window: RegionConfig


class BuyButtonConfig(BaseModel):
    """购买按钮位置配置"""
    high: list[float] = Field(..., min_length=2, max_length=2)
    medium: list[float] = Field(..., min_length=2, max_length=2)
    low: list[float] = Field(..., min_length=2, max_length=2)
    buy: list[float] = Field(..., min_length=2, max_length=2)


class WindowBuyButtonConfig(BaseModel):
    """窗口模式购买按钮配置"""
    window: BuyButtonConfig
    borderless_window: BuyButtonConfig


class BuyButtonsConfig(BaseModel):
    """购买按钮配置集合"""
    key_card: WindowBuyButtonConfig
    bullet: WindowBuyButtonConfig


class OneTimeBuyNumConfig(BaseModel):
    """单次购买数量映射"""
    low: int
    medium: int
    high: int


class OneTimeBuyNumMapping(BaseModel):
    """单次购买数量映射集合"""
    key_card: OneTimeBuyNumConfig
    bullet: OneTimeBuyNumConfig


class MenuButtonImgPathMapping(BaseModel):
    """菜单按钮图片路径映射"""
    yaoshi: str
    danyao: str
    jiaoyihang: str
    buy_menu: str
    buy_succeed: str
    buy_failed: str


class SysConfig(BaseModel):
    """系统配置模型"""
    windows_resize: list[int] = Field(default=[1920, 1080], min_length=2, max_length=2)
    position_mapping: dict[str, list[float]]
    item_name_region: WindowRegionConfig
    item_price_region: WindowRegionConfig
    buy_button_position: BuyButtonsConfig
    one_time_buy_num_mapping: OneTimeBuyNumMapping
    name_cn_mapping: dict[str, str]
    menu_button_img_path_mapping: MenuButtonImgPathMapping
    max_time_per: int = Field(default=120, ge=10, le=3600)
    max_premium_percent: str = Field(default="10%")

    @field_validator("max_premium_percent")
    @classmethod
    def validate_premium_percent(cls, v: str) -> str:
        if not v.endswith("%"):
            raise ValueError("max_premium_percent 必须以 % 结尾")
        try:
            value = int(v.replace("%", ""))
            if not 0 <= value <= 100:
                raise ValueError("溢价百分比必须在 0-100 之间")
        except ValueError as e:
            raise ValueError(f"无效的溢价百分比格式: {v}") from e
        return v

    @property
    def window_config(self) -> WindowConfig:
        return WindowConfig(width=self.windows_resize[0], height=self.windows_resize[1])

    @property
    def max_premium_decimal(self) -> float:
        """返回溢价百分比的小数值（如 10% -> 0.1）"""
        return int(self.max_premium_percent.replace("%", "")) / 100


class BuyItemConfig(BaseModel):
    """单个购买物品配置"""
    name: str
    ideal_price: int = Field(..., ge=1)
    base_price: int | None = Field(default=None, ge=1)
    position: str = Field(..., pattern=r"^\d-\d$")
    want_to_buy: str | bool = Field(default="false")
    one_time_buy_num: Literal["low", "medium", "high"] = Field(default="low")
    buy_times_limit: int = Field(default=2, ge=1, le=1000)
    buyed_times: int = Field(default=0, ge=0)

    @field_validator("want_to_buy", mode="before")
    @classmethod
    def parse_want_to_buy(cls, v):
        """支持字符串 'true'/'false' 或布尔值"""
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, str):
            return v.lower() if v.lower() in ("true", "false") else "false"
        return "false"

    @property
    def is_wanted(self) -> bool:
        """是否想要购买"""
        return self.want_to_buy == "true"


class ItemsConfig(BaseModel):
    """物品配置模型"""
    key_cards: dict[str, list[BuyItemConfig]] = Field(default_factory=dict)
    bullets: dict[str, list[BuyItemConfig]] = Field(default_factory=dict)

    def get_items_to_buy(self) -> tuple[dict[str, list[BuyItemConfig]], dict[str, list[BuyItemConfig]]]:
        """获取需要购买的物品（过滤掉不想买的和已达上限的）"""
        key_cards_to_buy: dict[str, list[BuyItemConfig]] = {}
        bullets_to_buy: dict[str, list[BuyItemConfig]] = {}

        for map_name, cards in self.key_cards.items():
            wanted_cards = [
                card for card in cards
                if card.is_wanted and card.buyed_times < card.buy_times_limit
            ]
            if wanted_cards:
                key_cards_to_buy[map_name] = wanted_cards

        for bullet_type, bullets in self.bullets.items():
            wanted_bullets = [
                bullet for bullet in bullets
                if bullet.is_wanted and bullet.buyed_times < bullet.buy_times_limit
            ]
            if wanted_bullets:
                bullets_to_buy[bullet_type] = wanted_bullets

        return key_cards_to_buy, bullets_to_buy

    def increment_buy_count(self, item_type: str, category: str, item_name: str) -> bool:
        """增加购买次数，返回是否成功"""
        items_dict = self.key_cards if item_type == "key_card" else self.bullets
        if category not in items_dict:
            return False

        for item in items_dict[category]:
            if item.name == item_name:
                if item.buyed_times < item.buy_times_limit:
                    item.buyed_times += 1
                    return True
                return False
        return False


class OCRConfig(BaseModel):
    """OCR 配置"""
    tesseract_path: str | None = Field(default=None, env="TESSERACT_PATH")
    lang: str = Field(default="chi_sim+eng")
    psm: int = Field(default=10, ge=0, le=13)
    oem: int = Field(default=3, ge=0, le=3)
    scale_percent: int = Field(default=175, ge=100, le=400)


class AppConfig(BaseModel):
    """应用总配置"""
    ocr: OCRConfig = Field(default_factory=OCRConfig)
