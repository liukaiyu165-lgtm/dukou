'use strict';
const el=id=>document.getElementById(id);
const node=(tag,text)=>{const n=document.createElement(tag);n.textContent=text;return n;};
const storeKey='dukou.judge.topics.v1';
function fresh(){return {name:'新话题',turns:[],draft:''};}
let topics=[fresh()],current=0,pending=false;
try{
  const saved=JSON.parse(sessionStorage.getItem(storeKey));
  if(saved?.topics?.length && saved.topics[saved.current])({topics,current}=saved);
}catch{}
function persist(){try{sessionStorage.setItem(storeKey,JSON.stringify({topics,current}));}catch{}}
function renderKnowledge(thread){
  const panel=el('knowledge'),groups=new Map(),nodes=new Set();
  panel.hidden=!thread.turns.length;
  if(panel.hidden)return;
  const add=(left,verb,right,i,url)=>{
    if(!left||!right)return;
    const key=JSON.stringify([left,verb]);
    if(!groups.has(key))groups.set(key,{left,verb,items:new Map()});
    const items=groups.get(key).items;
    if(!items.has(right))items.set(right,{i,url});
    nodes.add(left);nodes.add(right);
  };
  thread.turns.forEach((turn,i)=>{
    for(const step of turn.steps||[]){
      add(thread.name,'包含环节',step.name,i);
      add(step.name,'负责角色',step.role,i);
      add(step.name,'交接物',step.handoff,i);
    }
    for(const ref of turn.sources||[])add(turn.q,'本轮检索',ref.title,i,ref.url);
  });
  const edges=[...groups.values()].reduce((n,g)=>n+g.items.size,0);
  panel.replaceChildren(node('h2','行业知识图谱'),node('small',nodes.size+' 个节点 · '+edges+' 条关系'));
  for(const g of groups.values()){
    const section=node('section',''),list=node('ul','');
    section.append(node('strong',g.left),node('small',' · '+g.verb));
    for(const [label,info] of g.items){
      const item=node('li',label),link=node('a',info.url?'原帖 ↗':'原回答');
      if(info.url){link.href=info.url;link.target='_blank';link.rel='noreferrer';}
      else link.href='#answer-'+(info.i+1);
      item.append(link);list.append(item);
    }
    section.append(list);panel.append(section);
  }
}
function display(){
  const thread=topics[current];renderKnowledge(thread);
  el('intro').hidden=thread.turns.length>0;
  el('toolbar').hidden=topics.length===1&&!thread.turns.length;
  el('topics').replaceChildren(...topics.map((t,i)=>{const o=node('option',t.name);o.value=i;return o;}));
  el('topics').value=current;el('topics').disabled=pending;el('new').disabled=pending;
  el('q').value=thread.draft||'';el('send').disabled=pending;
  el('answers').replaceChildren(...thread.turns.map((t,i)=>{
    const art=node('article',''), question=node('p',t.q), answer=node('div',t.a);
    art.id='answer-'+(i+1);question.className='q';answer.className='body';art.append(question,answer);
    if(t.steps?.length){
      const map=node('details',''),list=node('ol','');map.className='src';
      map.append(node('summary','查看本轮行业图 · '+t.steps.length+' 个环节'));
      for(const step of t.steps){const li=node('li','');li.append(node('strong',step.name),node('small','负责 · '+step.role),node('small','交接 · '+step.handoff));list.append(li);}
      map.append(list);art.append(map);
    }
    if(t.sources?.length){
      const details=node('details',''),ol=node('ol','');details.className='src';
      details.append(node('summary','本轮检索到的知乎原帖 · '+t.sources.length));
      for(const r of t.sources){
        const li=node('li',''),a=node('a',r.title);
        a.href=r.url;a.target='_blank';a.rel='noreferrer';li.append(a,node('small',r.author),node('small',r.excerpt));ol.append(li);
      }
      details.append(ol);art.append(details);
    }
    return art;
  }));
}
function setError(msg=''){el('error').textContent=msg;el('error').hidden=!msg;}
el('q').oninput=()=>{topics[current].draft=el('q').value;persist();};
el('topics').onchange=()=>{current=Number(el('topics').value);setError();persist();display();};
el('new').onclick=()=>{topics.push(fresh());current=topics.length-1;setError();persist();display();el('q').focus();};
el('form').onsubmit=async event=>{
  event.preventDefault();const q=el('q').value.trim();if(!q||pending)return;
  let thread=topics[current];
  if(thread.turns.length && /^(?:换个行业(?:聊聊)?|换(?:到|成)(?:另一个行业)?|换个话题[，：:])/.test(q)){
    thread.draft='';thread=fresh();thread.draft=q;topics.push(thread);current=topics.length-1;persist();
  }
  pending=true;setError();el('q').readOnly=true;el('status').textContent='正在检索知乎并整理回答…';display();
  try{
    const recent=thread.turns.length<=4?thread.turns:[thread.turns[0],...thread.turns.slice(-3)];
    const history=recent.map(t=>({q:t.q.slice(0,500),a:t.a.slice(0,550)}));
    const response=await fetch('api/ask',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,history})});
    const result=await response.json();if(!response.ok)throw Error(result.error||'暂时无法完成提问。');
    if(!thread.turns.length)thread.name=q.slice(0,32);
    thread.turns.push({q,a:result.answer,sources:result.sources,steps:result.steps});thread.draft='';persist();
  }catch(e){setError(e.message||'服务连接中断，请重试。');}finally{
    pending=false;el('q').readOnly=false;el('status').textContent='';display();
    el('answers').lastElementChild?.scrollIntoView({block:'start'});
  }
};
try{
 const from=JSON.parse(sessionStorage.getItem('dukou.judge.fromCase'));
 if(from){sessionStorage.removeItem('dukou.judge.fromCase');const t=fresh();t.name=from.title;t.draft=from.question;t.turns=from.history;
 topics.push(t);current=topics.length-1;persist();}
}catch{}
display();
