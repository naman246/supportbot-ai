import pytest
from fastapi import HTTPException
from app.tools.registry import *
from app.database.models import Conversation,SupportTicket

def ctx(db,alice):
    c=Conversation(customer_id=alice.customer_id);db.add(c);db.flush();return Context(db,alice,c.id)
def test_product_search(db,alice):
    found=search_products(ctx(db,alice),'headphones',5000)
    assert len(found)==2 and all(x['price']<=5000 for x in found)
def test_comparisons(db,alice):
    products=compare_products(ctx(db,alice),[1,2]);assert len(products)==2 and products[0]['price']!=products[1]['price']
def test_order_lookup(db,alice):assert get_order_status(ctx(db,alice),'ORD1001')['status']=='shipped'
def test_foreign_order_forbidden(db,alice):
    with pytest.raises(HTTPException) as exc:get_order_status(ctx(db,alice),'ORD2001')
    assert exc.value.status_code==403
def test_policy(db,alice):assert '7 calendar days' in get_refund_policy(ctx(db,alice))['policy']
def test_refund_eligible(db,alice):assert check_refund_eligibility(ctx(db,alice),'ORD1002')['eligible']
def test_return_creation(db,alice):
    c=ctx(db,alice);created=create_return_request(c,'ORD1002','Screen malfunction')
    assert db.get(SupportTicket,created['ticket_id']).subject=='Return request ORD1002'
def test_missing_order(db,alice):assert get_order_status(ctx(db,alice),'INVALID')['error']=='Order not found'
def test_human_handoff(db,alice):
    c=ctx(db,alice);t=create_support_ticket(c,'Repeated issue','Still not fixed')
    assert escalate_to_human(c,t['ticket_id'],'Repeated contact')['status']=='escalated'
def test_retrieval(db):
    from app.rag.retriever import retrieve
    found=retrieve(db,'refund days return');assert found and 'return-policy' in found[0]['source']
def test_customer_scope(db,maya):
    with pytest.raises(HTTPException):get_customer_profile(Context(db,maya,1),1)
