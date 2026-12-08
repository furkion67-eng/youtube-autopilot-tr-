"""Small mobile-first control panel served by the API itself."""
from fastapi import APIRouter, Header
from fastapi.responses import HTMLResponse

router = APIRouter()


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def dashboard():
    return HTMLResponse(r"""
<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#111827"><title>YouTube Autopilot TR</title>
<style>
:root{color-scheme:dark;font:16px system-ui;background:#0b1220;color:#e5e7eb}*{box-sizing:border-box}
body{margin:0 auto;padding:24px 16px;max-width:760px}h1{font-size:1.55rem;margin:.2rem 0}
p{color:#9ca3af}.panel{background:#151f31;border:1px solid #29364b;border-radius:14px;padding:18px;margin:16px 0}
label{display:block;margin:12px 0 6px;color:#cbd5e1}input,button{font:inherit;width:100%;padding:12px;border-radius:9px;border:1px solid #40506a;background:#0e1727;color:#fff}
button{background:#2563eb;border:0;font-weight:650;margin-top:14px;cursor:pointer}button.secondary{background:#334155}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}.job{padding:12px 0;border-top:1px solid #29364b;overflow-wrap:anywhere}
small{color:#94a3b8}.status{color:#93c5fd}#message{min-height:1.5em;color:#fbbf24}
@media(max-width:480px){.grid{grid-template-columns:1fr}}
</style></head><body>
<h1>YouTube Autopilot TR</h1><p>Bulut üretim kuyruğu · kullanıcı onayı olmadan yayın yapılmaz.</p>
<section class="panel"><label for="token">API erişim anahtarı</label>
<input id="token" type="password" autocomplete="off" placeholder="Railway API_TOKEN" />
<small>Anahtar yalnızca bu sekmenin belleğinde kullanılır; tarayıcı depolamasına yazılmaz.</small>
<label for="topic">Video konusu</label><input id="topic" maxlength="300" placeholder="Örn. Türkiye'de yapay zekâ" />
<div class="grid"><div><label for="audience">Hedef kitle</label><input id="audience" value="Türkiye'deki genel izleyici" maxlength="200"></div>
<div><label for="seconds">Hedef süre (saniye)</label><input id="seconds" type="number" min="15" max="180" value="45"></div></div>
<button id="create">Üretim işi oluştur</button><button class="secondary" id="refresh">İşleri yenile</button>
<div id="message" role="status" aria-live="polite"></div></section>
<section class="panel"><h2>Son işler</h2><div id="jobs"><small>İşleri görmek için erişim anahtarını girip yenileyin.</small></div></section>
<script>
let token='';
const $=id=>document.getElementById(id);
async function api(path,options={}){const response=await fetch(path,{...options,headers:{'Content-Type':'application/json','Authorization':'Bearer '+token,...(options.headers||{})}});const body=await response.json().catch(()=>({detail:'Sunucu yanıtı okunamadı'}));if(!response.ok)throw Error(body.detail||('HTTP '+response.status));return body}
function message(value){$('message').textContent=value}
async function refresh(){token=$('token').value.trim();if(!token){message('Önce API erişim anahtarını girin.');return}
try{const jobs=await api('/api/jobs');const root=$('jobs');root.replaceChildren();if(!jobs.length){root.textContent='Henüz iş yok.';return}
for(const job of jobs){const item=document.createElement('div');item.className='job';const title=document.createElement('strong');title.textContent='#'+job.id+' · '+job.topic;const state=document.createElement('div');state.className='status';state.textContent=job.status;const detail=document.createElement('small');detail.textContent=job.error||job.created_at||'';item.append(title,state,detail);root.append(item)}}catch(error){message(error.message)}}
$('refresh').addEventListener('click',refresh);
$('create').addEventListener('click',async()=>{token=$('token').value.trim();if(!token){message('Önce API erişim anahtarını girin.');return}
try{const result=await api('/api/create',{method:'POST',headers:{'Idempotency-Key':crypto.randomUUID()},body:JSON.stringify({topic:$('topic').value,audience:$('audience').value,target_seconds:Number($('seconds').value)})});message('İş kuyruğa alındı: #'+result.job_id);await refresh()}catch(error){message(error.message)}});
</script></body></html>""")


@router.get("/api/queue/stats")
def queue_stats_endpoint(authorization: str | None = Header(default=None)):
    """Authenticated aggregate queue telemetry for the cloud control panel."""
    import hmac
    from fastapi import HTTPException
    from app.config import settings
    from app.queue import queue_stats

    expected = settings.api_token
    supplied = (authorization or "").removeprefix("Bearer ").strip()
    if not expected or not hmac.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="API authentication required")
    return queue_stats()
