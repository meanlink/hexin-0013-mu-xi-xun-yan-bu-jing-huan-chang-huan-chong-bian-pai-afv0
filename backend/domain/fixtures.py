from datetime import date, timedelta
from random import Random

SHOW = {
    "code": "RIVER-26",
    "title": "折柳去山那边 · 江堤小剧场站",
    "venue": "江堤小剧场",
    "venue_class": "blackbox",
    "changeover_budget_seconds": 270,
}

CUES = (
    ("CUE-02", "渡口", 4, 3, 10, 6, 85),
    ("CUE-03", "客栈后墙", 8, 4, 18, 10, 100),
    ("CUE-04", "夜车", 5, 5, 15, 4, 95),
)


def timing_samples():
    generator = Random(261125)
    first_day = date(2026, 9, 6)
    for venue_class, prefix, offset in (("blackbox", "BX", 0), ("proscenium", "PR", 7)):
        for session in range(12):
            for take in range(6):
                panels = generator.randint(1, 10)
                crew = generator.randint(2, 7)
                crossing = generator.randint(3, 30)
                hold = generator.randint(0, 24)
                unpredictable_pause = generator.choice((-6, -4, -1, 0, 2, 4, 7, 13))
                elapsed = round(
                    16 + 1.6 * panels + 5.2 * panels / crew + crossing * 1.1
                    + hold + offset + unpredictable_pause
                )
                yield {
                    "sample_code": f"{prefix}-{session + 1:02d}-{take + 1:02d}",
                    "rehearsal_ref": f"{prefix}- rehearsal register {session + 1:02d}",
                    "venue_class": venue_class,
                    "measured_on": first_day + timedelta(days=session * 3),
                    "panels": panels,
                    "crew": crew,
                    "crossing_m": crossing,
                    "hold_seconds": hold,
                    "elapsed_seconds": elapsed,
                }
