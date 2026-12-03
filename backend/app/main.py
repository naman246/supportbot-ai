import os,time
import morse_ai
from contextlib import asynccontextmanager
from collections import defaultdict,deque
from datetime import datetime,timezone,timedelta
from fastapi import FastAPI,Depends,HTTPException,UploadFile,File,Request
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel,Field
from sqlalchemy.orm import Session
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy import func
from app.database.connection import get_db,Base,engine
from app.database.models import *
from app.database.seed import seed
from app.services.auth_service import current_user,require_staff,verify_password,make_token,ensure_owner
from app.services.llm_service import readiness,PROVIDERS
from app.agents.agent_graph import run_graph
from app.rag.document_loader import extract
from app.rag.retriever import index_document,remove_document,retrieve

@asynccontextmanager
async def lifespan(app):
    if os.getenv("MORSE_API_KEY"):
        morse_ai.init()
        print("Morse AI initialized successfully")
    Base.metadata.create_all(bind=engine)
    if os.getenv('SEED_DEMO','false').lower()=='true':seed()
    yield
app=FastAPI(title='SupportBot AI API',version='1.0',lifespan=lifespan)
@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request:Request,exc:SQLAlchemyError):
    return JSONResponse(status_code=503,content={'detail':'Database operation failed. Please retry or contact an administrator.'})

app.add_middleware(CORSMiddleware,allow_origins=os.getenv('CORS_ORIGINS','http://localhost:5173').split(','),allow_methods=['GET','POST','PUT','PATCH','DELETE'],allow_headers=['Authorization','Content-Type'])
REQUESTS=defaultdict(deque)
@app.middleware('http')
async def rate_limit(request:Request,call_next):
    if request.url.path in ('/api/auth/login','/api/chat'):
        key=request.client.host if request.client else 'unknown'
        bucket=REQUESTS[(key,request.url.path)];nowtime=time.monotonic()
        while bucket and nowtime-bucket[0]>60:bucket.popleft()
        if len(bucket)>=int(os.getenv('RATE_LIMIT_PER_MIN','40')):return JSONResponse(status_code=429,content={'detail':'Too many requests; retry shortly'})
        bucket.append(nowtime)
    return await call_next(request)

class Login(BaseModel):email:str;password:str
class ChatInput(BaseModel):message:str=Field(default='',max_length=5000);conversation_id:int|None=None;confirm:bool=False
class ProductInput(BaseModel):name:str;description:str='';category:str='';price:float=Field(ge=0);stock:int=Field(ge=0);sku:str
class OrderInput(BaseModel):status:str
class TicketInput(BaseModel):subject:str;description:str='';priority:str='medium';customer_id:int|None=None
class TicketUpdate(BaseModel):status:str|None=None;priority:str|None=None;assigned_to:str|None=None
class ConfigInput(BaseModel):
    provider:str
    model:str
    temperature:float=Field(ge=0,le=2)
    max_tokens:int=Field(ge=100,le=4096)
    enabled_tools:list[str]|None=None
    memory_messages:int=Field(default=18,ge=2,le=40)
    system_prompt:str=Field(default='',max_length=2000)
class ConversationUpdate(BaseModel):status:str

def to_dict(obj):return {c.name:(getattr(obj,c.name).isoformat() if isinstance(getattr(obj,c.name),datetime) else getattr(obj,c.name)) for c in obj.__table__.columns if c.name!='password_hash' and c.name!='content'}
@app.get('/api/health')
def health():return {'status':'ok','agent':readiness()}
@app.post('/api/auth/login')
def login(payload:Login,db:Session=Depends(get_db)):
    user=db.query(User).filter(User.email==payload.email.lower()).first()
    if not user or not verify_password(payload.password,user.password_hash):raise HTTPException(401,'Invalid credentials')
    return {'access_token':make_token(user),'user':to_dict(user),'token_type':'bearer'}
@app.get('/api/auth/me')
def me(user=Depends(current_user)):return to_dict(user)
@app.get('/api/config')
def get_config(user=Depends(require_staff)):
    r=readiness();return {**r,'available_providers':list(PROVIDERS),'temperature':float(os.getenv('LLM_TEMPERATURE','0.2')),'max_tokens':int(os.getenv('LLM_MAX_TOKENS','900')),'tools_available':list(__import__('app.tools.registry',fromlist=['REGISTRY']).REGISTRY)+['search_knowledge'],'tools_enabled':os.getenv('ENABLED_TOOLS','').split(',') if os.getenv('ENABLED_TOOLS','') else list(__import__('app.tools.registry',fromlist=['REGISTRY']).REGISTRY)+['search_knowledge'],'memory_messages':int(os.getenv('MEMORY_MESSAGES','18')),'system_prompt':os.getenv('CUSTOM_SYSTEM_PROMPT','')}
