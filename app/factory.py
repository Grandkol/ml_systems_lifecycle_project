from . import config


def build_rag():
    config.check_config()
    # Import the model stack only when starting the real service.
    from src.llm import LocalQwen
    from src.rag import RAG
    from src.retrieval import Retriever

    retriever = Retriever(
        model_name=config.EMBEDDING,
        index_path=config.INDEX,
        chunks_path=config.CHUNKS,
    )
    return RAG(
        llm=LocalQwen(model_path=config.MODEL),
        retriever=retriever,
        prompt_template=config.PROMPT.read_text(encoding="utf-8"),
        top_k=config.TOP_K,
        validator_prompt=config.VALIDATOR.read_text(encoding="utf-8"),
    )
