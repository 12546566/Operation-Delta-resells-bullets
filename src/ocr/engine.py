"""OCR 引擎模块"""
import logging
from pathlib import Path
from typing import Optional

import cv2
import numpy as np
import pytesseract
from PIL import Image

from ..config.models import OCRConfig, WindowRegionConfig

logger = logging.getLogger(__name__)


class OCRError(Exception):
    """OCR 错误"""
    pass


class OCREngine:
    """OCR 引擎封装"""

    def __init__(self, config: OCRConfig):
        self.config = config
        self._setup_tesseract()

    def _setup_tesseract(self) -> None:
        """配置 Tesseract 路径"""
        if self.config.tesseract_path:
            pytesseract.pytesseract.tesseract_cmd = self.config.tesseract_path
            logger.info(f"已设置 Tesseract 路径: {self.config.tesseract_path}")
        else:
            # 尝试从环境变量读取
            import os
            tesseract_path = os.getenv("TESSERACT_PATH")
            if tesseract_path:
                pytesseract.pytesseract.tesseract_cmd = tesseract_path
                logger.info(f"已从环境变量设置 Tesseract 路径: {tesseract_path}")
            else:
                logger.warning("未设置 Tesseract 路径，使用系统默认")

    def preprocess_image(
        self,
        image: np.ndarray,
        scale_percent: int | None = None
    ) -> np.ndarray:
        """
        图像预处理
        
        Args:
            image: 输入图像 (BGR 格式)
            scale_percent: 缩放百分比，None 则使用配置默认值
            
        Returns:
            预处理后的灰度图像
        """
        # 1. 转为灰度图
        if len(image.shape) == 3:
            gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        else:
            gray = image

        # 2. 去噪
        denoised = cv2.fastNlMeansDenoising(
            gray,
            h=15,
            templateWindowSize=7,
            searchWindowSize=21
        )

        # 3. 放大图像（提高 OCR 准确度）
        scale = scale_percent or self.config.scale_percent
        width = int(denoised.shape[1] * scale / 100)
        height = int(denoised.shape[0] * scale / 100)
        resized = cv2.resize(denoised, (width, height), interpolation=cv2.INTER_CUBIC)

        return resized

    def recognize_text(
        self,
        image: np.ndarray,
        whitelist: str | None = None
    ) -> str:
        """
        识别图像中的文字
        
        Args:
            image: 输入图像（预处理后的灰度图）
            whitelist: 允许的字符白名单，None 则不限制
            
        Returns:
            识别到的文字
        """
        try:
            # 构建 Tesseract 配置
            config_parts = [f"--psm {self.config.psm}", f"--oem {self.config.oem}"]
            if whitelist:
                config_parts.append(f"-c tessedit_char_whitelist={whitelist}")
            config = " ".join(config_parts)

            text = pytesseract.image_to_string(
                image,
                lang=self.config.lang,
                config=config
            )

            return text.strip()
        except Exception as e:
            raise OCRError(f"OCR 识别失败: {e}") from e

    def recognize_number(self, image: np.ndarray) -> Optional[int]:
        """
        识别图像中的数字
        
        Args:
            image: 输入图像
            
        Returns:
            识别到的数字，失败返回 None
        """
        try:
            # 数字白名单
            whitelist = "0123456789,"
            text = self.recognize_text(image, whitelist=whitelist)

            if not text:
                return None

            # 清理文本（处理 OCR 常见错误）
            cleaned = (
                text
                .replace("o", "0")
                .replace("O", "0")
                .replace("l", "1")
                .replace("I", "1")
                .replace(",", "")
                .replace("，", "")
                .strip()
            )

            # 提取数字
            digits = ''.join(c for c in cleaned if c.isdigit())
            if digits:
                return int(digits)
            return None
        except Exception as e:
            logger.warning(f"数字识别失败: {e}")
            return None

    def save_debug_image(self, image: np.ndarray, path: str | Path) -> None:
        """保存调试图像"""
        cv2.imwrite(str(path), image)


class ScreenOCR:
    """屏幕 OCR 封装（用于特定区域的文字识别）"""

    def __init__(
        self,
        ocr_engine: OCREngine,
        screen_width: int,
        screen_height: int
    ):
        self.ocr = ocr_engine
        self.screen_width = screen_width
        self.screen_height = screen_height

    def calculate_region(
        self,
        region_config: WindowRegionConfig,
        window_type: str
    ) -> tuple[int, int, int, int]:
        """
        计算屏幕区域坐标
        
        Returns:
            (left, top, width, height) 像素坐标
        """
        config = region_config.window if window_type == "window" else region_config.borderless_window

        left = int(self.screen_width * config.left)
        top = int(self.screen_height * config.top)
        width = int(self.screen_width * config.width)
        height = int(self.screen_height * config.height)

        return (left, top, width, height)

    def recognize_region(
        self,
        screenshot: np.ndarray,
        region_config: WindowRegionConfig,
        window_type: str,
        recognize_type: str = "text"
    ) -> str | int | None:
        """
        识别指定区域的文字
        
        Args:
            screenshot: 屏幕截图
            region_config: 区域配置
            window_type: 窗口类型
            recognize_type: 识别类型 ("text" 或 "number")
            
        Returns:
            识别结果
        """
        # 计算区域
        left, top, width, height = self.calculate_region(region_config, window_type)

        # 裁剪区域
        region_img = screenshot[top:top+height, left:left+width]

        if region_img.size == 0:
            logger.warning("裁剪区域为空")
            return None

        # 预处理
        processed = self.ocr.preprocess_image(region_img)

        # 识别
        if recognize_type == "number":
            return self.ocr.recognize_number(processed)
        else:
            return self.ocr.recognize_text(processed)

    def recognize_item_name(
        self,
        screenshot: np.ndarray,
        name_region_config: WindowRegionConfig,
        window_type: str
    ) -> str | None:
        """识别物品名称"""
        result = self.recognize_region(
            screenshot, name_region_config, window_type, "text"
        )
        if result:
            logger.info(f"识别到物品名称: {result}")
        return result

    def recognize_item_price(
        self,
        screenshot: np.ndarray,
        price_region_config: WindowRegionConfig,
        window_type: str
    ) -> int | None:
        """识别物品价格"""
        result = self.recognize_region(
            screenshot, price_region_config, window_type, "number"
        )
        if result is not None:
            logger.info(f"识别到物品价格: {result}")
        return result
