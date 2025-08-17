"""
Main configuration settings for the TradingAgents system.
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings


class TimeframeConfig(BaseModel):
    """Timeframe configuration."""
    long: List[str] = Field(default=["1D", "1W"], description="Long-term timeframes")
    mid: List[str] = Field(default=["4H", "1H"], description="Medium-term timeframes")
    short: List[str] = Field(default=["15m", "5m"], description="Short-term timeframes")


class AlignmentThresholds(BaseModel):
    """Alignment thresholds for different timeframes."""
    long: float = Field(default=0.4, ge=0.0, le=1.0, description="Long timeframe alignment threshold")
    mid: float = Field(default=0.3, ge=0.0, le=1.0, description="Mid timeframe alignment threshold")
    short: float = Field(default=0.2, ge=0.0, le=1.0, description="Short timeframe alignment threshold")


class RiskConfig(BaseModel):
    """Risk management configuration."""
    base_risk_pct: float = Field(default=0.25, ge=0.01, le=5.0, description="Base risk per trade as % of equity")
    max_daily_drawdown_pct: float = Field(default=2.0, ge=0.1, le=10.0, description="Maximum daily drawdown %")
    max_concurrent_trades: int = Field(default=3, ge=1, le=20, description="Maximum concurrent trades")
    per_symbol_leverage_cap: float = Field(default=3.0, ge=1.0, le=10.0, description="Per-symbol leverage cap")
    portfolio_leverage_cap: float = Field(default=5.0, ge=1.0, le=20.0, description="Portfolio leverage cap")


class ExecutionConfig(BaseModel):
    """Execution configuration."""
    slippage_bp: int = Field(default=2, ge=0, le=50, description="Slippage in basis points")
    spread_guard_bp: int = Field(default=3, ge=0, le=100, description="Spread guard in basis points")
    news_blackout_minutes: int = Field(default=10, ge=0, le=60, description="News blackout period in minutes")
    max_tick_age_ms: int = Field(default=1000, ge=100, le=10000, description="Maximum tick age in milliseconds")
    use_bracket_orders: bool = Field(default=True, description="Use bracket orders for entry/exit")
    partial_take_profits: bool = Field(default=True, description="Enable partial take profits")
    trailing_stops: bool = Field(default=True, description="Enable trailing stops")


class ProbabilityConfig(BaseModel):
    """Probability and calibration configuration."""
    recipe_min_trades: int = Field(default=50, ge=10, le=1000, description="Minimum trades for recipe calibration")
    min_win_prob: float = Field(default=0.48, ge=0.4, le=0.8, description="Minimum win probability")
    min_expectancy_r: float = Field(default=0.10, ge=0.01, le=1.0, description="Minimum expectancy in R units")


class DebateConfig(BaseModel):
    """Debate configuration."""
    rounds: int = Field(default=1, ge=0, le=3, description="Number of debate rounds")
    enabled: bool = Field(default=True, description="Enable debate between Pro/Contra")


class MT5Config(BaseModel):
    """MetaTrader 5 configuration."""
    magic_number: int = Field(default=424242, description="Magic number for orders")
    slippage: int = Field(default=10, ge=1, le=100, description="Default slippage in points")
    retry_attempts: int = Field(default=3, ge=1, le=10, description="Retry attempts for failed orders")
    retry_delay_ms: int = Field(default=1000, ge=100, le=10000, description="Delay between retries in milliseconds")


class AgentConfig(BaseModel):
    """Agent configuration."""
    enabled_agents: List[str] = Field(default_factory=list, description="List of enabled agent names")
    agent_weights: Dict[str, float] = Field(default_factory=dict, description="Agent weight multipliers")
    custom_prompts: Dict[str, str] = Field(default_factory=dict, description="Custom prompts for agents")


class TradingConfig(BaseSettings):
    """Main configuration for the TradingAgents system."""
    
    # Basic settings
    symbols: List[str] = Field(default=["NASDAQ:NVDA", "NASDAQ:MSFT"], description="Trading symbols")
    timeframes: TimeframeConfig = Field(default_factory=TimeframeConfig, description="Timeframe configuration")
    
    # Alignment and decision making
    alignment_thresholds: AlignmentThresholds = Field(default_factory=AlignmentThresholds, description="Alignment thresholds")
    
    # Risk management
    risk: RiskConfig = Field(default_factory=RiskConfig, description="Risk management configuration")
    
    # Execution
    execution: ExecutionConfig = Field(default_factory=ExecutionConfig, description="Execution configuration")
    
    # Probability and calibration
    probability: ProbabilityConfig = Field(default_factory=ProbabilityConfig, description="Probability configuration")
    
    # Debate system
    debate: DebateConfig = Field(default_factory=DebateConfig, description="Debate configuration")
    
    # MT5 integration
    mt5: MT5Config = Field(default_factory=MT5Config, description="MT5 configuration")
    
    # Agent configuration
    agents: AgentConfig = Field(default_factory=AgentConfig, description="Agent configuration")
    
    # Logging
    log_level: str = Field(default="INFO", description="Logging level")
    log_file: Optional[str] = Field(default=None, description="Log file path")
    
    # Performance monitoring
    enable_monitoring: bool = Field(default=True, description="Enable performance monitoring")
    monitoring_interval_seconds: int = Field(default=60, ge=10, le=3600, description="Monitoring interval")
    
    # Backtesting
    enable_backtesting: bool = Field(default=True, description="Enable backtesting capabilities")
    backtest_start_date: Optional[str] = Field(default=None, description="Backtest start date (YYYY-MM-DD)")
    backtest_end_date: Optional[str] = Field(default=None, description="Backtest end date (YYYY-MM-DD)")
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
    
    def get_agent_weight(self, agent_name: str) -> float:
        """Get weight for a specific agent."""
        return self.agents.agent_weights.get(agent_name, 1.0)
    
    def is_agent_enabled(self, agent_name: str) -> bool:
        """Check if an agent is enabled."""
        if not self.agents.enabled_agents:
            return True  # All agents enabled by default
        return agent_name in self.agents.enabled_agents
    
    def get_custom_prompt(self, agent_name: str) -> Optional[str]:
        """Get custom prompt for a specific agent."""
        return self.agents.custom_prompts.get(agent_name)
    
    def validate_config(self) -> bool:
        """Validate configuration settings."""
        try:
            # Validate risk percentages
            if self.risk.base_risk_pct * self.risk.max_concurrent_trades > 10.0:
                raise ValueError("Total risk exceeds 10% of equity")
            
            # Validate leverage caps
            if self.risk.per_symbol_leverage_cap > self.risk.portfolio_leverage_cap:
                raise ValueError("Per-symbol leverage cap cannot exceed portfolio leverage cap")
            
            # Validate probability thresholds
            if self.probability.min_win_prob < 0.5:
                raise ValueError("Minimum win probability should be >= 0.5 for positive expectancy")
            
            return True
            
        except Exception as e:
            print(f"Configuration validation failed: {e}")
            return False
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert configuration to dictionary."""
        return self.model_dump()
    
    @classmethod
    def from_dict(cls, config_dict: Dict[str, Any]) -> "TradingConfig":
        """Create configuration from dictionary."""
        return cls(**config_dict) 