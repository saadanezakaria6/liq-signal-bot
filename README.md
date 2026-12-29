# LIQ Signal Bot (Demo)

Gold (XAUUSD) M5 signal bot based on the LIQ Sweep Hunter strategy. It runs free on GitHub Actions every 15 minutes and sends signals to Telegram with Entry, TP1, TP2, and SL, plus result updates when TP or SL is hit. Paper balance $150, risk 1% per trade. Demo only, no real money.

## Strategy
Liquidity sweep (trailing stop + swing break), volume profile dominance, cumulative delta confirmation, and rejection entry. EMA20/50 trend filter, maximum stop $9.

## Backtest (60 days, XAUUSD M5)
36 trades, TP1 win rate 58.3% in both halves, total +7.5R before spread and fees. Historical result, not a guarantee of future performance.

## Setup
1. Create a Telegram bot with @BotFather and get the token.
2. Message your bot, then get your chat ID from @userinfobot.
3. In this repository, go to Settings, Secrets and variables, Actions, and add two secrets: TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID. Never put the token in code or chat.
4. The workflow runs automatically every 15 minutes. You can also run it manually from the Actions tab.

## Notes
GitHub Actions can start a few minutes late, so signals may arrive slightly after the candle close. Results are recorded in trades.csv and state.json. Demo only.
