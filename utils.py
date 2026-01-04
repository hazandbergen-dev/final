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
    logger.info(f"🐼 BABY CLAUDE v{config.version} - STARTING")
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
            logger.debug("🔓 Lock acquired")
        yield
    finally:
        lock.release()
        if logger:
            logger.debug("🔓 Lock released")
