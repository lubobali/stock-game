# Speed and memory of the perfect answer

Measured on an Apple M1 Pro with 16 GB, Python 3.12.16, December 22, 2026. All prices are made up. Other programs were open.

| Round | Runs | Middle time | Fastest to slowest | Highest memory |
|---|---:|---:|---:|---:|
| Normal: 5 stocks, 30 days, starts with $10,000 | 7 | 5.9 s | 4.5 to 6.3 s | 329 MB |
| Slow: 5 stocks, 30 days, starts with $10,000 and jumps close to the $100,000 limit on day 2 | 3 | 83.6 s | 83.1 to 83.7 s | 555 MB |
| Largest: 50 stocks, 250 days, close to the $100,000 limit all the time | 1 | 5,812 s (about 97 minutes) | one run only | 318 MB |

- The normal round has different prices in every run (seeds 1 to 7). The slow round is always the same.
- The largest round ran only once, and other heavy work ran on the same computer at the same time. The real time could be shorter.
- The time is only for finding the answer. The memory is for the whole program, including playing the answer once.
- More money, more rising stocks and more days usually take longer. The slow round is hard on purpose, but we did not prove that no round is slower.

Run it again:

```
cd engine
uv run --locked python tools/measure.py normal 7
uv run --locked python tools/measure.py slow 3
uv run --locked python tools/measure.py largest 1
```
