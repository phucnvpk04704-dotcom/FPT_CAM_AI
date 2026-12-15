import {useEffect,useRef,useState} from 'react';
import {Camera,RefreshCw} from 'lucide-react';
export default function CameraCapture({onCapture,label='Chụp ảnh xác thực'}){
 const video=useRef(null), stream=useRef(null); const [error,setError]=useState(''); const [ready,setReady]=useState(false);
 useEffect(()=>{ (async()=>{try{stream.current=await navigator.mediaDevices.getUserMedia({video:{facingMode:'user',width:{ideal:640},height:{ideal:480}},audio:false}); if(video.current){video.current.srcObject=stream.current; await video.current.play();setReady(true)}}catch(e){setError('Không truy cập được camera. Hãy cấp quyền camera và dùng HTTPS hoặc localhost.')}})(); return ()=>stream.current?.getTracks().forEach(t=>t.stop()) },[]);
 const capture=()=>{if(!video.current)return;const c=document.createElement('canvas');c.width=video.current.videoWidth;c.height=video.current.videoHeight;c.getContext('2d').drawImage(video.current,0,0);onCapture(c.toDataURL('image/jpeg',.9));};
 return <div className="camera-box"><video ref={video} playsInline muted/><div className="camera-actions"><button className="btn primary" disabled={!ready} onClick={capture}><Camera size={16}/>{label}</button></div>{error&&<p className="error">{error}</p>}</div>
}
