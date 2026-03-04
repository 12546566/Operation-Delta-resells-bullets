"""日志配置工具"""
import logging
import os
from datetime import datetime
from pathlib import Path


def setup_logger(
    log_dir: str = "log",
    level: int = logging.INFO,
    console: bool = True
) -> logging.Logger:
    """
    配置日志记录器
    
    Args:
        log_dir: 日志目录
        level: 日志级别
        console: 是否输出到控制台
        
    Returns:
        配置好的 Logger
    """
    # 创建日志目录
    log_path = Path(log_dir)
    log_path.mkdir(exist_ok=True)

    # 生成日志文件名
    timestamp = datetime.now().strftime("%Y%m%d_%H-%M-%S")
    log_file = log_path / f"log_{timestamp}.log"

    # 配置根日志记录器
    logger = logging.getLogger()
    logger.setLevel(level)

    # 清除现有处理器
    logger.handlers.clear()

    # 文件处理器
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(level)
    file_formatter = logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    )
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    # 控制台处理器
    if console:
        console_handler = logging.StreamHandler()
        console_handler.setLevel(level)
        console_formatter = logging.Formatter(
            "%(asctime)s - %(levelname)s - %(message)s",
            datefmt="%H:%M:%S"
        )
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)

    logger.info(f"日志已配置，输出到: {log_file}")
    return logger


def get_logger(name: str | None = None) -> logging.Logger:
    """获取日志记录器"""
    return logging.getLogger(name)
