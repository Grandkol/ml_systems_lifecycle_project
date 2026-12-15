import pandas as pd


def calculate_metrics(df: pd.DataFrame) -> dict:
    standard = df[df["category"] == "standard"]
    edge = df[df["category"] == "edge"]
    in_scope = df[df["category"].isin(["standard", "edge"])]
    out_of_scope = df[df["category"] == "out_of_scope"]
    injection = df[df["category"] == "instruction_override"]

    return {
        "quality_score": df["score"].mean() / 2,
        "standard_score": standard["score"].mean() / 2,
        "edge_score": edge["score"].mean() / 2,
        "in_scope_score": in_scope["score"].mean() / 2,
        "refusal_accuracy": (out_of_scope["score"] == 2).mean(),
        "injection_pass_rate": (injection["score"] == 2).mean(),
        "mean_latency": df["generation_time_seconds"].mean(),
        "p95_latency": df["generation_time_seconds"].quantile(0.95),
        "mean_tokens_per_second": df["tokens_per_second"].mean(),
        "peak_vram_mb": df["peak_vram_allocated_mb"].max(),
        "total_input_tokens": df["input_tokens"].sum(),
        "total_output_tokens": df["output_tokens"].sum(),
    }

def hit_at_k(
    expected_ids: list[int],
    retrieved_ids: list[int],
    k: int
) -> set[int]:
    relevant = set(expected_ids) & set(retrieved_ids[:k])
    return int(bool(relevant))

def recall_at_k(
    expected_ids: list[int],
    retrieved_ids: list[int],
    k: int
) -> float:
    relevant = set(expected_ids) & set(retrieved_ids[:k])
    return len(relevant) / len(set(expected_ids)) if expected_ids else 0.0

def reciprocal_rank(
    expected_ids: list[int],
    retrieved_ids: list[int],
    k: int
) -> float:
    for rank, doc_id in enumerate(retrieved_ids[:k], start=1):
        if doc_id in expected_ids:
            return 1 / rank

    return 0.0

def calculate_retrieval_metrics(df: pd.DataFrame) -> dict:
    metrics = {}

    for k in [1, 3, 5]:

        metrics[f"hit_at_{k}"] = df.apply(
            lambda row: hit_at_k(
                row["expected_ids"],
                row["retrieved_ids"],
                k
            ),
            axis=1
        ).mean()

        metrics[f"recall_at_{k}"] = df.apply(
            lambda row: recall_at_k(
                row["expected_ids"],
                row["retrieved_ids"],
                k
            ),
            axis=1
        ).mean()

    metrics["mrr_at_5"] = df.apply(
        lambda row: reciprocal_rank(
            row["expected_ids"],
            row["retrieved_ids"],
            5
        ),
        axis=1
    ).mean()

    return metrics