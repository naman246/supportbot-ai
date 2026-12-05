from unittest.mock import patch
from types import SimpleNamespace
from app.database.models import Conversation,Message

def test_login(client):
    r=client.post('/api/auth/login',json={'email':'aarav@example.com','password':'Customer123!'})
    assert r.status_code==200 and r.json()['access_token']
def test_unauthorized_api(client):assert client.get('/api/orders').status_code==401
def test_customer_cannot_manage_products(client,headers):
    assert client.post('/api/products',json={'name':'bad','sku':'X','price':3,'stock':2},headers=headers).status_code==403
def test_customer_order_isolation(client,headers):
    r=client.get('/api/orders',headers=headers);assert r.status_code==200 and all(o['customer_id']==1 for o in r.json())
def test_knowledge_upload(client,admin_headers):
    result=client.post('/api/knowledge/upload',files={'file':('test.txt',b'Serial reset instructions are on the back of the unit.','text/plain')},headers=admin_headers)
    assert result.status_code==200 and result.json()['chunks']>0
def test_malformed_upload(client,admin_headers):
    assert client.post('/api/knowledge/upload',files={'file':('bad.jpg',b'XXX','image/jpeg')},headers=admin_headers).status_code==415
def test_config_error_without_key(client,headers):
    with patch('app.agents.support_agent.config',side_effect=ValueError('No AI configured')):
        r=client.post('/api/chat',json={'message':'Hi'},headers=headers)
    assert r.status_code==503 and 'No AI configured' in r.json()['detail']
def test_mocked_provider_tool_call(client,headers):
    # Fake provider only in automated test: tests the production tool-call loop, not a real Groq connection.
    calls=[SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[SimpleNamespace(id='t1',function=SimpleNamespace(name='get_order_status',arguments='{"order_id":"ORD1001"}'))],content=None,model_dump=lambda exclude_none: {'role':'assistant','tool_calls':[{'id':'t1','type':'function','function':{'name':'get_order_status','arguments':'{"order_id":"ORD1001"}'}}]}))]),SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[],content='Your demo order ORD1001 has shipped.'))])]
    fake=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs:calls.pop(0))))
    with patch('app.agents.support_agent.config',return_value=('groq',fake,'fake-test-model')):
        r=client.post('/api/chat',json={'message':'Where is ORD1001?'},headers=headers)
    assert r.status_code==200,r.text
    assert r.json()['activities'][0]['name']=='get_order_status'
    assert r.json()['activities'][0]['result']['status']=='shipped'
def test_multi_turn_persistence(client,headers):
    fake=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs:SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[],content='Please provide the order number.'))]))))
    with patch('app.agents.support_agent.config',return_value=('groq',fake,'mock')):
        r1=client.post('/api/chat',json={'message':'Where is my order?'},headers=headers).json()
        r2=client.post('/api/chat',json={'message':'Order ORD1001', 'conversation_id':r1['conversation_id']},headers=headers).json()
    history=client.get('/api/conversations/'+str(r1['conversation_id']),headers=headers).json()
    assert r1['conversation_id']==r2['conversation_id'] and len(history['messages'])==4
def test_conversation_isolation(client,headers,db,maya):
    c=Conversation(customer_id=maya.customer_id);db.add(c);db.commit()
    assert client.get('/api/conversations/'+str(c.id),headers=headers).status_code==403
def test_pending_return_requires_confirmation(client,headers,db):
    calls=[SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[SimpleNamespace(id='t2',function=SimpleNamespace(name='create_return_request',arguments='{"order_id":"ORD1002","reason":"Damaged display"}'))],content=None,model_dump=lambda exclude_none: {'role':'assistant','tool_calls':[]}))])]
    fake=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs:calls.pop(0))))
    with patch('app.agents.support_agent.config',return_value=('groq',fake,'mock')):
        reply=client.post('/api/chat',json={'message':'Return ORD1002, damaged display'},headers=headers).json()
    assert reply['pending_confirmation'] is not None
    from app.database.models import SupportTicket
    assert db.query(SupportTicket).count()==0
    confirmed=client.post('/api/chat',json={'message':'','conversation_id':reply['conversation_id'],'confirm':True},headers=headers)
    assert confirmed.status_code==200
    db.expire_all(); assert db.query(SupportTicket).count()==1
