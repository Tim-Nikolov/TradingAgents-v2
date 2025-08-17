"""
MetaTrader 5 execution module for trade execution.
"""

try:
    import MetaTrader5 as mt5
    MT5_AVAILABLE = True
except ImportError:
    MT5_AVAILABLE = False
    mt5 = None

from typing import Dict, Any, Optional, Tuple
from datetime import datetime
import logging
import time

from ..core.types import TradePlan, Direction


class MT5Executor:
    """
    MetaTrader 5 execution handler.

    Requires MetaTrader 5 terminal running & logged in.
    """

    def __init__(self, config: Dict[str, Any] = None):
        self.config = config or {}
        self.logger = logging.getLogger("MT5Executor")
        self.initialized = False
        self.magic_number = self.config.get("magic_number", 424242)

        if not MT5_AVAILABLE:
            self.logger.warning("MetaTrader5 package not available. MT5Executor will be in simulation mode.")
            self.simulation_mode = True
        else:
            self.simulation_mode = False
            # Initialize MT5 connection
            self._initialize_mt5()

    def _initialize_mt5(self) -> bool:
        """Initialize MetaTrader 5 connection."""
        if self.simulation_mode:
            self.logger.info("MT5Executor in simulation mode")
            self.initialized = True
            return True

        try:
            if not mt5.initialize():
                error = mt5.last_error()
                self.logger.error(f"MT5 initialization failed: {error}")
                return False

            # Check if we're logged in
            account_info = mt5.account_info()
            if not account_info:
                self.logger.error("Not logged into MT5 account")
                return False

            self.logger.info(f"Connected to MT5: {account_info.login} on {account_info.server}")
            self.initialized = True
            return True

        except Exception as e:
            self.logger.error(f"Error initializing MT5: {e}")
            return False

    def get_symbol_info(self, symbol: str) -> Optional[Any]:
        """Get symbol information and ensure it's visible."""
        if self.simulation_mode:
            # Return mock symbol info
            return type('MockSymbolInfo', (), {
                'visible': True,
                'name': symbol,
                'point': 0.01,
                'digits': 2
            })()

        try:
            info = mt5.symbol_info(symbol)
            if info is None:
                self.logger.error(f"Symbol {symbol} not found")
                return None

            if not info.visible:
                # Try to select the symbol
                if not mt5.symbol_select(symbol, True):
                    self.logger.error(f"Failed to select symbol {symbol}")
                    return None
                info = mt5.symbol_info(symbol)

            return info

        except Exception as e:
            self.logger.error(f"Error getting symbol info for {symbol}: {e}")
            return None

    def get_current_price(self, symbol: str) -> Optional[Tuple[float, float]]:
        """Get current bid/ask prices for a symbol."""
        if self.simulation_mode:
            # Return mock prices
            return 100.0, 100.05

        try:
            tick = mt5.symbol_info_tick(symbol)
            if tick is None:
                return None

            return tick.bid, tick.ask

        except Exception as e:
            self.logger.error(f"Error getting price for {symbol}: {e}")
            return None

    def place_bracket_order(self, trade_plan: TradePlan,
                           entry_price: float = None,
                           stop_loss: float = None,
                           take_profit: float = None) -> Optional[Dict[str, Any]]:
        """
        Place a bracket order (entry + stop loss + take profit).

        Args:
            trade_plan: Trade plan with execution details
            entry_price: Entry price (if None, uses market price)
            stop_loss: Stop loss price
            take_profit: Take profit price

        Returns:
            Order result dictionary or None if failed
        """
        try:
            if not self.initialized:
                self.logger.error("MT5 not initialized")
                return None

            symbol = trade_plan.symbol
            symbol_info = self.get_symbol_info(symbol)
            if not symbol_info:
                return None

            # Get current prices if not provided
            if entry_price is None:
                current_prices = self.get_current_price(symbol)
                if not current_prices:
                    return None
                bid, ask = current_prices
                entry_price = ask if trade_plan.recipe.direction == Direction.LONG else bid

            if stop_loss is None:
                stop_loss = trade_plan.stop_loss
            if take_profit is None:
                take_profit = trade_plan.take_profit

            if self.simulation_mode:
                # Simulate order placement
                self.logger.info(f"SIMULATION: Placing bracket order for {symbol}")
                return {
                    "order_ticket": 12345,
                    "symbol": symbol,
                    "volume": trade_plan.quantity,
                    "price": entry_price,
                    "stop_loss": stop_loss,
                    "take_profit": take_profit,
                    "direction": trade_plan.recipe.direction,
                    "magic": self.magic_number,
                    "simulated": True
                }

            # Determine order type
            if trade_plan.recipe.direction == Direction.LONG:
                if entry_price > ask:
                    order_type = mt5.ORDER_TYPE_BUY_STOP
                else:
                    order_type = mt5.ORDER_TYPE_BUY_LIMIT
            else:  # SHORT
                if entry_price < bid:
                    order_type = mt5.ORDER_TYPE_SELL_STOP
                else:
                    order_type = mt5.ORDER_TYPE_SELL_LIMIT

            # Prepare order request
            request = {
                "action": mt5.TRADE_ACTION_PENDING,
                "symbol": symbol,
                "volume": trade_plan.quantity,
                "type": order_type,
                "price": entry_price,
                "sl": stop_loss,
                "tp": take_profit,
                "deviation": self.config.get("slippage", 10),
                "magic": self.magic_number,
                "comment": f"AgentEntry_{trade_plan.recipe.name}",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_RETURN
            }

            # Send order
            result = mt5.order_send(request)
            if result.retcode != mt5.TRADE_RETCODE_DONE:
                self.logger.error(f"Order failed: {result.retcode} - {result.comment}")
                return None

            self.logger.info(f"Bracket order placed: {result.order}")

            return {
                "order_ticket": result.order,
                "symbol": symbol,
                "volume": trade_plan.quantity,
                "price": entry_price,
                "stop_loss": stop_loss,
                "take_profit": take_profit,
                "direction": trade_plan.recipe.direction,
                "magic": self.magic_number
            }

        except Exception as e:
            self.logger.error(f"Error placing bracket order: {e}")
            return None

    def modify_stop_loss(self, order_ticket: int, new_stop_loss: float) -> bool:
        """Modify stop loss for an existing order."""
        if self.simulation_mode:
            self.logger.info(f"SIMULATION: Modified stop loss for order {order_ticket}: {new_stop_loss}")
            return True

        try:
            # Get order information
            order = mt5.order_get(ticket=order_ticket)
            if not order:
                self.logger.error(f"Order {order_ticket} not found")
                return False

            # Prepare modification request
            request = {
                "action": mt5.TRADE_ACTION_SLTP,
                "symbol": order.symbol,
                "position": order_ticket,
                "sl": new_stop_loss,
                "tp": order.tp,
                "magic": order.magic
            }

            # Send modification
            result = mt5.order_send(request)
            if result.retcode != mt5.TRADE_RETCODE_DONE:
                self.logger.error(f"Stop loss modification failed: {result.retcode}")
                return False

            self.logger.info(f"Stop loss modified for order {order_ticket}: {new_stop_loss}")
            return True

        except Exception as e:
            self.logger.error(f"Error modifying stop loss: {e}")
            return False

    def close_position(self, position_ticket: int) -> bool:
        """Close an open position."""
        if self.simulation_mode:
            self.logger.info(f"SIMULATION: Closed position {position_ticket}")
            return True

        try:
            # Get position information
            position = mt5.positions_get(ticket=position_ticket)
            if not position:
                self.logger.error(f"Position {position_ticket} not found")
                return False

            pos = position[0]

            # Determine close order type
            if pos.type == mt5.POSITION_TYPE_BUY:
                close_type = mt5.ORDER_TYPE_SELL
                price = mt5.symbol_info_tick(pos.symbol).bid
            else:
                close_type = mt5.ORDER_TYPE_BUY
                price = mt5.symbol_info_tick(pos.symbol).ask

            # Prepare close request
            request = {
                "action": mt5.TRADE_ACTION_DEAL,
                "symbol": pos.symbol,
                "volume": pos.volume,
                "type": close_type,
                "position": position_ticket,
                "price": price,
                "deviation": self.config.get("slippage", 10),
                "magic": self.magic_number,
                "comment": "AgentClose",
                "type_time": mt5.ORDER_TIME_GTC,
                "type_filling": mt5.ORDER_FILLING_RETURN
            }

            # Send close order
            result = mt5.order_send(request)
            if result.retcode != mt5.TRADE_RETCODE_DONE:
                self.logger.error(f"Position close failed: {result.retcode}")
                return False

            self.logger.info(f"Position {position_ticket} closed")
            return True

        except Exception as e:
            self.logger.error(f"Error closing position: {e}")
            return False

    def get_open_positions(self) -> list:
        """Get all open positions."""
        if self.simulation_mode:
            # Return mock positions
            return [
                {
                    "ticket": 12345,
                    "symbol": "NASDAQ:NVDA",
                    "type": "BUY",
                    "volume": 100,
                    "price_open": 150.0,
                    "price_current": 152.0,
                    "sl": 148.0,
                    "tp": 155.0,
                    "profit": 200.0,
                    "magic": self.magic_number
                }
            ]

        try:
            positions = mt5.positions_get()
            if positions is None:
                return []

            return [
                {
                    "ticket": pos.ticket,
                    "symbol": pos.symbol,
                    "type": "BUY" if pos.type == mt5.POSITION_TYPE_BUY else "SELL",
                    "volume": pos.volume,
                    "price_open": pos.price_open,
                    "price_current": pos.price_current,
                    "sl": pos.sl,
                    "tp": pos.tp,
                    "profit": pos.profit,
                    "magic": pos.magic
                }
                for pos in positions
            ]

        except Exception as e:
            self.logger.error(f"Error getting open positions: {e}")
            return []

    def get_account_info(self) -> Optional[Dict[str, Any]]:
        """Get account information."""
        if self.simulation_mode:
            # Return mock account info
            return {
                "login": 12345,
                "server": "Simulation",
                "balance": 100000.0,
                "equity": 100200.0,
                "margin": 20000.0,
                "free_margin": 80200.0,
                "profit": 200.0,
                "leverage": 1.0
            }

        try:
            account = mt5.account_info()
            if not account:
                return None

            return {
                "login": account.login,
                "server": account.server,
                "balance": account.balance,
                "equity": account.equity,
                "margin": account.margin,
                "free_margin": account.margin_free,
                "profit": account.profit,
                "leverage": account.leverage
            }

        except Exception as e:
            self.logger.error(f"Error getting account info: {e}")
            return None

    def shutdown(self):
        """Shutdown MT5 connection."""
        if self.initialized and not self.simulation_mode:
            mt5.shutdown()
            self.initialized = False
            self.logger.info("MT5 connection closed")
        elif self.simulation_mode:
            self.logger.info("MT5Executor simulation mode shutdown")

    def __del__(self):
        """Cleanup on deletion."""
        self.shutdown() 