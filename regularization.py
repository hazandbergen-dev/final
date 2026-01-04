"""
BABY CLAUDE V9BC - REGULARIZATION TECHNIQUES
EWC, Adaptive LR, Differential Sharpe Ratio
Refactored volgens MASTERPLAN - FASE 3 AI Laag
"""

import torch
import torch.nn as nn
import numpy as np
from typing import Dict, Optional


class EWC:
    """
    Elastic Weight Consolidation - Voorkomt catastrophic forgetting
    
    Gebruik:
        ewc = EWC(model)
        ewc.register_task(dataloader)  # Na task A
        loss = rl_loss + ewc.penalty(model) * lambda_ewc
    """
    
    def __init__(self, model: nn.Module, lambda_ewc: float = 1000.0):
        self.model = model
        self.lambda_ewc = lambda_ewc
        self.fisher_matrix: dict = {}
        self.optimal_params: dict = {}
    
    def register_task(self, fisher_dict: dict = None):
        """Registreer huidige taak"""
        for n, p in self.model.named_parameters():
            self.optimal_params[n] = p.data.clone()
        
        if fisher_dict is not None:
            self.fisher_matrix = fisher_dict
        else:
            for n, p in self.model.named_parameters():
                self.fisher_matrix[n] = torch.ones_like(p)
    
    def penalty(self, model: nn.Module = None) -> torch.Tensor:
        """Bereken EWC penalty"""
        if model is None:
            model = self.model
        
        if not self.fisher_matrix:
            return torch.tensor(0.0)
        
        loss = 0.0
        for n, p in model.named_parameters():
            if n in self.fisher_matrix:
                fisher = self.fisher_matrix[n]
                optimal = self.optimal_params[n]
                loss += (fisher * (p - optimal).pow(2)).sum()
        
        return self.lambda_ewc * loss


class AdaptiveLRScheduler:
    """
    Adaptive Learning Rate Scheduler
    Past LR aan op basis van performance
    """
    
    def __init__(self, optimizer, initial_lr: float = 3e-4,
                 min_lr: float = 1e-6, max_lr: float = 1e-3,
                 patience: int = 5, factor: float = 0.5):
        self.optimizer = optimizer
        self.current_lr = initial_lr
        self.min_lr = min_lr
        self.max_lr = max_lr
        self.patience = patience
        self.factor = factor
        self.best_metric = float('-inf')
        self.steps_without_improvement = 0
        self.history: list = []
    
    def step(self, metric: float) -> float:
        """Update LR op basis van metric"""
        self.history.append(metric)
        
        if metric > self.best_metric:
            self.best_metric = metric
            self.steps_without_improvement = 0
        else:
            self.steps_without_improvement += 1
        
        if self.steps_without_improvement >= self.patience:
            self._reduce_lr()
            self.steps_without_improvement = 0
        
        if len(self.history) >= 10:
            recent_mean = np.mean(self.history[-5:])
            older_mean = np.mean(self.history[-10:-5])
            if recent_mean < older_mean * 0.5:
                self._increase_lr()
        
        return self.current_lr
    
    def _reduce_lr(self):
        """Reduce LR"""
        new_lr = max(self.current_lr * self.factor, self.min_lr)
        self._set_lr(new_lr)
    
    def _increase_lr(self):
        """Increase LR"""
        new_lr = min(self.current_lr / self.factor, self.max_lr)
        self._set_lr(new_lr)
    
    def _set_lr(self, lr: float):
        """Set new LR"""
        self.current_lr = lr
        for param_group in self.optimizer.param_groups:
            param_group['lr'] = lr


class DifferentialSharpeRatio:
    """
    Differential Sharpe Ratio - Risk-adjusted reward voor online learning
    
    Bron: Moody & Saffell (2001)
    """
    
    def __init__(self, eta: float = 1/252):
        """
        Args:
            eta: Learning rate (1/window_size)
        """
        self.eta = eta
        self.A_tm1 = 0.0  # Moving avg return
        self.B_tm1 = 0.0  # Moving avg squared return
        self.initialized = False

    def calculate(self, return_t: float) -> float:
        """
        Bereken DSR reward
        
        Args:
            return_t: Return op tijdstap t
            
        Returns:
            DSR reward
        """
        if not self.initialized:
            self.A_tm1 = return_t
            self.B_tm1 = return_t ** 2
            self.initialized = True
            return 0.0

        # Recursieve updates
        delta_A = return_t - self.A_tm1
        delta_B = (return_t ** 2) - self.B_tm1
        
        self.A_tm1 += self.eta * delta_A
        self.B_tm1 += self.eta * delta_B

        # Variantie
        variance = self.B_tm1 - (self.A_tm1 ** 2)
        
        if variance <= 1e-9:
            return 0.0

        # DSR formule
        dsr = (self.B_tm1 * delta_A - 0.5 * self.A_tm1 * delta_B) / (variance ** 1.5)
        
        return dsr
    
    def reset(self):
        """Reset state"""
        self.A_tm1 = 0.0
        self.B_tm1 = 0.0
        self.initialized = False