"""
Main trading graph orchestrator using LangGraph.
"""

from typing import Dict, List, Any, Optional
import asyncio
import logging
from datetime import datetime

from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from .types import (
    AgentOutput, TimeframeFusion, TradeRecipe, TradePlan, 
    TechnicalFeatures, PortfolioState, RiskLimits
)
from .agent_base import BaseAgent, AgentRegistry


class TradingState:
    """State object for the trading graph."""
    
    def __init__(self):
        self.symbol: str = ""
        self.features: Optional[TechnicalFeatures] = None
        self.agent_outputs: Dict[str, AgentOutput] = {}
        self.timeframe_fusion: Optional[TimeframeFusion] = None
        self.trade_recipe: Optional[TradeRecipe] = None
        self.trade_plan: Optional[TradePlan] = None
        self.portfolio_state: Optional[PortfolioState] = None
        self.risk_limits: Optional[RiskLimits] = None
        self.decision: str = "continue"
        self.errors: List[str] = []
        self.metadata: Dict[str, Any] = {}


class TradingGraph:
    """Main trading decision graph."""
    
    def __init__(self, agent_registry: AgentRegistry, config: Dict[str, Any] = None):
        self.agent_registry = agent_registry
        self.config = config or {}
        self.logger = logging.getLogger("TradingGraph")
        
        # Build the graph
        self.graph = self._build_graph()
        self.memory = MemorySaver()
        
    def _build_graph(self) -> StateGraph:
        """Build the trading decision graph."""
        
        # Create the graph
        workflow = StateGraph(TradingState)
        
        # Add nodes
        workflow.add_node("run_agents", self._run_agents)
        workflow.add_node("fuse_timeframes", self._fuse_timeframes)
        workflow.add_node("check_alignment", self._check_alignment)
        workflow.add_node("generate_recipe", self._generate_recipe)
        workflow.add_node("risk_check", self._risk_check)
        workflow.add_node("create_plan", self._create_plan)
        workflow.add_node("execute_trade", self._execute_trade)
        
        # Define the flow
        workflow.set_entry_point("run_agents")
        workflow.add_edge("run_agents", "fuse_timeframes")
        workflow.add_edge("fuse_timeframes", "check_alignment")
        workflow.add_conditional_edges(
            "check_alignment",
            self._should_continue,
            {
                "continue": "generate_recipe",
                "stop": END
            }
        )
        workflow.add_edge("generate_recipe", "risk_check")
        workflow.add_conditional_edges(
            "risk_check",
            self._risk_approved,
            {
                "approved": "create_plan",
                "rejected": END
            }
        )
        workflow.add_edge("create_plan", "execute_trade")
        workflow.add_edge("execute_trade", END)
        
        return workflow.compile(checkpointer=self.memory)
    
    async def _run_agents(self, state: TradingState) -> TradingState:
        """Run all agents in parallel."""
        try:
            self.logger.info(f"Running agents for {state.symbol}")
            
            # Get all agents
            agents = self.agent_registry.get_all_agents()
            
            # Run agents in parallel
            tasks = []
            for agent in agents:
                if agent.enabled:
                    task = agent.run(state.features)
                    tasks.append((agent.name, task))
            
            # Wait for all agents to complete
            results = {}
            for name, task in tasks:
                try:
                    result = await task
                    if result:
                        results[name] = result
                except Exception as e:
                    self.logger.error(f"Agent {name} failed: {e}")
                    state.errors.append(f"Agent {name}: {e}")
            
            state.agent_outputs = results
            self.logger.info(f"Completed {len(results)} agents")
            
        except Exception as e:
            self.logger.error(f"Error running agents: {e}")
            state.errors.append(f"Agent execution: {e}")
        
        return state
    
    async def _fuse_timeframes(self, state: TradingState) -> TradingState:
        """Fuse agent outputs across timeframes."""
        try:
            self.logger.info("Fusing timeframe signals")
            
            # Group outputs by timeframe
            long_outputs = []
            mid_outputs = []
            short_outputs = []
            
            for output in state.agent_outputs.values():
                if output.timeframe == "long":
                    long_outputs.append(output)
                elif output.timeframe == "mid":
                    mid_outputs.append(output)
                elif output.timeframe == "short":
                    short_outputs.append(output)
            
            # Calculate weighted averages
            def weighted_avg(outputs):
                if not outputs:
                    return 0.0, 0.0
                total_score = sum(o.dir_score * o.conf for o in outputs)
                total_conf = sum(o.conf for o in outputs)
                return total_score / total_conf if total_conf > 0 else 0.0, total_conf / len(outputs)
            
            dir_long, conf_long = weighted_avg(long_outputs)
            dir_mid, conf_mid = weighted_avg(mid_outputs)
            dir_short, conf_short = weighted_avg(short_outputs)
            
            # Get regime trendiness from regime agent
            regime_trendiness = 0.5  # Default
            if "RegimeAgent" in state.agent_outputs:
                regime_output = state.agent_outputs["RegimeAgent"]
                regime_trendiness = regime_output.evidence.get("trendiness", 0.5)
            
            # Get breadth score from breadth agent
            breadth_score = 0.0  # Default
            if "BreadthAgent" in state.agent_outputs:
                breadth_output = state.agent_outputs["BreadthAgent"]
                breadth_score = breadth_output.dir_score
            
            # Create timeframe fusion
            state.timeframe_fusion = TimeframeFusion(
                dir_long=dir_long,
                dir_mid=dir_mid,
                dir_short=dir_short,
                conf_long=conf_long,
                conf_mid=conf_mid,
                conf_short=conf_short,
                regime_trendiness=regime_trendiness,
                breadth_score=breadth_score
            )
            
            self.logger.info(f"Timeframe fusion: L={dir_long:.3f}, M={dir_mid:.3f}, S={dir_short:.3f}")
            
        except Exception as e:
            self.logger.error(f"Error fusing timeframes: {e}")
            state.errors.append(f"Timeframe fusion: {e}")
        
        return state
    
    async def _check_alignment(self, state: TradingState) -> TradingState:
        """Check if timeframes are aligned for trading."""
        try:
            if not state.timeframe_fusion:
                state.decision = "stop"
                return state
            
            fusion = state.timeframe_fusion
            
            # Check alignment thresholds
            long_aligned = fusion.dir_long > 0.4
            mid_aligned = fusion.dir_mid > 0.3
            short_aligned = fusion.dir_short > 0.2
            breadth_ok = fusion.breadth_score >= 0
            
            # Check mean reversion guard
            mean_rev_blocked = False
            if "MeanRevAgent" in state.agent_outputs:
                mean_rev_output = state.agent_outputs["MeanRevAgent"]
                mean_rev_blocked = mean_rev_output.dir_score < -0.5
            
            # Decision logic
            if (long_aligned and mid_aligned and short_aligned and 
                breadth_ok and not mean_rev_blocked):
                state.decision = "continue"
                self.logger.info("All timeframes aligned - proceeding with trade")
            else:
                state.decision = "stop"
                self.logger.info("Timeframes not aligned - stopping")
            
        except Exception as e:
            self.logger.error(f"Error checking alignment: {e}")
            state.errors.append(f"Alignment check: {e}")
            state.decision = "stop"
        
        return state
    
    def _should_continue(self, state: TradingState) -> str:
        """Determine if we should continue based on alignment."""
        return state.decision
    
    async def _generate_recipe(self, state: TradingState) -> TradingState:
        """Generate trading recipe based on agent outputs."""
        try:
            self.logger.info("Generating trading recipe")
            
            # Determine direction
            if state.timeframe_fusion.dir_long > 0:
                direction = "long"
            else:
                direction = "short"
            
            # Get pattern information
            pattern_info = ""
            if "PatternAgent" in state.agent_outputs:
                pattern_output = state.agent_outputs["PatternAgent"]
                pattern_info = pattern_output.rationale
            
            # Create recipe name
            recipe_name = f"{direction.upper()}_ALIGNED_{state.symbol}"
            
            # Calculate win probability (simplified)
            win_prob = 0.5  # Base probability
            if state.timeframe_fusion.regime_trendiness > 0.7:
                win_prob += 0.1
            if abs(state.timeframe_fusion.breadth_score) > 0.5:
                win_prob += 0.1
            
            # Ensure probability is within bounds
            win_prob = min(max(win_prob, 0.1), 0.9)
            
            # Create trade recipe
            state.trade_recipe = TradeRecipe(
                name=recipe_name,
                direction=direction,
                entry_trigger=f"Break of {pattern_info or 'recent high/low'}",
                win_probability=win_prob,
                expected_value=0.2,  # Simplified
                risk_reward_ratio=2.0  # Target 2:1
            )
            
            self.logger.info(f"Generated recipe: {recipe_name}")
            
        except Exception as e:
            self.logger.error(f"Error generating recipe: {e}")
            state.errors.append(f"Recipe generation: {e}")
        
        return state
    
    async def _risk_check(self, state: TradingState) -> TradingState:
        """Check risk management rules."""
        try:
            if not state.trade_recipe:
                state.decision = "rejected"
                return state
            
            # Basic risk checks
            if state.trade_recipe.win_probability < 0.48:
                self.logger.info("Win probability too low")
                state.decision = "rejected"
                return state
            
            if state.trade_recipe.expected_value < 0.1:
                self.logger.info("Expected value too low")
                state.decision = "rejected"
                return state
            
            # Portfolio risk checks
            if state.portfolio_state:
                if state.portfolio_state.daily_drawdown < -state.risk_limits.max_daily_drawdown_pct / 100:
                    self.logger.info("Daily drawdown limit exceeded")
                    state.decision = "rejected"
                    return state
                
                if len(state.portfolio_state.open_positions) >= state.risk_limits.max_concurrent_trades:
                    self.logger.info("Max concurrent trades reached")
                    state.decision = "rejected"
                    return state
            
            state.decision = "approved"
            self.logger.info("Risk check passed")
            
        except Exception as e:
            self.logger.error(f"Error in risk check: {e}")
            state.errors.append(f"Risk check: {e}")
            state.decision = "rejected"
        
        return state
    
    def _risk_approved(self, state: TradingState) -> str:
        """Determine if risk check was approved."""
        return state.decision
    
    async def _create_plan(self, state: TradingState) -> TradingState:
        """Create detailed trade execution plan."""
        try:
            self.logger.info("Creating trade plan")
            
            if not state.trade_recipe or not state.features:
                return state
            
            # Calculate position size based on risk
            risk_amount = state.portfolio_state.equity * state.risk_limits.base_risk_pct / 100
            stop_distance = state.features.atr_14 * 2  # 2x ATR for stop
            
            # Calculate quantity
            quantity = risk_amount / stop_distance
            
            # Entry price (current market price approximation)
            entry_price = state.features.ema20
            
            # Stop loss and take profit
            if state.trade_recipe.direction == "long":
                stop_loss = entry_price - stop_distance
                take_profit = entry_price + (stop_distance * state.trade_recipe.risk_reward_ratio)
            else:
                stop_loss = entry_price + stop_distance
                take_profit = entry_price - (stop_distance * state.trade_recipe.risk_reward_ratio)
            
            # Create trade plan
            state.trade_plan = TradePlan(
                symbol=state.symbol,
                recipe=state.trade_recipe,
                quantity=quantity,
                entry_price=entry_price,
                stop_loss=stop_loss,
                take_profit=take_profit,
                risk_amount=risk_amount,
                confidence=state.timeframe_fusion.conf_long,
                timeframes_aligned=["long", "mid", "short"]
            )
            
            self.logger.info(f"Created trade plan: {state.trade_plan}")
            
        except Exception as e:
            self.logger.error(f"Error creating trade plan: {e}")
            state.errors.append(f"Trade plan creation: {e}")
        
        return state
    
    async def _execute_trade(self, state: TradingState) -> TradingState:
        """Execute the trade (placeholder for now)."""
        try:
            if state.trade_plan:
                self.logger.info(f"Executing trade: {state.trade_plan}")
                # TODO: Integrate with MT5 executor
                state.metadata["executed"] = True
                state.metadata["execution_time"] = datetime.now().isoformat()
            else:
                self.logger.warning("No trade plan to execute")
                
        except Exception as e:
            self.logger.error(f"Error executing trade: {e}")
            state.errors.append(f"Trade execution: {e}")
        
        return state
    
    async def run(self, symbol: str, features: TechnicalFeatures, 
                  portfolio_state: PortfolioState = None, 
                  risk_limits: RiskLimits = None) -> TradingState:
        """Run the complete trading decision process."""
        
        # Initialize state
        state = TradingState()
        state.symbol = symbol
        state.features = features
        state.portfolio_state = portfolio_state
        state.risk_limits = risk_limits or RiskLimits()
        
        # Run the graph
        try:
            final_state = await self.graph.ainvoke(state)
            return final_state
        except Exception as e:
            self.logger.error(f"Error running trading graph: {e}")
            state.errors.append(f"Graph execution: {e}")
            return state 