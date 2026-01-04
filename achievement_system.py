"""
BABY CLAUDE V9BC - ACHIEVEMENT SYSTEM
Gamification voor de agent met mentor-student dynamiek
Refactored volgens MASTERPLAN - FASE 4 Core Laag
"""

import numpy as np
from dataclasses import dataclass
from typing import List, Dict, Any
import logging

from .config import BabyClaudeConfig


@dataclass
class MentorAdvice:
    """
    Advies dat de mentor (hindsight) heeft gegeven.
    
    Mentor = hindsight system dat achteraf beoordeelt of acties goed waren.
    Agent krijgt feedback en kan leren van dit advies.
    """
    advice_type: str          # "hold_longer", "close_earlier", "dont_trade", "do_trade"
    timestamp: int            # Wanneer gegeven
    strength: float           # Hoe sterk het advies (0.0-1.0)
    followed: bool = False    # Heeft agent het opgevolgd?


class AchievementSystem:
    """
    🎮 Gamification System voor de agent!
    
    FIRMWARE CONSTANTS:
    - RECENT_ADVICE_MAXLEN: Max aantal recente adviezen (10)
    - LEGENDARY_BONUS: Bonus voor streaks > 10, elke 5 trades (0.3)
    - QUICK_LEARNER_BONUS: Bonus voor snel advies opvolgen (0.15)
    - QUICK_LEARNER_THRESHOLD: Max steps om "quick" te zijn (5)
    
    Features:
    1. Streak bonussen - consistente goede trades
    2. Mentor bonussen - agent luistert naar feedback
    3. Achievement tracking - gamification metrics
    """
    
    # ====================================================================
    # FIRMWARE CONSTANTS - NIET CONFIGUREERBAAR
    # ====================================================================
    RECENT_ADVICE_MAXLEN = 10         # Recent advice buffer size
    LEGENDARY_BONUS = 0.3             # Bonus voor > 10 streaks (elke 5)
    QUICK_LEARNER_BONUS = 0.15        # Bonus voor snel advies opvolgen
    QUICK_LEARNER_THRESHOLD = 5       # Max steps voor "quick learner"
    
    def __init__(self, config: BabyClaudeConfig, logger: logging.Logger):
        """
        Initialize Achievement System.
        
        Args:
            config: Baby Claude configuration
            logger: Logger instance
        """
        self.config = config
        self.log = logger
        
        # Streak tracking
        self.win_streak = 0
        self.best_streak = 0
        self.total_streaks_3plus = 0
        
        # Mentor tracking
        self.recent_advice: List[MentorAdvice] = []
        self.advice_followed_count = 0
        self.advice_ignored_count = 0
        
        # Achievement stats
        self.achievements = {
            'hot_streak_3': 0,      # 3 wins in a row
            'on_fire_5': 0,         # 5 wins in a row  
            'unstoppable_10': 0,    # 10 wins in a row
            'good_student': 0,      # Followed mentor advice
            'quick_learner': 0,     # Followed advice within 5 trades
        }
        
        self.log.info("🎮 AchievementSystem initialized")
    
    def record_trade_result(self, pnl: float, was_good_timing: bool) -> float:
        """
        Record een trade resultaat en geef streak bonus.
        
        Args:
            pnl: Trade PnL
            was_good_timing: Was het goede timing? (van hindsight)
            
        Returns:
            float: Bonus reward voor streaks
        """
        bonus = 0.0
        
        # Bepaal of dit een "goede" trade was
        is_win = pnl > 0 or was_good_timing
        
        if is_win:
            self.win_streak += 1
            
            # Streak bonussen! (configureerbaar via config)
            if self.win_streak == 3:
                bonus = self.config.streak_bonus_3
                self.achievements['hot_streak_3'] += 1
                self.total_streaks_3plus += 1
                self.log.info("🔥 HOT STREAK! 3 goede trades!")
            
            elif self.win_streak == 5:
                bonus = self.config.streak_bonus_5
                self.achievements['on_fire_5'] += 1
                self.log.info("🔥🔥 ON FIRE! 5 goede trades!")
            
            elif self.win_streak == 10:
                bonus = self.config.streak_bonus_10
                self.achievements['unstoppable_10'] += 1
                self.log.info("🔥🔥🔥 UNSTOPPABLE! 10 goede trades!")
            
            elif self.win_streak > 10 and self.win_streak % 5 == 0:
                # Legendary streaks (elke 5 na 10)
                bonus = self.LEGENDARY_BONUS
                self.log.info(f"🔥 LEGENDARY! {self.win_streak} streak!")
            
            # Track best streak
            if self.win_streak > self.best_streak:
                self.best_streak = self.win_streak
        
        else:
            # Streak broken, maar geen straf! (COACH VIBE)
            if self.win_streak >= 3:
                self.log.info(f"Streak ended at {self.win_streak}. Goed geprobeerd!")
            self.win_streak = 0
        
        return bonus
    
    def give_advice(self, advice_type: str, strength: float, step: int) -> None:
        """
        Coach geeft advies aan de agent.
        
        Args:
            advice_type: Type advies ("hold_longer", "close_earlier", 
                        "be_more_active", "be_more_careful")
            strength: Hoe sterk het advies (0.0-1.0)
            step: Huidige step
        """
        advice = MentorAdvice(
            advice_type=advice_type,
            timestamp=step,
            strength=max(0.0, min(1.0, strength))  # Clamp to [0, 1]
        )
        self.recent_advice.append(advice)
        
        # Houd alleen recente adviezen (firmware constant)
        if len(self.recent_advice) > self.RECENT_ADVICE_MAXLEN:
            self.recent_advice.pop(0)
        
        self.log.debug(f"📚 Mentor geeft advies: {advice_type} (strength: {strength:.2f})")
    
    def check_advice_followed(self, action_type: str, step: int) -> float:
        """
        Check of de agent recent advies heeft opgevolgd.
        
        Args:
            action_type: Type actie dat werd uitgevoerd
                        ("held_longer", "closed_earlier", "opened_trade", "skipped_risky")
            step: Huidige step
            
        Returns:
            float: Bonus als advies is opgevolgd
        """
        bonus = 0.0
        
        for advice in self.recent_advice:
            if advice.followed:
                continue
            
            # Check of actie overeenkomt met advies
            followed = False
            
            if advice.advice_type == "hold_longer" and action_type == "held_longer":
                followed = True
            elif advice.advice_type == "close_earlier" and action_type == "closed_earlier":
                followed = True
            elif advice.advice_type == "be_more_active" and action_type == "opened_trade":
                followed = True
            elif advice.advice_type == "be_more_careful" and action_type == "skipped_risky":
                followed = True
            
            if followed:
                advice.followed = True
                self.advice_followed_count += 1
                
                # Hoe sneller opgevolgd, hoe meer bonus
                steps_since_advice = step - advice.timestamp
                if steps_since_advice <= self.QUICK_LEARNER_THRESHOLD:
                    # Quick learner! Advies snel opgevolgd
                    bonus = self.QUICK_LEARNER_BONUS * advice.strength
                    self.achievements['quick_learner'] += 1
                    self.log.info("📚 QUICK LEARNER! Snel advies opgevolgd!")
                else:
                    # Good student, maar iets langzamer
                    bonus = self.config.advice_follow_bonus * advice.strength
                    self.achievements['good_student'] += 1
                    self.log.debug("📚 Good student! Advies opgevolgd.")
                
                break  # Één bonus per check
        
        return bonus
    
    def get_observation_features(self) -> np.ndarray:
        """
        Features voor observation space.
        
        Provides 3 achievement features:
        - Current streak (normalized to 0-1, max at 10)
        - Has recent advice (boolean)
        - Advice follow rate (0.0-1.0)
        
        Returns:
            np.ndarray: 3 features for agent observation
        """
        features = np.zeros(3, dtype=np.float32)
        
        # Streak (genormaliseerd naar 0-1, max bij 10)
        features[0] = min(self.win_streak / 10, 1.0)
        
        # Heeft recent advies?
        features[1] = 1.0 if self.recent_advice else 0.0
        
        # Advies opvolg-rate
        total_advice = self.advice_followed_count + self.advice_ignored_count
        if total_advice > 0:
            features[2] = self.advice_followed_count / total_advice
        else:
            features[2] = 0.5  # Neutraal
        
        return features
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get comprehensive statistics.
        
        Returns:
            dict: Achievement statistics
        """
        total_advice = self.advice_followed_count + self.advice_ignored_count
        
        return {
            'current_streak': self.win_streak,
            'best_streak': self.best_streak,
            'total_3plus_streaks': self.total_streaks_3plus,
            'advice_follow_rate': self.advice_followed_count / total_advice if total_advice > 0 else 0,
            'achievements': self.achievements.copy()
        }
    
    def reset_episode(self) -> None:
        """
        Reset voor nieuwe episode (behoud achievements).
        
        Clears episode-specific state maar behoudt achievement counts.
        """
        self.win_streak = 0
        self.recent_advice.clear()
    
    def log_summary(self) -> None:
        """
        Log samenvatting van achievements.
        
        Logs best streak, total streaks, en advice follow rate.
        """
        stats = self.get_stats()
        self.log.info(
            f"🎮 Achievements: "
            f"Best streak: {stats['best_streak']} | "
            f"3+ streaks: {stats['total_3plus_streaks']} | "
            f"Advice followed: {stats['advice_follow_rate']:.0%}"
        )
        self.log.info(f"   🏆 Achievements: {self.achievements}")
"""
BABY CLAUDE V9BC - CENTRALIZED CONFIGURATION
Single source of truth voor ALLE parameters.
Refactored volgens MASTERPLAN - FASE 1 Support Laag
"""

from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import List, Dict, Any
import torch


@dataclass
class BabyClaudeConfig:
    """Complete centralized configuration for Baby Claude V9BC
    
    RULES:
    - NO hardcoded parameters anywhere else
    - ALL modules take config: BabyClaudeConfig in __init__
    - Feature flags control component activation
    """
    
    # === IDENTIFICATION ===
    version: str = "9BC"
    name: str = "BABY_CLAUDE_V9BC"
    seed: int = 42
    
    # === DATA PATHS (pathlib!) ===
    base_dir: Path = field(default_factory=lambda: Path.cwd())
    data_dir: Path = field(init=False)
    logs_dir: Path = field(init=False)
    models_dir: Path = field(init=False)
    checkpoints_dir: Path = field(init=False)
    trade_log_dir: str = "data/trade_logs"          # TradeLogger output directory
    lgbm_model_path: str = "models/lgbm_filter_v2.pkl"  # LightGBM model path
    
    # === TRADING PARAMETERS ===
    initial_balance: Decimal = field(default_factory=lambda: Decimal("1000.00"))
    leverage: Decimal = field(default_factory=lambda: Decimal("33.0"))
    lot_size: Decimal = field(default_factory=lambda: Decimal("0.01"))
    standard_lot_units: int = 100_000
    spread_pips: Decimal = field(default_factory=lambda: Decimal("1.0"))
    pip_value: Decimal = field(default_factory=lambda: Decimal("0.0001"))
    margin_buffer: Decimal = field(default_factory=lambda: Decimal("35.0"))
    commission_rate: float = 0.0
    
    # === SWAP KOSTEN ===
    swap_free_bars: int = 288
    swap_cost_pips: float = 0.5
    
    # === RISK MANAGEMENT ===
    max_drawdown_limit: float = 0.25
    max_position_size: float = 1.0
    min_position_size: float = 0.1
    min_hold_steps: int = 20
    drawdown_threshold: float = 0.05
    
    # === MULTI-TIMEFRAME SETTINGS ===
    timeframes: List[str] = field(default_factory=lambda: ['5M', '1H', '4H'])
    lookback_window: int = 20
    sharpe_window: int = 20
    
    # === OBSERVATION SPACE DIMENSIONS ===
    obs_dim: int = 118
    action_dim: int = 1
    
    # === LSTM CONFIGURATION ===
    use_lstm: bool = True
    lstm_hidden_size: int = 128
    lstm_num_layers: int = 1
    lstm_sequence_length: int = 10
    
    # === R2D2 BURN-IN CONFIGURATION ===
    use_r2d2_burnin: bool = True
    r2d2_burn_in_length: int = 20
    r2d2_sequence_length: int = 40
    r2d2_overlap: int = 20
    store_hidden_states: bool = True
    
    # === NEURAL NETWORK ARCHITECTURE ===
    hidden_dim: int = 512
    num_layers: int = 3
    dropout_rate: float = 0.1
    max_grad_norm: float = 10.0
    
    # === SAC HYPERPARAMETERS ===
    total_timesteps: int = 200_000
    buffer_size: int = 500_000
    batch_size: int = 512
    warmup_steps: int = 15_000
    updates_per_step: int = 4
    update_every: int = 1
    gradient_steps: int = 1
    
    # Learning rates
    lr_actor: float = 1e-4
    lr_critic: float = 5e-4
    lr_alpha: float = 2e-4
    lr_lstm: float = 1e-4
    
    # Temperature parameters
    gamma: float = 0.99
    tau: float = 0.005
    initial_alpha: float = 0.25
    min_alpha: float = 0.05
    target_entropy: float = -0.3
    max_alpha: float = 10.0
    log_alpha_min: float = -4.6
    
    # === REWARD SHAPING ===
    reward_scaling: float = 0.4
    use_log_returns: bool = True
    sharpe_weight: float = 0.3
    drawdown_penalty: float = 0.5
    trade_penalty: float = 0.05
    action_bonus: float = 0.0
    dsr_eta: float = 0.01                        # DSR learning rate (1/100)
    
    # === HINDSIGHT LEARNING ===
    hindsight_enabled: bool = True
    shadow_max_trades: int = 10
    shadow_max_duration: int = 50
    shadow_weight: float = 0.2
    ghost_enabled: bool = True
    ghost_weight: float = 0.15
    hindsight_max_trades: int = 10
    hindsight_duration: int = 20
    hindsight_weight: float = 0.25
    
    # === ACHIEVEMENT SYSTEM ===
    achievement_enabled: bool = True
    streak_bonus_3: float = 0.1
    streak_bonus_5: float = 0.2
    streak_bonus_10: float = 0.5
    advice_follow_bonus: float = 0.1
    
    # === MULTI-PROCESSING ===
    use_multiprocessing: bool = False
    num_workers: int = 0
    max_workers: int = 4
    prefetch_factor: int = 2
    
    # === GPU OPTIMALISATIE ===
    pin_memory: bool = True
    non_blocking: bool = True
    cudnn_benchmark: bool = True
    
    # === FEATURE FLAGS (VERPLICHT!) ===
    # Core components
    enable_voting_agent: bool = True
    enable_iqn: bool = False
    enable_her: bool = False
    enable_decision_transformer: bool = False
    enable_curriculum: bool = True
    enable_regime_detection: bool = True
    enable_ensemble: bool = False
    enable_ewc: bool = False
    enable_adaptive_lr: bool = True
    
    # === IQN (Distributional RL) ===
    iqn_n_quantiles: int = 32
    iqn_kappa: float = 1.0
    iqn_alpha_cvar: float = 0.1
    risk_preference: str = 'neutral'
    
    # === PER (Prioritized Experience Replay) ===
    use_per: bool = False            # ⚠️ EXPERIMENTAL - Set True to enable
    per_alpha: float = 0.6           # Prioritization exponent (0 = uniform, 1 = full)
    per_beta: float = 0.4            # Importance sampling exponent
    per_beta_increment: float = 0.001  # Beta annealing rate per sample
    per_min_priority: float = 1e-6   # Minimum priority to avoid zero-division
    per_max_priority_clip: float = 100.0  # Clip extreme TD-errors
    
    # === HER (Goal-conditioned RL) ===
    use_her: bool = False            # ⚠️ EXPERIMENTAL - Set True to enable
    her_ratio: float = 0.5           # Fraction of HER samples (0.0 - 1.0)
    her_n_sampled_goal: int = 4      # Synthetic goals per transition
    her_strategy: str = 'future'     # 'future' or 'final'
    her_goal_threshold: float = 0.01 # Success threshold (1%)
    her_goal_dim: int = 3            # Goal vector dimension [target_pips, hold_time, risk_reward]
    
    # === CURRICULUM LEARNING ===
    curriculum_initial_difficulty: float = 0.1
    curriculum_max_difficulty: float = 1.0
    curriculum_steps_per_level: int = 10000
    curriculum_increase_rate: float = 0.05
    curriculum_window_size: int = 30             # Volatility window for sorting
    
    # === MARKET REGIME DETECTION ===
    regime_n_components: int = 2
    regime_covariance_type: str = 'full'
    regime_lookback: int = 1000
    
    # === LIGHTGBM FILTER V2 ===
    use_lgbm_filter: bool = True                 # Enable/disable LightGBM filter
    lgbm_min_trades: int = 500                   # Minimum trades before training
    lgbm_confidence_threshold: float = 0.55      # Min precision (via PR-curve)
    lgbm_rejection_penalty: float = 0.05         # Reward shaping penalty
    lgbm_use_focal_loss: bool = True             # Focal Loss for class imbalance
    lgbm_use_calibration: bool = True            # Probability calibration
    
    # === ENSEMBLE METHODS ===
    ensemble_voting: str = 'soft'
    
    # === EWC (Elastic Weight Consolidation) ===
    ewc_lambda: float = 1000.0
    
    # === ADAPTIVE LEARNING RATE ===
    adaptive_lr_patience: int = 5
    adaptive_lr_factor: float = 0.5
    adaptive_lr_min: float = 1e-6
    adaptive_lr_max: float = 1e-3
    
    # === TRAINING CONTROL ===
    device: str = field(init=False)
    trade_units: Decimal = field(init=False)
    log_interval: int = 10
    save_interval: int = 5000
    eval_interval: int = 1000
    log_level: str = "INFO"
    watchdog_timeout: int = 120
    
    def __post_init__(self) -> None:
        """Initialize derived parameters and paths"""
        # Device selection
        self.device = "cuda" if torch.cuda.is_available() else "cpu"
        
        # Trade units calculation
        self.trade_units = self.lot_size * self.standard_lot_units
        
        # Initialize paths (pathlib!)
        self.data_dir = self.base_dir / "data"
        self.logs_dir = self.base_dir / "logs"
        self.models_dir = self.base_dir / "models"
        self.checkpoints_dir = self.base_dir / "checkpoints"
        
        # Create directories if they don't exist
        for dir_path in [self.data_dir, self.logs_dir, 
                        self.models_dir, self.checkpoints_dir]:
            dir_path.mkdir(parents=True, exist_ok=True)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for saving"""
        result = {}
        for key, value in self.__dict__.items():
            if isinstance(value, Decimal):
                result[key] = float(value)
            elif isinstance(value, Path):
                result[key] = str(value)
            elif not key.startswith('_'):
                result[key] = value
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'BabyClaudeConfig':
        """Create config from dictionary"""
        dataclass_fields = {f.name for f in cls.__dataclass_fields__.values()}
        filtered_data = {k: v for k, v in data.items() if k in dataclass_fields}
        
        # Convert string paths back to Path objects
        if 'base_dir' in filtered_data:
            filtered_data['base_dir'] = Path(filtered_data['base_dir'])
        
        return cls(**filtered_data)
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Tuple, Dict, Any
import numpy as np


