# DeltaForceMarketBot 重构说明

## 重构完成内容

本次重构完成了以下 3 个方向的改进：

### 1. 架构拆分 ✅

**原问题:** `main.py` 783 行，所有功能耦合在一起

**改进后:**
```
src/
├── config/           # 配置管理模块
│   ├── models.py     # Pydantic 配置模型
│   └── loader.py     # 配置加载器
├── core/             # 核心业务逻辑
│   ├── state.py      # 状态管理（替代全局变量）
│   ├── buyer.py      # 购买逻辑
│   └── bot.py        # Bot 主控类
├── ocr/              # OCR 模块
│   └── engine.py     # Tesseract 封装
├── ui/               # UI 交互模块
│   ├── window.py     # 窗口管理
│   └── locator.py    # 图像定位/点击控制
└── utils/            # 工具模块
    └── logger.py     # 日志配置
```

### 2. 配置管理强化 ✅

**原问题:** 
- 配置修改需要重启程序
- 没有配置校验
- 硬编码 Tesseract 路径

**改进后:**
- 使用 **Pydantic** 进行严格的配置校验
- 支持环境变量配置（`TESSERACT_PATH`）
- 提供 `.env.example` 模板
- 配置错误时给出明确的错误提示

**配置模型:**
```python
class BuyItemConfig(BaseModel):
    name: str
    ideal_price: int = Field(..., ge=1)
    position: str = Field(..., pattern=r"^\d-\d$")
    want_to_buy: str | bool
    one_time_buy_num: Literal["low", "medium", "high"]
    buy_times_limit: int = Field(..., ge=1, le=1000)
    buyed_times: int = Field(..., ge=0)
```

### 3. 状态管理改进 ✅

**原问题:**
```python
# 全局变量，线程不安全
IS_RUNNING = False
IS_PAUSED = False
WINDOW_TYPE = "window"
```

**改进后:**
```python
class StateManager:
    """线程安全的状态管理器"""
    
    # 定义允许的状态转换
    VALID_TRANSITIONS = {
        BotState.STOPPED: {BotState.RUNNING},
        BotState.RUNNING: {BotState.PAUSED, BotState.STOPPED},
        BotState.PAUSED: {BotState.RUNNING, BotState.STOPPED},
    }
    
    def transition_to(self, new_state: BotState) -> bool:
        # 状态机校验，防止非法状态转换
        ...
    
    @property
    def is_running(self) -> bool:
        ...
    
    def record_success(self) -> None:
        # 记录购买统计
        ...
```

## 使用方法

### 1. 安装依赖

```bash
# 使用 uv（推荐）
uv sync

# 或使用 pip
pip install -e .
```

### 2. 配置环境变量（可选）

```bash
# 复制示例文件
cp .env.example .env

# 编辑 .env，设置 Tesseract 路径（如果需要）
TESSERACT_PATH=C:\Program Files\Tesseract-OCR\tesseract.exe
```

### 3. 运行 Bot

```bash
python main.py
```

### 4. 热键控制

- **F8** - 开始自动购买
- **F9** - 停止自动购买

## 配置文件

重构版本完全兼容原有的配置文件格式：

- `config/buy_items_info.json` - 购买物品清单
- `config/sys_info.json` - 系统配置（坐标、按钮位置等）

无需修改现有配置即可使用新版本。

## 代码使用示例

```python
from src.config.loader import ConfigLoader
from src.core.bot import MarketBot

# 加载配置
loader = ConfigLoader("config")

# 创建 Bot
bot = MarketBot(loader)

# 运行
bot.run()
```

## 架构对比

| 方面 | 重构前 | 重构后 |
|------|--------|--------|
| 代码组织 | 单文件 783 行 | 模块化，职责分离 |
| 配置校验 | 无，运行时才报错 | Pydantic 预校验，明确错误提示 |
| 状态管理 | 全局变量 | StateManager 类，线程安全 |
| 可测试性 | 低（紧耦合） | 高（依赖注入） |
| 可扩展性 | 低 | 高（模块独立） |
| 类型安全 | 无类型注解 | 完整的类型注解 |

## 后续改进建议

如需进一步改进，可以考虑：

1. **错误处理** - 添加重试机制、更完善的异常处理
2. **异步优化** - 购买过程中也能响应 F9 停止热键
3. **数据持久化** - SQLite 存储购买记录，支持统计查询
4. **GUI 界面** - 可视化配置编辑器

## 兼容性说明

- ✅ 完全兼容原有 `buy_items_info.json` 格式
- ✅ 完全兼容原有 `sys_info.json` 格式
- ✅ 保持原有的 F8/F9 热键控制
- ✅ 保持原有的 OCR 识别逻辑
- ✅ 保持原有的购买流程

原版本的 `main.py` 已被重构版本替换，如需查看旧代码请参考 Git 历史记录。
