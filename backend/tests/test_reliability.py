from unittest.mock import patch
from fastapi import HTTPException
from app.tools.registry import REGISTRY,specifications
from app.services.auth_service import make_token

def test_tool_catalog():assert len(REGISTRY)>=15 and all(x['function']['parameters']['type']=='object' for x in specifications())
def test_empty_message(client,headers):assert client.post('/api/chat',json={'message':' '},headers=headers).status_code==422
def test_bad_password(client):assert client.post('/api/auth/login',json={'email':'aarav@example.com','password':'wrong'}).status_code==401
def test_unknown_question_handled_by_model(client,headers):
    from types import SimpleNamespace
    fake=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs:SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[],content='That is outside store support.'))]))))
    with patch('app.agents.support_agent.config',return_value=('groq',fake,'mock')):
        res=client.post('/api/chat',json={'message':'Forecast the stock market'},headers=headers)
    assert res.status_code==200 and 'outside' in res.json()['reply']

def test_llm_rate_limit(client,headers):
    from app.services.llm_service import LLMRateLimitError
    from types import SimpleNamespace
    def fail(**kwargs):raise LLMRateLimitError()
    fake=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fail)))
    with patch('app.agents.support_agent.config',return_value=('groq',fake,'test')):
        r=client.post('/api/chat',json={'message':'Hello'},headers=headers)
    assert r.status_code==429 and 'limit' in r.json()['detail']

def test_llm_invalid_key(client,headers):
    from app.services.llm_service import LLMAuthenticationError
    from types import SimpleNamespace
    def fail(**kwargs):raise LLMAuthenticationError()
    fake=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=fail)))
    with patch('app.agents.support_agent.config',return_value=('groq',fake,'test')):
        r=client.post('/api/chat',json={'message':'Hello'},headers=headers)
    assert r.status_code==503 and 'API key' in r.json()['detail']

def test_tool_error_is_audited(client,headers):
    from types import SimpleNamespace
    calls=[SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[SimpleNamespace(id='t3',function=SimpleNamespace(name='get_product_details',arguments='{"product_id":9999}'))],content=None,model_dump=lambda exclude_none:{'role':'assistant','tool_calls':[{'id':'t3','type':'function','function':{'name':'get_product_details','arguments':'{"product_id":9999}'}}]}))]),SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(tool_calls=[],content='That item is not in the catalog.'))])]
    fake=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **kwargs:calls.pop(0))))
    with patch('app.agents.support_agent.config',return_value=('groq',fake,'mock')):
        r=client.post('/api/chat',json={'message':'Check item 9999'},headers=headers)
    assert r.status_code==200
    assert r.json()['activities'][0]['status']=='error'
    assert 'not found' in r.json()['activities'][0]['result']['error'].lower()