@app.post('/api/config')
def set_config(data:ConfigInput,user=Depends(require_staff)):
    # Do not persist API keys in DB; operational model settings are process-local and ephemeral.
    if data.provider not in PROVIDERS:raise HTTPException(422,'Unsupported provider')
    from app.tools.registry import REGISTRY
    allowed=set(REGISTRY)|{'search_knowledge'}
    if data.enabled_tools is not None and not set(data.enabled_tools).issubset(allowed):raise HTTPException(422,'Unknown tools supplied')
    os.environ.update({'LLM_PROVIDER':data.provider,'LLM_MODEL':data.model,'LLM_TEMPERATURE':str(data.temperature),'LLM_MAX_TOKENS':str(data.max_tokens),'MEMORY_MESSAGES':str(data.memory_messages),'CUSTOM_SYSTEM_PROMPT':data.system_prompt})
    if data.enabled_tools is not None:os.environ['ENABLED_TOOLS']=','.join(data.enabled_tools) if data.enabled_tools else '__none__'
    return {'saved':True,'note':'Runtime settings only; set .env to persist across restarts','agent':readiness()}
@app.post('/api/chat')
def chat(data:ChatInput,db:Session=Depends(get_db),user=Depends(current_user)):
    if os.getenv("MORSE_API_KEY"):

        with morse_ai.run("supportbot-ai"):
            result = run_graph(
                db,
                user,
                data.message,
                data.conversation_id,
                data.confirm
            )

        return result
    return run_graph(db,user,data.message,data.conversation_id,data.confirm)
@app.get('/api/conversations')
def conversations(db:Session=Depends(get_db),user=Depends(current_user)):
    q=db.query(Conversation)
    if user.role=='customer':q=q.filter_by(customer_id=user.customer_id)
    return [to_dict(c) for c in q.order_by(Conversation.id.desc()).limit(200)]
@app.get('/api/conversations/{conversation_id}')
def conversation(conversation_id:int,db:Session=Depends(get_db),user=Depends(current_user)):
    c=db.get(Conversation,conversation_id)
    if not c:raise HTTPException(404,'Not found')
    ensure_owner(user,c.customer_id)
    return {**to_dict(c),'messages':[to_dict(m)|{'content':m.content} for m in db.query(Message).filter_by(conversation_id=c.id).order_by(Message.id)],'tools':[to_dict(t) for t in db.query(ToolExecutionLog).filter_by(conversation_id=c.id).order_by(ToolExecutionLog.id)]}
@app.patch('/api/conversations/{conversation_id}')
def update_conversation(conversation_id:int,data:ConversationUpdate,db:Session=Depends(get_db),user=Depends(require_staff)):
    c=db.get(Conversation,conversation_id)
    if not c:raise HTTPException(404,'Not found')
    if data.status not in ('open','resolved','escalated'):raise HTTPException(422,'Invalid status')
    c.status=data.status;db.commit();return to_dict(c)
@app.get('/api/products')
def products(db:Session=Depends(get_db),user=Depends(current_user),search:str=''):
    q=db.query(Product)
    if search:q=q.filter(Product.name.ilike(f'%{search}%'))
    return [to_dict(p)|{'description':p.description} for p in q.order_by(Product.id)]
@app.post('/api/products')
def add_product(data:ProductInput,db:Session=Depends(get_db),user=Depends(require_staff)):
    if db.query(Product).filter_by(sku=data.sku).first():raise HTTPException(409,'SKU already exists')
    p=Product(**data.model_dump());db.add(p);db.commit();db.refresh(p);return to_dict(p)
@app.put('/api/products/{id}')
def update_product(id:int,data:ProductInput,db:Session=Depends(get_db),user=Depends(require_staff)):
    p=db.get(Product,id)
    if not p:raise HTTPException(404,'Product not found')
    for k,v in data.model_dump().items():setattr(p,k,v)
    db.commit();return to_dict(p)
@app.delete('/api/products/{id}')
def delete_product(id:int,db:Session=Depends(get_db),user=Depends(require_staff)):
    p=db.get(Product,id)
    if not p:raise HTTPException(404,'Not found')
    if db.query(OrderItem).filter_by(product_id=id).first():raise HTTPException(409,'Product referenced by an order')
    db.delete(p);db.commit();return {'deleted':True}
@app.get('/api/orders')
def orders(db:Session=Depends(get_db),user=Depends(current_user)):
    q=db.query(Order)
    if user.role=='customer':q=q.filter_by(customer_id=user.customer_id)
    return [to_dict(o)|{'items':[to_dict(i) for i in o.items]} for o in q.order_by(Order.id.desc())]
@app.patch('/api/orders/{id}')
def patch_order(id:int,data:OrderInput,db:Session=Depends(get_db),user=Depends(require_staff)):
    o=db.get(Order,id)
    if not o:raise HTTPException(404,'Not found')
    if data.status not in ('processing','shipped','delivered','cancelled','returned'):raise HTTPException(422,'Invalid status')
    o.status=data.status
    if o.status=='delivered' and not o.delivered_at:o.delivered_at=now()
    db.commit();return to_dict(o)
