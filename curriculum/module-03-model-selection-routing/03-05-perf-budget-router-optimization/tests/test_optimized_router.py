from optimized_router import (
    BenchmarkOutcome,
    QueryItem,
    SmartRouter,
    percentile_95,
)


class DeterministicExecutor:
    _PROFILES = {
        "slm-8b": ("slm", 0.001, 90.0),
        "frontier-32b": ("frontier", 0.010, 400.0),
        "vlm-vision": ("vlm", 0.012, 480.0),
        "lrm-70b": ("lrm", 0.080, 2100.0),
    }

    def execute(self, model_id: str, query: QueryItem) -> BenchmarkOutcome:
        tier, cost, latency = self._PROFILES[model_id]
        if query.has_image:
            accurate = model_id == "vlm-vision"
        elif query.requires_multi_step_reasoning:
            accurate = model_id == "lrm-70b"
        elif query.task_type == "summarize":
            accurate = model_id in ("frontier-32b", "lrm-70b")
        else:
            accurate = True
        return BenchmarkOutcome(
            model_id=model_id,
            tier=tier,
            cost_usd=cost,
            latency_ms=latency,
            accurate=accurate,
        )


def _build_benchmark_queries() -> list[QueryItem]:
    queries: list[QueryItem] = []
    for i in range(24):
        task = ("classify", "extract", "faq")[i % 3]
        queries.append(
            QueryItem(
                query_id=f"simple-{i}",
                prompt=f"{task} payload {i}",
                task_type=task,
                token_count=200,
                requires_multi_step_reasoning=False,
                has_image=False,
            )
        )
    for i in range(10):
        queries.append(
            QueryItem(
                query_id=f"mod-{i}",
                prompt=f"summarize report {i}",
                task_type="summarize",
                token_count=900,
                requires_multi_step_reasoning=False,
                has_image=False,
            )
        )
    for i in range(4):
        queries.append(
            QueryItem(
                query_id=f"img-{i}",
                prompt=f"parse invoice image {i}",
                task_type="extract",
                token_count=1200,
                requires_multi_step_reasoning=False,
                has_image=True,
            )
        )
    for i in range(2):
        queries.append(
            QueryItem(
                query_id=f"hard-{i}",
                prompt=f"multi-step audit invariant {i}",
                task_type="reason",
                token_count=1500,
                requires_multi_step_reasoning=True,
                has_image=False,
            )
        )
    return queries


def test_optimized_router_cuts_cost_and_meets_p95_sla_and_accuracy() -> None:
    queries = _build_benchmark_queries()
    executor = DeterministicExecutor()
    baseline_outcomes = [executor.execute("lrm-70b", q) for q in queries]
    baseline_cost = sum(o.cost_usd for o in baseline_outcomes)

    router = SmartRouter()
    outcomes = router.route_batch(queries, executor)
    routed_cost = sum(o.cost_usd for o in outcomes)
    cost_reduction_pct = ((baseline_cost - routed_cost) / baseline_cost) * 100.0
    p95_ms = percentile_95([o.latency_ms for o in outcomes])

    hard_outcomes = [
        o for q, o in zip(queries, outcomes, strict=True) if q.requires_multi_step_reasoning
    ]
    hard_accuracy = sum(1 for o in hard_outcomes if o.accurate) / len(hard_outcomes)
    overall_accuracy = sum(1 for o in outcomes if o.accurate) / len(outcomes)

    assert cost_reduction_pct >= 60.0
    assert p95_ms <= 900.0
    assert hard_accuracy == 1.0
    assert overall_accuracy >= 0.95


def test_select_model_routes_by_modality_and_complexity() -> None:
    router = SmartRouter()
    assert (
        router.select_model(
            QueryItem("q1", "tag", "classify", 100, False, False)
        )
        == "slm-8b"
    )
    assert (
        router.select_model(
            QueryItem("q2", "sum", "summarize", 500, False, False)
        )
        == "frontier-32b"
    )
    assert (
        router.select_model(
            QueryItem("q3", "ocr", "extract", 800, False, True)
        )
        == "vlm-vision"
    )
    assert (
        router.select_model(
            QueryItem("q4", "proof", "reason", 1000, True, False)
        )
        == "lrm-70b"
    )
