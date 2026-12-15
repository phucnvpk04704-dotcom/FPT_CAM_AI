const API = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000/api';
export function setToken(token){ token ? localStorage.setItem('fpc_token',token) : localStorage.removeItem('fpc_token'); }
export async function request(path, options={}){
  const headers = {...(options.headers||{})};
  const token=localStorage.getItem('fpc_token'); if(token) headers.Authorization=`Bearer ${token}`;
  if(options.body && !(options.body instanceof FormData)) headers['Content-Type']='application/json';
  const res=await fetch(`${API}${path}`,{...options,headers});
  const data=await res.json().catch(()=>({detail:'Lỗi phản hồi từ máy chủ'}));
  if(!res.ok){const error=new Error(data.detail || 'Có lỗi xảy ra');error.status=res.status;throw error;}
  return data;
}
export async function requestBlob(path){
  const headers={};const token=localStorage.getItem('fpc_token');if(token)headers.Authorization=`Bearer ${token}`;
  const res=await fetch(`${API}${path}`,{headers});
  if(!res.ok){const data=await res.json().catch(()=>({detail:'Request failed'}));throw new Error(data.detail||'Request failed');}
  const blob = await res.blob();
  const disposition = res.headers.get('Content-Disposition') || '';
  const match = disposition.match(/filename="?([^";]+)"?/i);
  blob.downloadName = match?.[1] || 'report.xlsx';
  return blob;
}
