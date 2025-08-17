"""
Volatility Agent - Risk-based entry sizing and volatility analysis.
"""

import numpy as np
from typing import Dict, Any

from ..core.agent_base import BaseAgent
from ..core.types import AgentOutput, TechnicalFeatures, Timeframe


class VolatilityAgent(BaseAgent):
    """
    Volatility Agent: Risk-based entry sizing and volatility analysis.

    Goal: Risk-based entry sizing and volatility analysis.
    Features: ATR, realized vol, BB width, Keltner width, volatility regime.
    Signal: Volatility-adjusted risk score.
    """

    name: str = "VolatilityAgent"
    timeframe: Timeframe = Timeframe.SHORT

    def get_required_features(self) -> list:
        """Return list of required feature names."""
        return [
            'atr_14', 'atr_5', 'realized_vol', 'bb_width', 'keltner_width',
            'atr_price_ratio'
        ]

    async def analyze(self, features: TechnicalFeatures, context: Dict[str, Any] = None) -> AgentOutput:
        """
        Analyze volatility for risk-based entry sizing.

        Args:
            features: Technical analysis features
            context: Additional context

        Returns:
            AgentOutput with volatility analysis
        """

        # Calculate ATR-based volatility score
        atr_score = self._calculate_atr_volatility(features)

        # Calculate realized volatility score
        realized_vol_score = self._calculate_realized_volatility(features)

        # Calculate band width score
        band_width_score = self._calculate_band_width(features)

        # Calculate volatility regime score
        regime_score = self._calculate_volatility_regime(features)

        # Combine scores for final volatility score
        dir_score = self._combine_volatility_scores(atr_score, realized_vol_score, band_width_score, regime_score)

        # Calculate confidence
        confidence = self.calculate_confidence(features, context)

        # Generate rationale
        rationale = self._generate_rationale(atr_score, realized_vol_score, band_width_score, regime_score, dir_score)

        # Prepare evidence
        evidence = {
            'atr_score': atr_score,
            'realized_vol_score': realized_vol_score,
            'band_width_score': band_width_score,
            'regime_score': regime_score,
            'atr_14': features.atr_14,
            'atr_5': features.atr_5,
            'realized_vol': features.realized_vol,
            'bb_width': features.bb_width,
            'keltner_width': features.keltner_width,
            'atr_price_ratio': features.atr_price_ratio
        }

        return AgentOutput(
            timeframe=self.timeframe,
            dir_score=dir_score,
            conf=confidence,
            rationale=rationale,
            evidence=evidence
        )

    def _calculate_atr_volatility(self, features: TechnicalFeatures) -> float:
        """Calculate volatility score based on ATR analysis."""

        atr_14 = features.atr_14
        atr_5 = features.atr_5
        atr_ratio = features.atr_price_ratio

        # ATR volatility analysis
        # Higher ATR indicates higher volatility
        atr_score = np.tanh(atr_ratio * 100)  # Normalize ATR/price ratio

        # Adjust based on ATR trend (5-period vs 14-period)
        if atr_5 > atr_14 * 1.2:  # Increasing volatility
            atr_score *= 1.2
        elif atr_5 < atr_14 * 0.8:  # Decreasing volatility
            atr_score *= 0.8

        return np.clip(atr_score, -1.0, 1.0)

    def _calculate_realized_volatility(self, features: TechnicalFeatures) -> float:
        """Calculate volatility score based on realized volatility."""

        realized_vol = features.realized_vol

        # Realized volatility analysis
        # Normalize to [-1, 1] range
        # Assuming realized_vol is in decimal form (e.g., 0.025 = 2.5%)
        realized_score = np.tanh(realized_vol * 20)  # Scale factor for normalization

        return realized_score

    def _calculate_band_width(self, features: TechnicalFeatures) -> float:
        """Calculate volatility score based on Bollinger Band and Keltner widths."""

        bb_width = features.bb_width
        keltner_width = features.keltner_width

        # Band width analysis
        # Wider bands indicate higher volatility
        bb_score = np.tanh(bb_width * 10)  # Normalize BB width
        keltner_score = np.tanh(keltner_width * 15)  # Normalize Keltner width

        # Combine band width scores
        band_score = (bb_score + keltner_score) / 2.0

        return np.clip(band_score, -1.0, 1.0)

    def _calculate_volatility_regime(self, features: TechnicalFeatures) -> float:
        """Calculate volatility regime score."""

        atr_ratio = features.atr_price_ratio
        realized_vol = features.realized_vol

        # Volatility regime classification
        if atr_ratio > 0.03 and realized_vol > 0.025:  # High volatility
            regime_score = 0.8
        elif atr_ratio > 0.02 and realized_vol > 0.015:  # Medium-high volatility
            regime_score = 0.4
        elif atr_ratio < 0.01 and realized_vol < 0.01:  # Low volatility
            regime_score = -0.6
        elif atr_ratio < 0.015 and realized_vol < 0.015:  # Medium-low volatility
            regime_score = -0.2
        else:  # Normal volatility
            regime_score = 0.0

        return np.clip(regime_score, -1.0, 1.0)

    def _combine_volatility_scores(self, atr_score: float, realized_vol_score: float,
                                  band_width_score: float, regime_score: float) -> float:
        """Combine individual volatility scores into final score."""

        # Weighted combination
        # ATR and realized vol get highest weights as they're most reliable
        combined_score = (
            atr_score * 0.4 +
            realized_vol_score * 0.3 +
            regime_score * 0.2 +
            band_width_score * 0.1
        )

        return np.clip(combined_score, -1.0, 1.0)

    def _generate_rationale(self, atr_score: float, realized_vol_score: float,
                           band_width_score: float, regime_score: float, dir_score: float) -> str:
        """Generate human-readable rationale for the volatility analysis."""

        # ATR description
        if atr_score > 0.5:
            atr_desc = "high ATR volatility"
        elif atr_score > 0.2:
            atr_desc = "moderate ATR volatility"
        elif atr_score < -0.5:
            atr_desc = "low ATR volatility"
        elif atr_score < -0.2:
            atr_desc = "moderate-low ATR volatility"
        else:
            atr_desc = "normal ATR volatility"

        # Realized volatility description
        if realized_vol_score > 0.5:
            realized_desc = "high realized volatility"
        elif realized_vol_score > 0.2:
            realized_desc = "moderate realized volatility"
        elif realized_vol_score < -0.5:
            realized_desc = "low realized volatility"
        elif realized_vol_score < -0.2:
            realized_desc = "moderate-low realized volatility"
        else:
            realized_desc = "normal realized volatility"

        # Overall volatility
        if dir_score > 0.5:
            volatility = "high volatility regime"
        elif dir_score > 0.2:
            volatility = "moderate-high volatility regime"
        elif dir_score < -0.5:
            volatility = "low volatility regime"
        elif dir_score < -0.2:
            volatility = "moderate-low volatility regime"
        else:
            volatility = "normal volatility regime"

        rationale = (
            f"ATR shows {atr_desc}, realized volatility indicates {realized_desc}. "
            f"Overall market is in a {volatility} "
            f"(ATR: {atr_score:.2f}, Realized: {realized_vol_score:.2f}, "
            f"Bands: {band_width_score:.2f}, Regime: {regime_score:.2f})"
        )

        return rationale

    def calculate_confidence(self, features: TechnicalFeatures, context: Dict[str, Any] = None) -> float:
        """Calculate confidence score for volatility analysis."""

        # Start with base confidence
        confidence = 0.5

        # Higher confidence with clear volatility signals
        if features.atr_price_ratio > 0.02:
            confidence += 0.2

        # Higher confidence with clear realized volatility
        if features.realized_vol > 0.015:
            confidence += 0.2

        # Higher confidence with clear band widths
        if features.bb_width > 0.05 or features.keltner_width > 0.04:
            confidence += 0.1

        # Ensure confidence is within bounds
        return min(max(confidence, 0.0), 1.0) 