"""Лабораторна 4, Крок 2: аналіз сеансів у Spark і порівняння стратегій.

Що робить скрипт:
  1. читає Parquet-лог (user_id, session_id, event_timestamp) у Spark;
  2. базовий алгоритм: groupBy(user_id, session_id) -> MAX-MIN -> середнє;
  3. стратегія A «високе перетасування»: зайвий repartition(200) перед groupBy;
  4. стратегія B «низьке перетасування»: один hash-repartition на кількість
     ядер за ключем групування (подальша агрегація локальна);
  5. вимірює медіанний час (без I/O — джерело закешоване) та байти/записи
     перетасування через Spark REST API (http://<ui>/api/v1/...);
  6. закон Амдала: baseline і стратегія B на local[1], local[2], local[4],
     local[8], апроксимація послідовної частки s та максимального прискорення;
  7. data skew: набір, де один користувач має ~90% сеансів; виявлення за
     тривалістю задач reduce-стадії; пом'якшення через «сіль» (salt) і
     групування за унікальним session_id.

Результат: data/lab4/metrics/analysis.json (усі числа для звіту).
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import statistics
import time
import urllib.error
import urllib.request

os.environ.setdefault("JAVA_HOME", r"C:\Program Files\Java\jdk-23")

from pyspark.sql import SparkSession, functions as F  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "lab4"
OUT = DATA / "metrics" / "analysis.json"

BASE_MS = 1_760_000_000_000
SHUFFLE_PARTS = 200
SKEW_PARTS = 32


def build_session(master: str, app_name: str) -> SparkSession:
    spark = (
        SparkSession.builder.master(master)
        .appName(app_name)
        .config("spark.driver.extraJavaOptions", "-Djava.security.manager=allow")
        .config("spark.executor.extraJavaOptions", "-Djava.security.manager=allow")
        .config("spark.sql.adaptive.enabled", "false")   # фіксовані 200 розділів
        .config("spark.sql.shuffle.partitions", str(SHUFFLE_PARTS))
        .config("spark.ui.enabled", "true")
        .config("spark.ui.showConsoleProgress", "false")
        .config("spark.driver.memory", "4g")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def event_files(directory: Path) -> list[str]:
    files = sorted(directory.glob("part-*.parquet"))
    if not files:
        raise FileNotFoundError(f"Немає parquet-файлів у {directory}")
    return [str(path) for path in files]


def read_events(spark: SparkSession, directory: Path):
    # Читаємо файли явно: на Windows без winutils каталог-джерело не відкривається.
    return spark.read.parquet(*event_files(directory))


class RestMetrics:
    """Знімки стадій Spark через REST API (байти перетасування, задачі)."""

    def __init__(self, spark: SparkSession):
        base = spark.sparkContext.uiWebUrl or "http://localhost:4040"
        self.app_id = spark.sparkContext.applicationId
        self.url = f"{base}/api/v1/applications/{self.app_id}"

    def _get(self, path: str):
        with urllib.request.urlopen(self.url + path, timeout=15) as response:
            return json.loads(response.read().decode("utf-8"))

    def snapshot(self) -> list[dict]:
        return self._get("/stages")

    def details(self, stages: list[dict]) -> list[dict]:
        result = []
        for stage in stages:
            info = {
                "stage_id": stage["stageId"],
                "name": stage.get("name", "")[:120],
                "status": stage.get("status"),
                "num_tasks": stage.get("numTasks", 0),
                "shuffle_write_bytes": stage.get("shuffleWriteBytes", 0),
                "shuffle_write_records": stage.get("shuffleWriteRecords", 0),
                "shuffle_read_bytes": stage.get("shuffleReadBytes", 0),
                "shuffle_read_records": stage.get("shuffleReadRecords", 0),
                "input_bytes": stage.get("inputBytes", 0),
                "output_bytes": stage.get("outputBytes", 0),
                "durations_ms": [],
                "records_read": [],
            }
            if stage.get("numTasks", 0) > 0:
                try:
                    detail = self._get(
                        f"/stages/{stage['stageId']}/{stage.get('attemptId', 0)}"
                    )
                    tasks = detail.get("tasks") or {}
                    info["durations_ms"] = sorted(
                        int(task.get("duration", 0)) for task in tasks.values()
                    )
                    info["records_read"] = sorted(
                        int(
                            ((task.get("taskMetrics") or {})
                             .get("shuffleReadMetrics") or {})
                            .get("recordsRead", 0)
                        )
                        for task in tasks.values()
                    )
                except (urllib.error.URLError, TimeoutError, ValueError):
                    pass
            result.append(info)
        return result


def new_stages(before: list[dict], after: list[dict]) -> list[dict]:
    known = {stage["stageId"] for stage in before}
    return [stage for stage in after if stage["stageId"] not in known]


def summarize(stages: list[dict]) -> dict:
    return {
        "stages": len(stages),
        "tasks": sum(stage["num_tasks"] for stage in stages),
        "shuffle_write_bytes": sum(stage["shuffle_write_bytes"] for stage in stages),
        "shuffle_write_records": sum(stage["shuffle_write_records"] for stage in stages),
        "shuffle_read_bytes": sum(stage["shuffle_read_bytes"] for stage in stages),
        "shuffle_read_records": sum(stage["shuffle_read_records"] for stage in stages),
        "input_bytes": sum(stage["input_bytes"] for stage in stages),
    }


def pick_reduce_stage(stages: list[dict]) -> dict | None:
    """Стадія фінальної агрегації: найбільше задач і читання з shuffle."""
    candidates = [
        stage for stage in stages
        if stage["num_tasks"] >= 2 and stage["shuffle_read_records"] > 0
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda stage: stage["num_tasks"])


def task_stats(durations: list[int]) -> dict:
    if not durations:
        return {}
    ordered = sorted(durations)
    count = len(ordered)
    p95_index = min(count - 1, int(round(0.95 * (count - 1))))
    median = statistics.median(ordered)
    return {
        "count": count,
        "min_ms": ordered[0],
        "median_ms": median,
        "p95_ms": ordered[p95_index],
        "max_ms": ordered[-1],
        "mean_ms": round(statistics.fmean(ordered), 1),
        "max_over_median": round(ordered[-1] / median, 2) if median else None,
    }


def records_stats(records: list[int]) -> dict:
    if not records:
        return {}
    ordered = sorted(records)
    median = statistics.median(ordered)
    return {
        "median": median,
        "max": ordered[-1],
        "total": sum(ordered),
        "max_over_median": round(ordered[-1] / median, 2) if median else None,
        "max_share": round(ordered[-1] / sum(ordered), 4) if sum(ordered) else None,
    }


def benchmark(fn, metrics: RestMetrics, runs: int) -> dict:
    """Прогрів + `runs` вимірювань; повертає медіану та метрики останнього."""
    value = fn()
    samples = []
    last_stages: list[dict] = []
    for _ in range(runs):
        before = metrics.snapshot()
        started = time.perf_counter()
        value = fn()
        elapsed = time.perf_counter() - started
        stages = metrics.details(new_stages(before, metrics.snapshot()))
        samples.append({"seconds": round(elapsed, 3), **summarize(stages)})
        last_stages = stages

    reduce_stage = pick_reduce_stage(last_stages)
    return {
        "value": value,
        "seconds_median": round(statistics.median(s["seconds"] for s in samples), 3),
        "seconds_runs": [s["seconds"] for s in samples],
        "shuffle_write_bytes": int(statistics.median(
            s["shuffle_write_bytes"] for s in samples)),
        "shuffle_write_records": int(statistics.median(
            s["shuffle_write_records"] for s in samples)),
        "shuffle_read_bytes": int(statistics.median(
            s["shuffle_read_bytes"] for s in samples)),
        "tasks": int(statistics.median(s["tasks"] for s in samples)),
        "stages": int(statistics.median(s["stages"] for s in samples)),
        "reduce_stage": (
            {
                "stage_id": reduce_stage["stage_id"],
                "num_tasks": reduce_stage["num_tasks"],
                "task_stats": task_stats(reduce_stage["durations_ms"]),
                "records_stats": records_stats(reduce_stage["records_read"]),
            }
            if reduce_stage else None
        ),
    }


# ---------------------------------------------------------------- алгоритми

def session_durations(df):
    return df.groupBy("user_id", "session_id").agg(
        (F.max("event_timestamp") - F.min("event_timestamp")).alias("duration_ms")
    )


def average_duration(durations) -> float:
    return durations.agg(F.avg("duration_ms").alias("avg")).first()[0]


def algo_baseline(df) -> float:
    """Алгоритм 1: типові налаштування Spark (200 shuffle-розділів)."""
    return average_duration(session_durations(df))


def algo_high_shuffle(df, parts: int = SHUFFLE_PARTS) -> float:
    """Стратегія A: зайвий повний repartition(200) перед групуванням."""
    repartitioned = df.repartition(parts)
    return average_duration(session_durations(repartitioned))


def algo_low_shuffle(df, cores: int) -> float:
    """Стратегія B: один hash-repartition за ключем на кількість ядер.

    Після такого розподілу групуюча агрегація виконується локально в межах
    розділу — Spark не робить другого Exchange.
    """
    repartitioned = df.repartition(cores, "user_id", "session_id")
    return average_duration(session_durations(repartitioned))


def algo_salted(df, buckets: int = SKEW_PARTS) -> int:
    """Пом'якшення skew: додаємо до ключа «сіль» від session_id."""
    salted = df.withColumn(
        "salt", F.pmod(F.xxhash64("session_id"), F.lit(buckets))
    )
    repartitioned = salted.repartition(buckets, "user_id", "salt")
    counts = repartitioned.groupBy("user_id", "salt").agg(
        F.count("*").alias("events")
    )
    return counts.agg(F.sum("events")).first()[0]