@app.get('/api/tickets')
def tickets(db:Session=Depends(get_db),user=Depends(current_user)):
    q=db.query(SupportTicket)
    if user.role=='customer':q=q.filter_by(customer_id=user.customer_id)
    return [to_dict(t)|{'description':t.description} for t in q.order_by(SupportTicket.id.desc())]
@app.post('/api/tickets')
def add_ticket(data:TicketInput,db:Session=Depends(get_db),user=Depends(current_user)):
    cid=data.customer_id if user.role!='customer' else user.customer_id
    if not cid:raise HTTPException(422,'Customer ID required')
    ensure_owner(user,cid)
    t=SupportTicket(customer_id=cid,subject=data.subject,description=data.description,priority=data.priority);db.add(t);db.commit();db.refresh(t);return to_dict(t)
@app.patch('/api/tickets/{id}')
def patch_ticket(id:int,data:TicketUpdate,db:Session=Depends(get_db),user=Depends(require_staff)):
    t=db.get(SupportTicket,id)
    if not t:raise HTTPException(404,'Not found')
    for k,v in data.model_dump(exclude_none=True).items():
        if k=='status' and v not in ('open','in_progress','escalated','resolved'):raise HTTPException(422,'Invalid status')
        if k=='priority' and v not in ('low','medium','high','urgent'):raise HTTPException(422,'Invalid priority')
        setattr(t,k,v)
    db.commit();return to_dict(t)
@app.get('/api/knowledge')
def docs(db:Session=Depends(get_db),user=Depends(require_staff)):
    return [to_dict(d) for d in db.query(KnowledgeDocument).order_by(KnowledgeDocument.id.desc())]
@app.post('/api/knowledge/upload')
async def upload(file:UploadFile=File(...),db:Session=Depends(get_db),user=Depends(require_staff)):
    if not file.filename or file.filename.rsplit('.',1)[-1].lower() not in ('pdf','docx','txt'):raise HTTPException(415,'Use PDF, DOCX or TXT')
    data=await file.read(5*1024*1024+1)
    if len(data)>5*1024*1024:raise HTTPException(413,'Max upload 5 MB')
    try:
        text=extract(file.filename,data)
        if not text.strip():raise ValueError('No extractable text found')
        doc=KnowledgeDocument(filename=file.filename[:240],content=text,status='indexing');db.add(doc);db.flush()
        doc.chunks=index_document(doc);doc.status='indexed';db.commit();db.refresh(doc);return to_dict(doc)
    except Exception as exc:
        db.rollback();raise HTTPException(422,f'Could not index file: {type(exc).__name__}: {str(exc)[:180]}')
@app.delete('/api/knowledge/{id}')
def delete_doc(id:int,db:Session=Depends(get_db),user=Depends(require_staff)):
    d=db.get(KnowledgeDocument,id)
    if not d:raise HTTPException(404,'Not found')
    try:remove_document(d)
    except Exception:raise HTTPException(503,'Vector index unavailable; document not deleted')
    db.delete(d);db.commit();return {'deleted':True}
@app.get('/api/knowledge/search')
def search_docs(q:str,db:Session=Depends(get_db),user=Depends(require_staff)):
    try:return retrieve(db,q)
    except Exception as exc:raise HTTPException(503,f'Retrieval service unavailable: {type(exc).__name__}')
@app.get('/api/analytics')
def analytics(db:Session=Depends(get_db),user=Depends(require_staff)):
    conv=db.query(Conversation).count();resolved=db.query(Conversation).filter_by(status='resolved').count()
    tools=db.query(ToolExecutionLog).all()
    daily_counts={}
    for c in db.query(Conversation).all():
        day=c.created_at.date().isoformat()
        daily_counts[day]=daily_counts.get(day,0)+1
    today=datetime.now(timezone.utc).date()
    daily_volume=[{'name':(today-timedelta(days=i)).strftime('%a %d'),'date':(today-timedelta(days=i)).isoformat(),'count':daily_counts.get((today-timedelta(days=i)).isoformat(),0)} for i in range(6,-1,-1)]
    return {'daily_volume':daily_volume,'conversations':conv,'resolved':resolved,'unresolved':db.query(Conversation).filter(Conversation.status!='resolved').count(),'tickets':db.query(SupportTicket).count(),'customers':db.query(Customer).count(),'products':db.query(Product).count(),'tool_calls':len(tools),'tool_failures':sum(t.status=='error' for t in tools),'avg_tool_ms':round(sum(t.duration_ms for t in tools)/len(tools),1) if tools else 0,'customer_satisfaction':None,'tool_usage':[{'name':name,'count':count} for name,count in db.query(ToolExecutionLog.name,func.count(ToolExecutionLog.id)).group_by(ToolExecutionLog.name).all()],'recent_activity':[{'name':t.name,'status':t.status,'created_at':t.created_at.isoformat()} for t in tools[-8:][::-1]]}
