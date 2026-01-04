"""
BABY CLAUDE V9BC - FEATURE EXTRACTOR
HindsightEyes: 118 features met LSTM support
Refactored volgens MASTERPLAN - FASE 2 Input Laag
"""

import numpy as np
import pandas as pd
from typing import Optional, Dict
from collections import deque
import logging

from core.config import BabyClaudeConfig
from core.constants import Constants


class HindsightEyes:
    """
    Feature extractor met Hindsight en LSTM support
    
    Total features: 118
    - Multi-timeframe: 93 (31 × 3)
    - Position: 4
    - Calendar: 5
    - Volatility: 3
    - Hindsight: 6
    - Achievement: 3
    - LSTM context: 4
    """
    
    def __init__(self, config: BabyClaudeConfig, logger: logging.Logger):
        self.config = config
        self.log = logger
        self.lookback = config.lookback_window
        
        # Data storage
        self.data: Dict[str, Dict[str, np.ndarray]] = {}
        self.df: Optional[pd.DataFrame] = None
        self.hours: Optional[np.ndarray] = None
        self.days: Optional[np.ndarray] = None
        
        # LSTM memory
        self.returns_history: deque = deque(maxlen=config.sharpe_window)
        self.price_history: deque = deque(maxlen=config.lstm_sequence_length)
        self.feature_history: deque = deque(maxlen=config.lstm_sequence_length)
        
        self.log.info(f"HindsightEyes: {config.obs_dim} features")
        if config.use_lstm:
            self.log.info(f"  + LSTM sequence: {config.lstm_sequence_length} steps")
    
    def prepare_data(self, aligned_df: pd.DataFrame) -> pd.DataFrame:
        """Prepare and store aligned multi-timeframe data"""
        self.data['5M'] = {
            'Open': aligned_df['Open'].values.astype(np.float32),
            'High': aligned_df['High'].values.astype(np.float32),
            'Low': aligned_df['Low'].values.astype(np.float32),
            'Close': aligned_df['Close'].values.astype(np.float32)
        }
        
        for tf in self.config.timeframes:
            if tf != '5M':
                self.data[tf] = {
                    'Open': aligned_df[f'Open_{tf}'].values.astype(np.float32),
                    'High': aligned_df[f'High_{tf}'].values.astype(np.float32),
                    'Low': aligned_df[f'Low_{tf}'].values.astype(np.float32),
                    'Close': aligned_df[f'Close_{tf}'].values.astype(np.float32)
                }
        
        self.hours = aligned_df['Hour'].values.astype(np.float32)
        self.days = aligned_df['DayOfWeek'].values.astype(np.float32)
        self.df = aligned_df
        
        self.log.info(f"✅ Data prepared: {len(aligned_df)} rows")
        return aligned_df
    
    def get_observation(self, step: int, position: float = 0.0,
                        pnl: float = 0.0, time_in_trade: int = 0,
                        drawdown: float = 0.0, last_return: float = 0.0,
                        hindsight_features: Optional[np.ndarray] = None,
                        achievement_features: Optional[np.ndarray] = None) -> np.ndarray:
        """Get complete observation vector"""
        features = np.zeros(self.config.obs_dim, dtype=np.float32)
        fi = 0
        
        # 1. MULTI-TIMEFRAME (93)
        for tf in self.config.timeframes:
            tf_features = self._extract_tf_features(step, tf)
            features[fi:fi + len(tf_features)] = tf_features
            fi += len(tf_features)
        
        # 2. POSITION (4)
        features[fi] = np.clip(drawdown, 0, 1)
        features[fi + 1] = np.clip(position, -1, 1)
        features[fi + 2] = np.clip(pnl / Constants.PNL_NORM_DIVISOR, -1, 1)
        features[fi + 3] = min(time_in_trade, Constants.MAX_TIME_IN_TRADE) / Constants.MAX_TIME_IN_TRADE
        fi += 4
