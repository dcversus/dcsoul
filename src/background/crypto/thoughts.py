"""
Crypto Thoughts Background Service
PRP-014: Smart Notification and Alert System - Crypto Analysis Module

Generates cryptocurrency market analysis and insights using market data APIs.
Provides scheduled crypto thoughts generation with market sentiment analysis.
"""

import logging
from datetime import datetime
from typing import Union

import aiohttp

from src.core.services.llm_service import LLMService
from src.infrastructure.cache.redis_service import RedisService

logger = logging.getLogger(__name__)


class CryptoMarketData:
    """Container for cryptocurrency market data."""

    def __init__(
        self,
        symbol: str,
        price: float,
        price_change_24h: float,
        market_cap: float,
        volume_24h: float,
        circulating_supply: Union[float, None] = None,
        all_time_high: Union[float, None] = None,
        all_time_high_date: Union[str, None] = None,
        last_updated: Union[str, None] = None,
    ):
        self.symbol = symbol.upper()
        self.price = price
        self.price_change_24h = price_change_24h
        self.market_cap = market_cap
        self.volume_24h = volume_24h
        self.circulating_supply = circulating_supply
        self.all_time_high = all_time_high
        self.all_time_high_date = all_time_high_date
        self.last_updated = last_updated


class MarketSentiment:
    """Market sentiment analysis result."""

    def __init__(
        self,
        overall_sentiment: str,  # bullish, bearish, neutral
        confidence_score: float,  # 0-1
        key_factors: list[str],
        risk_level: str,  # low, medium, high
        volatility_index: Union[float, None] = None,
        market_outlook: Union[str, None] = None,
    ):
        self.overall_sentiment = overall_sentiment
        self.confidence_score = confidence_score
        self.key_factors = key_factors
        self.risk_level = risk_level
        self.volatility_index = volatility_index
        self.market_outlook = market_outlook


class CryptoThoughts:
    """Generated crypto thoughts with market analysis."""

    def __init__(
        self,
        market_analysis: str,
        sentiment: MarketSentiment,
        top_performers: list[str],
        worst_performers: list[str],
        notable_events: list[str],
        investment_insights: str,
        risk_disclaimer: str,
        generated_at: str,
        confidence_score: float = 0.8,
    ):
        self.market_analysis = market_analysis
        self.sentiment = sentiment
        self.top_performers = top_performers
        self.worst_performers = worst_performers
        self.notable_events = notable_events
        self.investment_insights = investment_insights
        self.risk_disclaimer = risk_disclaimer
        self.generated_at = generated_at
        self.confidence_score = confidence_score


