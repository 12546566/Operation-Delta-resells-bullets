"""Bot 状态管理"""
from enum import Enum, auto
from dataclasses import dataclass, field
from threading import Lock
from typing import Callable
import logging

logger = logging.getLogger(__name__)


class BotState(Enum):
    """Bot 运行状态"""
    STOPPED = auto()
    RUNNING = auto()
    PAUSED = auto()


class StateTransitionError(Exception):
    """状态转换错误"""
    pass


@dataclass
class BotStatistics:
    """Bot 运行统计"""
    total_attempts: int = 0
    successful_buys: int = 0
    failed_buys: int = 0
    skipped_items: int = 0
    start_time: float | None = None
    end_time: float | None = None

    @property
    def runtime_seconds(self) -> float:
        """运行时间（秒）"""
        if self.start_time is None:
            return 0.0
        end = self.end_time or __import__('time').time()
        return end - self.start_time

    def reset(self) -> None:
        """重置统计"""
        self.total_attempts = 0
        self.successful_buys = 0
        self.failed_buys = 0
        self.skipped_items = 0
        self.start_time = None
        self.end_time = None


class StateManager:
    """
    Bot 状态管理器
    
    管理 Bot 的运行状态和统计信息，线程安全
    """

    # 定义允许的状态转换
    VALID_TRANSITIONS = {
        BotState.STOPPED: {BotState.RUNNING},
        BotState.RUNNING: {BotState.PAUSED, BotState.STOPPED},
        BotState.PAUSED: {BotState.RUNNING, BotState.STOPPED},
    }

    def __init__(self):
        self._state = BotState.STOPPED
        self._lock = Lock()
        self._statistics = BotStatistics()
        self._callbacks: dict[BotState, list[Callable]] = {
            state: [] for state in BotState
        }
        self._should_stop_current: bool = False

    @property
    def state(self) -> BotState:
        """获取当前状态"""
        with self._lock:
            return self._state

    @property
    def is_running(self) -> bool:
        """是否正在运行"""
        return self.state == BotState.RUNNING

    @property
    def is_stopped(self) -> bool:
        """是否已停止"""
        return self.state == BotState.STOPPED

    @property
    def is_paused(self) -> bool:
        """是否已暂停"""
        return self.state == BotState.PAUSED

    @property
    def should_stop(self) -> bool:
        """检查是否应该停止当前操作（用于中断长时间操作）"""
        with self._lock:
            return self._should_stop_current

    @property
    def statistics(self) -> BotStatistics:
        """获取统计信息（只读副本）"""
        with self._lock:
            return BotStatistics(
                total_attempts=self._statistics.total_attempts,
                successful_buys=self._statistics.successful_buys,
                failed_buys=self._statistics.failed_buys,
                skipped_items=self._statistics.skipped_items,
                start_time=self._statistics.start_time,
                end_time=self._statistics.end_time,
            )

    def transition_to(self, new_state: BotState) -> bool:
        """
        转换到新的状态
        
        Args:
            new_state: 目标状态
            
        Returns:
            bool: 是否转换成功
            
        Raises:
            StateTransitionError: 如果状态转换不允许
        """
        with self._lock:
            current = self._state

            if current == new_state:
                logger.debug(f"状态已经是 {new_state.name}，无需转换")
                return True

            if new_state not in self.VALID_TRANSITIONS[current]:
                raise StateTransitionError(
                    f"不允许的状态转换: {current.name} -> {new_state.name}"
                )

            self._state = new_state
            self._should_stop_current = (new_state == BotState.STOPPED)

            # 更新统计时间
            if new_state == BotState.RUNNING and self._statistics.start_time is None:
                self._statistics.start_time = __import__('time').time()
            elif new_state == BotState.STOPPED:
                self._statistics.end_time = __import__('time').time()

        logger.info(f"状态转换: {current.name} -> {new_state.name}")

        # 执行回调
        self._execute_callbacks(new_state)
        return True

    def start(self) -> bool:
        """启动 Bot"""
        try:
            if self.transition_to(BotState.RUNNING):
                self._statistics.reset()
                self._statistics.start_time = __import__('time').time()
                return True
        except StateTransitionError as e:
            logger.warning(f"启动失败: {e}")
        return False

    def stop(self) -> bool:
        """停止 Bot"""
        try:
            return self.transition_to(BotState.STOPPED)
        except StateTransitionError as e:
            logger.warning(f"停止失败: {e}")
            return False

    def pause(self) -> bool:
        """暂停 Bot"""
        try:
            return self.transition_to(BotState.PAUSED)
        except StateTransitionError as e:
            logger.warning(f"暂停失败: {e}")
            return False

    def resume(self) -> bool:
        """恢复运行"""
        try:
            return self.transition_to(BotState.RUNNING)
        except StateTransitionError as e:
            logger.warning(f"恢复失败: {e}")
            return False

    def request_stop(self) -> None:
        """请求停止当前操作（不立即改变状态，但设置停止标志）"""
        with self._lock:
            self._should_stop_current = True
        logger.debug("已发送停止请求")

    def check_interrupted(self) -> bool:
        """检查是否被中断，如果是则抛出异常"""
        if self.should_stop:
            raise InterruptedError("操作被中断")
        return False

    def on_state_change(self, state: BotState, callback: Callable) -> None:
        """
        注册状态变化回调
        
        Args:
            state: 监听的状态
            callback: 回调函数，无参数
        """
        self._callbacks[state].append(callback)

    def _execute_callbacks(self, state: BotState) -> None:
        """执行状态回调"""
        for callback in self._callbacks[state]:
            try:
                callback()
            except Exception as e:
                logger.error(f"状态回调执行失败: {e}")

    def record_attempt(self) -> None:
        """记录一次购买尝试"""
        with self._lock:
            self._statistics.total_attempts += 1

    def record_success(self) -> None:
        """记录一次成功购买"""
        with self._lock:
            self._statistics.successful_buys += 1

    def record_failure(self) -> None:
        """记录一次失败购买"""
        with self._lock:
            self._statistics.failed_buys += 1

    def record_skip(self) -> None:
        """记录一次跳过"""
        with self._lock:
            self._statistics.skipped_items += 1

    def __str__(self) -> str:
        stats = self.statistics
        return (
            f"StateManager(state={self.state.name}, "
            f"attempts={stats.total_attempts}, "
            f"success={stats.successful_buys}, "
            f"failed={stats.failed_buys})"
        )
