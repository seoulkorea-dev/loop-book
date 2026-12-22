"""동일한 입력·한도에서 모의 작성기 두 전략을 반복 비교한다."""
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from time import perf_counter
from loop_demo import run

for mode in ("blind", "repair"):
    successes, rounds, times = [], [], []
    with TemporaryDirectory() as directory:
        for index in range(10):
            start = perf_counter()
            state = run(Path(directory) / f"{index}.json", mode=mode, budget=3)
            times.append(perf_counter() - start)
            successes.append(state["status"] == "completed")
            rounds.append(state["round"])
    print(f"{mode}: success={sum(successes)}/10, mean_rounds={mean(rounds):.1f}, mean_ms={mean(times)*1000:.3f}")