def algo_session_key(df) -> int:
    """Пом'якшення skew: розподіл за унікальним session_id."""
    repartitioned = df.repartition(SKEW_PARTS, "session_id")
    counts = repartitioned.groupBy("session_id").agg(F.count("*").alias("events"))
    return counts.agg(F.sum("events")).first()[0]


def algo_skew_naive(df) -> int:
    """Наївний розподіл за user_id: 90% подій одного користувача — в 1 розділі."""
    repartitioned = df.repartition(SKEW_PARTS, "user_id")
    counts = repartitioned.groupBy("user_id").agg(F.count("*").alias("events"))
    return counts.agg(F.sum("events")).first()[0]


def physical_plan(df, operation: str) -> dict:
    if operation == "high":
        frame = session_durations(df.repartition(SHUFFLE_PARTS))
    elif operation == "low":
        frame = session_durations(df.repartition(4, "user_id", "session_id"))
    else:
        frame = session_durations(df)
    plan = frame._jdf.queryExecution().executedPlan().toString()
    return {
        "exchanges": plan.count("Exchange"),
        "plan": plan[:4000],
    }


# ---------------------------------------------------------------- профілі

def profile(spark: SparkSession, directory: Path, label: str) -> dict:
    files = event_files(directory)
    df = spark.read.parquet(*files).cache()
    rows = df.count()

    sessions = df.select("user_id", "session_id").distinct()
    session_count = sessions.count()
    user_count = sessions.select("user_id").distinct().count()
    top_user = (
        sessions.groupBy("user_id").count()
        .orderBy(F.desc("count")).limit(1).first()
    )
    duration = df.groupBy("session_id").agg(
        (F.max("event_timestamp") - F.min("event_timestamp")).alias("ms")
    )
    stats = duration.agg(
        F.min("ms").alias("min"),
        F.avg("ms").alias("avg"),
        F.max("ms").alias("max"),
    ).first()

    result = {
        "label": label,
        "path": str(directory.relative_to(ROOT)),
        "files": len(files),
        "bytes": sum(Path(path).stat().st_size for path in files),
        "events": int(rows),
        "sessions": int(session_count),
        "users": int(user_count),
        "top_user": top_user["user_id"],
        "top_user_sessions": int(top_user["count"]),
        "top_user_share": round(top_user["count"] / session_count, 4),
        "events_per_session": round(rows / session_count, 2),
        "duration_ms": {
            "min": int(stats["min"]),
            "avg": round(stats["avg"], 1),
            "max": int(stats["max"]),
        },
    }
    df.unpersist()
    return result


