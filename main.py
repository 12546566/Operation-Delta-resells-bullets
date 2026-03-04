#!/usr/bin/env python3
"""
DeltaForce Market Bot

基于 OCR + 模拟点击的三角洲行动交易行自动购买机器人

使用方法:
    python main.py
    
热键:
    F8 - 开始自动购买
    F9 - 停止自动购买

配置:
    - config/buy_items_info.json - 购买物品清单
    - config/sys_info.json - 系统配置（坐标、按钮位置等）
    
环境变量:
    TESSERACT_PATH - Tesseract OCR 安装路径（如不在系统 PATH 中）
"""
import sys
from pathlib import Path

# 添加 src 到路径
sys.path.insert(0, str(Path(__file__).parent / "src"))

from src.utils.logger import setup_logger
from src.core.bot import run_bot


def main():
    """主入口"""
    # 配置日志
    setup_logger(log_dir="log", level="INFO", console=True)

    # 运行 Bot
    run_bot(config_dir="config")


if __name__ == "__main__":
    main()
