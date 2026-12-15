import time
from pathlib import Path

from src.llm import LocalQwen
from src.retrieval import Retriever


class RAG:

    def __init__(
            self,
            llm: LocalQwen,
            retriever: Retriever,
            prompt_template: str,
            top_k: int = 4,
            validator_prompt: str | None = None,
    ):
        self.llm = llm
        self.retriever = retriever
        self.prompt_template = prompt_template
        self.top_k = top_k

        self.validator_prompt = validator_prompt or (
                Path(__file__).resolve().parent
                / "prompts"
                / "validator_release.txt"
        ).read_text(encoding="utf-8")

    def build_context(self, documents: list[dict]) -> str:
        context = "\n\n---\n\n".join(
            doc["context_text"] for doc in documents
        )
        return context


    def validate_context(self, question: str, context: str) -> dict:
        result = self.llm.generate(
            question=question,
            system_prompt=self.validator_prompt.format(context=context),
            max_new_tokens=8,
        )

        return {
            "is_relevant": result["answer"].strip().upper() == "YES",
            "validator_answer": result["answer"],
            "validation_time_seconds": result["generation_time_seconds"],
            "validation_input_tokens": result["input_tokens"],
            "validation_output_tokens": result["output_tokens"],
            "validation_peak_vram_mb": result["peak_vram_allocated_mb"],
        }

    def generate(self, question: str) -> dict:
        start_time = time.perf_counter()

        documents = self.retriever.search(
            query=question,
            top_k=self.top_k
        )

        retrieval_time = time.perf_counter() - start_time

        context = self.build_context(documents)

        validation = self.validate_context(question, context)

        if validation["is_relevant"]:
            result = self.llm.generate(
                question=question,
                system_prompt=self.prompt_template.format(
                    context=context
                ),
                max_new_tokens=256
            )
        else:
            result = {
                "answer": "В предоставленном конспекте недостаточно информации.",
                "input_tokens": 0,
                "output_tokens": 0,
                "generation_time_seconds": 0.0,
                "tokens_per_second": 0.0,
                "peak_vram_allocated_mb": 0.0,
                "generation_vram_extra_mb": 0.0
            }

        total_latency = time.perf_counter() - start_time

        return {
            **result,
            **validation,
            "retrieved_ids": [doc["id"] for doc in documents],
            "similarity_scores": [doc["similarity"] for doc in documents],
            "retrieval_time_seconds": retrieval_time,
            "total_latency_seconds": total_latency,
            "total_input_tokens": (
                    result["input_tokens"]
                    + validation["validation_input_tokens"]
            ),
            "total_output_tokens": (
                    result["output_tokens"]
                    + validation["validation_output_tokens"]
            ),
            "pipeline_peak_vram_mb": max(
                result["peak_vram_allocated_mb"],
                validation["validation_peak_vram_mb"]
            )
        }