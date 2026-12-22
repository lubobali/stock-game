# Speed and memory of the perfect answer

Measured on an Apple M1 Pro with 16 GB, Python 3.12.16, December 22, 2026. All prices are made up. Every run is a new process. Other programs were open.

| Round | Runs | Middle time | Fastest to slowest | Highest memory |
|---|---:|---:|---:|---:|
| Normal: 5 stocks, 30 days, starts with $10,000 | 7 | 5.7 s | 4.7 to 6.2 s | 345 MB |
| Slow: 5 stocks, 30 days, always close to the $100,000 limit | 3 | 68.2 s | 68.0 to 68.7 s | 332 MB |

The time grows with the money, the number of rising stocks and the number of days. The slow round is hard on purpose, but we did not prove that no round is slower.

Run it again: `python tools/measure.py normal 7`