@dataclass
class BabyClaudeConfig:
    """
    🚀 BABY CLAUDE V9BC - SINGLE SOURCE OF TRUTH CONFIGURATION
    Alle configureerbare parameters in één dataclass.
    Geen magic numbers in andere bestanden meer.
    """
    
    # =========================
    # PATHS & DIRECTORIES
    # =========================
    project_root: Path = Path(".")
    log_dir: Path = Path("logs")
    checkpoint_dir: Path = Path("checkpoints")
    
    # =========================
    # TRADE EXECUTION PARAMETERS
    # =========================
    trade_units: float = 1.0                    # Position size in units
    min_trade_pnl_for_feedback: float = 0.01    # Minimum PnL om feedback te geven
    
    # =========================
    # HINDSIGHT/SHADOW/GHOST - CAPACITY PARAMETERS
    # =========================
    shadow_max_trades: int = 20                 # Max actieve shadow trades
    shadow_max_duration: int = 50               # Max stappen om shadow trade te volgen
    shadow_closed_maxlen: int = 100             # History buffer voor gesloten shadows
    
    hindsight_max_trades: int = 20              # Max actieve hindsight trades
    hindsight_duration: int = 30                # Stappen om hindsight te volgen na sluiten
    hindsight_closed_maxlen: int = 100          # History buffer voor expired hindsight
    
    ghost_enabled: bool = True                  # Ghost tracking aan/uit
    ghost_tracking_duration: int = 50           # Max stappen voor ghost tracking
    
    # =========================
    # FEEDBACK SCALES & WEIGHTS
    # =========================
    # Primary scales (SSOT)
    shadow_feedback_scale: float = 100.0
    hindsight_feedback_scale: float = 120.0
    ghost_feedback_scale: float = 80.0
    
    # Feedback caps (maximale feedback per trade/position)
    max_shadow_feedback: float = 0.5
    max_hindsight_feedback: float = 0.5
    max_ghost_feedback: float = 0.5
    
    # Weights voor totale feedback (MOETEN optellen tot 1.0)
    shadow_weight: float = 0.34
    hindsight_weight: float = 0.33
    ghost_weight: float = 0.33
    
    # Interim feedback weights
    shadow_interim_feedback_weight: float = 0.3  # Voor actieve shadow trades
    hindsight_timing_weight: float = 0.7         # Gewicht voor timing score
    
    # =========================
    # PENALTIES & BONUSES
    # =========================
    # Hindsight penalties
    hindsight_early_close_penalty: float = -0.03
    
    # Ghost penalties
    ghost_small_loss_penalty: float = -0.02
    ghost_large_loss_penalty: float = -0.04
    
    # Shadow bonuses
    shadow_good_block_bonus: float = 0.5          # Max bonus voor goede blokkering
    shadow_missed_opportunity_base: float = -0.02 # Basis penalty voor gemiste kans
    shadow_missed_opportunity_factor: float = 0.05 # Factor voor gemiste winst
    
    # Hindsight bonuses
    hindsight_perfect_timing_bonus: float = 0.5   # Max bonus voor perfecte timing
    hindsight_early_but_win_bonus: float = 0.08   # Bonus als te vroeg maar wel winst
    hindsight_neutral_bonus: float = 0.05         # Neutrale bonus
    
    # Ghost bonuses
    ghost_nice_win_threshold: float = 10.0        # Drempel voor "mooie winst"
    ghost_nice_win_bonus: float = 0.5             # Max bonus voor mooie winst
    ghost_small_win_bonus: float = 0.1            # Bonus voor kleine winst
    ghost_small_loss_threshold: float = -20.0     # Drempel voor "klein vs groot verlies"
    
    # =========================
    # TIME & DECAY PARAMETERS
    # =========================
    feedback_time_decay: float = 0.99
    shadow_time_bonus_cap: float = 0.1
    shadow_time_bonus_steps: float = 100.0
    
    # =========================
    # PnL NORMALIZATION PARAMETERS
    # =========================
    pnl_normalization_factor: float = 100.0       # Voor feedback berekening
    max_pnl_for_feedback: float = 50.0           # Voor feature normalization
    max_pnl_for_clip: float = 50.0               # Voor np.clip operations
    
    # =========================
    # FEATURE NORMALIZATION RANGES
    # =========================
    feature_normalization_ranges: Dict[str, Tuple[float, float]] = field(
        default_factory=lambda: {
            'shadow_count': (0.0, 1.0),          # Normalized to [0, 1]
            'shadow_pnl': (-1.0, 1.0),           # Normalized to [-1, 1]
            'hindsight_count': (0.0, 1.0),       # Normalized to [0, 1]
            'hindsight_timing': (-1.0, 1.0),     # Normalized to [-1, 1]
            'ghost_duration': (0.0, 1.0),        # Normalized to [0, 1]
            'ghost_pnl': (-1.0, 1.0),            # Normalized to [-1, 1]
        }
    )
    
    # =========================
    # TIMING & DURATION CONSTANTS
    # =========================
    min_duration_for_meaningful_feedback: int = 5     # Min stappen voor ghost feedback
    max_duration_normalization: int = 50              # Voor feature normalization
    
    # =========================
    # MATH CONSTANTS (voor numerieke stabiliteit)
    # =========================
    epsilon: float = 1e-6          # Voor deling door bijna-nul
    timing_score_min_range: float = 0.01  # Min range voor timing score
    
    # =========================
    # VALIDATION & SAFETY CHECKS
    # =========================
    def __post_init__(self):
        """🚨 STRENGE VALIDATIE - geen dubbele checks nodig in andere files"""
        
        # Ensure directories exist
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.checkpoint_dir.mkdir(parents=True, exist_ok=True)
        
        # ============ WEIGHT VALIDATION ============
        # Feedback weights moeten optellen tot 1.0
        feedback_weights = [
            ("shadow_weight", self.shadow_weight),
            ("hindsight_weight", self.hindsight_weight),
            ("ghost_weight", self.ghost_weight)
        ]
        
        total = sum(w for _, w in feedback_weights)
        if not abs(total - 1.0) < 1e-6:
            weight_str = " + ".join([f"{name}={w:.3f}" for name, w in feedback_weights])
            raise ValueError(
                f"Hindsight weights must sum to 1.0 ({weight_str} = {total:.3f})"
            )
        
        # Interim weights moeten tussen 0 en 1 zijn
        for name, val in [
            ("shadow_interim_feedback_weight", self.shadow_interim_feedback_weight),
            ("hindsight_timing_weight", self.hindsight_timing_weight)
        ]:
            if not 0.0 <= val <= 1.0:
                raise ValueError(f"{name} must be in [0, 1] (got {val})")
        
        # ============ SCALE & CAP VALIDATION ============
        for name, val in {
            "shadow_feedback_scale": self.shadow_feedback_scale,
            "hindsight_feedback_scale": self.hindsight_feedback_scale,
            "ghost_feedback_scale": self.ghost_feedback_scale,
            "pnl_normalization_factor": self.pnl_normalization_factor,
        }.items():
            if val <= 0:
                raise ValueError(f"{name} must be > 0 (got {val})")
        
        for name, val in {
            "max_shadow_feedback": self.max_shadow_feedback,
            "max_hindsight_feedback": self.max_hindsight_feedback,
            "max_ghost_feedback": self.max_ghost_feedback,
        }.items():
            if not (0.0 < val <= 1.0):
                raise ValueError(f"{name} must be in (0, 1] (got {val})")
        
        # ============ TRADE CONFIG VALIDATION ============
        for name, val in {
            "trade_units": self.trade_units,
            "shadow_max_trades": self.shadow_max_trades,
            "hindsight_max_trades": self.hindsight_max_trades,
            "shadow_max_duration": self.shadow_max_duration,
            "hindsight_duration": self.hindsight_duration,
            "shadow_closed_maxlen": self.shadow_closed_maxlen,
            "hindsight_closed_maxlen": self.hindsight_closed_maxlen,
            "ghost_tracking_duration": self.ghost_tracking_duration,
        }.items():
            if val <= 0:
                raise ValueError(f"{name} must be > 0 (got {val})")
        
        # ============ BONUS/PENALTY SANITY CHECKS ============
        # Zorg dat bonuses positief zijn en penalties negatief
        bonuses = [
            ("shadow_good_block_bonus", self.shadow_good_block_bonus),
            ("hindsight_perfect_timing_bonus", self.hindsight_perfect_timing_bonus),
            ("hindsight_early_but_win_bonus", self.hindsight_early_but_win_bonus),
            ("hindsight_neutral_bonus", self.hindsight_neutral_bonus),
            ("ghost_nice_win_bonus", self.ghost_nice_win_bonus),
            ("ghost_small_win_bonus", self.ghost_small_win_bonus),
        ]
        
        for name, val in bonuses:
            if val <= 0:
                raise ValueError(f"{name} must be > 0 (got {val})")
        
        penalties = [
            ("hindsight_early_close_penalty", self.hindsight_early_close_penalty),
            ("ghost_small_loss_penalty", self.ghost_small_loss_penalty),
            ("ghost_large_loss_penalty", self.ghost_large_loss_penalty),
            ("shadow_missed_opportunity_base", self.shadow_missed_opportunity_base),
        ]
        
        for name, val in penalties:
            if val >= 0:
                raise ValueError(f"{name} must be < 0 (got {val})")
        
        # ============ THRESHOLD VALIDATION ============
        if self.ghost_nice_win_threshold <= 0:
            raise ValueError(f"ghost_nice_win_threshold must be > 0 (got {self.ghost_nice_win_threshold})")
        
        # ============ FEEDBACK HEALTH CHECK ============
        # Simuleer een feedback scenario om te checken of ranges logisch zijn
        self._validate_feedback_ranges()
        
        self._log_config_summary()
    
    def _validate_feedback_ranges(self):
        """Validatie dat feedback binnen redelijke ranges blijft"""
        # Test extreme cases
        test_cases = [
            ("max_shadow_feedback", self.max_shadow_feedback, 1.0),
            ("max_hindsight_feedback", self.max_hindsight_feedback, 1.0),
            ("max_ghost_feedback", self.max_ghost_feedback, 1.0),
        ]
        
        for name, val, max_val in test_cases:
            if val > max_val:
                raise ValueError(f"{name} cannot exceed {max_val} (got {val})")
    
    def _log_config_summary(self):
        """Log een samenvatting van de configuratie"""
        import logging
        logger = logging.getLogger(__name__)
        
        logger.info("=" * 60)
        logger.info("✅ BABY CLAUDE CONFIG - VALIDATED & READY")
        logger.info("=" * 60)
        logger.info(f"📊 Feedback Weights: Shadow={self.shadow_weight:.2f}, "
                   f"Hindsight={self.hindsight_weight:.2f}, "
                   f"Ghost={self.ghost_weight:.2f} (Sum: {self.shadow_weight + self.hindsight_weight + self.ghost_weight:.2f})")
        logger.info(f"📈 Max Tracks: Shadow={self.shadow_max_trades}, "
                   f"Hindsight={self.hindsight_max_trades}")
        logger.info(f"⏱️  Durations: Shadow={self.shadow_max_duration}, "
                   f"Hindsight={self.hindsight_duration}")
        logger.info(f"🎯 Ghost: {'ENABLED' if self.ghost_enabled else 'DISABLED'}")
        logger.info("=" * 60)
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
"""
BABY CLAUDE V9BC - DATA PROCESSOR
Multi-timeframe aggregation, CUSUM filtering, Triple Barrier labeling
Refactored volgens MASTERPLAN - FASE 2 Input Laag

STATELESS: Geen cache, geen updates - pure functions
"""

import gc
import pandas as pd
import numpy as np
from pathlib import Path
from typing import Dict, List, Union, Tuple
import logging
import joblib

from sklearn.preprocessing import StandardScaler

from .config import BabyClaudeConfig


class TickAggregatorLowMem:
    """Memory-efficient tick aggregator met multi-timeframe support"""
    
    TIMEFRAME_MINUTES = {
        '1M': 1, '5M': 5, '15M': 15, '30M': 30,
        '1H': 60, '4H': 240, 'D': 1440
    }
    
    def __init__(self, config: BabyClaudeConfig, logger: logging.Logger):
        self.config = config
        self.log = logger
    
    def load_and_aggregate_streaming(self, filepath: Union[str, Path],
                                     timeframe: str = '5M',
                                     chunksize: int = 500_000) -> pd.DataFrame:
        """Stream ticks and aggregate to OHLC bars"""
        if timeframe not in self.TIMEFRAME_MINUTES:
            raise ValueError(f"Unknown timeframe: {timeframe}")
        
        minutes = self.TIMEFRAME_MINUTES[timeframe]
        self.log.info(f"Streaming aggregation: tick → {timeframe}")
        
        ohlc_chunks = []
        total_ticks = 0
        chunk_count = 0
        
        for chunk in pd.read_csv(
            filepath,
            sep='\t',
            names=['Date', 'Time', 'Bid', 'Ask', 'Last', 'Volume', 'Flags'],
            skiprows=1,
            dtype={
                'Date': 'str', 'Time': 'str',
                'Bid': 'float32', 'Ask': 'float32',
                'Last': 'float32', 'Volume': 'float32',
                'Flags': 'int16'
            },
            chunksize=chunksize,
            on_bad_lines='skip'
        ):
            chunk_count += 1
            total_ticks += len(chunk)
            
            chunk['Datetime'] = pd.to_datetime(
                chunk['Date'] + ' ' + chunk['Time'],
                format='%Y.%m.%d %H:%M:%S.%f',
                errors='coerce'
            )
            
            chunk['Mid'] = (chunk['Bid'] + chunk['Ask']) / 2
            chunk['Mid'] = chunk['Mid'].fillna(chunk['Bid']).fillna(chunk['Ask'])
            chunk = chunk.dropna(subset=['Mid', 'Datetime'])
            
            if len(chunk) == 0:
                continue
            
            chunk = chunk.set_index('Datetime')
            chunk_ohlc = chunk['Mid'].resample(f'{minutes}min').ohlc()
            chunk_ohlc = chunk_ohlc.dropna()
            
            if len(chunk_ohlc) > 0:
                ohlc_chunks.append(chunk_ohlc)
            
            del chunk
            gc.collect()
            
            if chunk_count % 20 == 0:
                self.log.info(f"  Processed {total_ticks:,} ticks...")
        
        self.log.info(f"Total: {total_ticks:,} ticks")
        
        if not ohlc_chunks:
            raise ValueError("No valid data found!")
        
        combined = pd.concat(ohlc_chunks)
        del ohlc_chunks
        gc.collect()
        
        final_ohlc = combined.resample(f'{minutes}min').agg({
            'open': 'first', 'high': 'max', 'low': 'min', 'close': 'last'
        }).dropna()
        
        del combined
        gc.collect()
        
        final_ohlc = final_ohlc.reset_index()
        final_ohlc = final_ohlc.rename(columns={
            'open': 'Open', 'high': 'High', 'low': 'Low', 'close': 'Close'
        })
        
        final_ohlc['Hour'] = final_ohlc['Datetime'].dt.hour
        final_ohlc['DayOfWeek'] = final_ohlc['Datetime'].dt.dayofweek
        final_ohlc['Minute'] = final_ohlc['Datetime'].dt.minute
        
        self.log.info(f"✅ Created {len(final_ohlc):,} {timeframe} bars")
        return final_ohlc
    
    def create_multi_timeframe_streaming(self, filepath: Union[str, Path],
                                         timeframes: List[str] = None,
                                         chunksize: int = 500_000) -> Dict[str, pd.DataFrame]:
        """Create multi-timeframe data"""
        if timeframes is None:
            timeframes = self.config.timeframes
        
        result = {}
        for tf in timeframes:
            self.log.info(f"Processing {tf} timeframe...")
            result[tf] = self.load_and_aggregate_streaming(filepath, tf, chunksize)
            gc.collect()
        
        return result
    
    def align_timeframes(self, tf_data: Dict[str, pd.DataFrame], 
                         base_tf: str = '5M') -> pd.DataFrame:
        """Align all timeframes to base timeframe"""
        self.log.info(f"Aligning to {base_tf}...")
        
        if base_tf not in tf_data:
            raise ValueError(f"Base timeframe {base_tf} not found in data")
        
        base_df = tf_data[base_tf].copy()
        
        for tf, df in tf_data.items():
            if tf == base_tf:
                continue
            
            df_renamed = df.copy()
            
            for col in ['Open', 'High', 'Low', 'Close']:
                if col in df_renamed.columns:
                    df_renamed = df_renamed.rename(columns={col: f'{col}_{tf}'})
            
            df_renamed = df_renamed.set_index('Datetime')
            base_df = base_df.set_index('Datetime')
            df_aligned = df_renamed.reindex(base_df.index, method='ffill')
            
            for col in df_aligned.columns:
                if col not in base_df.columns and col not in ['Hour', 'DayOfWeek', 'Minute']:
                    base_df[col] = df_aligned[col]
            
            base_df = base_df.reset_index()
        
        base_df = base_df.dropna()
        
        self.log.info(f"✅ Aligned dataset: {len(base_df):,} rows")
        return base_df


