import re

STOPWORDS = set("what why when where who which how is are the a an of to in for does do it this that your our can could please me us tell about".split())


def tokens(text):
    words = [w for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in STOPWORDS]
    for run in re.findall(r"[\u3400-\u9fff]+", text):
        words.extend(run[i:i+2] for i in range(max(1, len(run)-1)))
    return list(dict.fromkeys(words))


class FTSStore:
    def __init__(self, database):
        self.database = database

    def search(self, query, k=50):
        terms = tokens(query)[:30]
        if not terms:
            return []
        expression = " OR ".join('"' + term.replace('"', '""') + '"' for term in terms)
        with self.database.lock:
            rows = self.database.connection.execute(
                "SELECT chunk_id, bm25(chunks_fts) AS score FROM chunks_fts WHERE chunks_fts MATCH ? ORDER BY score LIMIT ?",
                (expression, k)).fetchall()
        max_score = max((-row["score"] for row in rows), default=1) or 1
        return [(row["chunk_id"], max(0, min(1, -row["score"] / max_score))) for row in rows]
