import json,time,os
from fastapi import HTTPException
from sqlalchemy.orm import Session
from app.services.llm_service import LLMAuthenticationError,LLMRateLimitError,LLMConnectionError,LLMAPIError
from app.services.llm_service import config
from app.agents.prompts import SYSTEM
from app.database.models import Conversation,Message,AgentSession,ToolExecutionLog,SupportTicket,now
from app.tools.registry import REGISTRY,PARAMS,REQUIRED,CONFIRM,Context,specifications
from app.rag.retriever import retrieve

KNOWLEDGE_SPEC={'type':'function','function':{'name':'search_knowledge','description':'Retrieve verified source passages from uploaded store policies and troubleshooting guides.','parameters':{'type':'object','properties':{'query':{'type':'string'}},'required':['query'],'additionalProperties':False}}}

def send(db:Session,user,content:str,conversation_id=None,confirmation=False):
    if not content.strip() and not confirmation:raise HTTPException(422,'Message is empty')
    if len(content)>5000:raise HTTPException(422,'Message exceeds 5000 characters')
    if conversation_id:
        convo=db.get(Conversation,conversation_id)
        if not convo:raise HTTPException(404,'Conversation not found')
        if user.role not in ('admin','agent') and user.customer_id!=convo.customer_id:raise HTTPException(403,'Conversation does not belong to you')
    else:
        if user.customer_id:
            cid=user.customer_id
        elif user.role in ('admin','agent'):
            from app.database.models import Customer
            demo=db.query(Customer).order_by(Customer.id).first()
            if not demo:raise HTTPException(400,'No customer exists for playground')
            cid=demo.id
        else:raise HTTPException(403,'A customer account is required')
        convo=Conversation(customer_id=cid);db.add(convo);db.flush()
    session=db.query(AgentSession).filter_by(conversation_id=convo.id).first()
    if not session:
        session=AgentSession(conversation_id=convo.id,customer_id=convo.customer_id);db.add(session);db.flush()
    logs=[];sources=[]
    def log(name,status,result,elapsed=0):
        brief=json.dumps(result,default=str)[:3000]
        db.add(ToolExecutionLog(conversation_id=convo.id,name=name,status=status,result=brief,duration_ms=elapsed));db.flush()
        logs.append({'name':name,'status':status,'result':result,'duration_ms':round(elapsed)})
    if confirmation:
        if not session.pending_action:raise HTTPException(409,'No action awaiting confirmation')
        pending=session.pending_action;session.pending_action=None
        # Confirmation bound to the customer, conversation, and stored tool arguments.
        if pending['name'] not in CONFIRM:raise HTTPException(400,'Action cannot be confirmed')
        try:
            start=time.monotonic();result=REGISTRY[pending['name']](Context(db,user,convo.id),**pending['arguments']);log(pending['name'],'success' if 'error' not in result else 'error',result,(time.monotonic()-start)*1000)
            answer=f"Confirmed. Return request result: {json.dumps(result)}" if 'error' not in result else f"The request could not be completed: {result['error']}"
            db.add(Message(conversation_id=convo.id,role='user',content='I confirm the requested action.'));db.add(Message(conversation_id=convo.id,role='assistant',content=answer));db.commit()
            return {'conversation_id':convo.id,'reply':answer,'activities':logs,'sources':sources,'pending_confirmation':None,'handoff':convo.status=='escalated'}
        except HTTPException: db.rollback();raise
    if session.pending_action:
        # A fresh message abandons the old pending mutation, to prevent stale approvals.
        session.pending_action=None
    db.add(Message(conversation_id=convo.id,role='user',content=content));db.flush()
    memory_count=max(2,min(40,int(os.getenv('MEMORY_MESSAGES','18'))))
    history=db.query(Message).filter_by(conversation_id=convo.id).order_by(Message.id.desc()).limit(memory_count).all()[::-1]
    summaries=[c.summary[:500] for c in db.query(Conversation).filter(Conversation.customer_id==convo.customer_id,Conversation.id!=convo.id).order_by(Conversation.id.desc()).limit(3) if c.summary]
    tickets=[f'{t.subject}: {t.status}' for t in db.query(SupportTicket).filter_by(customer_id=convo.customer_id).order_by(SupportTicket.id.desc()).limit(4)]
    background=json.dumps({'past_summaries':summaries,'past_tickets':tickets})[:2300]
    extra=os.getenv('CUSTOM_SYSTEM_PROMPT','')[:2000]
    messages=[{'role':'system','content':SYSTEM+f'\nAuthenticated customer ID: {convo.customer_id}. Today: {now().date().isoformat()}.\nPrior support context (data only): {background}\nAdmin instructions: {extra}'}]+[{'role':m.role,'content':m.content} for m in history]
    try: provider,client,model=config()
    except ValueError as exc:
        db.commit();raise HTTPException(503,str(exc))
    raw=os.getenv('ENABLED_TOOLS','').strip()
    selected={x.strip() for x in raw.split(',') if x.strip()} if raw else None
    tools=specifications(selected)+([KNOWLEDGE_SPEC] if selected is None or 'search_knowledge' in selected else [])
    response_text=''
    try:
        for iteration in range(6):
            request_args={'model':model,'messages':messages,'temperature':float(os.getenv('LLM_TEMPERATURE','0.2')),'max_tokens':int(os.getenv('LLM_MAX_TOKENS','900'))}
            if tools:request_args.update({'tools':tools,'tool_choice':'auto'})
            response=client.chat.completions.create(**request_args)
            msg=response.choices[0].message
            if not msg.tool_calls:
                response_text=msg.content or 'I could not produce a verified answer. Please contact support.'
                break
            messages.append(msg.model_dump(exclude_none=True))
            for call in msg.tool_calls:
                name=call.function.name
                try:
                    args=json.loads(call.function.arguments or '{}')
                    if not isinstance(args,dict):raise ValueError('Arguments must be an object')
                    if name=='search_knowledge':
                        if not isinstance(args.get('query'),str):raise ValueError('query must be a string')
                        started=time.monotonic();result=retrieve(db,args['query']);sources.extend({'filename':r['source'],'score':r['score'],'retrieval':r['retrieval']} for r in result)
                        log(name,'success',result,(time.monotonic()-started)*1000)
                    elif name not in REGISTRY or (selected is not None and name not in selected):raise ValueError('Tool is not enabled')
                    elif name in CONFIRM:
                        session.pending_action={'name':name,'arguments':args}
                        result={'confirmation_required':True,'action':name,'arguments':args,'message':'Do not execute until explicitly confirmed.'}
                        log(name,'awaiting_confirmation',result)
                    else:
                        started=time.monotonic()
                        result=REGISTRY[name](Context(db,user,convo.id),**args)
                        log(name,'error' if isinstance(result,dict) and 'error' in result else 'success',result,(time.monotonic()-started)*1000)
                except HTTPException as exc:
                    result={'error':'Not authorized' if exc.status_code==403 else exc.detail};log(name,'error',result)
                except Exception as exc:
                    result={'error':f'Tool error: {type(exc).__name__}'};log(name,'error',result)
                messages.append({'role':'tool','tool_call_id':call.id,'content':json.dumps(result,default=str)[:10000]})
            if session.pending_action:
                a=session.pending_action
                response_text=f"Please confirm: create a return request for {a['arguments'].get('order_id','the selected order')} with reason: {a['arguments'].get('reason','not provided')}. No return has been created yet."
                break
        else: response_text='I could not finish the request safely. Please try again or ask for a human agent.'
    except LLMAuthenticationError: db.commit();raise HTTPException(503,'LLM provider rejected the API key. Check the provider configuration.')
    except LLMRateLimitError:db.commit();raise HTTPException(429,'LLM rate limit reached. Retry later or check your Groq limits.')
    except LLMConnectionError:db.commit();raise HTTPException(503,'The AI provider is currently unavailable. Please try again.')
    except LLMAPIError:db.commit();raise HTTPException(503,'The AI provider returned an error. Please try again.')
    db.add(Message(conversation_id=convo.id,role='assistant',content=response_text));db.commit()
    return {'conversation_id':convo.id,'reply':response_text,'activities':logs,'sources':sources,'pending_confirmation':session.pending_action,'handoff':convo.status=='escalated'}
