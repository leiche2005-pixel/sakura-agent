const $ = q => document.querySelector(q);
const icons = {
  skills:'M11 3l2.5 7.5L21 13l-7.5 2.5L11 23l-2.5-7.5L1 13l7.5-2.5zM19 2v6m-3-3h6',
  rules:'M5 3h10l4 4v14H5zM14 3v5h5M9 12h6M9 16h4',
  panel:'M3 4h18v16H3zM9 4v16',plus:'M5 12h14M12 5v14',
  search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0M15 15l6 6',
  book:'M12 6Q8 3 2 5v14q6-2 10 1 4-3 10-1V5q-6-2-10 1v14',
  brain:'M12 6a4 4 0 0 0-8 1 4 4 0 0 0-1 7 4 4 0 0 0 3 5q4 4 6-1V6a4 4 0 0 1 8 1 4 4 0 0 1 1 7 4 4 0 0 1-3 5q-4 4-6-1M5 7q0 3 3 3m11-3q0 3-3 3M8 16q0-3 4-3m4 3q0-3-4-3',
  archive:'M3 4h18v5H3zM5 9v11h14V9m-9 4h4',
  settings:'M12 3l2 2 3-.2 1 3 3 1-.5 3 .5 3-3 1-1 3-3-.2-2 2-2-2-3 .2-1-3-3-1 .5-3L3 9l3-1 1-3 3 .2zM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
  moon:'M21 14A9 9 0 0 1 10 3a9 9 0 1 0 11 11Z',
  sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1 1m12 12 1 1M5 19l1-1M18 6l1-1',
  compose:'M12 4H4v16h16v-8M11 13l1-4 7-7 3 3-7 7z',
  layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',
  arrow:'M12 20V4M5 11l7-7 7 7',stop:'M6 6h12v12H6z',
  globe:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M2 12h20M12 2q-9 10 0 20 9-10 0-20',
  pen:'M4 16 17 3l4 4-13 13-5 1zM14 6l4 4M4 16l4 4',
  code:'M7 7l-5 5 5 5M17 7l5 5-5 5M14 4l-4 16',
  close:'M5 5l14 14M19 5L5 19',copy:'M9 9h12v12H9zM15 6V3H3v12h3',
  more:'M5 12h.2m6.8 0h.2m6.8 0h.2'
};
function icon(node, name) {
  node.querySelector('svg')?.remove();
  node.insertAdjacentHTML('afterbegin','<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+icons[name]+'"/></svg>');
}
document.querySelectorAll('[data-i]').forEach(node=>icon(node,node.dataset.i));
function el(tag,cls,text){
  const item=document.createElement(tag);
  if(cls)item.className=cls;
  if(text!==undefined)item.textContent=text;
  return item;
}
function button(text,click,cls='row'){
  const b=el('button',cls,text);
  b.onclick=click;
  return b;
}
function iconButton(name,label,click){
  const node=button('',click,'icon');
  icon(node,name);
  node.title=label;
  node.setAttribute('aria-label',label);
  return node;
}
const modal=$('#modal'), content=$('#content'), input=$('#input'), send=$('#send');
let chats=[], current=null, run=null, loading=false, configured=false, model='', notice;
const mobile=matchMedia('(max-width:780px)');
const collapse=()=>document.body.classList.add('collapsed');
if(mobile.matches) collapse();
$('#expand').onclick=()=>document.body.classList.remove('collapsed');
$('#collapse').onclick=$('#veil').onclick=collapse;
function theme(dark){
  document.documentElement.classList.toggle('dark',dark);
  localStorage.sakuraTheme=dark?'dark':'light';
  icon($('#theme'), dark?'sun':'moon');
}
theme(localStorage.sakuraTheme==='dark');
$('#theme').onclick=()=>theme(localStorage.sakuraTheme!=='dark');
function toast(text){
  clearTimeout(notice);
  $('#toast').textContent=text;
  notice=setTimeout(()=>$('#toast').textContent='',4200);
}
function dialog(title,...nodes){
  $('.modal-title h2').textContent=title;
  content.replaceChildren(...nodes);
  if(!modal.open)modal.showModal();
}
$('.modal-title button').onclick=()=>modal.close();
modal.onclick=e=>{if(e.target===modal)modal.close()};
function status(label,ready){
  $('#status span').textContent=label;
  $('#status').classList.toggle('ready',ready);
}
async function api(path,body,method=body?'POST':'GET',signal){
  const response=await fetch('/api/'+path,{method,signal,headers:{'Content-Type':'application/json','X-Sakura':'web'},body:body?JSON.stringify(body):undefined});
  if(!response.ok){
    const info=await response.json().catch(()=>({}));
    throw Error(typeof info.detail==='string'?info.detail:'请求失败，请稍后重试。');
  }
  return path.endsWith('/stream')?response:response.json();
}
function drawChats(){
  const list=$('#chats');
  list.replaceChildren();
  for(const c of chats.filter(c=>!c.archived)){
    const row=el('div','chat'+(current===c.id?' active':''));
    const b=button(c.title,()=>select(c),'label');
    b.title=c.title;
    row.append(b,iconButton('more','对话选项',()=>manage(c)));
    list.append(row);
  }
  if(!list.children.length)list.append(el('div','empty','还没有对话'));
}
async function refresh(){
  const data=await api('chats');
  chats=data.chats;
  configured=data.configured;
  model=data.model;
  $('#model span').textContent=model.replace(/^deepseek-/i,'DeepSeek ').replace(/\bflash\b/i,'Flash');
  status(configured?'已连接':'待配置',configured);
  drawChats();
  resize();
}
function reset(c=null){
  current=c?.id||null;
  $('#title').textContent=c?.title||'新对话';
  $('#messages').replaceChildren();
  $('#approval').replaceChildren();
  $('main').classList.remove('busy-chat');
  input.value='';
  resize();
  drawChats();
  if(mobile.matches) collapse();
}
function locked(){
  if(run||loading){toast('请等待当前操作结束，或先停止生成。');return true}
  return false;
}
$('#new').onclick=$('#quickNew').onclick=()=>{
  if(!locked()){reset();input.focus()}
};
async function select(c){
  if(locked())return;
  modal.close();
  loading=true;
  reset(c);
  try{
    const history=await api('chats/'+c.id+'/messages');
    for(const item of history)bubble(item.role,item.text,item.html);
    bottom();
  }catch(e){reset();toast(e.message)}
  finally{loading=false;resize()}
}
async function change(c,body){
  if(locked())return;
  try{
    await api('chats/'+c.id,body,'PATCH');
    if(current===c.id){
      if(body.archived)reset();
      else if(body.title)$('#title').textContent=body.title;
    }
    await refresh();
    modal.close();
  }catch(e){toast(e.message);modal.close()}
}
function manage(c){
  const field=el('input');
  field.value=c.title;field.maxLength=80;field.setAttribute('aria-label','对话标题');
  const save=()=>{if(field.value.trim())change(c,{title:field.value.trim()})};
  field.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)save()};
  dialog('对话选项',field,button('保存标题',save,'primary'),button('归档对话',()=>change(c,{archived:true})));
  field.select();
}
function browse(archived){
  const field=el('input'),list=el('div');
  field.placeholder='按标题搜索…';
  field.oninput=()=>{
    list.replaceChildren();
    for(const c of chats.filter(c=>c.archived===archived&&c.title.toLowerCase().includes(field.value.toLowerCase()))){
      list.append(button((archived?'恢复 · ':'')+c.title,()=>archived?change(c,{archived:false}):select(c)));
    }
    if(!list.children.length)list.append(el('p','empty',archived?'暂无归档对话':'没有匹配的对话'));
  };
  dialog(archived?'已归档':'搜索对话',field,list);
  field.oninput();field.focus();
}
$('#search').onclick=()=>browse(false);
$('#archive').onclick=()=>browse(true);
document.addEventListener('keydown',e=>{
  if($('#studio').open)return;
  if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){e.preventDefault();browse(false)}
  if(e.key==='Escape'&&mobile.matches&&!modal.open)collapse();
});
$('#memory').onclick=async()=>{
  try{
    const values=Object.entries(await api('memory'));
    dialog('长期记忆',...values.map(([k,v])=>el('p','',k+' · '+v)),
      el('p','empty',values.length?'可以在对话中要求 Sakura 更新或忘记偏好。':'还没有记忆。试着说「请记住我喜欢简短回答」。'));
  }catch(e){toast(e.message)}
};
$('#notes').onclick=async()=>{
  try{
    const names=await api('notes');
    dialog('我的笔记',...names.map(name=>button(name,()=>readNote(name))));
    if(!names.length)content.append(el('p','empty','还没有笔记。可以在对话中让 Sakura 整理并保存。'));
  }catch(e){toast(e.message)}
};
async function readNote(name,offset=0){
  try{
    const page=await api('notes/'+encodeURIComponent(name)+'?offset='+offset);
    const article=el('article','body');
    article.innerHTML=page.html;
    dialog(name,article);
    if(offset)content.append(button('上一页',()=>readNote(name,offset-12000)));
    if(page.more)content.append(button('下一页',()=>readNote(name,offset+12000)));
    content.append(button('返回笔记列表',$('#notes').onclick));
    modal.scrollTop=0;
  }catch(e){modal.close();toast(e.message)}
}
$('#settings').onclick=()=>{
  const size=button('',()=>{
    localStorage.sakuraLarge=localStorage.sakuraLarge==='1'?'0':'1';
    updateSize();label();
  });
  const label=()=>size.textContent=localStorage.sakuraLarge==='1'?'使用标准字号':'使用大字号';
  label();
  dialog('设置',size,button('切换深浅色外观',$('#theme').onclick),button('查看模型与工具',()=>$('#model').click()));
};
function updateSize(){document.documentElement.style.setProperty('--size',localStorage.sakuraLarge==='1'?'19px':'16px')}
updateSize();
$('#model').onclick=()=>dialog('模型与工具',el('p','',model),
  el('p','','支持联网搜索、网页阅读、写作、笔记、工作区文件和 Bash。修改内容或执行命令前会请你确认。'),
  el('small','',configured?'对话和偏好保存在本机。':'请在 app/.env 中配置 DEEPSEEK_API_KEY 并重启服务。'));
