import time

from src.llm import LocalQwen
from src.retrieval import Retriever


class RAG:

    def __init__(
        self,
        llm: LocalQwen,
        retriever: Retriever,
        prompt_template: str,
        top_k: int = 4
    ):
        self.llm = llm
        self.retriever = retriever
        self.prompt_template = prompt_template
        self.top_k = top_k

    def build_context(self, documents: list[dict]) -> str:
        return "\n\n---\n\n".join(
            doc["context_text"] for doc in documents
        )

    def generate(self, question: str) -> dict:
        start_time = time.perf_counter()

        documents = self.retriever.search(
            query=question,
            top_k=self.top_k
        )

        retrieval_time = time.perf_counter() - start_time

        context = self.build_context(documents)

        system_prompt = self.prompt_template.format(
            context=context
        )

        result = self.llm.generate(
            question=question,
            system_prompt=system_prompt
        )

        total_latency = time.perf_counter() - start_time

        return {
            **result,
            "retrieved_ids": [doc["id"] for doc in documents],
            "similarity_scores": [doc["similarity"] for doc in documents],
            "retrieval_time_seconds": retrieval_time,
            "total_latency_seconds": total_latency
        }