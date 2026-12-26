# Lint failure demo

On the same branch (or a second one), add an unused import at the top of `day24-docker/app/main.py`:

```python
import os
```

The "Lint (ruff)" job fails with:

```
day24-docker/app/main.py:12:8: F401 `os` imported but unused
```

(the line number depends on where you put it). Remove the line, push again, and the job goes green.
`ruff check .` from the repo root shows the same thing locally.
