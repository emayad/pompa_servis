"""Bağımsız, paylaşılabilir HTML demo dosyasını üretir."""
import json
from pathlib import Path

import server
from mock_data import make_orders

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'demo-paylasim'

ADAPTER = r"""
const initialOrders = __ORDERS__;
const demoOptions = __OPTIONS__;
const storageKey = 'pompa-servis-share-demo-v2';
let memory = null;
function loadDemo(){
  if(memory) return memory;
  try { const saved=localStorage.getItem(storageKey); if(saved) memory=JSON.parse(saved); } catch(e) {}
  if(!memory) memory={orders:structuredClone(initialOrders),feedback:[]};
  return memory;
}
function persistDemo(state){
  try {localStorage.setItem(storageKey,JSON.stringify(state));}
  catch(e){throw Error('Tarayıcı depolaması kullanılamıyor veya dolu. Değişiklik kaydedilmedi.');}
  memory=state;
}
function serialKey(s){return String(s||'').trim().replace(/\s+/g,' ').toLowerCase()}
async function api(path,opts={}){
  const state=loadDemo();
  if(path==='/api/options')return demoOptions;
  if(path==='/api/orders' && !opts.method)return structuredClone(state.orders).sort((a,b)=>b.id-a.id);
  if(path.startsWith('/api/pumps/history?')){
    const serial=new URLSearchParams(path.split('?')[1]).get('serial');
    const rows=state.orders.filter(o=>serialKey(o.serial)===serialKey(serial)&&serialKey(serial));
    if(!rows.length)throw Error('Pompa bulunamadı.');
    return {pump:{serial,product:rows[0].product,model:rows[0].model},orders:structuredClone(rows).sort((a,b)=>b.id-a.id)};
  }
  if(opts.method==='POST'||opts.method==='PUT'){
    const data=JSON.parse(opts.body);
    const id=opts.method==='PUT'?Number(path.split('/').pop()):null;
    if(!data.number.trim()||!data.customer.trim())throw Error('İş emri numarası ve müşteri zorunludur.');
    if(data.start&&data.due&&data.due<data.start)throw Error('Termin, başlangıç tarihinden önce olamaz.');
    if(state.orders.some(o=>o.number===data.number.trim()&&o.id!==id))throw Error('Bu iş emri numarası zaten kayıtlı.');
    const next=structuredClone(state);
    data.number=data.number.trim(); data.customer=data.customer.trim();
    if(id!==null){
      const index=next.orders.findIndex(o=>o.id===id);
      if(index<0)throw Error('Kayıt bulunamadı.');
      next.orders[index]={...data,id};
    }else{
      data.id=Math.max(0,...next.orders.map(o=>o.id))+1;next.orders.push(data);
    }
    persistDemo(next);return {id:id??data.id};
  }
  throw Error('İşlem bulunamadı.');
}
"""

