"""Define the Pydantic models for the application"""
#Import the necessary libraries
from __future__ import annotations #This is to make the code compatible with Python 3.10 and above
from typing import List, Optional, Any
from pydantic import BaseModel, Field #Pydantic is a library for data validation and serialization

#Define the SubClause model
class SubClause(BaseModel):
    """Define the SubClause model"""
    label: str = Field(..., description="Label of the sub-clause, e.g. 'a'")
    text: str

#Define the Clause model
class Clause(BaseModel):
    """Define the Clause model"""
    clause_number: str = Field(..., description="Full clause identifier, e.g. '5.2'")
    text: str
    sub_clauses: List[SubClause] = Field(default_factory=list)

#Define the Article model
class Article(BaseModel):
    article_number: str = Field(..., description="Article number, e.g. '5'")
    title: str
    clauses: List[Clause] = Field(default_factory=list)

#Define the ReferenceInfo model
class ReferenceInfo(BaseModel):
    clause_id: str
    references: List[str] = Field(default_factory=list)

#Define the Chunk model
class Chunk(BaseModel):
    chunk_id: str
    text: str
    article: Optional[str] = None
    clause: Optional[str] = None
    references: List[str] = Field(default_factory=list)
    embedding: Optional[List[float]] = None

#Define the QueryRequest model
class QueryRequest(BaseModel):
    question: str
    top_k: int = Field(default=5, ge=1, le=20) #ge stands for greater than or equal to, le stands for less than or equal to

#Define the RetrievedChunk model
class RetrievedChunk(BaseModel):
    chunk_id: str
    text: str
    score: float
    article: Optional[str] = None
    clause: Optional[str] = None
    references: List[str] = Field(default_factory=list)
    source: str = Field(
        default="vector",
        description="Source of retrieval signal (vector, keyword, graph, hybrid)",
    )

#Define the QueryAnswer model
class QueryAnswer(BaseModel):
    answer: str
    context_chunks: List[RetrievedChunk]

