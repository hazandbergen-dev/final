"""
BABY CLAUDE V9BC - MARKET REGIME DETECTION
HMM voor markt regime detectie
Refactored volgens MASTERPLAN - FASE 3 AI Laag
"""

import numpy as np
from typing import Tuple, Optional

try:
    from hmmlearn.hmm import GaussianHMM
    HMM_AVAILABLE = True
except ImportError:
    HMM_AVAILABLE = False


class MarketRegimeDetector:
    """
    Hidden Markov Model voor markt regime detectie
    
    Detecteert automatisch:
    - Regime 0: Lage volatiliteit (Bull)
    - Regime 1: Hoge volatiliteit (Bear)
    - Regime 2: (optioneel) Sideways
    """
    
    def __init__(self, n_components: int = 2, covariance_type: str = "full", n_iter: int = 1000):
        if not HMM_AVAILABLE:
            raise ImportError("hmmlearn required: pip install hmmlearn")
        
        self.n_components = n_components
        self.model = GaussianHMM(
            n_components=n_components,
            covariance_type=covariance_type,
            n_iter=n_iter,
            random_state=42
        )
        self.state_map = None
        self.is_fitted = False
    
    def fit(self, returns: np.ndarray) -> 'MarketRegimeDetector':
        """Train HMM op historische returns"""
        if returns.ndim == 1:
            returns = returns.reshape(-1, 1)
        
        returns = np.nan_to_num(returns, nan=0.0, posinf=0.0, neginf=0.0)
        self.model.fit(returns)
        
        # Sorteer states op volatiliteit (0 = laagste)
        variances = []
        for i in range(self.n_components):
            if self.model.covariance_type == "full":
                variances.append(np.diag(self.model.covars_[i])[0])
            elif self.model.covariance_type == "diag":
                variances.append(self.model.covars_[i][0])
            else:
                variances.append(self.model.covars_[i])
        
        self.state_map = np.argsort(variances)
        self.is_fitted = True
        return self
    
    def predict_regime(self, recent_data: np.ndarray) -> Tuple[int, np.ndarray]:
        """
        Voorspel huidig regime
        
        Args:
            recent_data: Recent returns window
        
        Returns:
            (regime_id, probabilities)
        """
        if not self.is_fitted:
            raise ValueError("Model moet eerst gefit worden")
        
        if recent_data.ndim == 1:
            recent_data = recent_data.reshape(-1, 1)
        
        recent_data = np.nan_to_num(recent_data, nan=0.0, posinf=0.0, neginf=0.0)
        
        hidden_states = self.model.predict(recent_data)
        raw_state = hidden_states[-1]
        mapped_state = np.where(self.state_map == raw_state)[0][0]
        
        posteriors = self.model.predict_proba(recent_data)[-1]
        mapped_posteriors = posteriors[self.state_map]
        
        return int(mapped_state), mapped_posteriors
    
    def get_regime_name(self, regime_id: int) -> str:
        """Get regime naam"""
        names = {0: "LOW_VOLATILITY", 1: "HIGH_VOLATILITY", 2: "SIDEWAYS"}
        return names.get(regime_id, f"REGIME_{regime_id}")