# ---------------------------------------------------------------- Амдал

def fit_amdahl(points: list[dict]) -> dict:
    """Підбір послідовної частки s у S(N)=1/(s+(1-s)/N) за вимірами."""
    measured = [(p["parallelism"], p["seconds_median"]) for p in points]
    t1 = dict(measured).get(1)
    if not t1:
        return {}
    observed = {n: t1 / t for n, t in measured}

    best_s, best_error = None, None
    steps = 20000
    for i in range(steps + 1):
        s = i / steps
        error = 0.0
        for n, speedup in observed.items():
            predicted = 1.0 / (s + (1.0 - s) / n)
            error += (predicted - speedup) ** 2
        if best_error is None or error < best_error:
            best_s, best_error = s, error

    table = [
        {
            "parallelism": n,
            "seconds": t,
            "speedup": round(t1 / t, 3),
            "amdahl_speedup": round(1.0 / (best_s + (1.0 - best_s) / n), 3),
        }
        for n, t in measured
    ]
    return {
        "serial_fraction": round(best_s, 4),
        "parallel_fraction": round(1.0 - best_s, 4),
        "max_speedup": round(1.0 / best_s, 2) if best_s else None,
        "rmse": round((best_error / len(observed)) ** 0.5, 4),
        "points": table,
    }