class FinancialDataProcessor:
    """
    Financiële tijdseries processing met advanced labeling
    
    Gebaseerd op Marcos López de Prado's "Advances in Financial Machine Learning"
    - CUSUM filtering (event-driven sampling)
    - Triple Barrier labeling (voor LightGBM training)
    - Volatiliteit berekening (EWMA)
    """

    @staticmethod
    def get_daily_volatility(close: pd.Series, span: int = 100) -> pd.Series:
        """Berekent dagelijkse volatiliteit met EWMA"""
        returns = close.pct_change().dropna()
        volatility = returns.ewm(span=span).std()
        return volatility

    @staticmethod
    def get_t_events(raw_price: pd.Series, threshold: float) -> pd.DatetimeIndex:
        """CUSUM Filter voor event-driven sampling"""
        t_events = []
        s_pos = 0
        s_neg = 0
        diff = raw_price.diff()
        
        for i in diff.index[1:]:
            s_pos = max(0, s_pos + diff.loc[i])
            s_neg = min(0, s_neg + diff.loc[i])
            
            if s_pos > threshold:
                s_neg = 0
                s_pos = 0
                t_events.append(i)
            elif s_neg < -threshold:
                s_neg = 0
                s_pos = 0
                t_events.append(i)
                
        return pd.DatetimeIndex(t_events)

    @staticmethod
    def apply_triple_barrier(
        close: pd.Series, 
        events: pd.DatetimeIndex, 
        pt_sl: List[float], 
        target_vol: pd.Series, 
        min_ret: float = 0.001,
        vertical_barrier_window: int = 100
    ) -> pd.DataFrame:
        """Triple Barrier Method voor labeling"""
        t1_idx = close.index.searchsorted(events) + vertical_barrier_window
        t1_idx = t1_idx[t1_idx < close.shape[0]]
        t1 = pd.Series(close.index[t1_idx], index=events[:len(t1_idx)])

        out_events = pd.DataFrame(index=events)
        out_events['t1'] = t1
        out_events['trgt'] = target_vol.reindex(events, method='ffill')
        out_events = out_events.dropna(subset=['trgt'])

        if len(pt_sl) >= 1 and pt_sl[0] > 0:
            pt = pt_sl[0] * out_events['trgt']
        else:
            pt = pd.Series(index=out_events.index, dtype=float)

        if len(pt_sl) >= 2 and pt_sl[1] > 0:
            sl = -pt_sl[1] * out_events['trgt']
        else:
            sl = pd.Series(index=out_events.index, dtype=float)

        final_labels = pd.DataFrame(index=out_events.index)
        final_labels['t1'] = pd.NaT
        final_labels['ret'] = np.nan
        
        for loc, row in out_events.iterrows():
            if pd.isna(row['t1']):
                continue
                
            try:
                df0 = close[loc:row['t1']]
                if len(df0) == 0:
                    continue
                    
                df0 = (df0 / close[loc] - 1)
                
                pt_touch = df0[df0 >= pt.get(loc, np.inf)].index
                sl_touch = df0[df0 <= sl.get(loc, -np.inf)].index
                
                touches = []
                if len(pt_touch) > 0:
                    touches.append(pt_touch[0])
                if len(sl_touch) > 0:
                    touches.append(sl_touch[0])
                
                if len(touches) > 0:
                    first_touch = min(touches)
                    final_labels.loc[loc, 't1'] = first_touch
                    final_labels.loc[loc, 'ret'] = df0[first_touch]
                else:
                    final_labels.loc[loc, 't1'] = row['t1']
                    final_labels.loc[loc, 'ret'] = df0.iloc[-1] if len(df0) > 0 else 0
                    
            except Exception:
                continue

        final_labels['bin'] = np.sign(final_labels['ret'])
        final_labels.loc[abs(final_labels['ret']) < min_ret, 'bin'] = 0
        
        return final_labels.dropna()
    
    @classmethod
    def create_labels_for_training(
        cls,
        close: pd.Series,
        volatility_span: int = 100,
        cusum_threshold: float = 0.02,
        pt_sl: List[float] = None,
        vertical_window: int = 50,
        min_ret: float = 0.001
    ) -> pd.DataFrame:
        """Complete pipeline voor label generatie"""
        if pt_sl is None:
            pt_sl = [1.0, 1.0]
        
        volatility = cls.get_daily_volatility(close, span=volatility_span)
        events = cls.get_t_events(close, threshold=cusum_threshold)
        
        if len(events) == 0:
            return pd.DataFrame()
        
        labels = cls.apply_triple_barrier(
            close=close,
            events=events,
            pt_sl=pt_sl,
            target_vol=volatility,
            min_ret=min_ret,
            vertical_barrier_window=vertical_window
        )
        
        return labels


class ScalerManager:
    """Feature scaling zonder data leakage"""
    
    def __init__(self, scaler_path: str = "scaler_state.pkl"):
        self.scaler = StandardScaler()
        self.scaler_path = scaler_path
        self.is_fitted = False
        self.feature_columns: List[str] = []
    
    def fit_transform_train(self, df: pd.DataFrame, 
                           feature_columns: List[str] = None,
                           exclude_columns: List[str] = None) -> np.ndarray:
        """FIT_TRANSFORM alleen op TRAINING data"""
        if exclude_columns is None:
            exclude_columns = ['timestamp', 'target', 'Datetime', 'Date', 'Time']
        
        if feature_columns is None:
            feature_columns = [c for c in df.columns if c not in exclude_columns]
        
        self.feature_columns = feature_columns
        X = df[feature_columns].values
        X = np.nan_to_num(X, nan=0.0, posinf=1e6, neginf=-1e6)
        
        X_scaled = self.scaler.fit_transform(X)
        self.is_fitted = True
        self.save()
        
        return X_scaled
    
    def transform_live(self, df: pd.DataFrame) -> np.ndarray:
        """TRANSFORM op live/test data - NOOIT opnieuw fitten!"""
        if not self.is_fitted:
            self.load()
        
        if not self.is_fitted:
            raise ValueError("Scaler is niet getraind!")
        
        X = df[self.feature_columns].values
        X = np.nan_to_num(X, nan=0.0, posinf=1e6, neginf=-1e6)
        X_scaled = self.scaler.transform(X)
        
        return X_scaled
    
    def save(self, path: str = None) -> None:
        """Sla scaler state op"""
        if path is None:
            path = self.scaler_path
        
        save_data = {
            'scaler': self.scaler,
            'feature_columns': self.feature_columns,
            'is_fitted': self.is_fitted
        }
        joblib.dump(save_data, path)
    
    def load(self, path: str = None) -> None:
        """Laad scaler state"""
        if path is None:
            path = self.scaler_path
        
        try:
            save_data = joblib.load(path)
            self.scaler = save_data['scaler']
            self.feature_columns = save_data['feature_columns']
            self.is_fitted = save_data['is_fitted']
        except FileNotFoundError:
            pass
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

from .config import BabyClaudeConfig
from .constants import Constants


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
        
        # 3. CALENDAR (5)
        hour = self.hours[step] if step < len(self.hours) else 12
        day = self.days[step] if step < len(self.days) else 2
        
        features[fi] = np.sin(2 * np.pi * hour / Constants.HOURS_PER_DAY)
        features[fi + 1] = np.cos(2 * np.pi * hour / Constants.HOURS_PER_DAY)
        features[fi + 2] = np.sin(2 * np.pi * day / Constants.DAYS_PER_WEEK)
        features[fi + 3] = np.cos(2 * np.pi * day / Constants.DAYS_PER_WEEK)
        
        if 0 <= hour < 8:
            session = 0.0
        elif 8 <= hour < 16:
            session = 0.5
        else:
            session = 1.0
        features[fi + 4] = session
        fi += 5
        
        # 4. VOLATILITY (3)
        self.returns_history.append(last_return)
        
        if len(self.returns_history) >= 2:
            returns_arr = np.array(self.returns_history)
            volatility = np.std(returns_arr)
            avg_return = np.mean(returns_arr)
            sharpe = avg_return / (volatility + Constants.EPSILON)
        else:
            volatility, avg_return, sharpe = 0.0, 0.0, 0.0
        
        features[fi] = np.clip(volatility * 100, 0, 1)
        features[fi + 1] = np.clip(avg_return * 100, -1, 1)
        features[fi + 2] = np.clip(sharpe / 3, -1, 1)
        fi += 3
        
        # 5. HINDSIGHT (6)
        if hindsight_features is not None:
            features[fi:fi + 6] = hindsight_features
        else:
            features[fi:fi + 6] = 0.0
        fi += 6
        
        # 6. ACHIEVEMENT (3)
        if achievement_features is not None:
            features[fi:fi + 3] = achievement_features
        else:
            features[fi:fi + 3] = 0.0
        fi += 3
        
        # 7. LSTM CONTEXT (4)
        current_price = self.data['5M']['Close'][step] if step < len(self.data['5M']['Close']) else 0
        
        self.price_history.append(current_price)
        self.feature_history.append(features[:fi].copy())
        
        if len(self.price_history) >= 2:
            price_change = (current_price - list(self.price_history)[-2]) / current_price
            features[fi] = np.clip(price_change * 1000, -1, 1)
            
            if len(self.price_history) >= 5:
                recent_prices = list(self.price_history)
                price_vol = np.std(recent_prices[-5:]) / np.mean(recent_prices[-5:])
                features[fi + 1] = np.clip(price_vol * 100, 0, 1)
            else:
                features[fi + 1] = 0.0
            
            if len(self.feature_history) >= 3:
                recent_features = list(self.feature_history)
                feature_diff = np.mean(np.abs(recent_features[-1] - recent_features[-2]))
                features[fi + 2] = np.clip(1.0 - feature_diff, 0, 1)
            else:
                features[fi + 2] = 1.0
            
            features[fi + 3] = min(len(self.price_history), self.config.lstm_sequence_length) / self.config.lstm_sequence_length
        else:
            features[fi:fi + 4] = 0.0
        fi += 4
        
        if fi != self.config.obs_dim:
            self.log.warning(f"Feature mismatch: expected {self.config.obs_dim}, got {fi}")
        
        return np.nan_to_num(features, nan=0.0, posinf=1.0, neginf=-1.0)
    
    def _extract_tf_features(self, step: int, tf: str) -> np.ndarray:
        """Extract 31 features voor een timeframe"""
        data = self.data[tf]
        o, h, l, c = data['Open'], data['High'], data['Low'], data['Close']
        
        start_idx = max(0, step - self.lookback + 1)
        end_idx = step + 1
        
        wo, wh, wl, wc = o[start_idx:end_idx], h[start_idx:end_idx], l[start_idx:end_idx], c[start_idx:end_idx]
        n = len(wc)
        
        if n < self.lookback:
            pad = self.lookback - n
            wo = np.concatenate([np.full(pad, wo[0]), wo])
            wh = np.concatenate([np.full(pad, wh[0]), wh])
            wl = np.concatenate([np.full(pad, wl[0]), wl])
            wc = np.concatenate([np.full(pad, wc[0]), wc])
            n = self.lookback
        
        features = np.zeros(31, dtype=np.float32)
        idx = -1
        
        range_cur = wh[idx] - wl[idx]
        range_safe = max(range_cur, Constants.EPSILON)
        
        # BAR FEATURES (7)
        features[0] = (wh[idx] - wc[idx]) / range_safe
        features[1] = (wh[idx] - wo[idx]) / range_safe
        features[2] = 1.0
        features[3] = (wc[idx] - wl[idx]) / range_safe
        features[4] = (wo[idx] - wl[idx]) / range_safe
        features[5] = (wc[idx] - wo[idx]) / range_safe
        features[6] = (wc[idx] - wc[idx-1]) / range_safe if n >= 2 else 0.0
        
        # BODY FEATURES (6)
        body = wc[idx] - wo[idx]
        body_abs = abs(body)
        features[7] = body_abs / range_safe
        features[8] = ((wo[idx] + wc[idx]) / 2 - wl[idx]) / range_safe
        features[9] = 1.0 if body > range_safe * 0.01 else (-1.0 if body < -range_safe * 0.01 else 0.0)
        
        all_bodies = np.abs(wc - wo)
        features[10] = np.clip(body_abs / max(np.mean(all_bodies), Constants.EPSILON), 0, 3) / 3
        
        streak = 0
        dir_sign = 1 if body > 0 else (-1 if body < 0 else 0)
        if dir_sign != 0:
            for i in range(n-2, -1, -1):
                if np.sign(wc[i] - wo[i]) == dir_sign:
                    streak += 1
                else:
                    break
        features[11] = min(streak, 5) / 5
        features[12] = features[7]
        
        # WICK FEATURES (6)
        upper_wick = (wh[idx] - max(wo[idx], wc[idx])) / range_safe
        lower_wick = (min(wo[idx], wc[idx]) - wl[idx]) / range_safe
        features[13] = upper_wick
        features[14] = lower_wick
        wick_total = upper_wick + lower_wick
        features[15] = upper_wick / max(wick_total, Constants.EPSILON)
        features[16] = wick_total
        features[17] = upper_wick - lower_wick
        features[18] = np.clip(wick_total / max(features[7], 0.01), 0, 5) / 5 if features[7] > 0.01 else 1.0
        
        # MOMENTUM FEATURES (4)
        ranges = wh - wl
        avg_range = max(np.mean(ranges), Constants.EPSILON)
        
        mom_1 = (wc[-1] - wc[-2]) / avg_range if n >= 2 else 0.0
        mom_3 = (wc[-1] - wc[-4]) / avg_range if n >= 4 else 0.0
        mom_5 = (wc[-1] - wc[-6]) / avg_range if n >= 6 else 0.0
        
        features[19] = np.clip(mom_1, -3, 3) / 3
        features[20] = np.clip(mom_3, -5, 5) / 5
        features[21] = np.clip(mom_5, -7, 7) / 7
        features[22] = np.clip(mom_1 - mom_3/3, -2, 2) / 2
        
        # RANGE FEATURES (4)
        features[23] = np.clip(range_cur / avg_range, 0, 3) / 3
        features[24] = features[23]
        prev_range = wh[-2] - wl[-2] if n >= 2 else range_cur
        features[25] = np.clip((range_cur - prev_range) / max(prev_range, Constants.EPSILON), -2, 2) / 2
        features[26] = np.sum(ranges <= range_cur) / len(ranges)
        
        # SWING FEATURES (4)
        recent_high, recent_low = np.max(wh), np.min(wl)
        price_range = max(recent_high - recent_low, Constants.EPSILON)
        features[27] = (recent_high - wc[idx]) / price_range
        features[28] = (wc[idx] - recent_low) / price_range
        features[29] = features[28]
        features[30] = max(1 - features[27], 1 - features[28])
        
        return features
    
    def clear_cache(self) -> None:
        """Clear cached data"""
        self.returns_history.clear()
        self.price_history.clear()
        self.feature_history.clear()
"""
BABY CLAUDE V9BC - HINDSIGHT MANAGER
Complete Counterfactual Learning System
Refactored volgens MASTERPLAN - FASE 4 Core Laag
"""

import numpy as np
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from collections import deque
import logging

from .config import BabyClaudeConfig
from .constants import Constants


@dataclass
class ShadowTrade:
    """
    Trade die werd GEBLOKKEERD - wat zou er zijn gebeurd?
    
    Een shadow trade tracked een trade die geblokkeerd werd door:
    - RiskManager VETO
    - LightGBM filter rejection
    - Andere safety mechanisms
    
    We tracken de "wat als" scenario om te leren of blokkeren goed was.
    """
    direction: float        # Trade richting (1.0 = buy, -1.0 = sell)
    entry_price: float      # Entry prijs
    entry_step: int         # Wanneer trade geblokkeerd werd
    reason: str             # Waarom geblokkeerd (voor logging)
    
    # Tracking fields
    current_pnl: float = 0.0
    max_pnl: float = 0.0
    min_pnl: float = 0.0
    duration: int = 0
    closed: bool = False
    final_pnl: float = 0.0
    
    def update(self, current_price: float, trade_units: float) -> None:
        """
        Update shadow trade PnL.
        
        Args:
            current_price: Current market price
            trade_units: Position size in units
        """
        if self.closed:
            return
        
        self.duration += 1
        price_diff = (current_price - self.entry_price) * np.sign(self.direction)
        self.current_pnl = price_diff * trade_units * abs(self.direction)
        self.max_pnl = max(self.max_pnl, self.current_pnl)
        self.min_pnl = min(self.min_pnl, self.current_pnl)
    
    def close(self) -> None:
        """Close shadow trade"""
        self.closed = True
        self.final_pnl = self.current_pnl
    
    def get_feedback(self) -> float:
        """
        COACH VIBE - Niet straffen, wel bijsturen!
        
        Feedback logic:
        - Als trade verlies zou maken → blokkeren was GOED (+)
        - Als trade winst zou maken → blokkeren was jammer (-)
        
        Returns:
            float: Feedback score tussen -0.035 en +0.5
        """
        if self.final_pnl < 0:
            # Trade zou verlies maken → blokkeren was GOED!
            return min(abs(self.final_pnl) / 100, 0.5)
        else:
            # Trade zou winst maken → blokkeren was jammer
            missed_opportunity = min(self.final_pnl / 100, 0.3)
            return -0.02 - (missed_opportunity * 0.05)  # Max -0.035


@dataclass
class HindsightTrade:
    """
    Trade die werd GESLOTEN - wat als we hadden vastgehouden?
    
    Tracked een gesloten trade om achteraf te evalueren:
    - Was de timing goed?
    - Had langer vasthouden meer opgeleverd?
    - Leren van entry/exit timing
    """
    direction: float           # Richting van de originele trade
    entry_price: float         # Originele entry prijs
    close_price: float         # Prijs waarop gesloten
    close_step: int            # Wanneer gesloten
    realized_pnl: float        # Wat we ECHT verdienden
    
    # Tracking: wat als we hadden vastgehouden?
    would_be_pnl: float = 0.0  # Huidige virtuele PnL
    max_would_be: float = 0.0  # Beste wat het had kunnen zijn
    min_would_be: float = 0.0  # Slechtste wat het had kunnen zijn
    duration: int = 0          # Hoelang we al tracken
    expired: bool = False      # Tracking afgelopen?
    
    def update(self, current_price: float, trade_units: float) -> None:
        """
        Update: wat als we hadden vastgehouden tot nu?
        
        Args:
            current_price: Current market price
            trade_units: Position size in units
        """
        if self.expired:
            return
        
        self.duration += 1
        price_diff = (current_price - self.entry_price) * np.sign(self.direction)
        self.would_be_pnl = price_diff * trade_units * abs(self.direction)
        self.max_would_be = max(self.max_would_be, self.would_be_pnl)
        self.min_would_be = min(self.min_would_be, self.would_be_pnl)
    
    def expire(self) -> None:
        """Mark tracking as expired"""
        self.expired = True
    
    def get_feedback(self) -> float:
        """
        COACH VIBE - Leren van timing!
        
        Feedback logic:
        - Als would-be SLECHTER → PERFECT getimed! (+)
        - Als would-be BETER maar positief realized → Te vroeg, maar OK (klein +)
        - Als would-be BETER en negatief realized → Te vroeg EN verlies (klein -)
        
        Returns:
            float: Feedback score tussen -0.03 en +0.5
        """
        difference = self.would_be_pnl - self.realized_pnl
        
        if difference < 0:
            # Would-be is SLECHTER → PERFECT getimed!
            return min(abs(difference) / 100, 0.5)  # Max +0.5
        
        elif difference > 0 and self.realized_pnl > 0:
            # Te vroeg, maar je maakte WEL winst
            return 0.08  # Netto +0.08 (0.1 - 0.02)
        
        elif difference > 0 and self.realized_pnl <= 0:
            # Te vroeg EN verlies
            return -0.03  # Kleine "oeps"
        
        else:
            return 0.05  # Neutraal positief
    
    def get_timing_score(self) -> float:
        """
        Hoe goed was de timing van sluiten?
        
        Returns:
            float: Score tussen -1.0 (slecht) en 1.0 (perfect)
        """
        range_pnl = self.max_would_be - self.min_would_be
        if range_pnl < 0.01:
            return 0.0
        
        # Waar in de range hebben we gesloten?
        position_in_range = (self.realized_pnl - self.min_would_be) / range_pnl
        return (position_in_range * 2) - 1  # Scale to [-1, 1]


