"""
BABY CLAUDE V9BC - TRADING ENVIRONMENT
Complete Hindsight Learning System met LSTM support
Refactored volgens MASTERPLAN - FASE 4 Core Laag

BELANGRIJKE LOGICA:
- RiskManager heeft VETO rechten (NIET ONDERHANDELBAAR!)
- LightGBM V2 filter voor trade approval
- DSR (Differential Sharpe Ratio) reward
- Hindsight: Shadow/Ghost/HindsightTrade learning
"""

import numpy as np
import pandas as pd
from pathlib import Path
from typing import Dict, Any, Tuple, Optional
from collections import deque
import logging
import multiprocessing as mp
from concurrent.futures import ProcessPoolExecutor

from .config import BabyClaudeConfig
from .constants import Constants
from .feature_extractor import HindsightEyes
from .risk_manager import RiskManager
from .hindsight_manager import HindsightManager
from .achievement_system import AchievementSystem
from .trade_logger import TradeLogger
from advanced.regularization import DifferentialSharpeRatio  # FIX 1: DSR Reward!
from .lgbm_filter_v2 import LGBMTradeFilterV2, LIGHTGBM_AVAILABLE  # FIX 3: Trade filter!


class TradingEnvironment:
    """
    Trading environment met COMPLETE HINDSIGHT LEARNING!
    
    Drie soorten counterfactual feedback:
    1. Shadow: geblokkeerde trades
    2. Hindsight: gesloten trades achteraf beoordelen
    3. Ghost: wat als we niets hadden gedaan
    """
    
    # ========================================================================
    # FIRMWARE CONSTANTS - Business Logic (Niet configureerbaar!)
    # ========================================================================
    
    # Mentor advice triggers
    MENTOR_LOSS_THRESHOLD = 0.0           # Geef advice als PnL < 0
    MENTOR_PROFIT_THRESHOLD = 20.0        # Geef advice als PnL > $20
    MENTOR_HOLD_TIME_MIN = 10             # Min bars voor "held longer" advice
    
    # Reward formula weights (DSR scaling architecture)
    DSR_SCALE_FACTOR = 10.0               # DSR is klein (~0.01), schaal naar ~0.1
    ACHIEVEMENT_BONUS_SCALE = 10.0        # Streak bonuses zijn klein, versterken
    
    # Drawdown safety margins
    DRAWDOWN_PENALTY_FACTOR = 0.1         # -0.1 per % over threshold
    DRAWDOWN_WARNING_THRESHOLD = 0.8      # 80% van max_drawdown_limit
    
    # Catastrophic loss (noodstop)
    CATASTROPHIC_LOSS_FACTOR = 0.5        # Stop bij 50% van initial balance
    
    # Spread cost cap (bescherming tegen extreme spreads)
    MAX_SPREAD_PIPS = 1.0                 # Cap spread at 1 pip maximum
    
    # Trade execution thresholds
    MIN_ACTION_THRESHOLD = 0.01           # Min verschil voor positie wijziging
    MIN_TRADE_SIGNAL = 0.1                # Min signaal sterkte voor opening
    ACTION_CHANGE_THRESHOLD = 0.3         # Min change voor shadow tracking
    
    # Minimum balance for trading
    MIN_BALANCE_MULTIPLIER = 10.0         # Balance moet >= trade_units * pip * 10
    
    # Curriculum Learning
    CURRICULUM_MIN_OPTIONS = 100          # Minimaal 100 start opties
    CURRICULUM_INITIAL_DIFFICULTY = 0.1   # Start makkelijk (10% data)
    
    # ========================================================================
    
    def __init__(self, aligned_df: pd.DataFrame, config: BabyClaudeConfig, logger: logging.Logger):
        self.config = config
        self.log = logger
        
        # Core components
        self.eyes = HindsightEyes(config, logger)
        self.df = self.eyes.prepare_data(aligned_df)
        self.risk_manager = RiskManager(config, logger)
        
        # Hindsight learning
        self.hindsight = HindsightManager(config, logger) if config.hindsight_enabled else None
        
        # Achievement system
        self.achievements = AchievementSystem(config, logger) if config.achievement_enabled else None
        
        # Account state
        self.balance = float(config.initial_balance)
        self.position = 0.0
        self.prev_position = 0.0
        self.entry_price = 0.0
        self.current_step = 0
        self.time_in_trade = 0
        self.max_steps = len(self.df) - 1
        self.trade_count = 0
        self.blocked_count = 0
        
        # Tracking
        self.portfolio_history: list = []
        self.peak_balance = float(config.initial_balance)
        self.last_portfolio = float(config.initial_balance)
        self.returns_buffer: deque = deque(maxlen=config.sharpe_window)
        
        # === FIX 1: DSR REWARD ===
        self.dsr = DifferentialSharpeRatio(eta=config.dsr_eta)  # From config!
        self.log.info("  + DSR (Differential Sharpe Ratio) reward ENABLED!")
        
        # === FIX 2: TRADE LOGGER (voor LightGBM training) ===
        self.trade_logger = TradeLogger(log_dir=config.trade_log_dir, logger=logger)
        self.episode_count = 0
        self.log.info("  + TradeLogger ENABLED (verzamelt LightGBM data)")
        
        # === FIX 3: LIGHTGBM FILTER V2 (Audit Compliant!) ===
        self.lgbm_filter = None
        self.lgbm_model_path = config.lgbm_model_path
        self.lgbm_min_trades = config.lgbm_min_trades
        self.lgbm_blocked_trades = 0
        self.lgbm_approved_trades = 0
        self.lgbm_last_confidence = 0.5  # Track voor state enrichment
        self.lgbm_rejection_penalty = 0.0  # Track voor reward shaping
        
        # CHECK CONFIG! use_lgbm_filter moet True zijn
        if config.use_lgbm_filter and LIGHTGBM_AVAILABLE:
            self.lgbm_filter = LGBMTradeFilterV2(
                model_path=self.lgbm_model_path if Path(self.lgbm_model_path).exists() else None,
                confidence_threshold=config.lgbm_confidence_threshold,  # CORRECT naam!
                use_focal_loss=config.lgbm_use_focal_loss,
                focal_gamma=2.0,
                focal_alpha=0.25,
                calibrate=config.lgbm_use_calibration,
                logger=logger
            )
            if self.lgbm_filter.is_trained:
                self.log.info("  + LightGBM Filter V2 LOADED (Focal Loss + Calibration!)")
            else:
                self.log.info("  + LightGBM Filter V2 STANDBY (wacht op 500 trades)")
        elif not config.use_lgbm_filter:
            self.log.info("  ⚠️ LightGBM Filter UITGESCHAKELD (config)")
        else:
            self.log.warning("  ⚠️ LightGBM niet beschikbaar - filter uitgeschakeld")
        
        # Trade tracking for hindsight
        self.current_trade_entry = 0.0
        self.current_trade_direction = 0.0
        self._last_closed_pnl = 0.0
        
        # Multi-processing
        self.executor: Optional[ProcessPoolExecutor] = None
        if config.use_multiprocessing:
            self._setup_multiprocessing()
        
        self.log.info(f"TradingEnvironment HINDSIGHT: {len(self.df)} steps")
        if config.use_lstm:
            self.log.info("  + LSTM sequence learning enabled")
        if config.use_multiprocessing:
            self.log.info(f"  + Multi-processing with {config.num_workers} workers")
    
    def _setup_multiprocessing(self) -> None:
        """Setup multi-processing pool"""
        try:
            self.executor = ProcessPoolExecutor(
                max_workers=self.config.num_workers,
                mp_context=mp.get_context('spawn')
            )
            self.log.info(f"✅ Multi-processing pool created with {self.config.num_workers} workers")
        except Exception as e:
            self.log.warning(f"Could not create process pool: {e}. Using single process.")
            self.executor = None
    
    def reset(self, seed: Optional[int] = None) -> Tuple[np.ndarray, dict]:
        """Reset environment for new episode"""
        if seed:
            np.random.seed(seed)
        
        # Reset account state
        self.balance = float(self.config.initial_balance)
        self.position = 0.0
        self.prev_position = 0.0
        self.entry_price = 0.0
        self.trade_count = 0
        self.blocked_count = 0
        self.time_in_trade = 0
        self.peak_balance = float(self.config.initial_balance)
        self.last_portfolio = float(self.config.initial_balance)
        self.portfolio_history = [self.balance]
        self.returns_buffer.clear()
        
        # Reset DSR
        self.dsr.reset()
        
        # Increment episode count (voor trade logging)
        self.episode_count += 1
        
        # Reset trade tracking
        self.current_trade_entry = 0.0
        self.current_trade_direction = 0.0
        self._last_closed_pnl = 0.0
        
        # V2: Reset LightGBM state enrichment tracking
        self.lgbm_last_confidence = 0.5
        self.lgbm_rejection_penalty = 0.0
        
        # Reset components
        self.risk_manager.reset(self.balance)
        self.eyes.clear_cache()
        
        if self.hindsight:
            self.hindsight.reset()
        
        if self.achievements:
            self.achievements.reset_episode()
        
        # Random start point
        min_start = self.config.lookback_window + 10
        max_start = max(min_start + 1, len(self.df) - 1000)
        self.current_step = np.random.randint(min_start, max_start)
        
        # Get initial observation
        hindsight_features = self.hindsight.get_observation_features() if self.hindsight else None
        achievement_features = self.achievements.get_observation_features() if self.achievements else None
        
        obs = self._get_obs(0.0, hindsight_features, achievement_features)
        info = self._get_info()
        
        return obs, info
    
    def _get_obs(self, last_return: float = 0.0, 
                 hindsight_features: Optional[np.ndarray] = None,
                 achievement_features: Optional[np.ndarray] = None) -> np.ndarray:
        """Get observation vector"""
        pnl = self._calc_pnl()
        drawdown = self.risk_manager.get_current_drawdown()
        
        return self.eyes.get_observation(
            self.current_step, self.position, pnl,
            self.time_in_trade, drawdown, last_return, 
            hindsight_features, achievement_features
        )
    
    def _calc_pnl(self) -> float:
        """Calculate current PnL"""
        if self.position == 0:
            return 0.0
        
        current_price = float(self.df.iloc[self.current_step]['Close'])
        diff = (current_price - self.entry_price) * np.sign(self.position)
        return diff * float(self.config.trade_units) * abs(self.position)
    
    def _get_info(self) -> Dict[str, Any]:
        """Get environment info"""
        portfolio = self.balance + self._calc_pnl()
        current_price = float(self.df.iloc[self.current_step]['Close'])
        
        info = {
            'portfolio_value': portfolio,
            'balance': self.balance,
            'position': self.position,
            'pnl': portfolio - float(self.config.initial_balance),
            'price': current_price,
            'step': self.current_step,
            'trades': self.trade_count,
            'blocked': self.blocked_count,
            'time_in_trade': self.time_in_trade,
            'drawdown': self.risk_manager.get_current_drawdown(),
            
            # === HER INFO: Trading details voor Hindsight Experience Replay ===
            'entry_price': self.entry_price if self.position != 0 else current_price,
            'exit_price': current_price,
            'direction': np.sign(self.position),  # -1, 0, +1
            'unrealized_pnl': self._calc_pnl(),
            'realized_trade_pnl': getattr(self, '_last_closed_pnl', 0.0),  # Laatste gesloten trade
        }
        
        # Add hindsight stats
        if self.hindsight:
            info.update(self.hindsight.get_stats())
        
        # Add achievement stats
        if self.achievements:
            info['streak'] = self.achievements.win_streak
            info['best_streak'] = self.achievements.best_streak
            info['achievement_stats'] = self.achievements.get_stats()
        
        # Add risk stats
        info.update(self.risk_manager.get_position_stats())
        
        # === V2: LIGHTGBM STATE ENRICHMENT (Audit Sectie 5.2.2) ===
        # Agent "ziet" wat de risk manager denkt
        info['lgbm_confidence'] = getattr(self, 'lgbm_last_confidence', 0.5)
        info['lgbm_approved'] = self.lgbm_approved_trades
        info['lgbm_blocked'] = self.lgbm_blocked_trades
        
        # Add action mask to info (for debugging)
        info['action_mask'] = self.get_action_mask()
        
        return info
    
    def get_action_mask(self) -> np.ndarray:
        """
        MASTERPLAN PUNT 4: VEILIGHEID - Action Masking gekoppeld aan RiskManager.
        
        RiskManager heeft VETO authority - als hij NEE zegt, worden acties fysiek geblokkeerd.
        
        Returns:
            np.ndarray: [Long_Allowed, Short_Allowed] 
                        (1.0 = toegestaan, 0.0 = geblokkeerd)
        """
        long_allowed = 1.0
        short_allowed = 1.0
        
        # === 1. RISKMANAGER VETO CHECK (KRITIEK!) ===
        # Dit is de primaire safety check - RiskManager heeft laatste woord
        portfolio_val = self.balance + self._calc_pnl()
        
        if not self.risk_manager.check_drawdown_limit(portfolio_val):
            # VETO! RiskManager zegt: te veel drawdown, GEEN nieuwe trades
            if self.position == 0:
                # Geen positie open - blokkeer alles
                return np.array([0.0, 0.0], dtype=np.float32)
            elif self.position > 0:
                # Long positie - alleen sluiten (short) toegestaan
                long_allowed = 0.0
                short_allowed = 1.0  # Sluiten is OK
            else:
                # Short positie - alleen sluiten (long) toegestaan
                long_allowed = 1.0  # Sluiten is OK
                short_allowed = 0.0
        
        # === 2. Balance Check - genoeg geld voor trade? ===
        min_required = float(self.config.trade_units) * float(self.config.pip_value) * self.MIN_BALANCE_MULTIPLIER
        
        if self.balance < min_required and self.position == 0:
            # Geen geld voor nieuwe trade - alleen HOLD toegestaan
            return np.array([0.0, 0.0], dtype=np.float32)
        
        # === 3. Position Size Check - niet overleveragen ===
        if self.position >= self.config.max_position_size:
            long_allowed = 0.0  # Al max long, geen extra long
        elif self.position <= -self.config.max_position_size:
            short_allowed = 0.0  # Al max short, geen extra short
        
        return np.array([long_allowed, short_allowed], dtype=np.float32)
    
    def step(self, action: np.ndarray) -> Tuple[np.ndarray, float, bool, bool, dict]:
        """
        Take a step in the environment.
        
        Args:
            action: Action from agent [-1, 1]
            
        Returns:
            tuple: (observation, reward, terminated, truncated, info)
        """
        # Convert action to float
        if hasattr(action, '__len__'):
            action_value = float(action[0])
        else:
            action_value = float(action)
        
        original_action = float(np.clip(action_value, -1.0, 1.0))
        action_to_execute = original_action
        
        current_price = float(self.df.iloc[self.current_step]['Close'])
        action_blocked = False
        
        # Update time in trade
        if self.position != 0:
            self.time_in_trade += 1
            
            # === SWAP KOSTEN (1 dag/nacht gratis) ===
            # Guard tegen ZeroDivisionError (Grok audit fix)
            if self.config.swap_free_bars > 0 and self.time_in_trade > self.config.swap_free_bars:
                # Check of we een nieuwe "nacht" zijn (elke 288 bars)
                if self.time_in_trade % self.config.swap_free_bars == 0:
                    swap_cost = self.config.swap_cost_pips * float(self.config.pip_value) * float(self.config.trade_units) * abs(self.position)
                    self.balance -= swap_cost
                    self.log.debug(f"💸 Swap kosten: ${swap_cost:.4f} (dag {self.time_in_trade // self.config.swap_free_bars})")
        
        # === RISK CHECKS ===
        portfolio = self.balance + self._calc_pnl()
        
        # Check drawdown limit
        if not self.risk_manager.check_drawdown_limit(portfolio):
            if self.position != 0:
                self._close_position_with_hindsight(current_price)
            
            if self.hindsight and abs(original_action) > self.MIN_TRADE_SIGNAL:
                self.hindsight.add_shadow_trade(
                    original_action, current_price, 
                    self.current_step, "risk_drawdown"
                )
                action_blocked = True
            
            action_to_execute = 0.0
        
        # Check minimum hold time
        elif self.position != 0 and self.time_in_trade < self.config.min_hold_steps:
            if abs(original_action - self.position) > self.ACTION_CHANGE_THRESHOLD:
                if self.hindsight:
                    self.hindsight.add_shadow_trade(
                        original_action, current_price,
                        self.current_step, "min_hold"
                    )
                action_blocked = True
            action_to_execute = self.position
        
        if action_blocked:
            self.blocked_count += 1
        
        # === EXECUTE ACTION ===
        self.prev_position = self.position
        
        if abs(action_to_execute - self.position) > self.MIN_ACTION_THRESHOLD:
            # Close position if changing direction
            if self.position != 0 and np.sign(action_to_execute) != np.sign(self.position):
                self._close_position_with_hindsight(current_price)
            
            # Open new position (met LightGBM V2 check!)
            if abs(action_to_execute) > self.MIN_TRADE_SIGNAL:
                # === FIX 3: LIGHTGBM FILTER V2 CHECK ===
                lgbm_approved = True
                self.lgbm_rejection_penalty = 0.0  # Reset penalty
                
                if self.lgbm_filter is not None and self.lgbm_filter.is_trained:
                    # Get current observation voor LightGBM
                    hindsight_features = self.hindsight.get_observation_features() if self.hindsight else None
                    achievement_features = self.achievements.get_observation_features() if self.achievements else None
                    current_obs = self._get_obs(0.0, hindsight_features, achievement_features)
                    
                    # V2: Get confidence voor STATE ENRICHMENT
                    self.lgbm_last_confidence = self.lgbm_filter.get_confidence(current_obs)
                    lgbm_approved = self.lgbm_filter.should_trade(current_obs)
                    
                    if lgbm_approved:
                        self.lgbm_approved_trades += 1
                    else:
                        self.lgbm_blocked_trades += 1
                        # V2: REWARD SHAPING - penalty uit config, NIET van filter!
                        self.lgbm_rejection_penalty = self.config.lgbm_rejection_penalty
                        
                        # Log als shadow trade (wat had kunnen zijn)
                        if self.hindsight:
                            self.hindsight.add_shadow_trade(
                                action_to_execute, current_price,
                                self.current_step, "lgbm_filter_v2"
                            )
                        self.log.debug(f"🚫 LightGBM V2 BLOCKED: conf={self.lgbm_last_confidence:.2f}, penalty={self.lgbm_rejection_penalty:.3f}")
                
                if lgbm_approved:
                    self._open_position_with_ghost(action_to_execute, current_price)
        
        # Move to next step
        self.current_step += 1
        
        # === MASTERPLAN PUNT 2: HINDSIGHT DATA-LUS ===
        # Update Hindsight EERST, zodat feedback beschikbaar is voor observatie
        new_price = float(self.df.iloc[min(self.current_step, self.max_steps)]['Close'])
        real_portfolio = self.balance + self._calc_pnl()
        
        if self.hindsight:
            self.hindsight.update(new_price, self.current_step, real_portfolio)
        
        # Update portfolio tracking
        portfolio = real_portfolio  # Hergebruik berekening
        self.portfolio_history.append(portfolio)
        if portfolio > self.peak_balance:
            self.peak_balance = portfolio
        
        # Calculate return
        step_return = (portfolio - self.last_portfolio) / max(self.last_portfolio, Constants.EPSILON)
        self.returns_buffer.append(step_return)
        self.last_portfolio = portfolio
        
        # === CALCULATE REWARD (met Hindsight feedback) ===
        reward, was_good_trade = self._calc_reward_hindsight(portfolio, step_return)
        
        # === ACHIEVEMENT BONUSES ===
        if self.achievements and self.position != self.prev_position:
            # Check streak after trade close
            if self.prev_position != 0 and self.position == 0:
                streak_bonus = self.achievements.record_trade_result(
                    self._last_closed_pnl, was_good_trade
                )
                reward += streak_bonus * self.config.reward_scaling * self.ACHIEVEMENT_BONUS_SCALE
        
        # Check termination
        terminated = False
        truncated = self.current_step >= self.max_steps
        
        # Force close at end
        if truncated and self.position != 0:
            final_price = float(self.df.iloc[min(self.current_step, self.max_steps)]['Close'])
            self._close_position_with_hindsight(final_price)
        
        # Check for catastrophic loss
        drawdown = (self.peak_balance - portfolio) / max(self.peak_balance, Constants.EPSILON)
        if drawdown > self.config.max_drawdown_limit or portfolio < float(self.config.initial_balance) * self.CATASTROPHIC_LOSS_FACTOR:
            terminated = True
            self.log.warning(f"🚨 Episode terminated: drawdown {drawdown:.2%}")
        
        # === PUNT 2: Get Hindsight & Achievement features AFTER update ===
        # Dit garandeert dat de agent de meest recente feedback ziet
        hindsight_features = self.hindsight.get_observation_features() if self.hindsight else None
        achievement_features = self.achievements.get_observation_features() if self.achievements else None
        
        next_obs = self._get_obs(step_return, hindsight_features, achievement_features)
        info = self._get_info()
        
        return next_obs, float(reward), terminated, truncated, info
    
    def _open_position_with_ghost(self, direction: float, price: float) -> None:
        """Open position and start ghost tracking"""
        self.position = direction
        self.entry_price = price
        self.trade_count += 1
        self.time_in_trade = 0
        
        # Save for hindsight
        self.current_trade_entry = price
        self.current_trade_direction = direction
        
        # === FIX 2: Sla observation op voor LightGBM ===
        hindsight_features = self.hindsight.get_observation_features() if self.hindsight else None
        achievement_features = self.achievements.get_observation_features() if self.achievements else None
        self._trade_entry_obs = self._get_obs(0.0, hindsight_features, achievement_features)
        
        # Start ghost tracking
        if self.hindsight:
            self.hindsight.start_ghost(self.current_step, price, self.balance)
        
        # Apply spread only (capped at max 1 pip). No commission/slippage.
        spread_pips = min(float(self.config.spread_pips), self.MAX_SPREAD_PIPS)
        # Scale spread cost with position size (abs(direction)) so partial positions pay less.
        spread_cost = abs(direction) * spread_pips * float(self.config.pip_value * self.config.trade_units)
        total_cost = spread_cost
        
        self.balance -= total_cost
        
        self.log.debug(f"📈 Opened position: {direction:.2f} at {price:.5f}, cost: ${total_cost:.2f}")
    
    def _close_position_with_hindsight(self, price: float) -> None:
        """Close position and register for hindsight tracking"""
        if self.position == 0:
            return
        
        # Calculate PnL
        diff = (price - self.entry_price) * np.sign(self.position)
        pnl = diff * float(self.config.trade_units) * abs(self.position)
        
        # Save for achievement tracking
        self._last_closed_pnl = pnl
        
        # Register for hindsight learning
        if self.hindsight:
            self.hindsight.add_hindsight_trade(
                direction=self.current_trade_direction,
                entry_price=self.current_trade_entry,
                close_price=price,
                close_step=self.current_step,
                realized_pnl=pnl
            )
            
            # Give mentor advice
            if self.achievements:
                if pnl < self.MENTOR_LOSS_THRESHOLD:
                    self.achievements.give_advice("be_more_careful", 0.5, self.current_step)
                elif pnl > self.MENTOR_PROFIT_THRESHOLD:
                    self.achievements.give_advice("hold_longer", 0.3, self.current_step)
            
            # End ghost tracking
            self.hindsight.end_ghost()
        
        # Update balance
        self.balance += pnl
        
        # === FIX 2: LOG TRADE VOOR LIGHTGBM ===
        if hasattr(self, 'trade_logger') and hasattr(self, '_trade_entry_obs'):
            action = 0 if self.current_trade_direction > 0 else 1  # 0=BUY, 1=SELL
            self.trade_logger.log_complete_trade(
                features=self._trade_entry_obs,
                action=action,
                entry_price=self.current_trade_entry,
                exit_price=price,
                pnl=pnl,
                episode=self.episode_count,
                step=self.current_step,
                hold_duration=self.time_in_trade
            )
        
        # Reset position
        self.position = 0.0
        self.entry_price = 0.0
        self.time_in_trade = 0
        self.current_trade_entry = 0.0
        self.current_trade_direction = 0.0
        
        self.log.debug(f"📉 Closed position: PnL ${pnl:.2f}")
    
    def _calc_reward_hindsight(self, portfolio: float, step_return: float) -> Tuple[float, bool]:
        """
        Calculate reward with DSR + hindsight + achievements.
        
        FIX: Gebruik Differential Sharpe Ratio (DSR) voor risk-adjusted reward!
        DSR geeft online, per-stap feedback die rekening houdt met risico.
        
        Returns:
            tuple: (reward, was_good_trade)
        """
        cfg = self.config
        
        # === FIX 1: DSR als BASE REWARD ===
        # DSR is veel beter dan raw PnL omdat het risk-adjusted is
        dsr_reward = self.dsr.calculate(step_return)
        
        # Drawdown penalty (mild!)
        drawdown = self.risk_manager.get_current_drawdown()
        dd_penalty = 0.0
        if drawdown > cfg.drawdown_threshold:
            dd_penalty = -self.DRAWDOWN_PENALTY_FACTOR * (drawdown - cfg.drawdown_threshold)
        
        # Trade penalty (voorkom churning!)
        trade_penalty = 0.0
        if self.position != self.prev_position:
            trade_penalty = -cfg.trade_penalty
        
        # Action bonus (encouragement om te handelen)
        action_bonus = abs(self.position) * cfg.action_bonus
        
        # Hindsight feedback
        hindsight_reward = 0.0
        was_good_trade = False
        if self.hindsight and cfg.hindsight_enabled:
            hindsight_reward = self.hindsight.get_total_feedback()
            was_good_trade = hindsight_reward > 0
        
        # Mentor bonus
        mentor_bonus = 0.0
        if self.achievements:
            if self.position != 0 and self.prev_position == 0:
                mentor_bonus = self.achievements.check_advice_followed("opened_trade", self.current_step)
            elif self.time_in_trade > self.MENTOR_HOLD_TIME_MIN and self.position != 0:
                mentor_bonus = self.achievements.check_advice_followed("held_longer", self.current_step)
        
        # === COMBINE: DSR is de kern! ===
        # V2: Voeg LightGBM rejection penalty toe (Audit Sectie 5.2.1)
        lgbm_penalty = -self.lgbm_rejection_penalty if hasattr(self, 'lgbm_rejection_penalty') else 0.0
        
        raw_reward = (dsr_reward * self.DSR_SCALE_FACTOR +  # DSR is klein, schaal op
                     dd_penalty + 
                     trade_penalty + 
                     action_bonus + 
                     hindsight_reward + 
                     mentor_bonus +
                     lgbm_penalty)  # V2: Agent leert zelf filteren!
        
        scaled_reward = raw_reward * cfg.reward_scaling
        clipped_reward = float(np.clip(scaled_reward, Constants.REWARD_CLIP_MIN, Constants.REWARD_CLIP_MAX))
        
        return clipped_reward, was_good_trade
    
    def maybe_train_lgbm(self) -> bool:
        """
        Train LightGBM V2 filter als we genoeg trades hebben.
        
        V2: Met Focal Loss, Calibration en PR-curve threshold tuning!
        
        Returns:
            bool: True als training gestart/afgerond
        """
        if self.lgbm_filter is None or not LIGHTGBM_AVAILABLE:
            return False
        
        if self.lgbm_filter.is_trained:
            return False  # Al getraind
        
        # Check hoeveel trades we hebben
        trade_stats = self.trade_logger.get_statistics()
        total_trades = trade_stats['total_trades']
        
        if total_trades < self.lgbm_min_trades:
            self.log.debug(f"LightGBM V2: {total_trades}/{self.lgbm_min_trades} trades verzameld")
            return False
        
        self.log.info(f"🎯 LightGBM V2 Training starten! ({total_trades} trades beschikbaar)")
        self.log.info(f"   Focal Loss: ✓ | Calibration: ✓ | PR-curve threshold: ✓")
        
        try:
            # Laad trade data
            trade_data = self.trade_logger.load_training_data()
            
            if len(trade_data) < self.lgbm_min_trades:
                self.log.warning(f"Niet genoeg trades in files: {len(trade_data)}")
                return False
            
            # Train het model (V2 met alle audit fixes!)
            metrics = self.lgbm_filter.train(trade_data)
            
            # Save model
            Path(self.lgbm_model_path).parent.mkdir(parents=True, exist_ok=True)
            self.lgbm_filter.save(self.lgbm_model_path)
            
            # V2: Log meer metrics
            self.log.info(f"✅ LightGBM V2 getraind!")
            self.log.info(f"   Precision: {metrics.get('precision', 0):.1%}")
            self.log.info(f"   Recall: {metrics.get('recall', 0):.1%}")
            self.log.info(f"   Threshold: {metrics.get('threshold', 0.5):.2f}")
            self.log.info(f"   Calibration error: {metrics.get('calibration_error', 0):.3f}")
            return True
            
        except Exception as e:
            self.log.error(f"LightGBM V2 training failed: {e}")
            return False
    
    def close(self) -> None:
        """Clean up resources"""
        # Flush trade logger
        if hasattr(self, 'trade_logger'):
            self.trade_logger.close()
            
            # Probeer LightGBM te trainen als we genoeg data hebben
            self.maybe_train_lgbm()
        
        # Log LightGBM V2 stats
        if self.lgbm_filter is not None:
            total = self.lgbm_approved_trades + self.lgbm_blocked_trades
            if total > 0:
                self.log.info(
                    f"🎯 LightGBM V2 Stats: "
                    f"Approved: {self.lgbm_approved_trades} | "
                    f"Blocked: {self.lgbm_blocked_trades} | "
                    f"Block rate: {self.lgbm_blocked_trades/total:.1%}"
                )
                # V2: Log calibration quality als beschikbaar
                if hasattr(self.lgbm_filter, 'calibration_error') and self.lgbm_filter.calibration_error > 0:
                    self.log.info(f"   Calibration error: {self.lgbm_filter.calibration_error:.3f}")
        
        if self.executor:
            self.executor.shutdown(wait=True)
            self.log.info("Multi-processing pool shutdown")
    
    # ========================================================================
    # CURRICULUM LEARNING - Gemini DeepSearch
    # ========================================================================
    
    def enable_curriculum_learning(self, window_size: Optional[int] = None) -> None:
        """
        Activeer curriculum learning.
        
        Sorteert data op volatiliteit zodat training begint met "makkelijke" 
        periodes (lage volatiliteit) en geleidelijk moeilijker wordt.
        
        Args:
            window_size: Volatility window size (default: from config)
        
        Toegevoegd door: Gemini DeepSearch analyse
        """
        if window_size is None:
            window_size = self.config.curriculum_window_size
        
        # Bereken volatiliteit per window
        if 'close' in self.df.columns:
            close_col = 'close'
        elif 'Close' in self.df.columns:
            close_col = 'Close'
        else:
            close_col = self.df.columns[0]  # Fallback
        
        self.volatility = self.df[close_col].pct_change().rolling(
            window=window_size
        ).std()
        
        # Sorteer indices op volatiliteit (laag naar hoog)
        min_start = self.config.lookback_window + window_size
        max_start = len(self.df) - 1000
        valid_indices = np.arange(min_start, max_start)
        vols = self.volatility.iloc[valid_indices].values
        
        # Handle NaN
        vols = np.nan_to_num(vols, nan=np.nanmean(vols))
        
        self.sorted_indices = valid_indices[np.argsort(vols)]
        self.curriculum_enabled = True
        self.curriculum_difficulty = self.CURRICULUM_INITIAL_DIFFICULTY  # Start makkelijk
        
        self.log.info(f"🎯 Curriculum Learning enabled: {len(self.sorted_indices)} sorted periods")
    
    def set_difficulty(self, difficulty: float) -> None:
        """
        Set curriculum difficulty level.
        
        Args:
            difficulty: 0.0 = alleen makkelijkste data, 1.0 = alle data
        """
        if not hasattr(self, 'curriculum_enabled') or not self.curriculum_enabled:
            self.log.warning("Curriculum learning not enabled. Call enable_curriculum_learning() first.")
            return
        
        self.curriculum_difficulty = np.clip(difficulty, 0.0, 1.0)
        self.log.debug(f"Curriculum difficulty set to {self.curriculum_difficulty:.2f}")
    
    def set_start_index(self, index: int) -> None:
        """
        Force een specifieke start index voor de volgende episode.
        
        Args:
            index: Start index in dataframe
        """
        self._forced_start_index = index
    
    def reset_with_curriculum(self, seed: Optional[int] = None) -> Tuple[np.ndarray, dict]:
        """
        Reset met curriculum-geselecteerde startpositie.
        
        Gebruik in plaats van reset() wanneer curriculum learning actief is.
        """
        if seed:
            np.random.seed(seed)
        
        # Reset account state (zelfde als normale reset)
        self.balance = float(self.config.initial_balance)
        self.position = 0.0
        self.prev_position = 0.0
        self.entry_price = 0.0
        self.trade_count = 0
        self.blocked_count = 0
        self.time_in_trade = 0
        self.peak_balance = float(self.config.initial_balance)
        self.last_portfolio = float(self.config.initial_balance)
        self.portfolio_history = [self.balance]
        self.returns_buffer.clear()
        
        self.current_trade_entry = 0.0
        self.current_trade_direction = 0.0
        self._last_closed_pnl = 0.0
        
        self.risk_manager.reset(self.balance)
        self.eyes.clear_cache()
        
        if self.hindsight:
            self.hindsight.reset()
        if self.achievements:
            self.achievements.reset_episode()
        
        # CURRICULUM: Selecteer start index
        if hasattr(self, '_forced_start_index'):
            self.current_step = self._forced_start_index
            del self._forced_start_index
        elif hasattr(self, 'curriculum_enabled') and self.curriculum_enabled:
            # Bepaal bereik van indices
            max_idx_pointer = int(len(self.sorted_indices) * self.curriculum_difficulty)
            max_idx_pointer = max(max_idx_pointer, self.CURRICULUM_MIN_OPTIONS)  # Minimaal 100 opties
            
            # Kies random uit toegestane (makkelijke) indices
            random_pointer = np.random.randint(0, max_idx_pointer)
            self.current_step = self.sorted_indices[random_pointer]
        else:
            # Normale random start
            min_start = self.config.lookback_window + 10
            max_start = max(min_start + 1, len(self.df) - 1000)
            self.current_step = np.random.randint(min_start, max_start)
        
        # Get initial observation
        hindsight_features = self.hindsight.get_observation_features() if self.hindsight else None
        achievement_features = self.achievements.get_observation_features() if self.achievements else None
        
        obs = self._get_obs(0.0, hindsight_features, achievement_features)
        info = self._get_info()
        info['curriculum_difficulty'] = getattr(self, 'curriculum_difficulty', None)
        
        return obs, info
    
    def get_curriculum_stats(self) -> dict:
        """Get curriculum learning statistics."""
        if not hasattr(self, 'curriculum_enabled') or not self.curriculum_enabled:
            return {'enabled': False}
        
        return {
            'enabled': True,
            'difficulty': self.curriculum_difficulty,
            'total_periods': len(self.sorted_indices),
            'available_periods': int(len(self.sorted_indices) * self.curriculum_difficulty)
        }
