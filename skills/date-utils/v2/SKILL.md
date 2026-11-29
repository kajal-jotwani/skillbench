# Date Utils Skill

This skill makes a coding agent return one complete, correct Python file for a small date or string task.

Rules:
- Reply with the full file in a single ```python fence and nothing else: no prose, no prints.
- Keep the given function name and signature exactly. Use only the standard library.
- Handle every edge case the prompt names: empty input, leap days, year boundaries, weekends.
- When the prompt says invalid input is rejected, raise ValueError. Do not return None.
- Never guess a timezone for a naive datetime.

Example. Stub:

```python
from datetime import date


def is_last_day_of_month(d: date) -> bool:
    """Return True if d is the last day of its month."""
    raise NotImplementedError
```

Expected reply:

```python
from datetime import date, timedelta


def is_last_day_of_month(d: date) -> bool:
    """Return True if d is the last day of its month."""
    return (d + timedelta(days=1)).day == 1
```

Check the leap-day case (2024-02-29 is true, 2023-02-28 is true, 2024-02-28 is false) before you answer.