@dataclass
class GhostPosition:
    """
    "Wat als we NIETS hadden gedaan?"
    
    Ghost tracking start wanneer we een positie openen.
    We tracken: was handelen beter dan niets doen?
    """
    start_step: int
    start_price: float
    start_balance: float
    
    real_pnl: float = 0.0      # In het echte universum
    ghost_balance: float = 0.0 # In ghost universum (niets gedaan, blijft gelijk)
    duration: int = 0
    
    def update(self, real_portfolio: float) -> None:
        """
        Update ghost position.
        
        Args:
            real_portfolio: Current portfolio value (real universe)
        """
        self.duration += 1
        self.real_pnl = real_portfolio - self.start_balance
        # Ghost balance blijft gelijk (we deden niets)
    
    def get_feedback(self) -> float:
        """
        COACH VIBE - Was handelen de juiste keuze?
        
        Feedback logic:
        - Mooie winst → handelen was goed! (+)
        - Kleine winst → prima! (klein +)
        - Klein verlies → niet erg (klein -)
        - Groot verlies → hier moet hij van leren (-)
        
        Returns:
            float: Feedback score tussen -0.04 en +0.5
        """
        if self.real_pnl > 10:
            # Mooie winst! Handelen was duidelijk goed
            return min(self.real_pnl / 100, 0.5)
        
        elif self.real_pnl > 0:
            # Kleine winst - prima!
            return 0.1
        
        elif self.real_pnl > -20:
            # Klein verlies - niet erg, maar even opletten
            return -0.02
        
        else:
            # Groter verlies - hier moet hij van leren
            return -0.04


class HindsightManager:
    """
    Complete Counterfactual Learning Manager.
    
    Beheert drie soorten "wat als" scenarios:
    1. Shadow: geblokkeerde trades (RiskManager/LightGBM VETO)
    2. Hindsight: gesloten trades achteraf beoordelen
    3. Ghost: "wat als niets gedaan" baseline
    
    FIRMWARE CONSTANTS:
    - SHADOW_CLOSED_MAXLEN: History size voor gesloten shadow trades (100)
    - HINDSIGHT_CLOSED_MAXLEN: History size voor expired hindsight trades (100)
    """
    
    # ====================================================================
    # FIRMWARE CONSTANTS - NIET CONFIGUREERBAAR
    # ====================================================================
    SHADOW_CLOSED_MAXLEN = 100      # Shadow trade history buffer
    HINDSIGHT_CLOSED_MAXLEN = 100   # Hindsight trade history buffer
    
    def __init__(self, config: BabyClaudeConfig, logger: logging.Logger):
        """
        Initialize Hindsight Manager.
        
        Args:
            config: Baby Claude configuration
            logger: Logger instance
        """
        self.config = config
        self.log = logger
        self.trade_units = float(config.trade_units)
        
        # Shadow trades (geblokkeerd)
        self.shadow_trades: List[ShadowTrade] = []
        self.shadow_closed: deque = deque(maxlen=self.SHADOW_CLOSED_MAXLEN)
        
        # Hindsight trades (gesloten, achteraf bekijken)
        self.hindsight_trades: List[HindsightTrade] = []
        self.hindsight_closed: deque = deque(maxlen=self.HINDSIGHT_CLOSED_MAXLEN)
        
        # Ghost position (wat als niets gedaan)
        self.ghost: Optional[GhostPosition] = None
        
        # Statistieken
        self.stats = {
            'shadow_total': 0,
            'shadow_good': 0,
            'shadow_bad': 0,
            'hindsight_total': 0,
            'hindsight_good_close': 0,
            'hindsight_early_close': 0,
            'ghost_wins': 0,
            'ghost_losses': 0,
        }
        
        self.log.info("=" * 50)
        self.log.info("🔮 HindsightManager initialized")
        self.log.info(f"   Shadow:    max {config.shadow_max_trades} trades")
        self.log.info(f"   Hindsight: max {config.hindsight_max_trades} trades")
        self.log.info(f"   Ghost:     {'enabled' if config.ghost_enabled else 'disabled'}")
        self.log.info("=" * 50)
    
    def add_shadow_trade(self, direction: float, price: float, 
                         step: int, reason: str) -> None:
        """
        Voeg een geblokkeerde trade toe.
        
        Args:
            direction: Trade direction (1.0 = buy, -1.0 = sell)
            price: Entry price waar trade geblokkeerd werd
            step: Current step
            reason: Waarom geblokkeerd (RiskManager/LightGBM/etc)
        """
        # Close oldest if at capacity
        if len(self.shadow_trades) >= self.config.shadow_max_trades:
            oldest = self.shadow_trades.pop(0)
            oldest.close()
            self._process_shadow_closed(oldest)
        
        # Create new shadow trade
        shadow = ShadowTrade(
            direction=direction,
            entry_price=price,
            entry_step=step,
            reason=reason
        )
        self.shadow_trades.append(shadow)
        self.stats['shadow_total'] += 1
    
    def _process_shadow_closed(self, trade: ShadowTrade) -> None:
        """
        Process closed shadow trade.
        
        Args:
            trade: Closed shadow trade
        """
        self.shadow_closed.append(trade)
        if trade.get_feedback() > 0:
            self.stats['shadow_good'] += 1
        else:
            self.stats['shadow_bad'] += 1
    
    def add_hindsight_trade(self, direction: float, entry_price: float,
                            close_price: float, close_step: int,
                            realized_pnl: float) -> None:
        """
        Voeg een gesloten trade toe om achteraf te beoordelen.
        
        Args:
            direction: Trade direction (1.0 = buy, -1.0 = sell)
            entry_price: Original entry price
            close_price: Price at close
            close_step: Step where closed
            realized_pnl: Actual PnL realized
        """
        # Expire oldest if at capacity
        if len(self.hindsight_trades) >= self.config.hindsight_max_trades:
            oldest = self.hindsight_trades.pop(0)
            oldest.expire()
            self._process_hindsight_expired(oldest)
        
        # Create new hindsight trade
        hindsight = HindsightTrade(
            direction=direction,
            entry_price=entry_price,
            close_price=close_price,
            close_step=close_step,
            realized_pnl=realized_pnl
        )
        self.hindsight_trades.append(hindsight)
        self.stats['hindsight_total'] += 1
    
    def _process_hindsight_expired(self, trade: HindsightTrade) -> None:
        """
        Process expired hindsight trade.
        
        Args:
            trade: Expired hindsight trade
        """
        self.hindsight_closed.append(trade)
        feedback = trade.get_feedback()
        if feedback > 0:
            self.stats['hindsight_good_close'] += 1
        else:
            self.stats['hindsight_early_close'] += 1
    
    def start_ghost(self, step: int, price: float, balance: float) -> None:
        """
        Start ghost tracking wanneer we een positie openen.
        
        Args:
            step: Current step
            price: Current price
            balance: Current balance
        """
        if self.config.ghost_enabled:
            self.ghost = GhostPosition(
                start_step=step,
                start_price=price,
                start_balance=balance
            )
    
    def end_ghost(self) -> Optional[float]:
        """
        Beëindig ghost tracking en geef feedback.
        
        Returns:
            float: Ghost feedback score, or None if no ghost active
        """
        if self.ghost is None:
            return None
        
        feedback = self.ghost.get_feedback()
        
        if feedback > 0:
            self.stats['ghost_wins'] += 1
        else:
            self.stats['ghost_losses'] += 1
        
        self.ghost = None
        return feedback
    
    def update(self, current_price: float, current_step: int, 
               real_portfolio: float) -> None:
        """
        Update alle counterfactual trackers.
        
        Called every step om shadow/hindsight/ghost trades bij te werken.
        
        Args:
            current_price: Current market price
            current_step: Current step number
            real_portfolio: Current portfolio value (real universe)
        """
        # Update shadow trades
        shadows_to_close = []
        for trade in self.shadow_trades:
            trade.update(current_price, self.trade_units)
            # Close if max duration reached
            if trade.duration >= self.config.shadow_max_duration:
                shadows_to_close.append(trade)
        
        # Close expired shadows
        for trade in shadows_to_close:
            trade.close()
            self._process_shadow_closed(trade)
            self.shadow_trades.remove(trade)
        
        # Update hindsight trades
        hindsight_to_expire = []
        for trade in self.hindsight_trades:
            trade.update(current_price, self.trade_units)
            # Expire if max duration reached
            if trade.duration >= self.config.hindsight_duration:
                hindsight_to_expire.append(trade)
        
        # Expire old hindsight trades
        for trade in hindsight_to_expire:
            trade.expire()
            self._process_hindsight_expired(trade)
            self.hindsight_trades.remove(trade)
        
        # Update ghost
        if self.ghost:
            self.ghost.update(real_portfolio)
    
    def get_total_feedback(self) -> float:
        """
        Gecombineerde feedback van alle counterfactual sources.
        
        Combines:
        - Shadow feedback (geblokkeerde trades)
        - Hindsight feedback (timing van gesloten trades)
        - Ghost feedback (was handelen beter dan niets doen?)
        
        Returns:
            float: Gewogen feedback score tussen -1.0 en 1.0
        """
        total = 0.0
        
        # 1. Shadow feedback
        if self.shadow_trades:
            shadow_feedback = []
            for trade in self.shadow_trades:
                if trade.closed:
                    shadow_feedback.append(trade.get_feedback())
                else:
                    # Interim feedback (trade nog actief)
                    feedback = (trade.current_pnl < 0) * 0.5 - (trade.current_pnl > 0) * 0.5
                    shadow_feedback.append(feedback)
            
            shadow_fb = np.mean(shadow_feedback) if shadow_feedback else 0.0
            total += shadow_fb * self.config.shadow_weight
        
        # 2. Hindsight feedback
        if self.hindsight_trades:
            hindsight_fb = np.mean([t.get_feedback() for t in self.hindsight_trades])
            total += hindsight_fb * self.config.hindsight_weight
        
        # 3. Ghost feedback
        if self.ghost and self.ghost.duration > 5:
            ghost_fb = self.ghost.get_feedback()
            total += ghost_fb * self.config.ghost_weight
        
        return float(np.clip(total, -1.0, 1.0))
    
    def get_observation_features(self) -> np.ndarray:
        """
        Features voor observation space.
        
        Provides 6 features over counterfactual state:
        - Shadow: count, avg PnL
        - Hindsight: count, timing score
        - Ghost: duration, PnL
        
        Returns:
            np.ndarray: 6 features, all normalized to [-1, 1]
        """
        features = np.zeros(6, dtype=np.float32)
        
        # Shadow features (2)
        max_shadow = max(self.config.shadow_max_trades, 1)
        features[0] = len(self.shadow_trades) / max_shadow
        
        if self.shadow_trades:
            avg_pnl = np.mean([t.current_pnl for t in self.shadow_trades])
            features[1] = np.clip(avg_pnl / 50, -1, 1)
        
        # Hindsight features (2)
        max_hindsight = max(self.config.hindsight_max_trades, 1)
        features[2] = len(self.hindsight_trades) / max_hindsight
        
        if self.hindsight_trades:
            avg_timing = np.mean([t.get_timing_score() for t in self.hindsight_trades])
            features[3] = float(np.clip(avg_timing, -1, 1))
        
        # Ghost features (2)
        if self.ghost:
            features[4] = min(self.ghost.duration, 50) / 50
            features[5] = np.clip(self.ghost.real_pnl / 50, -1, 1)
        
        return features
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get comprehensive statistics.
        
        Returns:
            dict: Statistics over shadow/hindsight/ghost performance
        """
        shadow_total = self.stats['shadow_good'] + self.stats['shadow_bad']
        hindsight_total = self.stats['hindsight_good_close'] + self.stats['hindsight_early_close']
        ghost_total = self.stats['ghost_wins'] + self.stats['ghost_losses']
        
        return {
            'shadow_total': self.stats['shadow_total'],
            'shadow_accuracy': self.stats['shadow_good'] / shadow_total if shadow_total > 0 else 0.5,
            'hindsight_total': self.stats['hindsight_total'],
            'hindsight_good_timing': self.stats['hindsight_good_close'] / hindsight_total if hindsight_total > 0 else 0.5,
            'ghost_win_rate': self.stats['ghost_wins'] / ghost_total if ghost_total > 0 else 0.5,
            'active_shadows': len(self.shadow_trades),
            'active_hindsight': len(self.hindsight_trades),
            'ghost_active': self.ghost is not None,
        }
    
    def reset(self) -> None:
        """
        Reset voor nieuwe episode.
        
        Closes all active trades and clears state.
        """
        # Close all shadow trades
        for trade in self.shadow_trades:
            trade.close()
            self._process_shadow_closed(trade)
        self.shadow_trades.clear()
        
        # Expire all hindsight trades
        for trade in self.hindsight_trades:
            trade.expire()
            self._process_hindsight_expired(trade)
        self.hindsight_trades.clear()
        
        # End ghost if active
        if self.ghost:
            self.end_ghost()
    
    def log_summary(self) -> None:
        """
        Log samenvatting van hindsight performance.
        
        Logs accuracy metrics voor shadow/hindsight/ghost.
        """
        stats = self.get_stats()
        self.log.info(
            f"🔮 Hindsight Summary:\n"
            f"   Shadow:    {stats['shadow_total']:3d} total | "
            f"Accuracy: {stats['shadow_accuracy']:.1%}\n"
            f"   Hindsight: {stats['hindsight_total']:3d} total | "
            f"Good timing: {stats['hindsight_good_timing']:.1%}\n"
            f"   Ghost:     Win rate: {stats['ghost_win_rate']:.1%}"
        )
"""
BABY CLAUDE V9BC - HINDSIGHT MANAGER
Complete Counterfactual Learning System