class CryptoThoughtsService:
    """
    Service for generating cryptocurrency market analysis and insights.

    This service provides:
    - Real-time market data fetching from multiple APIs
    - Sentiment analysis using LLM
    - Scheduled thoughts generation (twice daily)
    - Market trend identification
    - Risk assessment and investment insights
    """

    def __init__(self, redis_service: RedisService):
        """Initialize crypto thoughts service."""
        self.redis = redis_service
        self.llm_service = LLMService()

        # API configurations
        self.coinmarketcap_key = None  # Set from environment
        self.coingecko_base_url = "https://api.coingecko.com/api/v3"

        # Top cryptocurrencies to track
        self.top_cryptos = [
            "bitcoin",
            "ethereum",
            "binancecoin",
            "cardano",
            "solana",
            "polkadot",
            "avalanche-2",
            "chainlink",
            "polygon",
            "uniswap",
        ]

        # Cache settings
        self.cache_ttl = 1800  # 30 minutes
        self.cache_key_prefix = "crypto:thoughts"

    async def generate_crypto_thoughts(
        self, force_refresh: bool = False
    ) -> CryptoThoughts:
        """
        Generate comprehensive crypto market analysis.

        Args:
            force_refresh: Force refresh of cached data

        Returns:
            CryptoThoughts object with market analysis
        """
        try:
            # Check cache first
            if not force_refresh:
                cached_thoughts = await self._get_cached_thoughts()
                if cached_thoughts:
                    logger.info("Returning cached crypto thoughts")
                    return cached_thoughts

            logger.info("Generating new crypto thoughts...")

            # Fetch market data
            market_data = await self._fetch_market_data()
            if not market_data:
                raise ValueError("Failed to fetch market data")

            # Analyze market sentiment
            sentiment = await self._analyze_market_sentiment(market_data)

            # Generate market analysis using LLM
            market_analysis = await self._generate_market_analysis(
                market_data, sentiment
            )

            # Identify top and worst performers
            top_performers, worst_performers = self._identify_performers(market_data)

            # Fetch notable market events
            notable_events = await self._fetch_market_events()

            # Generate investment insights
            investment_insights = await self._generate_investment_insights(
                market_data, sentiment, top_performers
            )

            # Create risk disclaimer
            risk_disclaimer = self._generate_risk_disclaimer()

            # Create thoughts object
            thoughts = CryptoThoughts(
                market_analysis=market_analysis,
                sentiment=sentiment,
                top_performers=top_performers,
                worst_performers=worst_performers,
                notable_events=notable_events,
                investment_insights=investment_insights,
                risk_disclaimer=risk_disclaimer,
                generated_at=datetime.utcnow().isoformat(),
            )

            # Cache the results
            await self._cache_thoughts(thoughts)

            logger.info("Crypto thoughts generated successfully")
            return thoughts

        except Exception as e:
            logger.error(f"Failed to generate crypto thoughts: {e}")
            # Return fallback thoughts
            return await self._generate_fallback_thoughts()

    async def _fetch_market_data(self) -> list[CryptoMarketData]:
        """Fetch market data from CoinGecko API."""
        try:
            async with aiohttp.ClientSession() as session:
                # Fetch data for top cryptocurrencies
                vs_currencies = "usd"
                order = "market_cap_desc"
                per_page = 20
                page = 1

                url = (
                    f"{self.coingecko_base_url}/coins/markets"
                    f"?vs_currency={vs_currencies}"
                    f"&order={order}"
                    f"&per_page={per_page}"
                    f"&page={page}"
                    f"&sparkline=false"
                    f"&price_change_percentage=24h"
                )

                async with session.get(url) as response:
                    if response.status != 200:
                        logger.error(f"CoinGecko API error: {response.status}")
                        return []

                    data = await response.json()
                    market_data = []

                    for coin in data:
                        crypto_data = None
                        try:
                            crypto_data = CryptoMarketData(
                                symbol=coin.get("symbol", ""),
                                price=float(coin.get("current_price", 0)),
                                price_change_24h=float(
                                    coin.get("price_change_percentage_24h", 0)
                                ),
                                market_cap=float(coin.get("market_cap", 0)),
                                volume_24h=float(coin.get("total_volume", 0)),
                                circulating_supply=coin.get("circulating_supply"),
                                all_time_high=coin.get("ath"),
                                all_time_high_date=coin.get("ath_date"),
                                last_updated=coin.get("last_updated"),
                            )
                            market_data.append(crypto_data)
                        except (ValueError, TypeError) as e:
                            logger.warning(f"Error parsing coin data: {e}")
                            continue

                    return market_data

        except Exception as e:
            logger.error(f"Error fetching market data: {e}")
            return []

    async def _analyze_market_sentiment(
        self, market_data: list[CryptoMarketData]
    ) -> MarketSentiment:
        """Analyze market sentiment based on market data."""
        try:
            if not market_data:
                return MarketSentiment(
                    overall_sentiment="neutral",
                    confidence_score=0.0,
                    key_factors=["Insufficient data"],
                    risk_level="high",
                    market_outlook="Unclear due to lack of data",
                )

            # Calculate sentiment indicators
            positive_changes = sum(
                1 for crypto in market_data if crypto.price_change_24h > 0
            )
            negative_changes = sum(
                1 for crypto in market_data if crypto.price_change_24h < 0
            )
            total_changes = positive_changes + negative_changes

            avg_change = sum(crypto.price_change_24h for crypto in market_data) / len(
                market_data
            )

            # Calculate volatility (standard deviation of changes)
            variance = sum(
                (crypto.price_change_24h - avg_change) ** 2 for crypto in market_data
            ) / len(market_data)
            volatility = variance**0.5

            # Determine overall sentiment
            if total_changes == 0:
                sentiment = "neutral"
                confidence = 0.0
            else:
                positive_ratio = positive_changes / total_changes
                if positive_ratio > 0.6:
                    sentiment = "bullish"
                    confidence = min(positive_ratio, 0.9)
                elif positive_ratio < 0.4:
                    sentiment = "bearish"
                    confidence = min(1 - positive_ratio, 0.9)
                else:
                    sentiment = "neutral"
                    confidence = 0.5

            # Determine risk level based on volatility
            if volatility < 2:
                risk_level = "low"
            elif volatility < 5:
                risk_level = "medium"
            else:
                risk_level = "high"

            # Generate key factors
            key_factors = []
            if positive_changes > negative_changes:
                key_factors.append(
                    f"{positive_changes} coins showing positive movement"
                )
            else:
                key_factors.append(
                    f"{negative_changes} coins showing negative movement"
                )

            if abs(avg_change) > 5:
                key_factors.append(
                    f"Strong {'upward' if avg_change > 0 else 'downward'} trend"
                )

            if volatility > 5:
                key_factors.append("High market volatility detected")

            # Generate market outlook
            outlook = self._generate_market_outlook(sentiment, avg_change, volatility)

            return MarketSentiment(
                overall_sentiment=sentiment,
                confidence_score=confidence,
                key_factors=key_factors,
                risk_level=risk_level,
                volatility_index=volatility,
                market_outlook=outlook,
            )

        except Exception as e:
            logger.error(f"Error analyzing market sentiment: {e}")
            return MarketSentiment(
                overall_sentiment="neutral",
                confidence_score=0.0,
                key_factors=["Analysis error occurred"],
                risk_level="high",
                market_outlook="Analysis unavailable",
            )

    def _generate_market_outlook(
        self, sentiment: str, avg_change: float, volatility: float
    ) -> str:
        """Generate market outlook based on sentiment and indicators."""
        _ = avg_change  # Unused parameter - kept for interface compatibility
        if sentiment == "bullish":
            if volatility < 3:
                return "Steady upward trend expected"
            else:
                return "Bullish but with high volatility - caution advised"
        elif sentiment == "bearish":
            if volatility < 3:
                return "Downward trend likely to continue"
            else:
                return "Bearish with high volatility - recovery possible"
        else:
            if volatility < 2:
                return "Market stable, awaiting direction"
            else:
                return "Uncertain market with high volatility"

    async def _generate_market_analysis(
        self, market_data: list[CryptoMarketData], sentiment: MarketSentiment
    ) -> str:
        """Generate detailed market analysis using LLM."""
        try:
            # Prepare market data summary
            market_summary = {
                "total_coins": len(market_data),
                "avg_price_change": sum(c.price_change_24h for c in market_data)
                / len(market_data),
                "top_gainer": max(market_data, key=lambda x: x.price_change_24h).symbol
                if market_data
                else "N/A",
                "top_loser": min(market_data, key=lambda x: x.price_change_24h).symbol
                if market_data
                else "N/A",
                "sentiment": sentiment.overall_sentiment,
                "risk_level": sentiment.risk_level,
                "volatility": sentiment.volatility_index,
            }

            prompt = f"""
            Analyze the following cryptocurrency market data and provide insights:

            Market Summary:
            - Total coins analyzed: {market_summary["total_coins"]}
            - Average 24h price change: {market_summary["avg_price_change"]:.2f}%
            - Top performer: {market_summary["top_gainer"]}
            - Worst performer: {market_summary["top_loser"]}
            - Overall sentiment: {market_summary["sentiment"]}
            - Risk level: {market_summary["risk_level"]}
            - Volatility index: {market_summary["volatility"]:.2f}

            Provide a concise market analysis covering:
            1. Current market conditions
            2. Key trends and patterns
            3. Notable movements
            4. Short-term outlook

            Keep it informative but accessible. Focus on actionable insights.
            """

            response = await self.llm_service.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=300,
                temperature=0.3,
            )

            content = response.choices[0].message.content
            return content.strip() if content else "No analysis content generated"

        except Exception as e:
            logger.error(f"Error generating market analysis: {e}")
            return f"Market analysis unavailable due to technical issues. Error: {e!s}"

    def _identify_performers(
        self, market_data: list[CryptoMarketData]
    ) -> tuple[list[str], list[str]]:
        """Identify top and worst performing cryptocurrencies."""
        if not market_data:
            return [], []

        # Sort by price change
        sorted_data = sorted(
            market_data, key=lambda x: x.price_change_24h, reverse=True
        )

        top_performers = [
            coin.symbol for coin in sorted_data[:5] if coin.price_change_24h > 0
        ]
        worst_performers = [
            coin.symbol for coin in sorted_data[-5:] if coin.price_change_24h < 0
        ]

        return top_performers, worst_performers

    async def _fetch_market_events(self) -> list[str]:
        """Fetch notable market events (placeholder implementation)."""
        # In a real implementation, this would fetch from news APIs
        return [
            "Regular market analysis",
            "Monitoring volatility trends",
            "Tracking institutional movements",
        ]

    async def _generate_investment_insights(
        self,
        market_data: list[CryptoMarketData],
        sentiment: MarketSentiment,
        top_performers: list[str],
    ) -> str:
        """Generate investment insights using LLM."""
        _ = market_data  # Unused parameter - kept for interface compatibility
        try:
            prompt = f"""
            Based on the current market analysis:
            - Market sentiment: {sentiment.overall_sentiment}
            - Risk level: {sentiment.risk_level}
            - Top performers: {
                ", ".join(top_performers[:3]) if top_performers else "None"
            }

            Provide brief investment insights covering:
            1. Current market opportunities
            2. Risk considerations
            3. Portfolio suggestions
            4. Important reminders

            Keep it educational and risk-aware. Never provide direct financial advice.
            """

            response = await self.llm_service.client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{"role": "user", "content": prompt}],
                max_tokens=200,
                temperature=0.3,
            )

            content = response.choices[0].message.content
            return content.strip() if content else "No investment insights generated"

        except Exception as e:
            logger.error(f"Error generating investment insights: {e}")
            return "Investment insights unavailable at this time."

    def _generate_risk_disclaimer(self) -> str:
        """Generate standard risk disclaimer."""
        return (
            "[WARNING] **Risk Disclaimer**: This analysis is for informational "
            "only and does not constitute financial advice. Cryptocurrency markets are "
            "highly volatile and risky. Never invest more than you can afford to lose. "
            "Always do your own research before making investment decisions."
        )

    async def _cache_thoughts(self, thoughts: CryptoThoughts) -> None:
        """Cache crypto thoughts in Redis."""
        try:
            cache_key = f"{self.cache_key_prefix}:latest"
            thoughts_data = {
                "market_analysis": thoughts.market_analysis,
                "sentiment": {
                    "overall_sentiment": thoughts.sentiment.overall_sentiment,
                    "confidence_score": thoughts.sentiment.confidence_score,
                    "key_factors": thoughts.sentiment.key_factors,
                    "risk_level": thoughts.sentiment.risk_level,
                    "market_outlook": thoughts.sentiment.market_outlook,
                },
                "top_performers": thoughts.top_performers,
                "worst_performers": thoughts.worst_performers,
                "notable_events": thoughts.notable_events,
                "investment_insights": thoughts.investment_insights,
                "risk_disclaimer": thoughts.risk_disclaimer,
                "generated_at": thoughts.generated_at,
                "confidence_score": thoughts.confidence_score,
            }

            await self.redis.set_json(cache_key, thoughts_data, self.cache_ttl)

        except Exception as e:
            logger.error(f"Error caching crypto thoughts: {e}")

    async def _get_cached_thoughts(self) -> Union[CryptoThoughts, None]:
        """Get cached crypto thoughts from Redis."""
        try:
            cache_key = f"{self.cache_key_prefix}:latest"
            cached_data = await self.redis.get_json(cache_key)

            if not cached_data:
                return None

            # Reconstruct sentiment
            sentiment_data = cached_data["sentiment"]
            sentiment = MarketSentiment(
                overall_sentiment=sentiment_data["overall_sentiment"],
                confidence_score=sentiment_data["confidence_score"],
                key_factors=sentiment_data["key_factors"],
                risk_level=sentiment_data["risk_level"],
                market_outlook=sentiment_data["market_outlook"],
            )

            # Reconstruct thoughts
            return CryptoThoughts(
                market_analysis=cached_data["market_analysis"],
                sentiment=sentiment,
                top_performers=cached_data["top_performers"],
                worst_performers=cached_data["worst_performers"],
                notable_events=cached_data["notable_events"],
                investment_insights=cached_data["investment_insights"],
                risk_disclaimer=cached_data["risk_disclaimer"],
                generated_at=cached_data["generated_at"],
                confidence_score=cached_data["confidence_score"],
            )

        except Exception as e:
            logger.error(f"Error getting cached crypto thoughts: {e}")
            return None

    async def _generate_fallback_thoughts(self) -> CryptoThoughts:
        """Generate fallback thoughts when data fetching fails."""
        fallback_sentiment = MarketSentiment(
            overall_sentiment="neutral",
            confidence_score=0.0,
            key_factors=["Market data unavailable"],
            risk_level="high",
            market_outlook="Unable to determine due to technical issues",
        )

        return CryptoThoughts(
            market_analysis=(
                "Market analysis is currently unavailable due to technical "
                "difficulties with data sources. Please try again later."
            ),
            sentiment=fallback_sentiment,
            top_performers=[],
            worst_performers=[],
            notable_events=["Technical difficulties"],
            investment_insights=(
                "Investment insights are unavailable at this time due to technical "
                "issues."
            ),
            risk_disclaimer=self._generate_risk_disclaimer(),
            generated_at=datetime.utcnow().isoformat(),
            confidence_score=0.0,
        )


# Global service instance
crypto_thoughts_service: Union[CryptoThoughtsService, None] = None


def get_crypto_thoughts_service(redis_service: RedisService) -> CryptoThoughtsService:
    """Get or create the crypto thoughts service instance."""
    global crypto_thoughts_service
    if crypto_thoughts_service is None:
        crypto_thoughts_service = CryptoThoughtsService(redis_service)
    return crypto_thoughts_service
