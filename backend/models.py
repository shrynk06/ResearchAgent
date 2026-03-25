# models.py

from pydantic import BaseModel
class ResearchRequest(BaseModel):
    question: str
 
 
class Source(BaseModel):
    title: str
    url: str
 
 
class ResearchResponse(BaseModel):
    report: str
    sources: list[Source]
    session_id: str
 
 
class Session(BaseModel):
    session_id: str
    question: str
    timestamp: str
 
 
class HistoryResponse(BaseModel):
    sessions: list[Session]
 
class AskRequest(BaseModel):
    question: str