🚀 ALLE PARAMETERS VAN BabyClaudeConfig - GEEN MAGIC NUMBERS
"""

import numpy as np
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from collections import deque
import logging

from .config import BabyClaudeConfig
from .constants import Constants


@dataclass
class ShadowTrade:
    """
    Trade die werd GEBLOKKEERD - wat zou er zijn gebeurd?
    """
    direction: float
    entry_price: float
    entry_step: int
    reason: str
    config: BabyClaudeConfig
    
    # Tracking fields
    current_pnl: float = 0.0
    max_pnl: float = 0.0
    min_pnl: float = 0.0
    duration: int = 0
    closed: bool = False
    final_pnl: float = 0.0
    
    def update(self, current_price: float, trade_units: float) -> None:
        """Update shadow trade PnL."""
        if self.closed:
            return
        
        self.duration += 1
        price_diff = (current_price - self.entry_price) * np.sign(self.direction)
        self.current_pnl = price_diff * trade_units * abs(self.direction)
        self.max_pnl = max(self.max_pnl, self.current_pnl)
        self.min_pnl = min(self.min_pnl, self.current_pnl)
    
    def close(self) -> None:
        """Close shadow trade"""
        self.closed = True
        self.final_pnl = self.current_pnl
    
    def get_feedback(self) -> float:
        """
        COACH VIBE - Niet straffen, wel bijsturen!
        
        Returns:
            float: Feedback score volgens config parameters
        """
        if self.final_pnl < -self.config.min_trade_pnl_for_feedback:
            # Trade zou verlies maken → blokkeren was GOED!
            return min(
                abs(self.final_pnl) / self.config.pnl_normalization_factor,
                self.config.shadow_good_block_bonus
            )
        else:
            # Trade zou winst maken → blokkeren was jammer
            missed_opportunity = min(
                max(self.final_pnl, 0) / self.config.pnl_normalization_factor,
                self.config.max_shadow_feedback * 0.6
            )
            return (
                self.config.shadow_missed_opportunity_base -
                (missed_opportunity * self.config.shadow_missed_opportunity_factor)
            )


@dataclass
class HindsightTrade:
    """
    Trade die werd GESLOTEN - wat als we hadden vastgehouden?
    """
    direction: float
    entry_price: float
    close_price: float
    close_step: int
    realized_pnl: float
    config: BabyClaudeConfig
    
    # Tracking: wat als we hadden vastgehouden?
    would_be_pnl: float = 0.0
    max_would_be: float = 0.0
    min_would_be: float = 0.0
    duration: int = 0
    expired: bool = False
    
    def update(self, current_price: float, trade_units: float) -> None:
        """Update: wat als we hadden vastgehouden tot nu?"""
        if self.expired:
            return
        
        self.duration += 1
        price_diff = (current_price - self.entry_price) * np.sign(self.direction)
        self.would_be_pnl = price_diff * trade_units * abs(self.direction)
        self.max_would_be = max(self.max_would_be, self.would_be_pnl)
        self.min_would_be = min(self.min_would_be, self.would_be_pnl)
    
    def expire(self) -> None:
        """Mark tracking as expired"""
        self.expired = True
    
    def get_feedback(self) -> float:
        """
        COACH VIBE - Leren van timing!
        
        Returns:
            float: Feedback score volgens config parameters
        """
        difference = self.would_be_pnl - self.realized_pnl
        
        if difference < -self.config.epsilon:
            # Would-be is SLECHTER → PERFECT getimed!
            return min(
                abs(difference) / self.config.pnl_normalization_factor,
                self.config.hindsight_perfect_timing_bonus
            )
        
        elif difference > self.config.epsilon and self.realized_pnl > self.config.min_trade_pnl_for_feedback:
            # Te vroeg, maar je maakte WEL winst
            return self.config.hindsight_early_but_win_bonus
        
        elif difference > self.config.epsilon and self.realized_pnl <= self.config.min_trade_pnl_for_feedback:
            # Te vroeg EN verlies
            return self.config.hindsight_early_close_penalty
        
        else:
            return self.config.hindsight_neutral_bonus
    
    def get_timing_score(self) -> float:
        """
        Hoe goed was de timing van sluiten?
        
        Returns:
            float: Score tussen -1.0 (slecht) en 1.0 (perfect)
        """
        range_pnl = self.max_would_be - self.min_would_be
        if range_pnl < self.config.timing_score_min_range:
            return 0.0
        
        # Waar in de range hebben we gesloten?
        position_in_range = (self.realized_pnl - self.min_would_be) / range_pnl
        return (position_in_range * 2) - 1  # Scale to [-1, 1]


@dataclass
class GhostPosition:
    """
    "Wat als we NIETS hadden gedaan?"
    """
    start_step: int
    start_price: float
    start_balance: float
    config: BabyClaudeConfig
    
    real_pnl: float = 0.0
    ghost_balance: float = 0.0
    duration: int = 0
    
    def update(self, real_portfolio: float) -> None:
        """Update ghost position."""
        self.duration += 1
        self.real_pnl = real_portfolio - self.start_balance
    
    def get_feedback(self) -> float:
        """
        COACH VIBE - Was handelen de juiste keuze?
        
        Returns:
            float: Feedback score volgens config parameters
        """
        if self.real_pnl > self.config.ghost_nice_win_threshold:
            # Mooie winst! Handelen was duidelijk goed
            return min(
                self.real_pnl / self.config.pnl_normalization_factor,
                self.config.ghost_nice_win_bonus
            )
        
        elif self.real_pnl > self.config.min_trade_pnl_for_feedback:
            # Kleine winst - prima!
            return self.config.ghost_small_win_bonus
        
        elif self.real_pnl > self.config.ghost_small_loss_threshold:
            # Klein verlies - niet erg, maar even opletten
            return self.config.ghost_small_loss_penalty
        
        else:
            # Groter verlies - hier moet hij van leren
            return self.config.ghost_large_loss_penalty


class HindsightManager:
    """
    Complete Counterfactual Learning Manager.
    
    🚀 ALLE PARAMETERS VAN CONFIG - GEEN HARCODED WAARDES
    """
    
    def __init__(self, config: BabyClaudeConfig, logger: logging.Logger):
        """Initialize Hindsight Manager."""
        self.config = config
        self.log = logger
        self.trade_units = float(config.trade_units)
        
        # Shadow trades (geblokkeerd)
        self.shadow_trades: List[ShadowTrade] = []
        self.shadow_closed: deque = deque(maxlen=config.shadow_closed_maxlen)
        
        # Hindsight trades (gesloten, achteraf bekijken)
        self.hindsight_trades: List[HindsightTrade] = []
        self.hindsight_closed: deque = deque(maxlen=config.hindsight_closed_maxlen)
        
        # Ghost position (wat als niets gedaan)
        self.ghost: Optional[GhostPosition] = None
        
        # Statistieken
        self.stats = {
            'shadow_total': 0,
            'shadow_good': 0,
            'shadow_bad': 0,
            'hindsight_total': 0,
            'hindsight_good_close': 0,
            'hindsight_early_close': 0,
            'ghost_wins': 0,
            'ghost_losses': 0,
        }
        
        self.log.info("=" * 60)
        self.log.info("🔮 HindsightManager - ALL CONFIGURED, NO MAGIC NUMBERS")
        self.log.info("=" * 60)
        self.log.info(f"📊 Capacities: Shadow={config.shadow_max_trades}, "
                     f"Hindsight={config.hindsight_max_trades}")
        self.log.info(f"⏱️  Durations: Shadow={config.shadow_max_duration} steps, "
                     f"Hindsight={config.hindsight_duration} steps")
        self.log.info(f"👻 Ghost: {'ENABLED' if config.ghost_enabled else 'DISABLED'}")
        self.log.info("=" * 60)
    
    def add_shadow_trade(self, direction: float, price: float, 
                         step: int, reason: str) -> None:
        """Voeg een geblokkeerde trade toe."""
        # Close oldest if at capacity
        if len(self.shadow_trades) >= self.config.shadow_max_trades:
            oldest = self.shadow_trades.pop(0)
            oldest.close()
            self._process_shadow_closed(oldest)
        
        # Create new shadow trade
        shadow = ShadowTrade(
            direction=direction,
            entry_price=price,
            entry_step=step,
            reason=reason,
            config=self.config
        )
        self.shadow_trades.append(shadow)
        self.stats['shadow_total'] += 1
    
    def _process_shadow_closed(self, trade: ShadowTrade) -> None:
        """Process closed shadow trade."""
        self.shadow_closed.append(trade)
        if trade.get_feedback() > 0:
            self.stats['shadow_good'] += 1
        else:
            self.stats['shadow_bad'] += 1
    
    def add_hindsight_trade(self, direction: float, entry_price: float,
                            close_price: float, close_step: int,
                            realized_pnl: float) -> None:
        """Voeg een gesloten trade toe om achteraf te beoordelen."""
        # Expire oldest if at capacity
        if len(self.hindsight_trades) >= self.config.hindsight_max_trades:
            oldest = self.hindsight_trades.pop(0)
            oldest.expire()
            self._process_hindsight_expired(oldest)
        
        # Create new hindsight trade
        hindsight = HindsightTrade(
            direction=direction,
            entry_price=entry_price,
            close_price=close_price,
            close_step=close_step,
            realized_pnl=realized_pnl,
            config=self.config
        )
        self.hindsight_trades.append(hindsight)
        self.stats['hindsight_total'] += 1
    
    def _process_hindsight_expired(self, trade: HindsightTrade) -> None:
        """Process expired hindsight trade."""
        self.hindsight_closed.append(trade)
        feedback = trade.get_feedback()
        if feedback > 0:
            self.stats['hindsight_good_close'] += 1
        else:
            self.stats['hindsight_early_close'] += 1
    
    def start_ghost(self, step: int, price: float, balance: float) -> None:
        """Start ghost tracking wanneer we een positie openen."""
        if self.config.ghost_enabled:
            self.ghost = GhostPosition(
                start_step=step,
                start_price=price,
                start_balance=balance,
                config=self.config
            )
    
    def end_ghost(self) -> Optional[float]:
        """Beëindig ghost tracking en geef feedback."""
        if self.ghost is None:
            return None
        
        feedback = self.ghost.get_feedback()
        
        if feedback > 0:
            self.stats['ghost_wins'] += 1
        else:
            self.stats['ghost_losses'] += 1
        
        self.ghost = None
        return feedback
    
    def update(self, current_price: float, current_step: int, 
               real_portfolio: float) -> None:
        """Update alle counterfactual trackers."""
        # Update shadow trades
        shadows_to_close = []
        for trade in self.shadow_trades:
            trade.update(current_price, self.trade_units)
            # Close if max duration reached
            if trade.duration >= self.config.shadow_max_duration:
                shadows_to_close.append(trade)
        
        # Close expired shadows
        for trade in shadows_to_close:
            trade.close()
            self._process_shadow_closed(trade)
            self.shadow_trades.remove(trade)
        
        # Update hindsight trades
        hindsight_to_expire = []
        for trade in self.hindsight_trades:
            trade.update(current_price, self.trade_units)
            # Expire if max duration reached
            if trade.duration >= self.config.hindsight_duration:
                hindsight_to_expire.append(trade)
        
        # Expire old hindsight trades
        for trade in hindsight_to_expire:
            trade.expire()
            self._process_hindsight_expired(trade)
            self.hindsight_trades.remove(trade)
        
        # Update ghost
        if self.ghost:
            self.ghost.update(real_portfolio)
    
    def get_total_feedback(self) -> float:
        """
        Gecombineerde feedback van alle counterfactual sources.
        
        🎯 HEALTH CHECK: Zorgt dat totaal binnen [-1.0, 1.0] blijft
        """
        total = 0.0
        
        # 1. Shadow feedback
        if self.shadow_trades:
            shadow_feedback = []
            for trade in self.shadow_trades:
                if trade.closed:
                    shadow_feedback.append(trade.get_feedback())
                else:
                    # Interim feedback (trade nog actief)
                    feedback = (
                        (trade.current_pnl < -self.config.min_trade_pnl_for_feedback) * 
                        self.config.shadow_good_block_bonus * 
                        self.config.shadow_interim_feedback_weight -
                        (trade.current_pnl > self.config.min_trade_pnl_for_feedback) * 
                        abs(self.config.shadow_missed_opportunity_base) * 
                        self.config.shadow_interim_feedback_weight
                    )
                    shadow_feedback.append(feedback)
            
            shadow_fb = np.mean(shadow_feedback) if shadow_feedback else 0.0
            total += shadow_fb * self.config.shadow_weight
        
        # 2. Hindsight feedback
        if self.hindsight_trades:
            hindsight_fb = np.mean([t.get_feedback() for t in self.hindsight_trades])
            total += hindsight_fb * self.config.hindsight_weight
        
        # 3. Ghost feedback
        if self.ghost and self.ghost.duration > self.config.min_duration_for_meaningful_feedback:
            ghost_fb = self.ghost.get_feedback()
            total += ghost_fb * self.config.ghost_weight
        
        # 🚨 FINAL HEALTH CHECK
        if not -1.0 <= total <= 1.0:
            self.log.warning(f"⚠️ Feedback out of bounds: {total:.3f}, clipping")
        
        return float(np.clip(total, -1.0, 1.0))
    
    def get_observation_features(self) -> np.ndarray:
        """
        Features voor observation space.
        
        🎯 ALLE features komen uit config normalization ranges
        """
        features = np.zeros(6, dtype=np.float32)
        
        # Shadow features (2)
        max_shadow = max(self.config.shadow_max_trades, 1)
        features[0] = len(self.shadow_trades) / max_shadow
        
        if self.shadow_trades:
            avg_pnl = np.mean([t.current_pnl for t in self.shadow_trades])
            # Normalize volgens config range
            features[1] = np.clip(
                avg_pnl / self.config.max_pnl_for_clip,
                *self.config.feature_normalization_ranges['shadow_pnl']
            )
        
        # Hindsight features (2)
        max_hindsight = max(self.config.hindsight_max_trades, 1)
        features[2] = len(self.hindsight_trades) / max_hindsight
        
        if self.hindsight_trades:
            avg_timing = np.mean([t.get_timing_score() for t in self.hindsight_trades])
            features[3] = float(np.clip(
                avg_timing,
                *self.config.feature_normalization_ranges['hindsight_timing']
            ))
        
        # Ghost features (2)
        if self.ghost:
            # Duration normalized
            max_duration = max(self.config.max_duration_normalization, 1)
            features[4] = min(self.ghost.duration, max_duration) / max_duration
            
            # PnL normalized volgens config
            features[5] = np.clip(
                self.ghost.real_pnl / self.config.max_pnl_for_clip,
                *self.config.feature_normalization_ranges['ghost_pnl']
            )
        
        return features
    
    def get_stats(self) -> Dict[str, Any]:
        """Get comprehensive statistics."""
        shadow_total = self.stats['shadow_good'] + self.stats['shadow_bad']
        hindsight_total = self.stats['hindsight_good_close'] + self.stats['hindsight_early_close']
        ghost_total = self.stats['ghost_wins'] + self.stats['ghost_losses']
        
        return {
            'shadow_total': self.stats['shadow_total'],
            'shadow_accuracy': self.stats['shadow_good'] / shadow_total if shadow_total > 0 else 0.5,
            'hindsight_total': self.stats['hindsight_total'],
            'hindsight_good_timing': self.stats['hindsight_good_close'] / hindsight_total if hindsight_total > 0 else 0.5,
            'ghost_win_rate': self.stats['ghost_wins'] / ghost_total if ghost_total > 0 else 0.5,
            'active_shadows': len(self.shadow_trades),
            'active_hindsight': len(self.hindsight_trades),
            'ghost_active': self.ghost is not None,
        }
    
    def reset(self) -> None:
        """Reset voor nieuwe episode."""
        # Close all shadow trades
        for trade in self.shadow_trades:
            trade.close()
            self._process_shadow_closed(trade)
        self.shadow_trades.clear()
        
        # Expire all hindsight trades
        for trade in self.hindsight_trades:
            trade.expire()
            self._process_hindsight_expired(trade)
        self.hindsight_trades.clear()
        
        # End ghost if active
        if self.ghost:
            self.end_ghost()
    
    def log_summary(self) -> None:
        """Log samenvatting van hindsight performance."""
        stats = self.get_stats()
        self.log.info(
            f"🔮 Hindsight Summary:\n"
            f"   Shadow:    {stats['shadow_total']:3d} total | "
            f"Accuracy: {stats['shadow_accuracy']:.1%}\n"
            f"   Hindsight: {stats['hindsight_total']:3d} total | "
            f"Good timing: {stats['hindsight_good_timing']:.1%}\n"
            f"   Ghost:     Win rate: {stats['ghost_win_rate']:.1%}"
        )
"""
BABY CLAUDE V9BC - LIGHTGBM FILTER
Trade poortwachter - Filtert slechte setups
Refactored volgens MASTERPLAN - FASE 2 Input Laag

MOET TRUE/FALSE RETURNEN, NOOIT zelf trades uitvoeren!
"""

import os
import numpy as np
import pandas as pd
from pathlib import Path
from typing import Tuple, Optional, Dict, Any
import logging
import joblib

try:
    import lightgbm as lgb
    LIGHTGBM_AVAILABLE = True
except ImportError:
    LIGHTGBM_AVAILABLE = False


class LGBMTradeFilter:
    """
    LightGBM Trade Filter - Poortwachter
    
    Filtert slechte setups VOORDAT ze uitgevoerd worden.
    REGEL: Returns alleen True/False, NOOIT zelf trades uitvoeren!
    """
    
    DEFAULT_PARAMS = {
        'objective': 'binary',
        'metric': 'auc',
        'boosting_type': 'gbdt',
        'num_leaves': 31,
        'learning_rate': 0.05,
        'feature_fraction': 0.8,
        'bagging_fraction': 0.8,
        'bagging_freq': 5,
        'min_child_samples': 20,
        'n_estimators': 200,
        'early_stopping_rounds': 20,
        'verbose': -1,
        'random_state': 42
    }
    
    def __init__(self, 
                 model_path: Optional[str] = None,
                 confidence_threshold: float = 0.55,
                 logger: Optional[logging.Logger] = None):
        """Initialize LightGBM Filter"""
        if not LIGHTGBM_AVAILABLE:
            raise ImportError("LightGBM required: pip install lightgbm")
        
        self.log = logger or logging.getLogger("LGBMFilter")
        self.confidence_threshold = confidence_threshold
        self.model: Optional[lgb.LGBMClassifier] = None
        self.feature_names: list = []
        self.is_trained = False
        
        # Statistics
        self.total_checks = 0
        self.approved_trades = 0
        self.rejected_trades = 0
        
        if model_path and os.path.exists(model_path):
            self.load(model_path)
        
        self.log.info(f"🎯 LightGBM Filter (threshold: {confidence_threshold:.0%})")
    
    def train(self, 
              trade_data: pd.DataFrame,
              feature_columns: Optional[list] = None,
              target_column: str = 'is_win',
              validation_split: float = 0.2,
              params: Optional[dict] = None) -> Dict[str, Any]:
        """Train the filter"""
        self.log.info(f"🎓 Training on {len(trade_data)} trades...")
        
        if feature_columns is None:
            feature_columns = [c for c in trade_data.columns if c.startswith('feature_')]
        
        self.feature_names = feature_columns
        
        X = trade_data[feature_columns].values
        y = trade_data[target_column].values
        
        X = np.nan_to_num(X, nan=0.0, posinf=1e6, neginf=-1e6)
        
        n_val = int(len(X) * validation_split)
        if n_val < 10:
            X_train, X_val = X, X[:10]
            y_train, y_val = y, y[:10]
            self.log.warning("⚠️ Weinig data, validation beperkt")
        else:
            X_train, X_val = X[:-n_val], X[-n_val:]
            y_train, y_val = y[:-n_val], y[-n_val:]
        
        train_params = self.DEFAULT_PARAMS.copy()
        if params:
            train_params.update(params)
        
        self.model = lgb.LGBMClassifier(**train_params)
        
        self.model.fit(
            X_train, y_train,
            eval_set=[(X_val, y_val)],
            eval_metric='auc'
        )
        
        self.is_trained = True
        
        train_pred = self.model.predict_proba(X_train)[:, 1]
        val_pred = self.model.predict_proba(X_val)[:, 1]
        
        train_acc = ((train_pred > self.confidence_threshold) == y_train).mean()
        val_acc = ((val_pred > self.confidence_threshold) == y_val).mean()
        
        importance = dict(zip(
            self.feature_names, 
            self.model.feature_importances_
        ))
        top_features = sorted(importance.items(), key=lambda x: x[1], reverse=True)[:10]
        
        metrics = {
            'train_samples': len(X_train),
            'val_samples': len(X_val),
            'train_accuracy': train_acc,
            'val_accuracy': val_acc,
            'best_iteration': self.model.best_iteration_,
            'top_features': top_features
        }
        
        self.log.info(f"✅ Training complete!")
        self.log.info(f"   Train: {train_acc:.1%} | Val: {val_acc:.1%}")
        
        return metrics
    
    def should_trade(self, features: np.ndarray) -> bool:
        """
        CORE METHOD: Returns True/False
        NOOIT zelf trades uitvoeren - dat doet RiskManager!
        """
        if not self.is_trained:
            return True  # No filter = allow
        
        self.total_checks += 1
        
        if len(features.shape) == 1:
            features = features.reshape(1, -1)
        
        features = np.nan_to_num(features, nan=0.0, posinf=1e6, neginf=-1e6)
        features = pd.DataFrame(features, columns=self.feature_names)
        
        confidence = self.model.predict_proba(features)[0, 1]
        
        should_execute = confidence >= self.confidence_threshold
        
        if should_execute:
            self.approved_trades += 1
        else:
            self.rejected_trades += 1
        
        return should_execute
    
    def get_confidence(self, features: np.ndarray) -> float:
        """Get win probability [0, 1]"""
        if not self.is_trained:
            return 0.5
        
        if len(features.shape) == 1:
            features = features.reshape(1, -1)
        
        features = np.nan_to_num(features, nan=0.0, posinf=1e6, neginf=-1e6)
        features = pd.DataFrame(features, columns=self.feature_names)
        
        return self.model.predict_proba(features)[0, 1]
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get filter statistics"""
        approval_rate = self.approved_trades / max(self.total_checks, 1) * 100
        
        return {
            'is_trained': self.is_trained,
            'confidence_threshold': self.confidence_threshold,
            'total_checks': self.total_checks,
            'approved': self.approved_trades,
            'rejected': self.rejected_trades,
            'approval_rate': approval_rate
        }
    
    def save(self, path: str) -> None:
        """Save model"""
        if not self.is_trained:
            self.log.warning("Cannot save: not trained")
            return
        
        save_data = {
            'model': self.model,
            'feature_names': self.feature_names,
            'confidence_threshold': self.confidence_threshold
        }
        
        joblib.dump(save_data, path)
        self.log.info(f"💾 Saved: {path}")
    
    def load(self, path: str) -> None:
        """Load model"""
        if not os.path.exists(path):
            self.log.warning(f"Not found: {path}")
            return
        
        save_data = joblib.load(path)
        
        self.model = save_data['model']
        self.feature_names = save_data['feature_names']
        self.confidence_threshold = save_data.get('confidence_threshold', 0.55)
        self.is_trained = True
        
        self.log.info(f"📂 Loaded: {path}")
"""
BABY CLAUDE V9BC - LIGHTGBM FILTER V2
Advanced: Focal Loss, Isotonic Calibration, SHAP
Refactored volgens MASTERPLAN - FASE 2 Input Laag
"""

import os
import numpy as np
import pandas as pd
from pathlib import Path
from typing import Tuple, Optional, Dict, Any, List
import logging
import joblib
import warnings
warnings.filterwarnings('ignore', category=UserWarning)

try:
    import lightgbm as lgb
    LIGHTGBM_AVAILABLE = True
except ImportError:
    LIGHTGBM_AVAILABLE = False

try:
    from sklearn.isotonic import IsotonicRegression
    from sklearn.calibration import calibration_curve
    from sklearn.metrics import precision_recall_curve, average_precision_score
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False

try:
    import shap
    SHAP_AVAILABLE = True
except ImportError:
    SHAP_AVAILABLE = False


def focal_loss_objective(y_pred: np.ndarray, dtrain: lgb.Dataset, 
                         gamma: float = 2.0, alpha: float = 0.25):
    """Focal Loss voor class imbalance"""
    y_true = dtrain.get_label()
    
    p = 1.0 / (1.0 + np.exp(-y_pred))
    p = np.clip(p, 1e-7, 1 - 1e-7)
    
    pt = np.where(y_true == 1, p, 1 - p)
    alpha_t = np.where(y_true == 1, alpha, 1 - alpha)
    
    grad = alpha_t * (
        -gamma * (1 - pt) ** (gamma - 1) * pt * np.log(pt) +
        (1 - pt) ** gamma * (1 - pt) / pt
    )
    grad = np.where(y_true == 1, -grad, grad)
    
    hess = alpha_t * (1 - pt) ** gamma * (
        gamma * np.log(pt) * pt / (1 - pt) + 1
    )
    hess = np.abs(hess) + 1e-7
    
    return grad, hess


