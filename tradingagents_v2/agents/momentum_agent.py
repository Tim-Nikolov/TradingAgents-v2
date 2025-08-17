"""
Momentum Agent - Confirms impulse moves and avoids exhausted moves.
"""

import numpy as np
from typing import Dict, Any

from ..core.agent_base import BaseAgent
from ..core.types import AgentOutput, TechnicalFeatures, Timeframe


class MomentumAgent(BaseAgent):
    """
    Momentum Agent: Confirms impulse moves in trend direction while avoiding exhausted moves.

    Goal: Confirm impulse moves in trend direction while avoiding exhausted moves.
    Features: RSI regime logic, MACD histogram changes, ROC, BB %B.
    Signal: Momentum confirmation score.
    """

    name: str = "MomentumAgent"
    timeframe: Timeframe = Timeframe.SHORT

    def get_required_features(self) -> list:
        """Return list of required feature names."""
        return [
            'rsi_14', 'rsi_4', 'macd_hist', 'macd_hist_delta', 'roc_10', 'bb_percent_b'
        ]

    async def analyze(self, features: TechnicalFeatures, context: Dict[str, Any] = None) -> AgentOutput:
        """
        Analyze momentum using RSI, MACD, and other momentum indicators.

        Args:
            features: Technical analysis features
            context: Additional context

        Returns:
            AgentOutput with momentum analysis
        """

        # Calculate RSI momentum score
        rsi_score = self._calculate_rsi_momentum(features)

        # Calculate MACD momentum score
        macd_score = self._calculate_macd_momentum(features)

        # Calculate ROC momentum score
        roc_score = self._calculate_roc_momentum(features)

        # Calculate BB momentum score
        bb_score = self._calculate_bb_momentum(features)

        # Combine scores for final momentum score
        dir_score = self._combine_momentum_scores(rsi_score, macd_score, roc_score, bb_score)

        # Calculate confidence
        confidence = self.calculate_confidence(features, context)

        # Generate rationale
        rationale = self._generate_rationale(rsi_score, macd_score, roc_score, bb_score, dir_score)

        # Prepare evidence
        evidence = {
            'rsi_score': rsi_score,
            'macd_score': macd_score,
            'roc_score': roc_score,
            'bb_score': bb_score,
            'rsi_14': features.rsi_14,
            'rsi_4': features.rsi_4,
            'macd_hist': features.macd_hist,
            'macd_hist_delta': features.macd_hist_delta,
            'roc_10': features.roc_10,
            'bb_percent_b': features.bb_percent_b
        }

        return AgentOutput(
            timeframe=self.timeframe,
            dir_score=dir_score,
            conf=confidence,
            rationale=rationale,
            evidence=evidence
        )

    def _calculate_rsi_momentum(self, features: TechnicalFeatures) -> float:
        """Calculate momentum score based on RSI regime logic."""

        # RSI 14 regime analysis
        rsi_14 = features.rsi_14
        rsi_4 = features.rsi_4

        # Bullish momentum conditions
        if 40 < rsi_14 < 70 and rsi_4 > rsi_14:  # Healthy momentum
            rsi_score = 0.6
        elif rsi_14 > 70 and rsi_4 < rsi_14:  # Overbought, potential reversal
            rsi_score = -0.3
        elif rsi_14 < 30 and rsi_4 > rsi_14:  # Oversold, potential reversal
            rsi_score = 0.4
        elif rsi_14 < 40:  # Weak momentum
            rsi_score = -0.2
        else:  # Neutral
            rsi_score = 0.0

        return np.clip(rsi_score, -1.0, 1.0)

    def _calculate_macd_momentum(self, features: TechnicalFeatures) -> float:
        """Calculate momentum score based on MACD histogram changes."""

        macd_hist = features.macd_hist
        macd_delta = features.macd_hist_delta

        # MACD momentum analysis
        if macd_hist > 0 and macd_delta > 0:  # Increasing bullish momentum
            macd_score = 0.8
        elif macd_hist > 0 and macd_delta < 0:  # Decreasing bullish momentum
            macd_score = 0.2
        elif macd_hist < 0 and macd_delta < 0:  # Increasing bearish momentum
            macd_score = -0.8
        elif macd_hist < 0 and macd_delta > 0:  # Decreasing bearish momentum
            macd_score = -0.2
        else:  # Neutral
            macd_score = 0.0

        return np.clip(macd_score, -1.0, 1.0)

    def _calculate_roc_momentum(self, features: TechnicalFeatures) -> float:
        """Calculate momentum score based on Rate of Change."""

        roc = features.roc_10

        # ROC momentum analysis (normalize to [-1, 1])
        # Assuming ROC is in decimal form (e.g., 0.03 = 3%)
        roc_score = np.tanh(roc * 10)  # Scale factor for normalization

        return roc_score

    def _calculate_bb_momentum(self, features: TechnicalFeatures) -> float:
        """Calculate momentum score based on Bollinger Band position."""

        bb_percent = features.bb_percent_b

        # BB momentum analysis
        if bb_percent > 0.8:  # Near upper band - potential reversal
            bb_score = -0.4
        elif bb_percent < 0.2:  # Near lower band - potential reversal
            bb_score = 0.4
        elif 0.4 < bb_percent < 0.6:  # Middle range - neutral
            bb_score = 0.0
        elif bb_percent > 0.6:  # Upper half - bullish
            bb_score = 0.3
        else:  # Lower half - bearish
            bb_score = -0.3

        return np.clip(bb_score, -1.0, 1.0)

    def _combine_momentum_scores(self, rsi_score: float, macd_score: float, 
                                roc_score: float, bb_score: float) -> float:
        """Combine individual momentum scores into final score."""

        # Weighted combination
        # MACD gets highest weight as it's most reliable for momentum
        combined_score = (
            macd_score * 0.4 +
            rsi_score * 0.3 +
            roc_score * 0.2 +
            bb_score * 0.1
        )

        return np.clip(combined_score, -1.0, 1.0)

    def _generate_rationale(self, rsi_score: float, macd_score: float, 
                           roc_score: float, bb_score: float, dir_score: float) -> str:
        """Generate human-readable rationale for the momentum analysis."""

        # RSI description
        if rsi_score > 0.5:
            rsi_desc = "strong bullish RSI momentum"
        elif rsi_score > 0.2:
            rsi_desc = "moderate bullish RSI momentum"
        elif rsi_score < -0.3:
            rsi_desc = "bearish RSI momentum"
        else:
            rsi_desc = "neutral RSI momentum"

        # MACD description
        if macd_score > 0.5:
            macd_desc = "strong bullish MACD momentum"
        elif macd_score > 0.2:
            macd_desc = "moderate bullish MACD momentum"
        elif macd_score < -0.5:
            macd_desc = "strong bearish MACD momentum"
        elif macd_score < -0.2:
            macd_desc = "moderate bearish MACD momentum"
        else:
            macd_desc = "neutral MACD momentum"

        # Overall momentum
        if dir_score > 0.5:
            momentum = "strong bullish momentum"
        elif dir_score > 0.2:
            momentum = "moderate bullish momentum"
        elif dir_score < -0.5:
            momentum = "strong bearish momentum"
        elif dir_score < -0.2:
            momentum = "moderate bearish momentum"
        else:
            momentum = "neutral momentum"

        rationale = (
            f"RSI shows {rsi_desc}, MACD indicates {macd_desc}. "
            f"Overall momentum is {momentum} "
            f"(RSI: {rsi_score:.2f}, MACD: {macd_score:.2f}, ROC: {roc_score:.2f}, BB: {bb_score:.2f})"
        )

        return rationale

    def calculate_confidence(self, features: TechnicalFeatures, context: Dict[str, Any] = None) -> float:
        """Calculate confidence score for momentum analysis."""

        # Start with base confidence
        confidence = 0.5

        # Higher confidence with clear RSI signals
        if 30 < features.rsi_14 < 70:
            confidence += 0.1

        # Higher confidence with clear MACD momentum
        if abs(features.macd_hist_delta) > 0.05:
            confidence += 0.2

        # Higher confidence with clear ROC
        if abs(features.roc_10) > 0.02:
            confidence += 0.1

        # Higher confidence with clear BB position
        if features.bb_percent_b < 0.3 or features.bb_percent_b > 0.7:
            confidence += 0.1

        # Ensure confidence is within bounds
        return min(max(confidence, 0.0), 1.0) 