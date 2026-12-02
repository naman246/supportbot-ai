from dataclasses import dataclass
from typing import Callable
from sqlalchemy.orm import Session
from fastapi import HTTPException
from app.database.models import *
from app.services.auth_service import ensure_owner

@dataclass
class Context:
    db:Session
    user:object
    conversation_id:int

def order_for(ctx,order_id):
    order=ctx.db.query(Order).filter(Order.order_number==order_id).first()
    if not order: return None
    ensure_owner(ctx.user,order.customer_id)
    return order

def search_products(ctx,query='',max_price=None):
    q=ctx.db.query(Product)
    if query: q=q.filter((Product.name.ilike(f'%{query}%')) | (Product.category.ilike(f'%{query}%')) | (Product.description.ilike(f'%{query}%')))
    if max_price is not None: q=q.filter(Product.price<=max_price)
    return [pdict(p) for p in q.limit(15)]
def pdict(p):return dict(id=p.id,name=p.name,sku=p.sku,description=p.description,category=p.category,price=p.price,stock=p.stock)
def get_product_details(ctx,product_id):
    p=ctx.db.get(Product,product_id); return pdict(p) if p else {'error':'Product not found'}
def check_product_availability(ctx,product_id):
    p=ctx.db.get(Product,product_id);return {'product_id':product_id,'available':p.stock>0,'stock':p.stock} if p else {'error':'Product not found'}
def compare_products(ctx,product_ids):
    return [pdict(p) for p in ctx.db.query(Product).filter(Product.id.in_(product_ids)).all()]
def get_order_status(ctx,order_id):
    o=order_for(ctx,order_id);return {'order_id':o.order_number,'status':o.status} if o else {'error':'Order not found'}
def get_order_details(ctx,order_id):
    o=order_for(ctx,order_id)
    if not o:return {'error':'Order not found'}
    return {'order_id':o.order_number,'status':o.status,'placed_at':o.placed_at.isoformat(),'items':[{'product_id':i.product_id,'quantity':i.quantity,'price':i.unit_price} for i in o.items]}
def get_tracking_information(ctx,order_id):
    o=order_for(ctx,order_id)
    return {'order_id':o.order_number,'status':o.status,'carrier':o.carrier,'tracking_number':o.tracking_number} if o else {'error':'Order not found'}
def get_refund_policy(ctx):
    d=ctx.db.query(KnowledgeDocument).filter(KnowledgeDocument.filename.ilike('%return-policy%')).first()
    return {'policy':d.content if d else None,'source':d.filename if d else None,'warning':None if d else 'No authoritative policy uploaded'}
def check_refund_eligibility(ctx,order_id):
    o=order_for(ctx,order_id)
    if not o:return {'error':'Order not found'}
    policy=get_refund_policy(ctx)
    if not policy['policy']:return {'eligible':None,'reason':'No refund policy available; human review required'}
    if o.status!='delivered':return {'eligible':False,'reason':'Order not delivered; contact support for cancellation options'}
    if not o.delivered_at:return {'eligible':None,'reason':'Delivery date missing; manual review required'}
    elapsed=(now().replace(tzinfo=None)-o.delivered_at.replace(tzinfo=None)).days
    return {'eligible':elapsed<=7,'days_since_delivery':elapsed,'reason':'Within 7-day demo return window, pending item inspection' if elapsed<=7 else 'Outside 7-day demo return window','policy_source':policy['source']}
def create_return_request(ctx,order_id,reason):
    o=order_for(ctx,order_id)
    if not o:return {'error':'Order not found'}
    eligibility=check_refund_eligibility(ctx,order_id)
    if eligibility.get('eligible') is not True:return {'error':'Return not automatically eligible','eligibility':eligibility}
    ticket=SupportTicket(customer_id=o.customer_id,conversation_id=ctx.conversation_id,subject=f'Return request {order_id}',description=reason,priority='medium',status='open')
    ctx.db.add(ticket);ctx.db.flush();return {'ticket_id':ticket.id,'status':'submitted','order_id':order_id}