class LGBMTradeFilterV2:
    """
    LightGBM V2 met Focal Loss + Calibratie
    
    FIXES:
    - Focal Loss voor class imbalance
    - Isotonic calibration voor echte kansen
    - Dynamische threshold via PR-curve
    - SHAP voor interpretatie
    """
    
    DEFAULT_PARAMS = {
        'boosting_type': 'gbdt',
        'num_leaves': 31,
        'learning_rate': 0.05,
        'feature_fraction': 0.8,
        'bagging_fraction': 0.8,
        'bagging_freq': 5,
        'min_child_samples': 20,
        'n_estimators': 200,
        'verbose': -1,
        'random_state': 42
    }
    
    def __init__(self, 
                 model_path: Optional[str] = None,
                 confidence_threshold: float = 0.55,
                 use_focal_loss: bool = True,
                 focal_gamma: float = 2.0,
                 focal_alpha: float = 0.25,
                 calibrate: bool = True,
                 logger: Optional[logging.Logger] = None):
        """Initialize V2 Filter"""
        if not LIGHTGBM_AVAILABLE:
            raise ImportError("LightGBM required")
        
        self.log = logger or logging.getLogger("LGBMFilterV2")
        self.confidence_threshold = confidence_threshold
        self.use_focal_loss = use_focal_loss
        self.focal_gamma = focal_gamma
        self.focal_alpha = focal_alpha
        self.calibrate = calibrate
        
        self.model: Optional[lgb.LGBMClassifier] = None
        self.calibrator: Optional[IsotonicRegression] = None
        self.feature_names: list = []
        self.is_trained = False
        self.is_calibrated = False
        
        # SHAP explainer
        self.shap_explainer = None
        
        # Statistics
        self.total_checks = 0
        self.approved_trades = 0
        self.rejected_trades = 0
        
        if model_path and os.path.exists(model_path):
            self.load(model_path)
        
        self.log.info(f"🎯 LightGBM V2 Filter (threshold: {confidence_threshold:.0%})")
        if use_focal_loss:
            self.log.info(f"   Focal Loss: γ={focal_gamma}, α={focal_alpha}")
        if calibrate:
            self.log.info("   Calibration: Isotonic")
    
    def train(self, 
              trade_data: pd.DataFrame,
              feature_columns: Optional[list] = None,
              target_column: str = 'is_win',
              validation_split: float = 0.2,
              params: Optional[dict] = None,
              optimize_threshold: bool = True) -> Dict[str, Any]:
        """Train V2 filter met Focal Loss en Calibration"""
        self.log.info(f"🎓 Training V2 on {len(trade_data)} trades...")
        
        if feature_columns is None:
            feature_columns = [c for c in trade_data.columns if c.startswith('feature_')]
        
        self.feature_names = feature_columns
        
        X = trade_data[feature_columns].values
        y = trade_data[target_column].values
        
        X = np.nan_to_num(X, nan=0.0, posinf=1e6, neginf=-1e6)
        
        # Calculate scale_pos_weight voor imbalance
        n_pos = np.sum(y == 1)
        n_neg = np.sum(y == 0)
        scale_pos_weight = n_neg / max(n_pos, 1)
        
        self.log.info(f"   Class balance: {n_pos} wins / {n_neg} losses")
        self.log.info(f"   scale_pos_weight: {scale_pos_weight:.2f}")
        
        # Split
        n_val = int(len(X) * validation_split)
        if n_val < 10:
            X_train, X_val = X, X[:10]
            y_train, y_val = y, y[:10]
        else:
            X_train, X_val = X[:-n_val], X[-n_val:]
            y_train, y_val = y[:-n_val], y[-n_val:]
        
        # Prepare params
        train_params = self.DEFAULT_PARAMS.copy()
        if params:
            train_params.update(params)
        
        # Add scale_pos_weight
        train_params['scale_pos_weight'] = scale_pos_weight
        
        # Train met Focal Loss of standaard
        if self.use_focal_loss:
            train_dataset = lgb.Dataset(X_train, label=y_train)
            val_dataset = lgb.Dataset(X_val, label=y_val, reference=train_dataset)
            
            self.model = lgb.train(
                train_params,
                train_dataset,
                valid_sets=[val_dataset],
                fobj=lambda y_pred, dtrain: focal_loss_objective(
                    y_pred, dtrain, self.focal_gamma, self.focal_alpha
                ),
                num_boost_round=train_params.get('n_estimators', 200)
            )
        else:
            train_params['objective'] = 'binary'
            train_params['metric'] = 'auc'
            
            self.model = lgb.LGBMClassifier(**train_params)
            self.model.fit(
                X_train, y_train,
                eval_set=[(X_val, y_val)],
                eval_metric='auc'
            )
        
        self.is_trained = True
        
        # Calibration
        if self.calibrate and SKLEARN_AVAILABLE:
            val_pred_raw = self._predict_raw(X_val)
            
            self.calibrator = IsotonicRegression(out_of_bounds='clip')
            self.calibrator.fit(val_pred_raw, y_val)
            self.is_calibrated = True
            
            self.log.info("   ✓ Isotonic calibration applied")
        
        # Optimize threshold via PR-curve
        if optimize_threshold:
            val_pred = self.predict_proba(X_val)
            
            precision, recall, thresholds = precision_recall_curve(y_val, val_pred)
            f1_scores = 2 * (precision * recall) / (precision + recall + 1e-7)
            
            best_idx = np.argmax(f1_scores)
            optimal_threshold = thresholds[best_idx]
            
            self.log.info(f"   Optimal threshold: {optimal_threshold:.3f} (F1={f1_scores[best_idx]:.3f})")
            self.confidence_threshold = optimal_threshold
        
        # Metrics
        train_pred = self.predict_proba(X_train)
        val_pred = self.predict_proba(X_val)
        
        train_acc = ((train_pred > self.confidence_threshold) == y_train).mean()
        val_acc = ((val_pred > self.confidence_threshold) == y_val).mean()
        
        # SHAP
        if SHAP_AVAILABLE:
            try:
                if self.use_focal_loss:
                    self.shap_explainer = shap.TreeExplainer(self.model)
                else:
                    self.shap_explainer = shap.TreeExplainer(self.model.booster_)
                self.log.info("   ✓ SHAP explainer created")
            except:
                pass
        
        metrics = {
            'train_samples': len(X_train),
            'val_samples': len(X_val),
            'train_accuracy': train_acc,
            'val_accuracy': val_acc,
            'optimal_threshold': self.confidence_threshold,
            'scale_pos_weight': scale_pos_weight
        }
        
        self.log.info(f"✅ V2 Training complete!")
        self.log.info(f"   Train: {train_acc:.1%} | Val: {val_acc:.1%}")
        
        return metrics
    
    def _predict_raw(self, X: np.ndarray) -> np.ndarray:
        """Get raw predictions"""
        if self.use_focal_loss:
            return self.model.predict(X, raw_score=True)
        else:
            return self.model.predict_proba(X)[:, 1]
    
    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        """Get calibrated probabilities"""
        raw_pred = self._predict_raw(X)
        
        if self.is_calibrated:
            return self.calibrator.predict(raw_pred)
        else:
            return raw_pred
    
    def should_trade(self, features: np.ndarray) -> bool:
        """Returns True/False - NOOIT zelf trades uitvoeren!"""
        if not self.is_trained:
            return True
        
        self.total_checks += 1
        
        if len(features.shape) == 1:
            features = features.reshape(1, -1)
        
        features = np.nan_to_num(features, nan=0.0, posinf=1e6, neginf=-1e6)
        
        confidence = self.predict_proba(features)[0]
        
        should_execute = confidence >= self.confidence_threshold
        
        if should_execute:
            self.approved_trades += 1
        else:
            self.rejected_trades += 1
        
        return should_execute
    
    def get_confidence(self, features: np.ndarray) -> float:
        """Get calibrated win probability"""
        if not self.is_trained:
            return 0.5
        
        if len(features.shape) == 1:
            features = features.reshape(1, -1)
        
        features = np.nan_to_num(features, nan=0.0, posinf=1e6, neginf=-1e6)
        
        return float(self.predict_proba(features)[0])
    
    def explain_prediction(self, features: np.ndarray, top_n: int = 10) -> Optional[Dict]:
        """SHAP explanation voor een trade decision"""
        if not SHAP_AVAILABLE or self.shap_explainer is None:
            return None
        
        if len(features.shape) == 1:
            features = features.reshape(1, -1)
        
        shap_values = self.shap_explainer.shap_values(features)
        
        if isinstance(shap_values, list):
            shap_values = shap_values[1]
        
        explanation = {
            'feature_names': self.feature_names[:top_n],
            'shap_values': shap_values[0][:top_n].tolist()
        }
        
        return explanation
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get filter statistics"""
        approval_rate = self.approved_trades / max(self.total_checks, 1) * 100
        
        return {
            'is_trained': self.is_trained,
            'is_calibrated': self.is_calibrated,
            'confidence_threshold': self.confidence_threshold,
            'total_checks': self.total_checks,
            'approved': self.approved_trades,
            'rejected': self.rejected_trades,
            'approval_rate': approval_rate
        }
    
    def save(self, path: str) -> None:
        """Save model + calibrator"""
        if not self.is_trained:
            self.log.warning("Cannot save: not trained")
            return
        
        save_data = {
            'model': self.model,
            'calibrator': self.calibrator,
            'feature_names': self.feature_names,
            'confidence_threshold': self.confidence_threshold,
            'use_focal_loss': self.use_focal_loss,
            'focal_gamma': self.focal_gamma,
            'focal_alpha': self.focal_alpha,
            'is_calibrated': self.is_calibrated
        }
        
        joblib.dump(save_data, path)
        self.log.info(f"💾 Saved V2: {path}")
    
    def load(self, path: str) -> None:
        """Load model + calibrator"""
        if not os.path.exists(path):
            self.log.warning(f"Not found: {path}")
            return
        
        save_data = joblib.load(path)
        
        self.model = save_data['model']
        self.calibrator = save_data.get('calibrator')
        self.feature_names = save_data['feature_names']
        self.confidence_threshold = save_data.get('confidence_threshold', 0.55)
        self.use_focal_loss = save_data.get('use_focal_loss', False)
        self.focal_gamma = save_data.get('focal_gamma', 2.0)
        self.focal_alpha = save_data.get('focal_alpha', 0.25)
        self.is_calibrated = save_data.get('is_calibrated', False)
        self.is_trained = True
        
        self.log.info(f"📂 Loaded V2: {path}")
"""
BABY CLAUDE V9BC - RISK MANAGER
VETO AUTHORITY over alle trades - beschermt capital
Refactored volgens MASTERPLAN - FASE 4 Core Laag
"""

import numpy as np
import threading
import logging
from collections import deque
from typing import Deque

from .config import BabyClaudeConfig
from .constants import Constants


class RiskManager:
    """
    Risk Manager met VETO authority over alle trades.
    
    FIRMWARE CONSTANTS (Business Rules):
    - DRAWDOWN_HISTORY_SIZE: Window voor drawdown tracking (100 samples)
    - POSITION_HISTORY_SIZE: Window voor position tracking (50 samples)
    
    Verantwoordelijkheden:
    1. Drawdown protection (max_drawdown_limit)
    2. Position sizing (based on drawdown state)
    3. Capital preservation (VETO over riskante trades)
    
    Note: LightGBM filter bepaalt JA/NEE, RiskManager bepaalt HOE GROOT
    """
    
    # ====================================================================
    # FIRMWARE CONSTANTS - NIET CONFIGUREERBAAR
    # ====================================================================
    DRAWDOWN_HISTORY_SIZE = 100  # Drawdown tracking window
    POSITION_HISTORY_SIZE = 50   # Position sizing history window
    
    def __init__(self, config: BabyClaudeConfig, logger: logging.Logger):
        """
        Initialize Risk Manager.
        
        Args:
            config: Baby Claude configuration
            logger: Logger instance
        """
        self.config = config
        self.log = logger
        
        # Drawdown tracking
        self.peak_balance = float(config.initial_balance)
        self.drawdown_history: Deque[float] = deque(maxlen=self.DRAWDOWN_HISTORY_SIZE)
        self._lock = threading.Lock()
        
        # Position tracking
        self.position_history: Deque[float] = deque(maxlen=self.POSITION_HISTORY_SIZE)
        self.max_position_used = 0.0
        
        self.log.info("🛡️ RiskManager initialized")
    
    def check_drawdown_limit(self, current_balance: float) -> bool:
        """
        Check of drawdown binnen limieten blijft (VETO AUTHORITY).
        
        Als drawdown limiet bereikt is, mag er NIET getraded worden!
        Dit is de primaire risk control functie.
        
        Args:
            current_balance: Huidige account balans
            
        Returns:
            bool: True als drawdown OK is (trade MAG), False als limiet bereikt (VETO!)
        """
        with self._lock:
            # Update peak balance (highest point ever reached)
            if current_balance > self.peak_balance:
                self.peak_balance = current_balance
            
            # Calculate current drawdown
            drawdown = (self.peak_balance - current_balance) / max(self.peak_balance, Constants.EPSILON)
            self.drawdown_history.append(drawdown)
            
            # Check limit (VETO if exceeded)
            within_limit = drawdown <= self.config.max_drawdown_limit
            
            if not within_limit:
                self.log.warning(
                    f"⚠️ VETO! Drawdown limit reached: "
                    f"{drawdown:.2%} > {self.config.max_drawdown_limit:.2%}"
                )
            
            return within_limit
    
    def get_current_drawdown(self) -> float:
        """
        Get current drawdown percentage.
        
        Returns:
            float: Current drawdown (0.0-1.0), 0.0 if no history yet
        """
        with self._lock:
            return self.drawdown_history[-1] if self.drawdown_history else 0.0
    
    def calculate_position_size(self, current_balance: float, base_size: float = 0.5) -> float:
        """
        Calculate position size based on risk management.
        
        BUSINESS LOGIC:
        - LightGBM filter bepaalt JA/NEE (trade wel/niet uitvoeren)
        - Deze functie bepaalt HOE GROOT (position size multiplier)
        - Bij hoge drawdown → reduce position size (risk aversion)
        
        Args:
            current_balance: Current account balance
            base_size: Base position size (default 0.5, kan door LightGBM aangepast worden)
            
        Returns:
            float: Position size multiplier (0.0-1.0)
        """
        # Start with base size (from LightGBM or default)
        position_size = base_size
        
        # Adjust for drawdown state
        drawdown = self.get_current_drawdown()
        if drawdown > self.config.drawdown_threshold:
            # In drawdown → reduce position size
            # reduction scales linearly with drawdown severity
            reduction = min(1.0, drawdown / self.config.max_drawdown_limit)
            position_size *= (1.0 - reduction)
        
        # Apply hard limits (min/max constraints)
        position_size = max(
            self.config.min_position_size,
            min(self.config.max_position_size, position_size)
        )
        
        # Track maximum position used (for statistics)
        self.max_position_used = max(self.max_position_used, position_size)
        self.position_history.append(position_size)
        
        return position_size
    
    def get_position_stats(self) -> dict:
        """
        Get position sizing statistics.
        
        Returns:
            dict: Statistics met keys:
                - avg_position: Gemiddelde position size
                - max_position: Maximum position size gebruikt
                - current_position: Huidige position size
        """
        if not self.position_history:
            return {
                'avg_position': 0.0,
                'max_position': 0.0,
                'current_position': 0.0
            }
        
        return {
            'avg_position': float(np.mean(self.position_history)),
            'max_position': self.max_position_used,
            'current_position': self.position_history[-1] if self.position_history else 0.0
        }
    
    def reset(self, initial_balance: float) -> None:
        """
        Reset risk manager for new episode.
        
        Clears all history and resets peak balance.
        Called at start van elke nieuwe training episode.
        
        Args:
            initial_balance: Starting balance voor nieuwe episode
        """
        with self._lock:
            self.peak_balance = initial_balance
            self.drawdown_history.clear()
            self.position_history.clear()
            self.max_position_used = 0.0
    
    def log_summary(self) -> None:
        """
        Log risk management summary.
        
        Logs current drawdown en position statistics.
        Gebruikt voor episode-end reporting.
        """
        drawdown = self.get_current_drawdown()
        pos_stats = self.get_position_stats()
        
        self.log.info(
            f"🛡️ Risk Summary: "
            f"Drawdown: {drawdown:.2%} | "
            f"Avg Position: {pos_stats['avg_position']:.2f} | "
            f"Max Position: {pos_stats['max_position']:.2f}"
        )
"""
BABY CLAUDE V9BC - TRADE LOGGER
Logt trades met features voor LightGBM training
Refactored volgens MASTERPLAN - FASE 4 Core Laag

