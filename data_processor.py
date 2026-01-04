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