def get_customer_profile(ctx,customer_id):
    ensure_owner(ctx.user,customer_id)
    c=ctx.db.get(Customer,customer_id)
    return {'id':c.id,'name':c.name,'email':c.email,'preferences':c.preferences} if c else {'error':'Customer not found'}
def get_customer_orders(ctx,customer_id):
    ensure_owner(ctx.user,customer_id)
    return [get_order_status(ctx,o.order_number) for o in ctx.db.query(Order).filter_by(customer_id=customer_id).all()]
def create_support_ticket(ctx,subject,description,priority='medium'):
    if priority not in ('low','medium','high','urgent'):priority='medium'
    t=SupportTicket(customer_id=ctx.user.customer_id or ctx.db.get(Conversation,ctx.conversation_id).customer_id,conversation_id=ctx.conversation_id,subject=subject[:200],description=description,priority=priority)
    ctx.db.add(t);ctx.db.flush();return {'ticket_id':t.id,'status':t.status}
def escalate_to_human(ctx,ticket_id,reason):
    t=ctx.db.get(SupportTicket,ticket_id)
    if not t: return {'error':'Ticket not found'}
    ensure_owner(ctx.user,t.customer_id)
    t.status='escalated';t.priority='high';ctx.db.get(Conversation,ctx.conversation_id).status='escalated'
    return {'ticket_id':t.id,'status':t.status,'reason':reason}
def save_conversation_summary(ctx,summary):
    c=ctx.db.get(Conversation,ctx.conversation_id);c.summary=summary[:4000];return {'saved':True}

# Tool definitions are used by the actual LLM API; handlers always run on the server.
REGISTRY={f.__name__:f for f in [search_products,get_product_details,check_product_availability,compare_products,get_order_status,get_order_details,get_tracking_information,get_refund_policy,check_refund_eligibility,create_return_request,get_customer_profile,get_customer_orders,create_support_ticket,escalate_to_human,save_conversation_summary]}
PARAMS={
 'search_products':{'query':{'type':'string'},'max_price':{'type':'number'}},
 'get_product_details':{'product_id':{'type':'integer'}},'check_product_availability':{'product_id':{'type':'integer'}},'compare_products':{'product_ids':{'type':'array','items':{'type':'integer'}}},
 'get_order_status':{'order_id':{'type':'string'}},'get_order_details':{'order_id':{'type':'string'}},'get_tracking_information':{'order_id':{'type':'string'}},
 'get_refund_policy':{},'check_refund_eligibility':{'order_id':{'type':'string'}},
 'create_return_request':{'order_id':{'type':'string'},'reason':{'type':'string'}},
 'get_customer_profile':{'customer_id':{'type':'integer'}},'get_customer_orders':{'customer_id':{'type':'integer'}},
 'create_support_ticket':{'subject':{'type':'string'},'description':{'type':'string'},'priority':{'type':'string','enum':['low','medium','high','urgent']}},
 'escalate_to_human':{'ticket_id':{'type':'integer'},'reason':{'type':'string'}},
 'save_conversation_summary':{'summary':{'type':'string'}}}
REQUIRED={'get_product_details':['product_id'],'check_product_availability':['product_id'],'compare_products':['product_ids'],'get_order_status':['order_id'],'get_order_details':['order_id'],'get_tracking_information':['order_id'],'check_refund_eligibility':['order_id'],'create_return_request':['order_id','reason'],'get_customer_profile':['customer_id'],'get_customer_orders':['customer_id'],'create_support_ticket':['subject','description'],'escalate_to_human':['ticket_id','reason'],'save_conversation_summary':['summary']}
MUTATIONS={'create_return_request','create_support_ticket','escalate_to_human','save_conversation_summary'}
CONFIRM={'create_return_request'}
def specifications(enabled=None):
    return [{'type':'function','function':{'name':name,'description':name.replace('_',' ').capitalize()+' using verified store records.','parameters':{'type':'object','properties':PARAMS[name],'required':REQUIRED.get(name,[]),'additionalProperties':False}}} for name in REGISTRY if enabled is None or name in enabled]
