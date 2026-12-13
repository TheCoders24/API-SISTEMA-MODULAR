"""Panel y API de seguridad (IPs bloqueadas, intentos, logs sospechosos)."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse

from ...Roles_system.roles_system import require_roles
from ..application.services import LogService

router = APIRouter(prefix="/seguridad", tags=["seguridad"])
service = LogService()


@router.get("/blocked-ips")
async def list_blocked_ips(
    limit: int = Query(200, ge=1, le=1000),
    _: dict = Depends(require_roles("admin")),
):
    return {"items": await service.list_blocked_ips(limit=limit)}


@router.delete("/blocked-ips/{ip}")
async def unblock_ip(ip: str, _: dict = Depends(require_roles("admin"))):
    removed = await service.unblock_ip(ip)
    return {"ip": ip, "unblocked": removed > 0, "removed": removed}


@router.get("/bad-attempts")
async def list_bad_attempts(
    limit: int = Query(200, ge=1, le=1000),
    _: dict = Depends(require_roles("admin")),
):
    return {"items": await service.list_bad_attempts(limit=limit)}


@router.delete("/bad-attempts")
async def clear_bad_attempts(
    ip: str | None = Query(None),
    _: dict = Depends(require_roles("admin")),
):
    removed = await service.clear_bad_attempts(ip)
    return {"ip": ip, "removed": removed}


@router.get("/suspicious-logs")
async def list_suspicious_logs(
    ip: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
    _: dict = Depends(require_roles("admin")),
):
    return {"items": await service.list_suspicious_logs(ip=ip, limit=limit)}


@router.get("/panel", response_class=HTMLResponse, include_in_schema=False)
async def seguridad_panel():
    return HTMLResponse(PANEL_HTML)


PANEL_HTML = """<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width,initial-scale=1"/>
  <title>Panel de Seguridad</title>
  <style>
    body{font-family:system-ui,Segoe UI,Arial;margin:24px;background:#f6f7fb;color:#1f2937}
    h1{margin:0 0 8px} .muted{color:#6b7280;margin-bottom:16px}
    .row{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:16px}
    input,button{padding:10px 12px;border:1px solid #d1d5db;border-radius:8px}
    button{cursor:pointer;background:#111827;color:#fff;border-color:#111827}
    button.secondary{background:#fff;color:#111827}
    .card{background:#fff;border:1px solid #e5e7eb;border-radius:12px;padding:16px;margin-bottom:16px}
    table{width:100%;border-collapse:collapse;font-size:14px}
    th,td{padding:8px;border-bottom:1px solid #e5e7eb;text-align:left;vertical-align:top}
    th{background:#f9fafb} .ok{color:#059669} .err{color:#dc2626}
    pre{white-space:pre-wrap;word-break:break-word;margin:0}
  </style>
</head>
<body>
  <h1>Panel de Seguridad</h1>
  <div class="muted">Administra IPs bloqueadas, intentos fallidos y logs sospechosos. Las APIs requieren rol <b>admin</b>.</div>
  <div class="row">
    <input id="token" style="min-width:420px" placeholder="Bearer token JWT de admin"/>
    <button onclick="loadAll()">Cargar</button>
    <button class="secondary" onclick="clearToken()">Limpiar token</button>
  </div>
  <div id="status" class="muted"></div>

  <div class="card">
    <h3>IPs bloqueadas</h3>
    <div class="row"><input id="unblockIp" placeholder="IP a desbloquear"/><button onclick="unblockIp()">Desbloquear</button></div>
    <table><thead><tr><th>IP</th><th>Motivo</th><th>Bloqueada hasta</th></tr></thead><tbody id="blocked"></tbody></table>
  </div>

  <div class="card">
    <h3>Intentos fallidos</h3>
    <div class="row"><input id="clearIp" placeholder="IP (vacío = todas)"/><button onclick="clearAttempts()">Limpiar intentos</button></div>
    <table><thead><tr><th>IP</th><th>Ruta</th><th>Intentos</th><th>Ventana expira</th><th>Último intento</th></tr></thead><tbody id="attempts"></tbody></table>
  </div>

  <div class="card">
    <h3>Logs sospechosos</h3>
    <table><thead><tr><th>Fecha</th><th>IP</th><th>Ruta</th><th>Patrón</th><th>Payload</th></tr></thead><tbody id="logs"></tbody></table>
  </div>

<script>
const $ = id => document.getElementById(id);
const token = () => localStorage.getItem('seg_token') || '';
$('token').value = token();
$('token').addEventListener('change', e => localStorage.setItem('seg_token', e.target.value.trim()));
function clearToken(){ localStorage.removeItem('seg_token'); $('token').value=''; }
async function api(path, opts={}){
  const r = await fetch(path, { ...opts, headers: { 'Content-Type':'application/json', ...(opts.headers||{}), 'Authorization': 'Bearer ' + ($('token').value.trim()||token()) }});
  const t = await r.text(); let d; try{ d=JSON.parse(t);}catch{ d=t; }
  if(!r.ok) throw new Error(typeof d==='string'?d:JSON.stringify(d));
  return d;
}
function esc(s){ return String(s??'').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
async function loadAll(){
  $('status').textContent='Cargando...';
  try{
    const [b,a,l] = await Promise.all([api('/api/v1/seguridad/blocked-ips'), api('/api/v1/seguridad/bad-attempts'), api('/api/v1/seguridad/suspicious-logs?limit=100')]);
    $('blocked').innerHTML = (b.items||[]).map(x=>`<tr><td>${esc(x.ip)}</td><td>${esc(x.reason)}</td><td>${esc(x.blocked_until)}</td></tr>`).join('') || '<tr><td colspan="3">Sin IPs bloqueadas</td></tr>';
    $('attempts').innerHTML = (a.items||[]).map(x=>`<tr><td>${esc(x.ip)}</td><td>${esc(x.route)}</td><td>${esc(x.attempts)}</td><td>${esc(x.window_expires_at)}</td><td>${esc(x.last_attempt)}</td></tr>`).join('') || '<tr><td colspan="5">Sin intentos</td></tr>';
    $('logs').innerHTML = (l.items||[]).map(x=>`<tr><td>${esc(x.created_at)}</td><td>${esc(x.ip)}</td><td>${esc(x.route)}</td><td>${esc(x.pattern)}</td><td><pre>${esc(x.payload_snippet)}</pre></td></tr>`).join('') || '<tr><td colspan="5">Sin logs</td></tr>';
    $('status').innerHTML = '<span class="ok">Datos cargados</span>';
  }catch(e){ $('status').innerHTML = '<span class="err">'+esc(e.message)+'</span>'; }
}
async function unblockIp(){ try{ await api('/api/v1/seguridad/blocked-ips/'+encodeURIComponent($('unblockIp').value.trim()), {method:'DELETE'}); $('unblockIp').value=''; await loadAll(); }catch(e){ $('status').innerHTML='<span class="err">'+esc(e.message)+'</span>'; } }
async function clearAttempts(){ try{ const ip=$('clearIp').value.trim(); await api('/api/v1/seguridad/bad-attempts'+(ip?'?ip='+encodeURIComponent(ip):''), {method:'DELETE'}); await loadAll(); }catch(e){ $('status').innerHTML='<span class="err">'+esc(e.message)+'</span>'; } }
</script>
</body>
</html>
"""
