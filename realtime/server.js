import express from 'express';
import cors from 'cors';
const app=express();
const upstream=process.env.PYTHON_API_URL;
app.use(cors({origin:process.env.FRONTEND_ORIGIN||false}));
app.get('/health',(_,res)=>res.json({status:'ok',service:'jeztech-realtime',configured:Boolean(upstream)}));
app.get('/api/v1/events',async(req,res)=>{
 const auth=req.get('authorization');
 if(!auth?.startsWith('Bearer '))return res.sendStatus(401);
 if(!upstream)return res.sendStatus(503);
 let closed=false,busy=false,timer;
 res.on('close',()=>{closed=true;clearInterval(timer)});
 async function poll(){
 if(closed||busy)return;
 busy=true;
 try{
 const r=await fetch(new URL('/api/v1/exam-workflow/allocations',upstream),{headers:{Authorization:auth},signal:AbortSignal.timeout(10000)});
 if(!r.ok){if(!res.headersSent)res.sendStatus(r.status);else res.end();return;}
 const rows=await r.json();
 if(closed)return;
 if(!res.headersSent){res.set({'Content-Type':'text/event-stream','Cache-Control':'no-cache, no-transform','X-Accel-Buffering':'no'});res.flushHeaders();}
 res.write('data: '+JSON.stringify({server_time:new Date().toISOString(),allocations:rows.map(x=>({id:x.id,exam_id:x.exam_id,closes:x.closes,submitted_at:x.submitted_at,decision:x.decision}))})+'\n\n');
 }catch{if(!res.headersSent)res.sendStatus(502);else res.end();}
 finally{busy=false;}
 }
 await poll();if(!closed&&!res.writableEnded)timer=setInterval(poll,10000);
});
app.listen(Number(process.env.PORT||3000),'0.0.0.0');
