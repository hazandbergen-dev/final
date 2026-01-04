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