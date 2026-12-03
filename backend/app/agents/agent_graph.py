"""LangGraph orchestration of request preflight, LLM/tool execution, and response validation.

The LLM/function-call loop stays in support_agent.send() so every function call is
verified and audited by the backend, not run by untrusted model-generated code.
"""
from functools import lru_cache
from typing import TypedDict,Any
from fastapi import HTTPException

class AgentState(TypedDict):
    db:Any
    user:Any
    content:str
    conversation_id:int|None
    confirmation:bool
    result:dict|None

def validate(state:AgentState):
    if not state['content'].strip() and not state['confirmation']:
        raise HTTPException(422,'Message is empty')
    return {}

def reason_and_execute(state:AgentState):
    from .support_agent import send
    result=send(state['db'],state['user'],state['content'],state.get('conversation_id'),state.get('confirmation',False))
    return {'result':result}

def validate_response(state:AgentState):
    result=state.get('result')
    if not result or 'reply' not in result or 'activities' not in result:
        raise HTTPException(503,'Agent execution did not return a valid result')
    return {}

@lru_cache(maxsize=1)
def compiled_graph():
    from langgraph.graph import StateGraph,START,END
    graph=StateGraph(AgentState)
    graph.add_node('preflight',validate)
    graph.add_node('reason_and_execute',reason_and_execute)
    graph.add_node('verify_result',validate_response)
    graph.add_edge(START,'preflight')
    graph.add_edge('preflight','reason_and_execute')
    graph.add_edge('reason_and_execute','verify_result')
    graph.add_edge('verify_result',END)
    return graph.compile()

def run_graph(db,user,content,conversation_id=None,confirmation=False):
    initial={'db':db,'user':user,'content':content,'conversation_id':conversation_id,'confirmation':confirmation,'result':None}
    try:
        return compiled_graph().invoke(initial)['result']
    except ImportError:
        # Only for isolated local installs without LangGraph. Still real tool/LLM logic.
        validate(initial)
        result=reason_and_execute(initial)['result']
        validate_response(initial|{'result':result})
        return result
