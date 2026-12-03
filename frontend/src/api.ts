export const API=import.meta.env.VITE_API_URL||'';
export const token=()=>localStorage.getItem('supportbot_token')||'';
export async function request<T=any>(path:string,options:RequestInit={}):Promise<T>{
  const headers:Record<string,string>={...(! (options.body instanceof FormData)?{'Content-Type':'application/json'}:{}),...(options.headers as Record<string,string>||{} )};
  if(token())headers.Authorization=`Bearer ${token()}`;
  let response:Response;
  try{response=await fetch(API+'/api'+path,{...options,headers})}catch{throw new Error('Backend is unavailable. Start FastAPI on port 8000.')}
  const result=await response.json().catch(()=>({detail:'Unexpected server response'}));
  if(!response.ok)throw new Error(typeof result.detail==='string'?result.detail:JSON.stringify(result.detail||result));
  return result;
}
export const post=(path:string,data:unknown)=>request(path,{method:'POST',body:JSON.stringify(data)});
export const patch=(path:string,data:unknown)=>request(path,{method:'PATCH',body:JSON.stringify(data)});
export const put=(path:string,data:unknown)=>request(path,{method:'PUT',body:JSON.stringify(data)});
export const del=(path:string)=>request(path,{method:'DELETE'});
