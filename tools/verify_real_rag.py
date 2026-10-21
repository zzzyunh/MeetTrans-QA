"""Optional real-model smoke test; downloads multilingual-e5-small on first run."""
import sys
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def main():
    from model_manager import apply_cache_env
    apply_cache_env()
    from config.settings import load_settings
    from storage.database import Database
    from rag.embeddings import SentenceTransformerEmbeddings
    from rag.retriever import Retriever
    directory = ROOT / ".tmp/real-rag"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "paper.txt"
    path.write_text("The retrieval threshold is 0.73. ATC filters irrelevant evidence before generation.", encoding="utf-8")
    db = Database(directory / "smoke.db")
    try:
        settings = load_settings()
        embeddings = SentenceTransformerEmbeddings(settings["embedding"]["model"],
            cache_folder=str(ROOT / "models/embeddings"), device=settings["embedding"].get("device", "auto"))
        retriever = Retriever(db, embeddings, settings["rag"])
        # Existing vectors remain compatible when only the compute device changes.
        if retriever.documents():
            assert retriever.retrieve("What is the retrieval threshold?")
        retriever.index(path)
        queries = ["What is the retrieval threshold?", "检索阈值是多少？", "What is the capital of France?"]
        result = {query: [{"text": chunk.text, "score": chunk.final_score} for chunk in retriever.retrieve(query)]
                  for query in queries}
        print(json.dumps(result, ensure_ascii=False, indent=2))
        import torch
        actual_device = str(embeddings._model.device)
        print(json.dumps({"embedding_device": actual_device,
                          "gpu": torch.cuda.get_device_name(0) if actual_device.startswith("cuda") else None}, indent=2))
        if settings["embedding"].get("device", "auto") == "auto" and torch.cuda.is_available():
            assert actual_device.startswith("cuda")
        assert result[queries[0]] and result[queries[1]]
        assert not result[queries[2]]
    finally:
        db.close()


if __name__ == "__main__":
    main()
