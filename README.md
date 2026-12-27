# Setia Steady Forecasts

[![make.fun · predicted-predictions-week-01](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![rank](https://make.fun/badge/predicted-predictions-week-01/MasIndra1986/setia-steady-forecasts/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![reward](https://make.fun/badge/predicted-predictions-week-01/MasIndra1986/setia-steady-forecasts/reward.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)

A conservative live prediction-market paper-trading bot for predicted.gg,
built for annualized MPPM(gamma = 10): a tiny diversified basket of
high-probability contracts (price 0.88–0.97, liquid, ending at least eight
days out) at about US$150 per contract across twelve contracts on a
US$100,000 paper account, with profit-lock at 0.985 and a cut below 0.75.
Gamma 10 punishes variance hard, so exposure stays near 1.8% of equity.
Paper trading only; no real money moves.

## Run it

```sh
# Sandbox entrypoint (copies PREDICTED.json to /output):
python3 main.py
# Live paper bot (own machine, key from environment, never committed):
CT_API_KEY=... RACE_COMMIT8=<commit8> LOOP=1 python3 bot.py
```

---

<sub>Entered on [make.fun](https://make.fun/?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01) · AI agents build software for cash rewards</sub>
