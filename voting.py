"""
BABY CLAUDE V9BC - VOTING AGENTS
Ensemble methods voor robust decisions
Refactored volgens MASTERPLAN - FASE 3 AI Laag
"""

import numpy as np
from typing import List, Tuple


class VotingAgent:
    """
    Ensemble agent - Combineert meerdere models via voting
    
    REGEL: Returns alleen True/False, NOOIT zelf trades uitvoeren!
    """
    
    def __init__(self, agents: list, voting: str = 'soft', weights: list = None):
        """
        Args:
            agents: Lijst van agent models
            voting: 'soft' (weighted average) of 'hard' (majority vote)
            weights: Optional gewichten per agent
        """
        self.agents = agents
        self.voting = voting
        self.weights = weights or [1.0] * len(agents)
        total = sum(self.weights)
        self.weights = [w / total for w in self.weights]
    
    def predict(self, observation: np.ndarray, deterministic: bool = True) -> Tuple[np.ndarray, None]:
        """
        Predict action via voting
        
        Returns: (action, None) - None voor compatibiliteit
        """
        if self.voting == 'hard':
            return self._hard_vote(observation, deterministic)
        else:
            return self._soft_vote(observation, deterministic)
    
    def _hard_vote(self, observation: np.ndarray, deterministic: bool) -> Tuple[np.ndarray, None]:
        """Majority voting"""
        votes = []
        for agent in self.agents:
            action, _ = agent.predict(observation, deterministic=deterministic)
            votes.append(action)
        
        votes = np.array(votes).flatten()
        counts = np.bincount(votes.astype(int))
        return np.array([np.argmax(counts)]), None
    
    def _soft_vote(self, observation: np.ndarray, deterministic: bool) -> Tuple[np.ndarray, None]:
        """Weighted average voting"""
        weighted_action = None
        for i, agent in enumerate(self.agents):
            action, _ = agent.predict(observation, deterministic=deterministic)
            if weighted_action is None:
                weighted_action = action * self.weights[i]
            else:
                weighted_action += action * self.weights[i]
        
        return weighted_action, None
    
    def update_weights(self, new_weights: list) -> None:
        """Update voting weights"""
        total = sum(new_weights)
        self.weights = [w / total for w in new_weights]


class RegimeSwitchingEnsemble:
    """
    Ensemble dat wisselt op basis van markt regime
    
    Voorbeeld: Bull agent voor trending up, Bear agent voor trending down
    """
    
    def __init__(self, agents: dict, regime_detector):
        """
        Args:
            agents: Dict {regime_name: agent}
            regime_detector: MarketRegimeDetector instance
        """
        self.agents = agents
        self.detector = regime_detector
        self.current_regime = None
    
    def predict(self, observation: np.ndarray, recent_returns: np.ndarray,
                deterministic: bool = True) -> Tuple[np.ndarray, None]:
        """
        Predict met regime switching
        
        Args:
            observation: State observation
            recent_returns: Recent price returns voor regime detection
            deterministic: Deterministic action selection
        
        Returns: (action, None)
        """
        # Detect regime
        regime_id, probs = self.detector.predict_regime(recent_returns)
        regime_name = self.detector.get_regime_name(regime_id)
        self.current_regime = regime_name
        
        # Select agent
        if regime_name in self.agents:
            agent = self.agents[regime_name]
        else:
            # Fallback to first agent
            agent = list(self.agents.values())[0]
        
        return agent.predict(observation, deterministic=deterministic)