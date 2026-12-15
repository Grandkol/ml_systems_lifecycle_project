from pathlib import Path

import faiss
import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer

class Retriever:

    def __init__(
        self,
        model_name: str,
        index_path: str | Path,
        chunks_path: str | Path
    ):
        self.embedding_model = SentenceTransformer(
            "intfloat/multilingual-e5-small",
            device="cuda"
        )
        self.index = faiss.read_index(str(index_path))
        self.documents = pd.read_json(
            chunks_path,
            lines=True
        ).set_index("id")


    def search(
        self,
        query: str,
        top_k: int = 3
    ) -> list[dict]:
        query_embedding = self.embedding_model.encode(
            ["query: " + query],
            normalize_embeddings=True,
            convert_to_numpy=True
        )
        scores, indices = self.index.search(
            query_embedding,
            k=min(top_k, self.index.ntotal)
        )
        retrieved = self.documents.loc[indices[0]].copy()
        retrieved["similarity"] = scores[0]
        return retrieved.reset_index().to_dict(orient="records")