DEMO_UI = """
<div id="demoBar" style="background:#fff1cc;padding:10px 18px;color:#674800;display:flex;gap:10px;align-items:center;flex-wrap:wrap">
<strong>DEMO</strong><span>40 örnek iş emri · Değişiklikler yalnızca bu tarayıcıda tutulur.</span>
<button class="secondary" id="feedbackOpen">Görüş bildir</button>
<button class="secondary" id="resetDemo">Demoyu sıfırla</button></div>
<div class="overlay" id="feedbackOverlay" hidden><div class="dialog" role="dialog" aria-modal="true" aria-labelledby="feedbackTitle">
<div class="panelhead"><h2 id="feedbackTitle">UI ve UX görüşü</h2><button class="secondary" id="feedbackClose">Kapat</button></div>
<form id="feedbackForm"><div class="formbody grid">
<label class="field">Kullanım kolaylığı<select name="ease" required><option value="">Seçin</option><option>1 - Çok zor</option><option>2 - Zor</option><option>3 - Orta</option><option>4 - Kolay</option><option>5 - Çok kolay</option></select></label>
<label class="field">Görsel tasarım<select name="design" required><option value="">Seçin</option><option>1 - Zayıf</option><option>2</option><option>3</option><option>4</option><option>5 - Çok iyi</option></select></label>
<label class="field full">Hangi ekranı denediniz?<input name="screen" placeholder="Örn. iş emri formu"></label>
<label class="field full">Neler iyileştirilmeli?<textarea name="comment" rows="4" required></textarea></label>
<p class="formhint full">Görüşler bu tarayıcıda kalır. Dosyayı indirip ekip sorumlusuna gönderebilirsiniz.</p>
<p id="feedbackMessage" class="full" role="status"></p></div>
<div class="actions"><button type="button" class="secondary" id="exportFeedback">Görüşleri indir</button><button class="primary">Görüşü kaydet</button></div>
</form></div></div>
<script>
document.getElementById('feedbackOpen').onclick=()=>{document.getElementById('feedbackOverlay').hidden=false;document.getElementById('feedbackMessage').textContent=''};
document.getElementById('feedbackClose').onclick=()=>document.getElementById('feedbackOverlay').hidden=true;
document.getElementById('feedbackForm').onsubmit=e=>{
  e.preventDefault();
  try{
    const state=structuredClone(loadDemo());state.feedback.push({...Object.fromEntries(new FormData(e.target)),date:new Date().toISOString()});
    persistDemo(state);e.target.reset();document.getElementById('feedbackMessage').textContent='Görüş kaydedildi. İsterseniz dosya olarak indirin.';
  }catch(err){document.getElementById('feedbackMessage').textContent=err.message}
};
document.getElementById('exportFeedback').onclick=()=>{
  const rows=loadDemo().feedback;
  if(!rows.length){document.getElementById('feedbackMessage').textContent='Henüz görüş kaydı yok.';return}
  const url=URL.createObjectURL(new Blob([JSON.stringify(rows,null,2)],{type:'application/json'}));
  const a=document.createElement('a');a.href=url;a.download='pompa-servis-gorusleri.json';a.click();URL.revokeObjectURL(url);
};
document.getElementById('resetDemo').onclick=()=>{
  if(!confirm('Bu tarayıcıdaki demo değişiklikleri ve görüşler silinsin mi? Önce görüşlerinizi indirin.'))return;
  try{persistDemo({orders:structuredClone(initialOrders),feedback:[]});location.reload()}
  catch(err){alert(err.message)}
};
document.addEventListener('keydown',e=>{if(e.key==='Escape')document.getElementById('feedbackOverlay').hidden=true});
</script>
"""

def build():
    html = (ROOT / 'index.html').read_text(encoding='utf-8')
    start = html.index('async function api(')
    end = html.index('function overdue(', start)
    orders = [dict(r, id=i + 1) for i, r in enumerate(make_orders(count=40))]
    adapter = ADAPTER.replace('__ORDERS__', json.dumps(orders, ensure_ascii=False))
    adapter = adapter.replace('__OPTIONS__', json.dumps({'activities': server.ACTIVITIES, 'statuses': server.STATUSES}, ensure_ascii=False))
    html = html[:start] + adapter + html[end:]
    html = html.replace('<div class="shell">', DEMO_UI + '<div class="shell">')
    html = html.replace('● Yerel çalışma alanı', '● Paylaşım demosu')
    html = html.replace('</head>', '''<style>
    .tablewrap td:last-child,.tablewrap th:last-child{position:sticky;right:0;background:#fff;box-shadow:-3px 0 5px #24384a15}
    .tablewrap th:last-child{background:#eaf0f4}
    .tablewrap tbody tr:nth-child(even) td:last-child{background:#f8fafb}
    .tablewrap tbody tr:hover td:last-child{background:#fff5df}
    </style></head>''')
    html = html.replace('Grundfos ürün bilgileri bu sürümde elle girilir.', 'Bu demo kurgusal ürün verileri kullanır. Grundfos bağlantısı yoktur.')
    OUT.mkdir(exist_ok=True)
    (OUT / 'index.html').write_text(html, encoding='utf-8')
    pages = ROOT / 'docs'
    pages.mkdir(exist_ok=True)
    (pages / 'index.html').write_text(html, encoding='utf-8')
    print(OUT / 'index.html')

if __name__ == '__main__':
    build()
