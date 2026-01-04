"""
BABY CLAUDE V9BC - CONSTANTS
Enums voor Actions, States en Market Regimes
Refactored volgens MASTERPLAN - FASE 1 Support Laag
"""

import numpy as np
from enum import IntEnum, Enum


class Action(IntEnum):
    """Trading actions - HARD ENUM"""
    SELL = -1
    HOLD = 0
    BUY = 1


class MarketRegime(IntEnum):
    """Market regime states"""
    TRENDING_UP = 0
    RANGING = 1
    TRENDING_DOWN = 2
    VOLATILE = 3


class TradeState(Enum):
    """Trade execution states"""
    IDLE = "idle"
    PENDING = "pending"
    ACTIVE = "active"
    CLOSING = "closing"
    CLOSED = "closed"


class Constants:
    """All constants in one place - NO LOGIC HERE"""
    
    # === NUMERICAL STABILITY ===
    EPSILON: float = 1e-8
    FLOAT_EPSILON: float = np.finfo(np.float32).eps
    
    # === TRADING LIMITS ===
    MAX_STREAK: int = 5
    MAX_TIME_IN_TRADE: int = 100
    MAX_ALPHA: float = 10.0
    MIN_POSITION_SIZE: float = 0.01
    
    # === NORMALIZATION ===
    PNL_NORM_DIVISOR: float = 100.0
    PRICE_CHANGE_SCALE: float = 0.0001
    
    # === REWARD CLIPPING ===
    REWARD_CLIP_MIN: float = -1.0
    REWARD_CLIP_MAX: float = 1.0
    
    # === TIME CONSTANTS ===
    SECONDS_PER_MINUTE: int = 60
    MINUTES_PER_HOUR: int = 60
    HOURS_PER_DAY: int = 24
    DAYS_PER_WEEK: int = 7
    
    # === LSTM CONSTANTS ===
    LSTM_FORGET_BIAS: float = 1.0
    LSTM_INIT_SCALE: float = 0.1
    
    # === MULTI-PROCESSING ===
    SHARED_MEMORY_CHUNK_SIZE: int = 1024 * 1024  # 1MB chunks
    MAX_QUEUE_SIZE: int = 1000
    
    # === RISK THRESHOLDS ===
    MARGIN_CALL_LEVEL: float = 0.20
    STOP_OUT_LEVEL: float = 0.10
    
    # === TECHNICAL INDICATORS ===
    RSI_OVERBOUGHT: float = 70.0
    RSI_OVERSOLD: float = 30.0
    BOLLINGER_SIGMA: float = 2.0
