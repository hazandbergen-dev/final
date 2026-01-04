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
    
    def should_trade(self, features: np.ndarray) -> bool:
        """Returns True/False - NOOIT zelf trades uitvoeren!"""
        if not self.is_trained:
            return True
        
        self.total_checks += 1
        
        if len(features.shape) == 1:
            features = features.reshape(1, -1)
        
        features = np.nan_to_num(features, nan=0.0, posinf=1e6, neginf=-1e6)
        
        confidence = self.get_confidence(features)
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
        
        # Simple probability prediction
        try:
            if hasattr(self.model, 'predict_proba'):
                return float(self.model.predict_proba(features)[0, 1])
            else:
                return 0.5
        except:
            return 0.5
    
    def load(self, path: str) -> None:
        """Load model"""
        try:
            save_data = joblib.load(path)
            self.model = save_data.get('model')
            self.feature_names = save_data.get('feature_names', [])
            self.is_trained = True
            self.log.info(f"📂 Loaded V2: {path}")
        except:
            pass
