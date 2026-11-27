from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=500,
                          examples=["Com quantos dias de antecedência preciso pedir férias?"])


class Source(BaseModel):
    document_id: str
    title: str


class AskResponse(BaseModel):
    answer: str
    sources: list[Source]
    origin: str = Field(description="exact_cache, semantic_cache ou model", examples=["model"])


class DocumentRequest(BaseModel):
    doc_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$", examples=["refeitorio-horario"])
    title: str = Field(min_length=1, max_length=200, examples=["Horário do refeitório"])
    content: str = Field(min_length=1, max_length=50000,
                         examples=["Informações do refeitório.\n\n## Horário\n"
                                   "O horário do refeitório da fábrica é das 11h às 14h, em todos os dias úteis."])


class Violation(BaseModel):
    rule: str
    excerpt: str


class RejectionDetail(BaseModel):
    message: str
    violations: list[Violation]


class DocumentRejected(BaseModel):
    detail: RejectionDetail