def parallelism_experiment(levels: list[int], runs: int) -> list[dict]:
    results = []
    for cores in levels:
        print(f"  local[{cores}] ...", flush=True)
        spark = build_session(f"local[{cores}]", f"lab4-amdahl-{cores}")
        metrics = RestMetrics(spark)
        df = read_events(spark, DATA / "events").cache()
        df.count()

        baseline = benchmark(lambda: algo_baseline(df), metrics, runs)
        low = benchmark(lambda: algo_low_shuffle(df, cores), metrics, runs)

        results.append({
            "parallelism": cores,
            "baseline": baseline,
            "low_shuffle": low,
        })
        print(
            f"    baseline {baseline['seconds_median']:.2f}s / "
            f"B {low['seconds_median']:.2f}s", flush=True,
        )
        spark.stop()
    return results


# ---------------------------------------------------------------- main

def main() -> None:
    parser = argparse.ArgumentParser(description="Аналіз сеансів у Spark")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--amdahl-runs", type=int, default=2)
    parser.add_argument("--levels", type=int, nargs="+", default=[1, 2, 4, 8])
    args = parser.parse_args()
    OUT.parent.mkdir(parents=True, exist_ok=True)

    spark = build_session("local[4]", "lab4-strategies")
    metrics = RestMetrics(spark)

    print("Профіль наборів ...", flush=True)
    normal_profile = profile(spark, DATA / "events", "normal")
    skew_profile = profile(spark, DATA / "events_skew", "skew")

    df = read_events(spark, DATA / "events").cache()
    df.count()
    print(f"  кешовано {normal_profile['events']:,} подій", flush=True)

    print("Плани запитів ...", flush=True)
    plans = {
        "baseline": physical_plan(df, "baseline"),
        "high_shuffle": physical_plan(df, "high"),
        "low_shuffle": physical_plan(df, "low"),
    }

    print("Стратегії ...", flush=True)
    baseline = benchmark(lambda: algo_baseline(df), metrics, args.runs)
    high = benchmark(lambda: algo_high_shuffle(df, SHUFFLE_PARTS), metrics, args.runs)
    low = benchmark(lambda: algo_low_shuffle(df, 4), metrics, args.runs)
    for name, result in (("baseline", baseline), ("A", high), ("B", low)):
        print(
            f"  {name}: {result['seconds_median']:.2f}s, "
            f"shuffle {result['shuffle_write_bytes'] / 1024 ** 2:.1f} МБ, "
            f"tasks {result['tasks']}", flush=True,
        )
    df.unpersist()

    print("Skew ...", flush=True)
    skew_df = read_events(spark, DATA / "events_skew").cache()
    skew_df.count()
    spark.conf.set("spark.sql.shuffle.partitions", str(SKEW_PARTS))
    skew_naive = benchmark(lambda: algo_skew_naive(skew_df), metrics, args.runs)
    skew_salted = benchmark(lambda: algo_salted(skew_df, SKEW_PARTS), metrics, args.runs)
    skew_session = benchmark(lambda: algo_session_key(skew_df), metrics, args.runs)
    for name, result in (("naive", skew_naive), ("salted", skew_salted),
                         ("session_key", skew_session)):
        stats = result["reduce_stage"]["task_stats"]
        records = result["reduce_stage"]["records_stats"]
        print(
            f"  {name}: {result['seconds_median']:.2f}s, "
            f"max/median задач {stats['max_over_median']}, "
            f"записів {records['max_over_median']}", flush=True,
        )
    spark.conf.set("spark.sql.shuffle.partitions", str(SHUFFLE_PARTS))
    skew_df.unpersist()
    spark.stop()

    print("Закон Амдала ...", flush=True)
    per_level = parallelism_experiment(args.levels, args.amdahl_runs)

    amdahl = {
        "baseline": fit_amdahl([{"parallelism": row["parallelism"],
                                 "seconds_median": row["baseline"]["seconds_median"]}
                                for row in per_level]),
        "low_shuffle": fit_amdahl([{"parallelism": row["parallelism"],
                                    "seconds_median": row["low_shuffle"]["seconds_median"]}
                                   for row in per_level]),
        "levels": per_level,
    }

    payload = {
        "config": {
            "shuffle_partitions": SHUFFLE_PARTS,
            "aqe": False,
            "runs": args.runs,
            "amdahl_runs": args.amdahl_runs,
            "levels": args.levels,
            "spark_version": "4.0.1",
            "master": "local[N]",
            "base_timestamp_ms": BASE_MS,
        },
        "profiles": {"normal": normal_profile, "skew": skew_profile},
        "strategies": {
            "baseline": baseline,
            "high_shuffle": high,
            "low_shuffle": low,
            "plans": plans,
        },
        "skew": {
            "profile": skew_profile,
            "naive": skew_naive,
            "salted": skew_salted,
            "session_key": skew_session,
        },
        "amdahl": amdahl,
    }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nМетрики збережено: {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