function promptFor(text){
  modal.close();input.value=text+input.value;resize();input.focus();
}
document.querySelectorAll('[data-prompt]').forEach(b=>b.onclick=()=>promptFor(b.dataset.prompt));
$('#options').onclick=()=>dialog('选择工具',...Object.entries({
  '读取网页':'请读取这个公开网页并总结核心内容：',
  '查看工作区':'请列出当前 /workspace/ 目录下的文件，说明各文件的用途。',
  '执行 Bash':'请使用本机 Bash 执行以下命令：',
  '记住偏好':'请长期记住我的偏好：'
}).map(([label,p])=>button(label,()=>promptFor(p))));
function bottom(){const el=$('#scroll');el.scrollTop=el.scrollHeight}
function finish(body,text,html){
  body.classList.remove('live');
  body.innerHTML=html;
  body.append(iconButton('copy','复制回复',async()=>{
    try{await navigator.clipboard.writeText(text);toast('已复制')}catch{toast('复制失败，请手动选择文字。')}
  }));
}
function bubble(role,text='',html=''){
  $('main').classList.add('busy-chat');
  const row=el('div','msg '+role), body=el('div','body',text);
  if(role==='ai'){
    const img=el('img');img.src='/static/flower.svg';img.alt='Sakura';
    row.append(img);
    if(html)finish(body,text,html);
    else body.classList.add('live');
  }
  row.append(body);
  $('#messages').append(row);
  return body;
}
function resize(){
  input.style.height='auto';
  input.style.height=Math.min(input.scrollHeight,210)+'px';
  send.disabled=!run&&(!input.value.trim()||loading);
  send.setAttribute('aria-label',run?'停止生成':'发送消息');
  icon(send,run?'stop':'arrow');
}
input.oninput=resize;
input.onkeydown=e=>{
  if(e.key==='Enter'&&!e.isComposing&&!e.shiftKey){
    e.preventDefault();
    if(!run)$('#form').requestSubmit();
  }
};
function approval({tool,args,id}){
  const panel=el('section');
  panel.id='request-'+id;
  const decide=async allow=>{
    panel.querySelectorAll('button').forEach(b=>b.disabled=true);
    try{await api('chats/'+current+'/approvals/'+id,{allow})}
    catch(e){toast(e.message);panel.querySelectorAll('button').forEach(b=>b.disabled=false)}
  };
  panel.append(el('strong','','等待确认 · '+tool),el('pre','',JSON.stringify(args,null,2)),
    el('small','',tool==='shell'?'命令将在本机运行，输出将发给模型。':'将修改本地内容。'),
    button('允许一次',()=>decide(true),'primary'),button('拒绝',()=>decide(false),'reject'));
  $('#approval').append(panel);
}
async function readStream(response,handle){
  const reader=response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer='';
  while(true){
    const {done,value}=await reader.read();
    if(done)break;
    buffer+=value;
    const frames=buffer.split(/\r?\n\r?\n/);
    buffer=frames.pop();
    for(const frame of frames){
      const rows=frame.split(/\r?\n/);
      const kind=rows.find(line=>line.startsWith('event:'))?.slice(6).trim();
      const data=rows.filter(line=>line.startsWith('data:')).map(line=>line.slice(5)).join('\n');
      if(kind&&data)handle(kind,JSON.parse(data));
    }
  }
}
$('#form').onsubmit=async e=>{
  e.preventDefault();
  if(run){run.abort();return}
  const message=input.value.trim();
  if(!message||loading)return;
  if(!configured){$('#model').click();return}
  run=new AbortController();
  const {signal}=run;
  input.value='';
  resize();
  let body,text='',complete=false;
  try{
    if(!current){
      const c=await api('chats',{},'POST',signal);
      current=c.id;chats.unshift(c);
    }
    const selected=chats.find(c=>c.id===current);
    if(selected?.title==='新对话')selected.title=message.slice(0,40);
    $('#title').textContent=selected?.title||message.slice(0,40);
    drawChats();
    bubble('human',message);body=bubble('ai');bottom();
    const response=await api('chats/'+current+'/stream',{message},'POST',signal);
    await readStream(response,(kind,data)=>{
      const area=$('#scroll');
      const atEnd=area.scrollHeight-area.scrollTop-area.clientHeight<100;
      if(kind==='delta'){text+=data.text;body.append(document.createTextNode(data.text))}
      if(kind==='approval')approval(data);
      if(kind==='resolved')document.getElementById('request-'+data.id)?.remove();
      if(kind==='error')throw Error(data.message);
      if(kind==='done'){complete=true;finish(body,text,data.html)}
      if(atEnd)bottom();
    });
    if(!complete)throw Error('连接中断，请重新发送。');
  }catch(err){
    const label=signal.aborted?'已停止生成':err.message;
    if(body){
      body.classList.remove('live');
      body.append(el('small','',label),button('重新发送',()=>{input.value=message;resize();input.focus()}));
      bottom();
    }else{toast(label);input.value=message}
  }finally{
    $('#approval').replaceChildren();
    run=null;resize();
    refresh().catch(()=>status('连接中断',false));
  }
};
refresh().catch(()=>{status('连接中断',false);toast('无法连接服务，请刷新页面。')});