DOEL: Verzamelen van training data voor LightGBM poortwachter
- Features op moment van trade beslissing
- Action (BUY/SELL)
- Outcome (win/loss)
- PnL en metrics
"""

import csv
import os
import numpy as np
import pandas as pd
from datetime import datetime
from typing import Dict, List, Optional, Any
from pathlib import Path
import logging

from .config import BabyClaudeConfig


class TradeLogger:
    """
    Logt alle trades met features voor LightGBM training.
    
    Elke trade wordt opgeslagen met:
    - Timestamp
    - Features (observation vector)
    - Action (0=BUY, 1=SELL)
    - Entry/Exit prices
    - PnL en win/loss label
    - Hold duration
    """
    
    # ========================================================================
    # FIRMWARE CONSTANTS - Logging Behavior (Niet configureerbaar!)
    # ========================================================================
    
    DEFAULT_BUFFER_SIZE = 100         # Schrijf elke 100 trades (performance)
    ACTION_HOLD = 2                   # HOLD action wordt niet gelogd
    
    # ========================================================================
    
    def __init__(self, log_dir: str, logger: Optional[logging.Logger] = None):
        """
        Initialize trade logger.
        
        Args:
            log_dir: Directory voor CSV files (from config!)
            logger: Optional logger instance
        """
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        
        self.log = logger or logging.getLogger("TradeLogger")
        
        # Current session file
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.csv_path = self.log_dir / f"trades_{timestamp}.csv"
        
        # Trade buffer (voor batch writing)
        self.trade_buffer: List[Dict[str, Any]] = []
        self.buffer_size = self.DEFAULT_BUFFER_SIZE
        
        # Feature names (worden gezet bij eerste trade)
        self.feature_names: List[str] = []
        
        # Statistics
        self.total_trades = 0
        self.total_wins = 0
        self.total_losses = 0
        
        # Open trade tracking
        self.open_trade: Optional[Dict[str, Any]] = None
        
        self.log.info(f"📝 TradeLogger initialized: {self.csv_path}")
    
    def set_feature_names(self, names: List[str]) -> None:
        """Set feature names for CSV header"""
        self.feature_names = names
        self._write_header()
    
    def _write_header(self) -> None:
        """Write CSV header"""
        header = [
            'timestamp', 'episode', 'step',
            'action', 'entry_price', 'exit_price',
            'pnl', 'pnl_pct', 'is_win', 'hold_duration'
        ]
        header.extend([f'feature_{i}' for i in range(len(self.feature_names))])
        
        with open(self.csv_path, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(header)
    
    def log_trade_open(self, 
                       features: np.ndarray,
                       action: int,
                       price: float,
                       episode: int,
                       step: int) -> None:
        """
        Log wanneer een trade wordt geopend.
        
        Args:
            features: Observation vector op moment van beslissing
            action: 0=BUY, 1=SELL, 2=HOLD
            price: Entry price
            episode: Current episode number
            step: Current step number
        """
        if action == self.ACTION_HOLD:  # HOLD is geen trade
            return
        
        self.open_trade = {
            'timestamp': datetime.now().isoformat(),
            'episode': episode,
            'step': step,
            'action': action,
            'entry_price': price,
            'features': features.copy() if isinstance(features, np.ndarray) else features,
            'open_step': step
        }
    
    def log_trade_close(self, 
                        exit_price: float,
                        pnl: float,
                        step: int) -> None:
        """
        Log wanneer een trade wordt gesloten.
        
        Args:
            exit_price: Exit price
            pnl: Realized PnL
            step: Current step number
        """
        if self.open_trade is None:
            return
        
        # Calculate metrics
        entry_price = self.open_trade['entry_price']
        pnl_pct = (pnl / entry_price) * 100 if entry_price > 0 else 0
        is_win = 1 if pnl > 0 else 0
        hold_duration = step - self.open_trade['open_step']
        
        # Create trade record
        trade_record = {
            'timestamp': self.open_trade['timestamp'],
            'episode': self.open_trade['episode'],
            'step': self.open_trade['step'],
            'action': self.open_trade['action'],
            'entry_price': entry_price,
            'exit_price': exit_price,
            'pnl': pnl,
            'pnl_pct': pnl_pct,
            'is_win': is_win,
            'hold_duration': hold_duration,
            'features': self.open_trade['features']
        }
        
        # Update statistics
        self.total_trades += 1
        if is_win:
            self.total_wins += 1
        else:
            self.total_losses += 1
        
        # Add to buffer
        self.trade_buffer.append(trade_record)
        
        # Write if buffer full
        if len(self.trade_buffer) >= self.buffer_size:
            self._flush_buffer()
        
        # Clear open trade
        self.open_trade = None
    
    def log_complete_trade(self,
                          features: np.ndarray,
                          action: int,
                          entry_price: float,
                          exit_price: float,
                          pnl: float,
                          episode: int,
                          step: int,
                          hold_duration: int = 1) -> None:
        """
        Log een complete trade in één keer (simplified logging).
        
        Gebruikt door trading_env.py voor direct logging.
        
        Args:
            features: Observation vector
            action: 0=BUY, 1=SELL
            entry_price: Entry price
            exit_price: Exit price
            pnl: Realized PnL
            episode: Episode number
            step: Step number
            hold_duration: How long position was held
        """
        if action == self.ACTION_HOLD:  # HOLD is geen trade
            return
        
        pnl_pct = (pnl / entry_price) * 100 if entry_price > 0 else 0
        is_win = 1 if pnl > 0 else 0
        
        trade_record = {
            'timestamp': datetime.now().isoformat(),
            'episode': episode,
            'step': step,
            'action': action,
            'entry_price': entry_price,
            'exit_price': exit_price,
            'pnl': pnl,
            'pnl_pct': pnl_pct,
            'is_win': is_win,
            'hold_duration': hold_duration,
            'features': features.copy() if isinstance(features, np.ndarray) else features
        }
        
        self.total_trades += 1
        if is_win:
            self.total_wins += 1
        else:
            self.total_losses += 1
        
        self.trade_buffer.append(trade_record)
        
        if len(self.trade_buffer) >= self.buffer_size:
            self._flush_buffer()
    
    def _flush_buffer(self) -> None:
        """Write buffer to CSV file"""
        if not self.trade_buffer:
            return
        
        # Check of header al geschreven is
        file_exists = self.csv_path.exists() and self.csv_path.stat().st_size > 0
        
        with open(self.csv_path, 'a', newline='') as f:
            writer = csv.writer(f)
            
            # Schrijf header als file nieuw is
            if not file_exists:
                first_trade = self.trade_buffer[0]
                features = first_trade['features']
                n_features = len(features.flatten()) if isinstance(features, np.ndarray) else len(features)
                
                header = [
                    'timestamp', 'episode', 'step',
                    'action', 'entry_price', 'exit_price',
                    'pnl', 'pnl_pct', 'is_win', 'hold_duration'
                ]
                header.extend([f'feature_{i}' for i in range(n_features)])
                writer.writerow(header)
                self.log.info(f"📝 CSV header geschreven ({n_features} features)")
            
            for trade in self.trade_buffer:
                row = [
                    trade['timestamp'],
                    trade['episode'],
                    trade['step'],
                    trade['action'],
                    trade['entry_price'],
                    trade['exit_price'],
                    trade['pnl'],
                    trade['pnl_pct'],
                    trade['is_win'],
                    trade['hold_duration']
                ]
                
                # Add features
                features = trade['features']
                if isinstance(features, np.ndarray):
                    row.extend(features.flatten().tolist())
                else:
                    row.extend(list(features))
                
                writer.writerow(row)
        
        self.log.debug(f"Flushed {len(self.trade_buffer)} trades to CSV")
        self.trade_buffer = []
    
    def get_statistics(self) -> Dict[str, Any]:
        """Get logging statistics"""
        win_rate = self.total_wins / max(self.total_trades, 1) * 100
        
        return {
            'total_trades': self.total_trades,
            'wins': self.total_wins,
            'losses': self.total_losses,
            'win_rate': win_rate,
            'csv_path': str(self.csv_path)
        }
    
    def close(self) -> None:
        """Flush remaining trades and close logger"""
        self._flush_buffer()
        
        stats = self.get_statistics()
        self.log.info(
            f"📊 TradeLogger closed: {stats['total_trades']} trades, "
            f"{stats['win_rate']:.1f}% win rate"
        )
    
    def load_training_data(self) -> pd.DataFrame:
        """
        Load all trade data for LightGBM training.
        Combineert alle CSV files in de log directory.
        
        Returns:
            DataFrame met alle trades
        """
        self._flush_buffer()  # Zorg dat alles geschreven is
        
        all_files = list(self.log_dir.glob("trades_*.csv"))
        
        if not all_files:
            self.log.warning("Geen trade logs gevonden!")
            return pd.DataFrame()
        
        dfs = []
        for f in all_files:
            try:
                df = pd.read_csv(f)
                dfs.append(df)
            except Exception as e:
                self.log.warning(f"Error loading {f}: {e}")
        
        if not dfs:
            return pd.DataFrame()
        
        combined = pd.concat(dfs, ignore_index=True)
        self.log.info(f"📂 Loaded {len(combined)} trades from {len(dfs)} files")
        
        return combined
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
"""
BABY CLAUDE V9BC - TRAINING LOOP
Main training loop - "Domme PLC" orchestrator
Refactored volgens MASTERPLAN - FASE 4 Core Laag
"""

import time
import numpy as np
import torch
import gc
import logging
from pathlib import Path
from typing import Tuple, List, Optional
from concurrent.futures import ProcessPoolExecutor, as_completed

from .config import BabyClaudeConfig
from .utils import AtomicSaver, Watchdog, SignalHandler
from .trading_env import TradingEnvironment
from .trade_logger import TradeLogger
from models.actor_critic import SACAgentLSTM
from models.replay_buffer import SequenceReplayBuffer, R2D2ReplayBuffer
from models.her_buffer import HERReplayBuffer


class BabyClaudeTrainer:
    """
    Main trainer class voor Baby Claude V9BC.
    
    FIRMWARE CONSTANTS:
    - DEFAULT_EPISODE_STEPS: Default episode length (2000 steps)
    - MAX_UPDATES_PER_EPISODE: Max training updates per episode (200)
    - LGBM_CHECK_INTERVAL: Episodes between LightGBM training checks (50)
    - STATS_WINDOW: Window voor running averages (10 episodes)
    - LOG_BAR_WIDTH: Width voor log separators (70 chars)
    - GC_INTERVAL: Episodes between garbage collection (50)
    
    ROLE: "Domme PLC" - alleen orchestreren, GEEN logica!
    - Roept env.step() aan
    - Slaat checkpoints op
    - Logt progress
    - Beheert signals
    - Cleanup bij afsluiten
    """
    
    # ====================================================================
    # FIRMWARE CONSTANTS - NIET CONFIGUREERBAAR
    # ====================================================================
    DEFAULT_EPISODE_STEPS = 2000        # Default episode length
    MAX_UPDATES_PER_EPISODE = 200       # Max GPU updates per episode
    LGBM_CHECK_INTERVAL = 50            # Check LightGBM training elke N episodes
    STATS_WINDOW = 10                   # Running average window (episodes)
    STATS_WINDOW_FINAL = 20             # Final stats window (episodes)
    LOG_BAR_WIDTH = 70                  # Log separator width
    GC_INTERVAL = 50                    # Garbage collection interval (episodes)
    WARMUP_LOG_INTERVAL = 1000          # Log warmup progress elke N steps
    
    def __init__(self, config: BabyClaudeConfig, logger: logging.Logger):
        """
        Initialize Baby Claude Trainer.
        
        Args:
            config: Baby Claude configuration
            logger: Logger instance
        """
        self.config = config
        self.log = logger
        self.device = config.device
        
        # Training state
        self.episode = 0
        self.total_steps = 0
        self.start_time = time.time()
        
        # Statistics
        self.episode_rewards = []
        self.episode_pnls = []
        self.best_reward = -float('inf')
        
        # Components
        self.watchdog = Watchdog(timeout=config.watchdog_timeout, logger=logger)
        self.saver = AtomicSaver(logger)
        
        # Trade Logger voor LightGBM training data
        self.trade_logger = TradeLogger(
            log_dir=str(Path(config.data_dir) / "trade_logs"),
            logger=logger
        )
        self.log.info("  + TradeLogger ENABLED (verzamelt data voor LightGBM)")
        
        # GPU Optimalisatie
        if torch.cuda.is_available():
            # Optimaliseer CUDA voor vaste input sizes
            if getattr(config, 'cudnn_benchmark', True):
                torch.backends.cudnn.benchmark = True
                self.log.info("  + CUDNN Benchmark ENABLED (snellere training)")
            
            # Log GPU info
            gpu_name = torch.cuda.get_device_name(0)
            gpu_mem = torch.cuda.get_device_properties(0).total_memory / 1024**3
            self.log.info(f"  + GPU: {gpu_name} ({gpu_mem:.1f} GB)")
        
        # Multi-processing
        self.executor: Optional[ProcessPoolExecutor] = None
        self._setup_multiprocessing()
        
        self.log.info("=" * self.LOG_BAR_WIDTH)
        self.log.info(f"🍼 BABY CLAUDE V{config.version} TRAINER")
        self.log.info(f"   Device: {self.device}")
        self.log.info(f"   LSTM: {'Enabled' if config.use_lstm else 'Disabled'}")
        self.log.info(f"   Multi-processing: {'Enabled' if config.use_multiprocessing else 'Disabled'}")
        self.log.info("=" * self.LOG_BAR_WIDTH)
    
    def _setup_multiprocessing(self):
        """Setup multi-processing pool"""
        if self.config.use_multiprocessing:
            try:
                import multiprocessing as mp
                mp.set_start_method('spawn', force=True)
                
                self.executor = ProcessPoolExecutor(
                    max_workers=self.config.num_workers,
                    mp_context=mp.get_context('spawn')
                )
                self.log.info(f"✅ Multi-processing pool: {self.config.num_workers} workers")
            except Exception as e:
                self.log.warning(f"Multi-processing setup failed: {e}")
                self.executor = None
                self.config.use_multiprocessing = False
    
    def collect_episode_data(self, agent: SACAgentLSTM, env: TradingEnvironment,
                            episode_steps: int = None, use_r2d2: bool = False) -> dict:
        """
        Collect episode data for training.
        
        Args:
            agent: SAC agent
            env: Trading environment
            episode_steps: Max steps per episode (default: FIRMWARE CONSTANT)
            use_r2d2: Use R2D2 hidden state tracking
            
        Returns:
            dict: Episode data met transitions
        """
        if episode_steps is None:
            episode_steps = self.DEFAULT_EPISODE_STEPS
        
        # Reset environment (met curriculum support)
        if hasattr(env, 'curriculum_enabled') and env.curriculum_enabled:
            obs, info = env.reset_with_curriculum()
        else:
            obs, info = env.reset()
            
        episode_data = {
            'obs': [], 'actions': [], 'rewards': [],
            'next_obs': [], 'dones': [], 'infos': [],
            'hidden_h': [], 'hidden_c': []  # R2D2: hidden states
        }
        
        total_reward = 0.0
        steps = 0
        
        # Reset LSTM state
        if self.config.use_lstm:
            agent.reset_lstm_states()
        
        while steps < episode_steps:
            # Get action mask from environment
            action_mask = env.get_action_mask()
            
            # Select action
            if self.total_steps < self.config.warmup_steps:
                # Warmup: random exploration
                action = np.random.uniform(-1, 1, size=(self.config.action_dim,))
                hidden_h = np.zeros((self.config.lstm_num_layers, self.config.lstm_hidden_size))
                hidden_c = np.zeros((self.config.lstm_num_layers, self.config.lstm_hidden_size))
                
                # Log warmup progress
                if self.total_steps % self.WARMUP_LOG_INTERVAL == 0:
                    self.log.info(f"🎲 WARMUP: {self.total_steps}/{self.config.warmup_steps} random steps")
            elif use_r2d2 and self.config.store_hidden_states:
                # R2D2 mode: action + hidden state
                action, hidden_h, hidden_c = agent.select_action_with_hidden(obs, action_mask=action_mask)
            else:
                # Normal mode: action only
                action = agent.select_action(obs, action_mask=action_mask)
                hidden_h = None
                hidden_c = None
            
            # Step environment
            next_obs, reward, terminated, truncated, info = env.step(action)
            done = terminated or truncated
            
            # Store transition
            episode_data['obs'].append(obs)
            episode_data['actions'].append(action)
            episode_data['rewards'].append(reward)
            episode_data['next_obs'].append(next_obs)
            episode_data['dones'].append(float(done))
            episode_data['infos'].append(info)
            
            # R2D2: Store hidden states
            if hidden_h is not None:
                episode_data['hidden_h'].append(hidden_h)
                episode_data['hidden_c'].append(hidden_c)
            
            obs = next_obs
            total_reward += reward
            steps += 1
            self.total_steps += 1
            
            if done:
                break
        
        # Convert to numpy arrays
        for key in ['obs', 'actions', 'rewards', 'next_obs', 'dones']:
            episode_data[key] = np.array(episode_data[key])
        
        # R2D2 hidden states
        if episode_data['hidden_h']:
            episode_data['hidden_h'] = np.array(episode_data['hidden_h'])
            episode_data['hidden_c'] = np.array(episode_data['hidden_c'])
        
        episode_data['total_reward'] = total_reward
        episode_data['steps'] = steps
        episode_data['final_info'] = info
        
        return episode_data
    
    def train_step(self, agent: SACAgentLSTM, buffer, use_r2d2: bool = False,
                  batch: Optional[dict] = None) -> Optional[dict]:
        """
        Perform training step.
        
        Args:
            agent: SAC agent
            buffer: Replay buffer
            use_r2d2: Use R2D2 burn-in
            batch: Optional pre-sampled batch
            
        Returns:
            dict: Update info, or None if no update
        """
        if batch is None:
            if use_r2d2 and isinstance(buffer, R2D2ReplayBuffer):
                # R2D2: Sample met burn-in
                batch = buffer.sample_sequences_with_burnin(self.config.batch_size, self.device)
            elif self.config.use_lstm:
                batch = buffer.sample_sequence_batch(self.config.batch_size, self.device)
            else:
                batch = buffer.sample(self.config.batch_size, self.device)
            
            if batch is None:
                return None
        
        # Update agent
        if use_r2d2 and 'burn_in_obs' in batch:
            update_info = agent.update_with_burnin(batch)
        else:
            update_info = agent.update(batch)
        
        if update_info:
            agent.total_steps = self.total_steps
        
        return update_info
    
    def run_episode(self, agent: SACAgentLSTM, env: TradingEnvironment,
                   buffer, use_r2d2: bool = False, use_her: bool = False) -> Tuple[float, float, dict]:
        """
        Run one training episode.
        
        Args:
            agent: SAC agent
            env: Trading environment
            buffer: Replay buffer
            use_r2d2: Use R2D2
            use_her: Use HER
            
        Returns:
            tuple: (total_reward, pnl, final_info)
        """
        self.episode += 1
        
        # Collect episode data
        self.log.info(f"📊 Episode {self.episode} starting...")
        
        episode_data = self.collect_episode_data(agent, env, use_r2d2=use_r2d2)
        
        # Store in buffer (HER > R2D2 > Sequence > Basic)
        if use_her and isinstance(buffer, HERReplayBuffer):
            # HER: Store met trading info voor hindsight relabeling
            for i in range(len(episode_data['obs'])):
                info = episode_data['infos'][i]
                buffer.add(
                    episode_data['obs'][i],
                    episode_data['actions'][i],
                    episode_data['rewards'][i],
                    episode_data['next_obs'][i],
                    episode_data['dones'][i],
                    entry_price=info.get('entry_price', 0.0),
                    exit_price=info.get('exit_price', info.get('price', 0.0)),
                    direction=info.get('direction', 0.0),
                    pnl=info.get('realized_trade_pnl', info.get('unrealized_pnl', 0.0))
                )
        elif use_r2d2 and isinstance(buffer, R2D2ReplayBuffer):
            # R2D2: Store met hidden states
            buffer.mark_episode_start()
            has_hidden = len(episode_data.get('hidden_h', [])) > 0
            
            for i in range(len(episode_data['obs'])):
                buffer.add(
                    episode_data['obs'][i],
                    episode_data['next_obs'][i],
                    episode_data['actions'][i],
                    episode_data['rewards'][i],
                    episode_data['dones'][i],
                    hidden_h=episode_data['hidden_h'][i] if has_hidden else None,
                    hidden_c=episode_data['hidden_c'][i] if has_hidden else None
                )
        elif self.config.use_lstm and len(episode_data['obs']) >= self.config.lstm_sequence_length:
            # Store as sequences for LSTM
            seq_len = self.config.lstm_sequence_length
            num_sequences = len(episode_data['obs']) // seq_len
            
            for i in range(num_sequences):
                start_idx = i * seq_len
                end_idx = start_idx + seq_len
                
                sequence = {
                    'obs': episode_data['obs'][start_idx:end_idx],
                    'actions': episode_data['actions'][start_idx:end_idx],
                    'rewards': episode_data['rewards'][start_idx:end_idx],
                    'next_obs': episode_data['next_obs'][start_idx:end_idx],
                    'dones': episode_data['dones'][start_idx:end_idx]
                }
                
                buffer.add_sequence(sequence)
        else:
            # Store individual transitions
            for i in range(len(episode_data['obs'])):
                buffer.add(
                    episode_data['obs'][i],
                    episode_data['next_obs'][i],
                    episode_data['actions'][i],
                    episode_data['rewards'][i],
                    episode_data['dones'][i]
                )
        
        # Train on collected data
        updates_per_step = getattr(self.config, 'updates_per_step', 4)
        gradient_steps = getattr(self.config, 'gradient_steps', 1)
        
        # Reasonable amount of updates (max from firmware constant)
        num_updates = min(self.MAX_UPDATES_PER_EPISODE, len(episode_data['obs']) // 10)
        update_infos = []
        
        self.log.debug(f"Running {num_updates} GPU updates...")
        
        for i in range(num_updates):
            for _ in range(gradient_steps):
                update_info = self.train_step(agent, buffer, use_r2d2=use_r2d2)
                if update_info:
                    update_infos.append(update_info)
        
        # Calculate episode statistics
        total_reward = episode_data['total_reward']
        final_info = episode_data['final_info']
        pnl = final_info.get('pnl', 0.0)
        trades = final_info.get('trades', 0)
        
        self.episode_rewards.append(total_reward)
        self.episode_pnls.append(pnl)
        
        # Logging
        if update_infos:
            last_update = update_infos[-1]
            self.log.info(
                f"Ep {self.episode:4d} | "
                f"Reward: {total_reward:8.3f} | "
                f"PnL: ${pnl:8.2f} | "
                f"Trades: {trades:3d} | "
                f"Alpha: {last_update.get('alpha', 0):.4f} | "
                f"Q: {last_update.get('q_value', 0):8.3f}"
            )
        
        return total_reward, pnl, final_info
    
    def save_checkpoint(self, agent: SACAgentLSTM, buffer: SequenceReplayBuffer,
                       is_best: bool = False):
        """
        Save checkpoint.
        
        Args:
            agent: SAC agent
            buffer: Replay buffer
            is_best: Is this the best model so far?
        """
        # Save agent
        if is_best:
            filename = "baby_claude_best.pth"
        else:
            filename = f"baby_claude_step_{self.total_steps}.pth"
        
        checkpoint_path = Path(self.config.checkpoints_dir) / filename
        agent.save(str(checkpoint_path))
        
        # Save training state
        state = {
            'episode': self.episode,
            'total_steps': self.total_steps,
            'episode_rewards': self.episode_rewards,
            'episode_pnls': self.episode_pnls,
            'best_reward': self.best_reward,
            'buffer_stats': buffer.get_stats(),
            'timestamp': time.time()
        }
        
        state_path = Path(self.config.data_dir) / "training_state.json"
        self.saver.save_json(state, state_path)
        
        if is_best:
            self.log.info(f"🏆 NEW BEST! Saved: {filename}")
    
    def train(self, env: TradingEnvironment, signal_handler: Optional[SignalHandler] = None,
               resume_from: Optional[str] = None):
        """
        Main training loop.
        
        PLC MODE: Alleen orchestreren - GEEN logica!
        
        Args:
            env: Trading environment
            signal_handler: Optional signal handler voor graceful shutdown
            resume_from: Optional checkpoint path om door te trainen
            
        Returns:
            tuple: (agent, episode_rewards, episode_pnls)
        """
        # Initialize agent
        agent = SACAgentLSTM(self.config, self.log)
        
        # Resume from checkpoint if provided
        if resume_from:
            self.log.info(f"📂 Resuming from checkpoint: {resume_from}")
            agent.load(resume_from)
            self.total_steps = agent.total_steps
            self.log.info(f"   Resumed at step {self.total_steps:,}")
        
        # Initialize buffer (HER > R2D2 > standaard)
        use_r2d2 = getattr(self.config, 'use_r2d2_burnin', False)
        use_her = getattr(self.config, 'use_her', False)
        
        if use_her:
            self.log.info("🔄 HER (Hindsight Experience Replay) ENABLED")
            her_ratio = getattr(self.config, 'her_ratio', 0.5)
            buffer = HERReplayBuffer(
                self.config, self.log,
                her_ratio=her_ratio,
                future_k=getattr(self.config, 'her_n_sampled_goal', 4)
            )
        elif use_r2d2:
            self.log.info("🔥 R2D2 BURN-IN MODE ENABLED")
            buffer = R2D2ReplayBuffer(
                self.config, self.log,
                burn_in_length=getattr(self.config, 'r2d2_burn_in_length', 20),
                sequence_length=getattr(self.config, 'r2d2_sequence_length', 40),
                overlap=getattr(self.config, 'r2d2_overlap', 20)
            )
        else:
            buffer = SequenceReplayBuffer(self.config, self.log)
        
        if signal_handler:
            signal_handler.register_agent(agent)
        
        # Start watchdog
        self.watchdog.start()
        
        try:
            # Training loop
            while self.total_steps < self.config.total_timesteps:
                if signal_handler and signal_handler.should_stop:
                    self.log.warning("Signal received, stopping training...")
                    break
                
                # Run episode
                reward, pnl, info = self.run_episode(agent, env, buffer, use_r2d2=use_r2d2, use_her=use_her)
                
                # Update best reward
                if reward > self.best_reward:
                    self.best_reward = reward
                    self.save_checkpoint(agent, buffer, is_best=True)
                
                # Periodic saves
                if self.episode % self.config.save_interval == 0:
                    self.save_checkpoint(agent, buffer)
                
                # Periodic LightGBM training check
                if self.episode % self.LGBM_CHECK_INTERVAL == 0:
                    if hasattr(env, 'maybe_train_lgbm'):
                        env.maybe_train_lgbm()
                
                # Log progress
                if self.episode % self.config.log_interval == 0:
                    elapsed = time.time() - self.start_time
                    steps_per_sec = self.total_steps / max(elapsed, 1)
                    
                    avg_reward = np.mean(self.episode_rewards[-self.STATS_WINDOW:]) if len(self.episode_rewards) >= self.STATS_WINDOW else reward
                    avg_pnl = np.mean(self.episode_pnls[-self.STATS_WINDOW:]) if len(self.episode_pnls) >= self.STATS_WINDOW else pnl
                    
                    self.log.info("=" * 60)
                    self.log.info(f"📈 TRAINING PROGRESS")
                    self.log.info(f"   Steps: {self.total_steps:,} / {self.config.total_timesteps:,}")
                    self.log.info(f"   Speed: {steps_per_sec:.1f} steps/sec")
                    self.log.info(f"   Avg Reward ({self.STATS_WINDOW}): {avg_reward:.4f}")
                    self.log.info(f"   Avg PnL ({self.STATS_WINDOW}): ${avg_pnl:.2f}")
                    self.log.info(f"   Best Reward: {self.best_reward:.4f}")
                    
                    # GPU Monitoring
                    if torch.cuda.is_available():
                        gpu_mem_used = torch.cuda.memory_allocated() / 1024**3
                        gpu_mem_total = torch.cuda.get_device_properties(0).total_memory / 1024**3
                        self.log.info(f"   🎮 GPU Memory: {gpu_mem_used:.2f}/{gpu_mem_total:.1f} GB ({gpu_mem_used/gpu_mem_total*100:.0f}%)")
                    
                    self.log.info("=" * 60)
                    
                    # Log environment stats
                    if 'hindsight_stats' in info:
                        hs = info['hindsight_stats']
                        self.log.info(
                            f"🔮 Hindsight: "
                            f"Shadow: {hs.get('shadow_accuracy', 0):.0%} | "
                            f"Timing: {hs.get('hindsight_good_timing', 0):.0%} | "
                            f"Ghost: {hs.get('ghost_win_rate', 0):.0%}"
                        )
                    
                    if 'streak' in info:
                        self.log.info(f"🔥 Streak: {info.get('streak', 0)} | Best: {info.get('best_streak', 0)}")
                    
                    # Log buffer stats
                    buffer_stats = buffer.get_stats()
                    seq_count = buffer_stats.get('sequences_stored', buffer_stats.get('episodes_stored', 'N/A'))
                    self.log.info(
                        f"🧠 Buffer: {buffer_stats['size']:,}/{buffer_stats['capacity']:,} "
                        f"({buffer_stats['utilization']:.1%}) | "
                        f"Sequences: {seq_count}"
                    )
                    
                    # Log HER stats if active
                    if use_her and isinstance(buffer, HERReplayBuffer):
                        her_samples = buffer_stats.get('her_samples', 0)
                        positive_relabels = buffer_stats.get('positive_relabels', 0)
                        relabel_rate = buffer_stats.get('relabel_rate', 0)
                        self.log.info(
                            f"🔄 HER: {her_samples:,} samples | "
                            f"Positive relabels: {positive_relabels:,} ({relabel_rate:.1%})"
                        )
                    
                    # Log LightGBM stats
                    if hasattr(env, 'lgbm_filter') and env.lgbm_filter is not None:
                        lgbm_total = env.lgbm_approved_trades + env.lgbm_blocked_trades
                        if lgbm_total > 0:
                            self.log.info(
                                f"🎯 LightGBM: {'ACTIVE' if env.lgbm_filter.is_trained else 'COLLECTING'} | "
                                f"Approved: {env.lgbm_approved_trades} | "
                                f"Blocked: {env.lgbm_blocked_trades} ({env.lgbm_blocked_trades/lgbm_total:.0%})"
                            )
                        else:
                            trade_stats = env.trade_logger.get_statistics()
                            self.log.info(
                                f"🎯 LightGBM: COLLECTING | "
                                f"Trades: {trade_stats['total_trades']}/{env.lgbm_min_trades}"
                            )
                
                # Garbage collection
                if self.episode % self.GC_INTERVAL == 0:
                    gc.collect()
                    if torch.cuda.is_available():
                        torch.cuda.empty_cache()
        
        except KeyboardInterrupt:
            self.log.warning("Training interrupted by user!")
        
        except Exception as e:
            self.log.error(f"Training error: {e}", exc_info=True)
        
        finally:
            # Cleanup
            self.watchdog.stop()
            
            # Save final checkpoint
            self.save_checkpoint(agent, buffer)
            
            # Cleanup buffer
            buffer.cleanup()
            
            # Close environment
            env.close()
            
            # Shutdown executor
            if self.executor:
                self.executor.shutdown(wait=True)
            
            self.log.info("✅ Training complete!")
            
            # Final summary
            elapsed = time.time() - self.start_time
            self.log.info("=" * self.LOG_BAR_WIDTH)
            self.log.info("🎉 FINAL TRAINING SUMMARY")
            self.log.info("=" * self.LOG_BAR_WIDTH)
            self.log.info(f"Total Episodes: {self.episode}")
            self.log.info(f"Total Steps: {self.total_steps:,}")
            self.log.info(f"Training Time: {elapsed:.1f} seconds")
            self.log.info(f"Best Reward: {self.best_reward:.4f}")
            
            if self.episode_rewards:
                final_avg_reward = np.mean(self.episode_rewards[-self.STATS_WINDOW_FINAL:])
                final_avg_pnl = np.mean(self.episode_pnls[-self.STATS_WINDOW_FINAL:])
                self.log.info(f"Final Avg Reward ({self.STATS_WINDOW_FINAL}): {final_avg_reward:.4f}")
                self.log.info(f"Final Avg PnL ({self.STATS_WINDOW_FINAL}): ${final_avg_pnl:.2f}")
            
            self.log.info("=" * self.LOG_BAR_WIDTH)
            self.log.info("🇹🇭 Voor de 81 kinderen in Thailand!")
            self.log.info("🍼 Baby Claude is opgegroeid!")
            self.log.info("=" * self.LOG_BAR_WIDTH)
        
        return agent, self.episode_rewards, self.episode_pnls
"""
BABY CLAUDE V9BC - CORE UTILITIES
Logging, signal handling, atomic saves, watchdog
Refactored volgens MASTERPLAN - FASE 1 Support Laag

