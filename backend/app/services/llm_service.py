"""OpenAI-compatible Chat Completions transport using httpx; supports Groq, OpenAI, Gemini, Ollama.
No provider SDK lock-in. All responses are returned as tool-call-compatible objects.
"""
import os,json,httpx
from types import SimpleNamespace

class LLMAuthenticationError(Exception):pass
class LLMRateLimitError(Exception):pass
class LLMConnectionError(Exception):pass
class LLMAPIError(Exception):pass
PROVIDERS={
 'groq':('GROQ_API_KEY','https://api.groq.com/openai/v1','llama-3.3-70b-versatile'),
 'openai':('OPENAI_API_KEY','https://api.openai.com/v1','gpt-4.1-mini'),
 'gemini':('GEMINI_API_KEY','https://generativelanguage.googleapis.com/v1beta/openai','gemini-2.5-flash'),
 'ollama':('OLLAMA_API_KEY','http://localhost:11434/v1','qwen2.5:7b')}
class CompatibleMessage:
    def __init__(self,raw):
        self.raw=raw;self.content=raw.get('content');self.tool_calls=[SimpleNamespace(id=t['id'],function=SimpleNamespace(**t['function'])) for t in raw.get('tool_calls',[]) or []]
    def model_dump(self,exclude_none=True):return {k:v for k,v in self.raw.items() if not exclude_none or v is not None}
class CompletionAPI:
    def __init__(self,key,url):self.key=key;self.url=url
    def create(self,**payload):
        try:
            with httpx.Client(timeout=httpx.Timeout(30,connect=8)) as client:
                response=client.post(self.url+'/chat/completions',headers={'Authorization':f'Bearer {self.key}'},json=payload)
        except (httpx.ConnectError,httpx.TimeoutException,httpx.NetworkError) as exc:raise LLMConnectionError from exc
        if response.status_code in (401,403):raise LLMAuthenticationError
        if response.status_code==429:raise LLMRateLimitError
        if not response.is_success:raise LLMAPIError(f'Provider HTTP {response.status_code}')
        try:return SimpleNamespace(choices=[SimpleNamespace(message=CompatibleMessage(c['message'])) for c in response.json()['choices']])
        except (KeyError,ValueError,TypeError) as exc:raise LLMAPIError('Invalid provider response') from exc
class ProviderClient:
    def __init__(self,key,url):self.chat=SimpleNamespace(completions=CompletionAPI(key,url))

class TracedCompletion:
    """Makes Morse-traced Groq calls compatible with the agent."""

    def __init__(self, client):
        self.client = client

    def create(self, **kwargs):
        import openai

        try:
            return self.client.chat.completions.create(
                **kwargs
            )

        except openai.AuthenticationError as exc:
            raise LLMAuthenticationError(
                "Provider authentication failed"
            ) from exc

        except openai.RateLimitError as exc:
            raise LLMRateLimitError(
                "Provider rate limit reached"
            ) from exc

        except (
            openai.APIConnectionError,
            openai.APITimeoutError
        ) as exc:
            raise LLMConnectionError(
                "Provider connection failed"
            ) from exc

        except openai.APIError as exc:
            raise LLMAPIError(
                "Provider API request failed"
            ) from exc


class TracedProvider:
    def __init__(self, client):
        self.chat = SimpleNamespace(
            completions=TracedCompletion(client)
        )

def config():
    provider=os.getenv('LLM_PROVIDER','groq').lower()
    if provider not in PROVIDERS:raise ValueError('Unknown LLM provider')
    key_name,url,default=PROVIDERS[provider]
    key=os.getenv(key_name, 'ollama' if provider=='ollama' else '')
    if not key:raise ValueError(f'No AI configured: set {key_name} in backend/.env and restart the backend.')
    
    model = os.getenv("LLM_MODEL", default)
    base_url = os.getenv("LLM_BASE_URL") or url

    # Use Morse tracing for Groq calls
    if provider == "groq" and os.getenv("MORSE_API_KEY"):
        from openai import OpenAI
        from morse_ai.adapters.openai import wrap

        groq_client = OpenAI(
            api_key=key,
            base_url=base_url,
            timeout=30.0
        )

        traced_client = wrap(groq_client)

        return (
            provider,
            TracedProvider(traced_client),
            model
        )

    # Keep the original client when Morse is disabled
    return (
        provider,
        ProviderClient(key, base_url),
        model
    )


def readiness():
    try:
        provider,_,model=config();return {'configured':True,'provider':provider,'model':model,'message':'API key configured; live connectivity is not verified'}
    except ValueError as exc:return {'configured':False,'provider':os.getenv('LLM_PROVIDER','groq'),'model':None,'message':str(exc)}
