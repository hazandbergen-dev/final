"""
BABY CLAUDE V9BC - IQN CRITIC
Implicit Quantile Networks voor Distributional RL
Refactored volgens MASTERPLAN - FASE 3 AI Laag

Voorspelt VERDELING van returns ipv één Q-waarde → Risk-sensitive trading
"""

import torch
import torch.nn as nn
import torch.nn.functional as F
import numpy as np

from core.config import BabyClaudeConfig


class IQNCritic(nn.Module):
    """
    IQN Critic - Distributional RL
    
    Kan CVaR berekenen: "Wat is gemiddelde return in SLECHTSTE 10% gevallen?"
    → Perfect voor risk-averse trading
    """
    
    def __init__(self, config: BabyClaudeConfig, n_quantiles: int = 32):
        super().__init__()
        self.config = config
        self.n_quantiles = n_quantiles
        
        # Quantile embedding (cosine basis)
        self.quantile_embed_dim = 64
        self.quantile_fc = nn.Linear(self.quantile_embed_dim, config.hidden_dim)
        
        # State-action encoder
        self.encoder = nn.Sequential(
            nn.Linear(config.obs_dim + config.action_dim, config.hidden_dim),
            nn.LayerNorm(config.hidden_dim),
            nn.ReLU(),
            nn.Dropout(config.dropout_rate),
            nn.Linear(config.hidden_dim, config.hidden_dim),
            nn.LayerNorm(config.hidden_dim),
            nn.ReLU()
        )
        
        # Quantile head
        self.quantile_head = nn.Linear(config.hidden_dim, 1)
        
    def forward(self, obs: torch.Tensor, action: torch.Tensor, 
                tau: torch.Tensor = None) -> torch.Tensor:
        """
        Forward pass
        
        Args:
            obs: [batch, obs_dim]
            action: [batch, action_dim]
            tau: [batch, n_quantiles] quantile fractions (optional)
        
        Returns:
            quantile_values: [batch, n_quantiles]
        """
        batch_size = obs.size(0)
        
        # Sample tau if not provided
        if tau is None:
            tau = torch.rand(batch_size, self.n_quantiles, device=obs.device)
        
        # Encode state-action
        sa = torch.cat([obs, action], dim=-1)
        sa_features = self.encoder(sa)  # [batch, hidden]
        
        # Quantile embedding (cos basis)
        # tau: [batch, n_quantiles] → [batch, n_quantiles, embed_dim]
        tau_embed = self._quantile_embedding(tau)  # [batch, n_quantiles, embed_dim]
        tau_features = self.quantile_fc(tau_embed)  # [batch, n_quantiles, hidden]
        
        # Combine: [batch, 1, hidden] * [batch, n_quantiles, hidden]
        combined = sa_features.unsqueeze(1) * tau_features
        
        # Quantile values
        quantile_values = self.quantile_head(combined).squeeze(-1)  # [batch, n_quantiles]
        
        return quantile_values
    
    def _quantile_embedding(self, tau: torch.Tensor) -> torch.Tensor:
        """
        Cosine basis embedding voor quantiles (IQN paper method)
        
        Args:
            tau: [batch, n_quantiles]
        
        Returns:
            embedding: [batch, n_quantiles, embed_dim]
        """
        # Cos embedding: cos(pi * i * tau) voor i = 1..embed_dim
        i = torch.arange(1, self.quantile_embed_dim + 1, device=tau.device, dtype=tau.dtype)
        i = i.unsqueeze(0).unsqueeze(0)  # [1, 1, embed_dim]
        
        tau = tau.unsqueeze(-1)  # [batch, n_quantiles, 1]
        
        embedding = torch.cos(np.pi * i * tau)  # [batch, n_quantiles, embed_dim]
        
        return embedding
    
    def get_cvar(self, obs: torch.Tensor, action: torch.Tensor, 
                 alpha: float = 0.1) -> torch.Tensor:
        """
        Conditional Value at Risk (CVaR) - gemiddelde van slechtste α%
        
        Args:
            obs: Observations
            action: Actions  
            alpha: Risk level (0.1 = slechtste 10%)
        
        Returns:
            cvar: CVaR waarde [batch, 1]
        """
        with torch.no_grad():
            # Sample quantiles
            batch_size = obs.size(0)
            tau = torch.linspace(0, alpha, self.n_quantiles, device=obs.device)
            tau = tau.unsqueeze(0).expand(batch_size, -1)
            
            # Get quantile values
            quantile_values = self.forward(obs, action, tau)
            
            # CVaR = mean van slechtste α%
            cvar = quantile_values.mean(dim=1, keepdim=True)
            
        return cvar
    
    def get_mean_q(self, obs: torch.Tensor, action: torch.Tensor) -> torch.Tensor:
        """Get mean Q-value (over alle quantiles)"""
        quantile_values = self.forward(obs, action)
        return quantile_values.mean(dim=1, keepdim=True)


def quantile_huber_loss(quantile_values: torch.Tensor,
                       target_quantiles: torch.Tensor,
                       tau: torch.Tensor,
                       kappa: float = 1.0) -> torch.Tensor:
    """
    Quantile Huber Loss voor IQN training
    
    Args:
        quantile_values: [batch, n_quantiles]
        target_quantiles: [batch, n_quantiles]
        tau: [batch, n_quantiles] quantile fractions
        kappa: Huber threshold
    
    Returns:
        loss: Scalar loss
    """
    # TD errors
    td_errors = target_quantiles.unsqueeze(1) - quantile_values.unsqueeze(2)
    
    # Huber loss
    huber_loss = torch.where(
        td_errors.abs() <= kappa,
        0.5 * td_errors.pow(2),
        kappa * (td_errors.abs() - 0.5 * kappa)
    )
    
    # Quantile weighting
    quantile_weight = (tau.unsqueeze(2) - (td_errors < 0).float()).abs()
    
    # Combine
    loss = (quantile_weight * huber_loss).sum(dim=2).mean(dim=1)
    
    return loss.mean()