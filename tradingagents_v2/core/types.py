"""
Core types and data structures for the TradingAgents system.
"""

from enum import Enum
from typing import Dict, List, Optional, Union, Any
from pydantic import BaseModel, Field
from datetime import datetime
import numpy as np


class Timeframe(str, Enum):
    """Trading timeframes."""
    LONG = "long"      # 1D, 1W
    MID = "mid"        # 4H, 1H  
    SHORT = "short"    # 15m, 5m


class Direction(str, Enum):
    """Trade direction."""
    LONG = "long"
    SHORT = "short"
    NEUTRAL = "neutral"


class AgentOutput(BaseModel):
    """Standard output format for all agents."""
    timeframe: Timeframe
    dir_score: float = Field(..., ge=-1.0, le=1.0)  # -1 strong short, +1 strong long
    conf: float = Field(..., ge=0.0, le=1.0)        # confidence 0-1
    rationale: str
    evidence: Dict[str, Any] = Field(default_factory=dict)
    
    class Config:
        use_enum_values = True


class TimeframeFusion(BaseModel):
    """Combined signals across timeframes."""
    dir_long: float = Field(..., ge=-1.0, le=1.0)
    dir_mid: float = Field(..., ge=-1.0, le=1.0)
    dir_short: float = Field(..., ge=-1.0, le=1.0)
    conf_long: float = Field(..., ge=0.0, le=1.0)
    conf_mid: float = Field(..., ge=0.0, le=1.0)
    conf_short: float = Field(..., ge=0.0, le=1.0)
    regime_trendiness: float = Field(..., ge=0.0, le=1.0)
    breadth_score: float = Field(..., ge=-1.0, le=1.0)


class TradeRecipe(BaseModel):
    """Trading recipe with entry conditions."""
    name: str
    direction: Direction
    entry_trigger: str
    entry_price: Optional[float] = None
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    invalidation: Optional[str] = None
    win_probability: float = Field(..., ge=0.0, le=1.0)
    expected_value: float
    risk_reward_ratio: float


class TradePlan(BaseModel):
    """Complete trade execution plan."""
    symbol: str
    recipe: TradeRecipe
    quantity: float
    entry_price: float
    stop_loss: float
    take_profit: float
    risk_amount: float
    confidence: float
    timeframes_aligned: List[Timeframe]
    created_at: datetime = Field(default_factory=datetime.now)
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class MarketData(BaseModel):
    """Market data structure."""
    symbol: str
    timeframe: str
    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float
    spread: Optional[float] = None
    
    class Config:
        json_encoders = {
            datetime: lambda v: v.isoformat()
        }


class TechnicalFeatures(BaseModel):
    """Technical analysis features."""
    # Structure
    swing_highs: List[float] = Field(default_factory=list)
    swing_lows: List[float] = Field(default_factory=list)
    hh_hl_count: int = 0
    lh_ll_count: int = 0
    last_break: Optional[str] = None
    
    # Moving Averages
    ema20: float
    ema50: float
    ema200: float
    ema20_slope: float
    ema50_slope: float
    ema200_slope: float
    
    # Momentum
    rsi_14: float
    rsi_4: float
    macd_hist: float
    macd_hist_delta: float
    roc_10: float
    bb_percent_b: float
    
    # Volatility
    atr_14: float
    atr_5: float
    realized_vol: float
    bb_width: float
    keltner_width: float
    
    # Regime
    adx_14: float
    rvi: float
    hurst_exponent: Optional[float] = None
    atr_price_ratio: float
    vwap_distance: float
    
    # Breadth
    index_trend: float
    advance_decline: float
    above_50ema_pct: float
    above_200ema_pct: float
    sector_direction: float


class PortfolioState(BaseModel):
    """Current portfolio state."""
    equity: float
    margin_used: float
    free_margin: float
    daily_pnl: float
    daily_drawdown: float
    open_positions: List[str] = Field(default_factory=list)
    max_daily_drawdown: float
    leverage_used: float


class RiskLimits(BaseModel):
    """Risk management limits."""
    base_risk_pct: float = 0.25
    max_daily_drawdown_pct: float = 2.0
    max_concurrent_trades: int = 3
    per_symbol_leverage_cap: float = 3.0
    portfolio_leverage_cap: float = 5.0
    min_win_prob: float = 0.48
    min_expectancy_r: float = 0.10


class ExecutionConfig(BaseModel):
    """Execution configuration."""
    slippage_bp: int = 2
    spread_guard_bp: int = 3
    news_blackout_minutes: int = 10
    max_tick_age_ms: int = 1000
    use_bracket_orders: bool = True
    partial_take_profits: bool = True
    trailing_stops: bool = True 