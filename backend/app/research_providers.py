"""Provider interfaces for local, evidence grounded research."""
from abc import ABC, abstractmethod
from collections import Counter
import math
import re

class RetrievalProvider(ABC):
    @abstractmethod
    def rank(self, question, pages): ...

class LocalVectorRetriever(RetrievalProvider):
    """TF-IDF vectors over stored pages. Replace this adapter for a vector database."""
    def rank(self, question, pages):
        def tokens(text): return re.findall(r"[a-z0-9]+",text.lower())
        counts=[Counter(tokens(p["text"])) for p in pages]
        df=Counter(t for row in counts for t in row)
        def vector(count):
            return {t:(1+math.log(n))*math.log(1+(len(pages)+1)/(df[t]+1)) for t,n in count.items()}
        query=vector(Counter(tokens(question)))
        def norm(v): return math.sqrt(sum(x*x for x in v.values()))
        qnorm=norm(query)
        ranked=[]
        for page,count in zip(pages,counts):
            v=vector(count); denom=qnorm*norm(v)
            score=sum(x*v.get(t,0) for t,x in query.items())/denom if denom else 0
            ranked.append((score,page["page_number"]))
        return sorted(ranked,reverse=True)

class AnswerProvider(ABC):
    @abstractmethod
    def answer(self, question, evidence): ...

class EvidenceOnlyAnswer(AnswerProvider):
    def answer(self, question, evidence):
        return {"facts": [{"text":e["excerpt"],"document":e["document"],"page":e["page"]} for e in evidence],
                "calculations":[],"assumptions":[],"interpretations":[],
                "limitations":["Retrieved excerpts require review of the source and test conditions."]}