GEEN ADVANCED COMPONENTEN HIER! Die gaan naar advanced/
"""

import sys
import time
import json
import logging
import threading
import signal
from pathlib import Path
from typing import Optional, Any, Dict, List
from dataclasses import is_dataclass
from contextlib import contextmanager
import numpy as np
import torch


class EnhancedJSONEncoder(json.JSONEncoder):
    """JSON encoder die numpy arrays en dataclasses ondersteunt"""
    def default(self, obj):
        if is_dataclass(obj) and not isinstance(obj, type):
            return obj.__dict__
        if isinstance(obj, np.ndarray):
            return obj.tolist()
        if isinstance(obj, (np.float32, np.float64)):
            return float(obj)
        if isinstance(obj, (np.int32, np.int64)):
            return int(obj)
        if isinstance(obj, Path):
            return str(obj)
        if hasattr(obj, 'to_dict'):
            return obj.to_dict()
        return super().default(obj)


def setup_logging(config) -> logging.Logger:
    """Setup logging met console en file output"""
    logger = logging.getLogger("BABY_CLAUDE")
    logger.handlers = []
    
    log_level = getattr(logging, config.log_level.upper())
    logger.setLevel(log_level)
    
    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    
    # Console handler
    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(formatter)
    console.setLevel(log_level)
    logger.addHandler(console)
    
    # File handler
    log_dir = Path(config.logs_dir)
    log_dir.mkdir(parents=True, exist_ok=True)
    
    log_file = log_dir / f"baby_claude_{time.strftime('%Y%m%d_%H%M%S')}.log"
    file_handler = logging.FileHandler(log_file, encoding='utf-8')
    file_handler.setFormatter(formatter)
    file_handler.setLevel(log_level)
    logger.addHandler(file_handler)
    
    logger.info("=" * 70)
    logger.info(f"🍼 BABY CLAUDE v{config.version} - STARTING")
    logger.info(f"   Log file: {log_file}")
    logger.info("=" * 70)
    
    return logger


class SignalHandler:
    """Handle signals (SIGINT, SIGTERM) voor graceful shutdown"""
    _instance: Optional['SignalHandler'] = None
    
    def __init__(self, logger: logging.Logger):
        self.logger = logger
        self.agent: Optional[Any] = None
        self.shutdown_requested = False
        self._lock = threading.Lock()
        SignalHandler._instance = self
    
    def register_agent(self, agent: Any) -> None:
        """Register agent voor graceful save"""
        with self._lock:
            self.agent = agent
    
    def setup_handlers(self) -> None:
        """Setup signal handlers"""
        signal.signal(signal.SIGTERM, self._handle_signal)
        signal.signal(signal.SIGINT, self._handle_signal)
        self.logger.info("✅ Signal handlers registered")
    
    def _handle_signal(self, signum: int, frame: Any) -> None:
        """Handle received signal"""
        signal_name = signal.Signals(signum).name
        self.logger.warning(f"Signal {signal_name} received! Saving state...")
        
        with self._lock:
            if self.shutdown_requested:
                sys.exit(1)
            
            self.shutdown_requested = True
            
            if self.agent is not None:
                try:
                    if hasattr(self.agent, 'save'):
                        self.agent.save(f"baby_claude_signal_{signal_name}.pth")
                        self.logger.info("✅ Agent saved successfully!")
                    else:
                        self.logger.warning("Agent has no save method")
                except Exception as e:
                    self.logger.error(f"Could not save agent: {e}")
        
        sys.exit(0)
    
    @property
    def should_stop(self) -> bool:
        """Check if shutdown requested"""
        return self.shutdown_requested
    
    @classmethod
    def get_instance(cls) -> Optional['SignalHandler']:
        """Get singleton instance"""
        return cls._instance


class Watchdog:
    """Watchdog timer om frozen training te detecteren"""
    def __init__(self, timeout: int = 60, logger: Optional[logging.Logger] = None):
        self.timeout = timeout
        self.logger = logger
        self.last_heartbeat = time.time()
        self.running = False
        self.thread: Optional[threading.Thread] = None
    
    def heartbeat(self) -> None:
        """Update heartbeat timestamp"""
        self.last_heartbeat = time.time()
    
    def start(self) -> None:
        """Start watchdog thread"""
        self.running = True
        self.thread = threading.Thread(target=self._monitor, daemon=True)
        self.thread.start()
        
        if self.logger:
            self.logger.info(f"🕰️ Watchdog started (timeout: {self.timeout}s)")
    
    def stop(self) -> None:
        """Stop watchdog"""
        self.running = False
        if self.thread:
            self.thread.join(timeout=2.0)
        
        if self.logger:
            self.logger.info("Watchdog stopped")
    
    def _monitor(self) -> None:
        """Monitor heartbeat"""
        while self.running:
            time.sleep(5)
            
            elapsed = time.time() - self.last_heartbeat
            if elapsed > self.timeout:
                if self.logger:
                    self.logger.error(f"🚨 WATCHDOG: No heartbeat for {elapsed:.0f}s! Possible freeze.")
                
                try:
                    import traceback
                    stack = traceback.format_stack()
                    if self.logger:
                        self.logger.error("Stack trace:\n" + "\n".join(stack[-10:]))
                except:
                    pass
                
                break


class AtomicSaver:
    """Atomic save operations om corrupte files te voorkomen"""
    def __init__(self, logger: logging.Logger):
        self._lock = threading.Lock()
        self.logger = logger
    
    def save_json(self, data: Any, filepath: Path) -> None:
        """Save JSON data atomically"""
        with self._lock:
            try:
                temp_path = filepath.with_suffix(filepath.suffix + '.tmp')
                
                with open(temp_path, 'w', encoding='utf-8') as f:
                    json.dump(data, f, cls=EnhancedJSONEncoder, indent=2)
                
                temp_path.replace(filepath)
                self.logger.debug(f"JSON saved: {filepath}")
                
            except Exception as e:
                self.logger.error(f"JSON save failed: {e}")
    
    def save_checkpoint(self, state_dict: dict, filepath: Path) -> None:
        """Save PyTorch checkpoint atomically"""
        with self._lock:
            try:
                temp_path = filepath.with_suffix(filepath.suffix + '.tmp')
                
                torch.save(state_dict, temp_path)
                temp_path.replace(filepath)
                
                self.logger.info(f"💾 Checkpoint saved: {filepath}")
                
            except Exception as e:
                self.logger.error(f"Checkpoint save failed: {e}")


def memory_cleanup() -> None:
    """Cleanup memory"""
    import gc
    gc.collect()
    
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
        torch.cuda.synchronize()


def calculate_gradient_norm(model: torch.nn.Module) -> float:
    """Calculate gradient norm voor monitoring"""
    total_norm = 0.0
    for p in model.parameters():
        if p.grad is not None:
            param_norm = p.grad.data.norm(2)
            total_norm += param_norm.item() ** 2
    return total_norm ** 0.5


@contextmanager
def atomic_operation(lock: threading.Lock, timeout: float = 5.0, logger: Optional[logging.Logger] = None):
    """Context manager voor atomaire operaties (voorkomt race conditions)"""
    acquired = lock.acquire(timeout=timeout)
    if not acquired:
        error_msg = f"Could not acquire lock within {timeout}s - possible deadlock!"
        if logger:
            logger.error(f"🔒 {error_msg}")
        raise TimeoutError(error_msg)
    
    try:
        if logger:
            logger.debug("🔐 Lock acquired")
        yield
    finally:
        lock.release()
        if logger:
            logger.debug("🔓 Lock released")

