import os,re
from sqlalchemy.orm import Session
from app.database.models import KnowledgeDocument

def chunks(text,size=900,overlap=140):
    text=' '.join(text.split())
    out=[]; start=0
    while start<len(text):
        end=min(start+size,len(text))
        if end<len(text):
            cut=text.rfind(' ',start+size//2,end)
            if cut>start:end=cut
        out.append(text[start:end])
        if end>=len(text):break
        start=max(start+1,end-overlap)
    return out

def chroma_collection():
    # Chroma with sentence-transformer embedding function; model downloads at first use.
    import chromadb
    from chromadb.utils.embedding_functions import SentenceTransformerEmbeddingFunction
    path=os.getenv('CHROMA_PATH','./chroma_data')
    return chromadb.PersistentClient(path=path).get_or_create_collection('supportbot_knowledge',embedding_function=SentenceTransformerEmbeddingFunction(model_name=os.getenv('EMBEDDING_MODEL','all-MiniLM-L6-v2')))

def index_document(doc):
    pieces=chunks(doc.content)
    if os.getenv('RAG_BACKEND','chroma')=='chroma':
        collection=chroma_collection()
        collection.upsert(ids=[f'{doc.id}:{i}' for i in range(len(pieces))],documents=pieces,metadatas=[{'document_id':doc.id,'filename':doc.filename,'chunk':i} for i in range(len(pieces))])
    return len(pieces)

def remove_document(doc):
    if os.getenv('RAG_BACKEND','chroma')=='chroma':
        collection=chroma_collection(); collection.delete(where={'document_id':doc.id})

def retrieve(db:Session,query:str,k=4):
    if os.getenv('RAG_BACKEND','chroma')=='chroma':
        col=chroma_collection()
        if col.count()==0:return []
        found=col.query(query_texts=[query],n_results=min(k,col.count()),include=['documents','metadatas','distances'])
        return [{'text':t,'source':m['filename'],'document_id':m['document_id'],'score':round(1/(1+max(0,d)),3),'retrieval':'semantic'} for t,m,d in zip(found['documents'][0],found['metadatas'][0],found['distances'][0])]
    # Explicit opt-in offline lexical fallback; not mislabeled as vector RAG.
    terms=set(re.findall(r'[a-z0-9]{3,}',query.lower()))
    hits=[]
    for doc in db.query(KnowledgeDocument).filter_by(status='indexed'):
        for piece in chunks(doc.content):
            words=set(re.findall(r'[a-z0-9]{3,}',piece.lower()))
            overlap=len(words & terms)
            if overlap: hits.append({'text':piece,'source':doc.filename,'document_id':doc.id,'score':overlap,'retrieval':'lexical-fallback'})
    return sorted(hits,key=lambda x:-x['score'])[:k]
