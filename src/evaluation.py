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

