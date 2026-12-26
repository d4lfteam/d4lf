import json
from math import ceil
from pathlib import Path
from statistics import median
from time import perf_counter_ns
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

samples: dict[str, Sequence[Sequence[float]]] = {}


def compare[T](name: str, original: Callable[[int], T], candidate: Callable[[int], T], rounds: int = 31) -> None:
    pairs = []
    for i in range(rounds + 1):
        row = [0.0, 0.0]
        outputs: list[T | None] = [None, None]
        for k in (i % 2, 1 - i % 2):
            fn = (original, candidate)[k]
            start = perf_counter_ns()
            result = fn(i)
            elapsed = perf_counter_ns() - start
            outputs[k] = result
            row[k] = elapsed / 1e6
        if outputs[0] != outputs[1]:
            raise ValueError((name, i, outputs))
        if i:
            pairs.append(row)
    report(name, pairs)


def report(name: str, pairs: Sequence[Sequence[float]]) -> None:
    samples[name] = pairs
    a, b = zip(*pairs, strict=True)
    print(
        name,
        len(a),
        median(a),
        median(b),
        median(a) / median(b),
        *(sorted(x)[ceil(len(x) * 0.95) - 1] for x in (a, b)),
        flush=True,
    )


def save(name: str) -> None:
    Path(f".venv/{name}.json").write_text(json.dumps(samples))
