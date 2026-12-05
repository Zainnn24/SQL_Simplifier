# Calcite and Terra comparison

Each repetition pairs one Calcite candidate per task with the archived Terra results.

| Repeat | Method | Equivalent | Strict | Nodes removed | Total reduction | Mean reduction |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 1 | Calcite | 80/80 | 47/80 | 219 | 21.24% | 25.49% |
| 1 | Terra first | 77/80 | 77/80 | 469 | 45.49% | 49.74% |
| 1 | Terra final | 80/80 | 80/80 | 485 | 47.04% | 50.78% |
| 2 | Calcite | 80/80 | 47/80 | 219 | 21.24% | 25.49% |
| 2 | Terra first | 78/80 | 78/80 | 476 | 46.17% | 50.22% |
| 2 | Terra final | 80/80 | 80/80 | 484 | 46.94% | 50.74% |
| 3 | Calcite | 80/80 | 47/80 | 219 | 21.24% | 25.49% |
| 3 | Terra first | 78/80 | 78/80 | 477 | 46.27% | 50.26% |
| 3 | Terra final | 80/80 | 80/80 | 485 | 47.04% | 50.78% |

## Latency and resources

| Repeat | Measurement | Timed tasks | Median ms | P95 ms | Calls | Input tokens | Output tokens |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | Calcite attempt | 80/80 | 14.057 | 18.241 | - | - | - |
| 1 | Terra attempt | 80/80 | 1252.511 | 2240.440 | 80 | 14042 | 1822 |
| 1 | Calcite end to end | 80/80 | 20.245 | 26.398 | - | - | - |
| 1 | Terra end to end | 80/80 | 1287.012 | 2540.413 | 83 | 14614 | 1920 |
| 2 | Calcite attempt | 80/80 | 14.057 | 18.241 | - | - | - |
| 2 | Terra attempt | 80/80 | 1043.755 | 1745.091 | 80 | 14042 | 1847 |
| 2 | Calcite end to end | 80/80 | 20.245 | 26.398 | - | - | - |
| 2 | Terra end to end | 80/80 | 1059.197 | 1894.092 | 82 | 14435 | 1920 |
| 3 | Calcite attempt | 80/80 | 14.057 | 18.241 | - | - | - |
| 3 | Terra attempt | 80/80 | 1031.344 | 1414.976 | 80 | 14042 | 1830 |
| 3 | Calcite end to end | 80/80 | 20.245 | 26.398 | - | - | - |
| 3 | Terra end to end | 80/80 | 1051.963 | 1463.717 | 82 | 14434 | 1905 |

The Calcite JVM took 594.158 ms to start before warm-up.

The comparison JSON includes outcomes, per-family metrics and paired cases.
