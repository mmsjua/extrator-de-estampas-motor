'use strict';
const q=id=>document.getElementById(id),view=q('view'),modal=q('modal'),fields=q('fields'),form=q('dialogForm'),csrf=document.querySelector('meta[name=csrf]').content;
const brl=n=>n==null?'—':new Intl.NumberFormat('pt-BR',{style:'currency',currency:'BRL'}).format(n/100);
const fmt=v=>!v?'—':v.length===10?v.split('-').reverse().join('/'):new Date(v).toLocaleString('pt-BR',{timeZone:'America/Recife'});
const today=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'America/Recife'}).format(new Date());
const places={'1':'DSTAK Magazine','2':'Exclusive','3':'Loja 3'};
const types={receive:'Recebimento',withdraw:'Sangria',supply:'Suprimento',refund:'Estorno',payment:'Recebimento'};
let me,page,orderId,lastRender=0;
class ApiError extends Error {constructor(data){super(data.error||'Não foi possível concluir.');this.data=data}}
async function api(path,data,nonce){
  const isFile=data instanceof FormData;
  const url=path.startsWith('/')?path:'/api/finance/'+path;
  const options=data===undefined?{}:{method:'POST',headers:{'X-CSRF-Token':csrf,...(nonce?{'Idempotency-Key':nonce}:{}),...(isFile?{}:{'Content-Type':'application/json'})},body:isFile?data:JSON.stringify(data)};
  let r; try{r=await fetch(url,options)}catch{throw Error('Sem conexão. Confira o histórico antes de repetir uma movimentação.')}
  if(r.status===401){location.reload();throw Error('Entre novamente.')}
  const j=await r.json().catch(()=>({error:'Não foi possível concluir. Confira os campos e a conexão.'}));
  if(!r.ok)throw new ApiError(j);
  return j;
}
function el(tag,props={},...nodes){
 const x=document.createElement(tag);
 for(const [k,v] of Object.entries(props)){
   if(v===undefined||v===null)continue;
   if(k==='class')x.className=v;
   else if(k==='click')x.addEventListener('click',v);
   else if(k==='change')x.addEventListener('change',v);
   else if(k==='submit')x.addEventListener('submit',v);
   else if(k==='checked'||k==='disabled'||k==='required'||k==='hidden'||k==='multiple')x[k]=v;
   else x.setAttribute(k,String(v));
 }
 x.append(...nodes.flat(Infinity).filter(n=>n!==null&&n!==undefined));return x;
}
const button=(s,click,primary=false)=>el('button',{type:'button',click,class:primary?'primary':''},s);
const a=(s,href)=>el('a',{class:'button',href,target:'_blank',rel:'noopener'},s);
const para=(s,cls)=>el('p',{class:cls},s);
const section=(title,...body)=>el('section',{class:'card'},el('h2',{},title),body);
const row=(...items)=>el('div',{class:'actions'},items);
const grid=(...items)=>el('div',{class:'grid'},items);
const metric=(title,val)=>el('div',{class:'card'},el('small',{},title),el('strong',{class:'metric'},val));
function table(head,rows,empty='Não há registros neste momento.'){
 return rows.length?el('div',{class:'tablewrap'},el('table',{},el('thead',{},el('tr',{},head.map(t=>el('th',{scope:'col'},t)))),el('tbody',{},rows.map(x=>el('tr',{},x.map(t=>el('td',{},t))))))):para(empty,'muted');
}
function message(s,error=false){
 const node=q('alert');node.textContent=s;node.hidden=!s;node.className=error?'error':'';
}
function field(name,label,type='text',opts={}){
 const x=type==='textarea'?el('textarea',{name,rows:3,...opts}):el('input',{name,type,...opts});
 if(type==='textarea'&&opts.value)x.value=opts.value;
 return el('label',{class:type==='checkbox'?'inline':''},type==='checkbox'?[x,label]:[label,x]);
}
function number(name,label,opts={}){return field(name,label,'number',{step:'1',...opts})}
function price(name,label,opts={}){return number(name,label,{step:'.01',min:0,...opts})}
function select(name,label,list,value='',required=false){
 return el('label',{},label,el('select',{name,required,'aria-label':label},list.map(t=>{
   const [id,caption]=Array.isArray(t)?t:[t,t];const o=el('option',{value:id},caption);
   if(String(id)===String(value))o.selected=true;return o;
 })));
}
const authFields=()=>[field('approver','Usuário de quem autoriza', 'text',{autocomplete:'off',maxlength:40}),field('pin','Código individual de autorização','password',{autocomplete:'off',maxlength:128})];
const dataOf=f=>Object.fromEntries(new FormData(f));
q('modalClose').addEventListener('click',()=>modal.close());
modal.addEventListener('close',()=>{form.onsubmit=null;fields.replaceChildren()});
function question(title,body,handler,label='Salvar'){
 fields.replaceChildren(...body.flat(Infinity));q('modalTitle').textContent=title;q('formStatus').hidden=true;
 q('submit').textContent=label;q('submit').disabled=false;
 form.onsubmit=async e=>{
   e.preventDefault();const status=q('formStatus');status.hidden=true;q('submit').disabled=true;
   try{
     const r=await handler(dataOf(form),status);
     if(!r)return;
     modal.close();message(r.message||'Registro salvo.');await load();
   }catch(err){status.textContent=err.message;status.hidden=false}
   finally{q('submit').disabled=false}
 };
 if(!modal.open)modal.showModal();
}
function confirmFields(status,s){status.textContent=s;status.hidden=false}
function heading(text,...controls){return el('div',{class:'heading'},para(text,'muted'),row(...controls))}
const cashMoves=x=>table(['Data','Movimentação','Forma','Valor','Responsável','Motivo'],x.map(m=>[fmt(m.created),types[m.kind]||m.kind,m.method,brl(m.amount),m.actor+(m.approver?' · autorização: '+m.approver:''),m.note]));
async function load(){
  const seq=++lastRender;
  try{
    let body=await pages[page][1]();
    if(seq===lastRender)view.replaceChildren(...body.flat(Infinity));
  }catch(e){if(seq===lastRender)message(e.message,true)}
}
function navigate(s){
 page=s;orderId=null;message('');
 q('title').textContent=pages[s][0];
 [...q('nav').children].forEach(x=>x.setAttribute('aria-current',x.dataset.view===s?'page':'false'));
 load();
}
function cashForm(action,open){
 const labels={open:'Abrir caixa',close:'Fechar caixa',withdraw:'Registrar sangria',supply:'Registrar suprimento'};
 const extra=el('div',{class:'stack'});
 question(labels[action],[
   action==='open'?para('Conte o dinheiro da gaveta antes de informar o troco.','muted'):select('cash','Caixa em que a operação será registrada',open.map(c=>[c.id,c.operator+' · '+fmt(c.started)]),open.find(x=>x.operator===me.user)?.id,true),
   price('amount',action==='open'||action==='close'?'Valor contado (R$)':'Valor (R$)',{required:true}),
   select('reason','Motivo',[['','Selecione'],['Sangria não registrada','Sangria não registrada'],['Troco incorreto','Troco incorreto'],['Recebimento divergente','Recebimento divergente'],['Não sei','Não sei'],['Outro','Outro']]),
   field('note',action==='open'||action==='close'?'Observação da contagem':'Detalhe a movimentação','textarea',{maxlength:600}),
   ...(action==='open'?[]:[el('details',{},el('summary',{},'Operação administrativa com código'),field('admin','Registrar com autorização administrativa','checkbox'),authFields())]),extra
 ],async(d,status)=>{
   d.action=action;d.note=[d.reason,d.note].filter(Boolean).join(' · ');d.admin=d.admin==='on';
   if(d.handover!==undefined)d.ack=d.handover==='sim';
   try{return await api('caixas',d)}
   catch(e){
     if(e.data?.handover){
       const h=e.data.handover;
       extra.replaceChildren(select('handover','Reconhece a passagem de caixa?', [['','Selecione'],['sim','Reconheço'],['nao','Não reconheço']], '',true));
       confirmFields(status,h.operator+' '+(h.still_open?'ainda tem um caixa aberto. Saldo esperado: ':'fechou o caixa com ')+brl(h.reference)+'. Diferença: '+brl(h.gap)+'.');
       return;
     }
     if(e.data?.difference!==undefined){confirmFields(status,(e.data.difference<0?'Falta de ':'Sobra de ')+brl(Math.abs(e.data.difference))+'. Informe uma observação ou selecione “Não sei”.');return}
     throw e;
   }
 },labels[action]);
}
async function cashPage(){
 const d=await api('caixas'),c=d.cash;
 const ownTurnAction=c
   ? button('Receber por OS',()=>navigate('pedidos'),true)
   : button('Abrir caixa',()=>cashForm('open',d.open),true);
 return [
   el('section',{class:'cash-register card'},
     el('div',{class:'cash-balance'},
       el('span',{class:c?'shift-status is-open':'shift-status'},c?'Caixa aberto':'Caixa fechado'),
       c?el('div',{},el('small',{},'Dinheiro esperado na gaveta'),el('strong',{class:'cash-amount'},brl(c.expected)))
        :el('h2',{},'Inicie seu turno'),
       c?para('Troco inicial '+brl(c.initial)+' · Abertura '+fmt(c.started),'muted')
        :para('Conte o dinheiro da gaveta e registre o troco de abertura.','muted')),
     el('div',{class:'cash-controls'},ownTurnAction,
       !c?button('Consultar pedidos',()=>navigate('pedidos')):null,
       d.open.length?el('div',{class:'cash-secondary'},
         button('Sangria',()=>cashForm('withdraw',d.open)),
         button('Suprimento',()=>cashForm('supply',d.open)),
         button('Fechar caixa',()=>cashForm('close',d.open))):null)),
   c?section('Totais por forma de pagamento',grid(...me.methods.map(m=>metric(m,brl(c.totals[m]))))) : null,
   section('Movimentações do turno',cashMoves(c?.movements||[])),
   section('Caixas abertos na loja',table(['Operador','Abertura'],d.open.map(r=>[r.operator,fmt(r.started)])))];
}

async function clientPage(){
 const cs=await api('clientes');
 return [heading('Cadastre pelo telefone para manter o histórico e o crédito no mesmo cliente.',button('Novo cliente',()=>question('Novo cliente',[
    field('name','Nome','text',{required:true,maxlength:120}),field('contact','Telefone','tel',{required:true,maxlength:22})
 ],d=>api('clientes',d)),true)),section('Clientes',table(['Nome','Telefone','Crédito'],cs.map(c=>[c.name,c.contact,brl(c.credit)])))];
}
function lineEditor(container,products,item={},discountDefault=0,options={}){
 const controls=el('div',{class:'item lineItem'},row(el('strong',{},'Peça'),button('Remover',()=>{if(container.children.length>1)controls.remove()})),
   select('product','Produto',[['','Selecione'],...products],item.product||'',true),
   field('sizes','Tamanhos e quantidades (ex.: P:2, G:3)','text',{required:true,maxlength:350,value:item.sizes?Object.entries(item.sizes).map(([k,v])=>k+':'+v).join(', '):''}),
   field('collar','Gola / configuração','text',{maxlength:120,value:item.collar||''}),field('item_notes','Observações da peça','text',{maxlength:300,value:item.notes||''}),
   number('item_discount','Desconto da peça (%)',{min:0,max:100,value:item.discount||discountDefault}));
 const productSelect=controls.querySelector('[name=product]');
 const sizesField=controls.querySelector('[name=sizes]');
 const sizeArea=el('div',{class:'stack'});
 sizesField.parentElement.after(sizeArea);
 function refreshSizes(){
   const cfg=options[productSelect.value];
   const previous=Object.create(null);
   if(item.sizes)Object.assign(previous,item.sizes);
   if(!cfg||!cfg.sizes?.length){sizesField.parentElement.hidden=false;sizesField.required=true;sizeArea.replaceChildren();return}
   sizesField.parentElement.hidden=true;
   sizesField.required=false;
   sizeArea.replaceChildren(para('Tamanhos cadastrados · informe a quantidade de cada tamanho','muted'));
   const grid=el('div',{class:'actions'});
   for(const size of cfg.sizes){grid.append(number('size_qty',''+size,{min:0,max:100000,step:1,value:previous[size]||0,'data-size':size}))}
   sizeArea.append(grid);
   if(cfg.fabrics?.length){sizeArea.append(select('fabric','Tecido',cfg.fabrics,item.fabric||'',false))}
 }
 productSelect.addEventListener('change',()=>{item={};refreshSizes()});refreshSizes();
 container.append(controls);
}
function lines(container){
 return [...container.children].map(elm=>{
  const get=k=>elm.querySelector('[name='+k+']').value;
  const sizes=Object.create(null);
  const quantityFields=[...elm.querySelectorAll('[name=size_qty]')];
  if(quantityFields.length){for(const input of quantityFields){const qty=Number(input.value);if(!Number.isInteger(qty)||qty<0)throw Error('Quantidade inválida.');if(qty>0)sizes[input.dataset.size]=qty;}}
  else for(const raw of get('sizes').split(/[,;]+/)){
    const m=raw.trim().match(/^([^:]+):\s*([0-9]+)$/);
    if(!m||Object.hasOwn(sizes,m[1].trim()))throw Error('Use tamanhos únicos no formato P:2, G:3.');
    sizes[m[1].trim()]=m[2];
  }
  if(!Object.keys(sizes).length)throw Error('Informe pelo menos um tamanho e sua quantidade.');
  const fabric=elm.querySelector('[name=fabric]')?.value||'';
  return {product:get('product'),sizes,collar:get('collar'),notes:[fabric?'Tecido: '+fabric:'',get('item_notes')].filter(Boolean).join(' · '),discount:get('item_discount')||0};
 });
}
async function artValue(d,scope=form){
 const file=scope.querySelector('[name=art_file]')?.files?.[0];
 if(!file)return d.artwork||'';
 const fd=new FormData();fd.append('file',file);
 return (await api('/artes',fd)).url;
}
const artFields=()=>[field('art_file','Anexar arte (PNG, JPEG ou WebP)','file',{accept:'image/png,image/jpeg,image/webp'}),field('artwork','Ou informe o link HTTPS da arte','url')];
async function pricingForm(mode,path,previous=null){
 try{
 const [cat,cs,configs]=await Promise.all([api('catalogo'),api('clientes'),api('catalogo/opcoes')]);
 const options=Object.fromEntries(configs.map(x=>[x.name,x]));
 const products=[...new Set(cat.map(x=>x.name))];
 if(!products.length){message('Cadastre uma faixa de preço antes de continuar.',true);return}
 if(!cs.length&&mode!=='extra'){message('Cadastre um cliente antes de continuar.',true);return}
 const box=el('div',{class:'stack'});
 (previous?.items||[{}]).forEach(i=>lineEditor(box,products,i,0,options));
 const isQuote=mode==='quote'||mode==='revise';
 const data=[
   ...(mode==='extra'||mode==='revise'?[]:[select('client','Cliente',cs.map(c=>[c.id,c.name+' · '+c.contact]),previous?.client||'',true)]),
   ...(!isQuote?[field('due','Data de entrega','date',{required:mode==='extra'}),...artFields()]:[number('validity','Validade (dias)',{min:1,max:365,value:me.settings.validity})]),
   ...(mode==='extra'?[field('reuse_art','Reutilizar a arte da primeira OS','checkbox',{checked:true})]:[]),
   ...(mode==='order'?[field('external','Referência da OS de origem, se houver','text',{maxlength:100})]:[]),
   box,button('Adicionar peça',()=>lineEditor(box,products,{},0,options)),number('discount','Desconto geral (%)',{value:previous?.discount||0,min:0,max:100}),
   field('notes','Observações gerais','textarea',{maxlength:1600,value:previous?.notes||''}),
   el('details',{},el('summary',{},'Autorizar um desconto acima do limite'),authFields()),
   para('O valor final usa a faixa de preço da quantidade e o desconto autorizado.','muted')];
 question(({quote:'Novo orçamento',revise:'Revisar orçamento vencido',order:'Novo pedido',extra:'Nova OS vinculada'})[mode],data,async d=>{
    d.items=lines(box);d.discount=d.discount||0;d.reuse_art=d.reuse_art==='on';
    if(!isQuote)d.artwork=await artValue(d);
    const r=await api(path,d);if(!isQuote)orderId=r.id;
    return {...r,message:isQuote?'Orçamento salvo: '+brl(r.total):'Ordem de serviço salva.'};
 });
 }catch(e){message(e.message,true)}
}
async function quotesPage(){
 const qs=await api('orcamentos');
 return [heading('Orçamentos não movimentam o caixa. O preço fica congelado até a data de validade.',button('Novo orçamento',()=>pricingForm('quote','orcamentos'),true)),
   section('Orçamentos',table(['Número','Cliente','Validade','Total','Situação','Ações'],qs.map(x=>[
     '#'+x.id,x.client_data.name,fmt(x.expires),brl(x.total),x.converted?'Convertido':x.expires<today()?'Vencido':'Aberto',
     row(a('Imprimir', '/documentos/orcamento/'+x.id),a('Exportar dados de teste','/intercambio/orcamento/'+x.id),x.converted?button('Abrir pedido',()=>{navigate('pedidos');orderId=x.converted;load()}):
       x.expires<today()?button('Revisar valores',()=>pricingForm('revise','orcamentos/'+x.id+'/revisar',x)):
       button('Abrir pedido',()=>question('Converter orçamento em OS',[
         para('O preço acordado será mantido. O cadastro da arte pode ser feito depois.','muted'),field('due','Data de entrega','date'),...artFields()
       ],async d=>{
         d.artwork=await artValue(d);
         const o=await api('orcamentos/'+x.id+'/converter',d);navigate('pedidos');orderId=o.id;return {message:'Orçamento convertido em OS.'};
       },'Converter')))
   ])))];
}
async function paymentModal(o,p,refund=false){
 try{
 const destinations=await api('contas');
 const methods=refund?me.methods:[...me.methods,'Crédito do cliente'];
 const payment=()=>row(select('method','Forma',methods,'Dinheiro',true),price('amount','Valor (R$)',{min:'.01',required:true}),
   select('destination','Conta PIX / maquininha',[['','Sem destino'],...destinations.map(a=>[a.id,a.kind+' · '+a.name])]));
 const box=el('div',{class:'stack'},payment());
 let last='',nonce='',confirmedExcess=null;
 const once=(url,body)=>{const str=JSON.stringify(body);if(str!==last){last=str;nonce=crypto.randomUUID()}return api(url,body,nonce)};
 if(refund){
   const items=o.entries.filter(x=>x.kind==='payment');
   if(!items.length){message('Não há recebimento para estornar.',true);return}
   question('Autorizar devolução',[
     para('Autorizar não lança dinheiro. Confirme a devolução realizada depois, no caixa aberto, sem alterar caixas fechados.','muted'),
     select('entry','Recebimento original',items.map(x=>[x.id,'#'+x.id+' · '+x.method+' · '+brl(x.amount)+' · '+fmt(x.created)]),'',true),
     payment(),field('note','Motivo','textarea',{required:true,maxlength:600}),
     field('cancel','Cancelar a OS se todos os pagamentos dela tiverem sido estornados','checkbox'), authFields()
   ],d=>once('pedidos/'+o.id+'/autorizar-devolucao',{...d,part:p.id,cancel:d.cancel==='on'}),'Autorizar');
   return;
 }
 const cs=await api('clientes'),avail=cs.find(c=>c.id===o.client)?.credit||0;
 const excess=el('div',{class:'stack'});
 question('Receber pagamento',[
   para('Saldo desta OS: '+brl(p.due_amount)+' · Saldo do pedido: '+brl(o.balance)+' · Crédito disponível: '+brl(avail),'muted'),
   para('O valor abate primeiro esta OS. O restante vai para as outras OS em aberto, na ordem.','muted'),
   box,button('Dividir entre formas',()=>{if(box.children.length<8){const more=payment();more.append(button('Remover forma',()=>more.remove()));box.append(more)}}),excess
 ],async(d,status)=>{
   const payments=[...box.children].map(l=>Object.fromEntries(['method','amount','destination'].map(k=>[k,l.querySelector('[name='+k+']').value])));
   try{await once('pedidos/'+o.id+'/receber',{part:p.id,payments,keep_credit:d.keep_credit==='on',confirmed_excess:d.keep_credit==='on'?confirmedExcess:null});return {message:'Recebimento registrado.'}}
   catch(e){
     if(e.data?.excess){confirmedExcess=e.data.excess;excess.replaceChildren(field('keep_credit','O cliente confirmou que quer deixar '+brl(e.data.excess)+' como crédito.','checkbox'));confirmFields(status,e.message);return}
     throw e;
   }
 },'Receber');
 }catch(e){message(e.message,true)}
}
function finishRefund(o,r){
 question('Confirmar devolução realizada',[
  para(brl(r.amount)+' · '+r.method+' · autorização de '+r.approver),
  para('Só confirme se o dinheiro já foi devolvido. O lançamento será feito no caixa aberto.','muted'),
  field('performed','Quem realizou a devolução? (opcional)','text',{maxlength:120}),
  field('proof','Link HTTPS do comprovante (opcional)','url')
 ],d=>api('pedidos/'+o.id+'/realizar-devolucao',{...d,refund:r.id}),'Confirmar devolução');
}
function nextStage(o,p){
 if(!me.finance&&!me.production_departments.includes(p.stage))return null;
 const list=me.finance?me.stages.slice(1,-1):me.stages.slice(me.stages.indexOf(p.stage)+1,me.stages.indexOf(p.stage)+2).filter(x=>!['Cancelada','Entregue'].includes(x));
 if(!list.length)return null;
 return button('Atualizar etapa',()=>question('Enviar OS para outra etapa',[
   select('stage','Etapa',list,list[0],true),...artFields()
 ],async d=>api('pedidos/'+o.id+'/status',{part:p.id,stage:d.stage,artwork:await artValue(d)})));
}
function importOrder(){
 question('Importar OS de teste',[
  para('Selecione um JSON DSTAK de teste. A importação usa a tabela desta loja e não acessa o sistema original.','muted'),
  field('exchange_file','Arquivo JSON','file',{accept:'application/json,.json',required:true})
 ],async()=>{
  const file=form.querySelector('[name=exchange_file]').files[0];
  if(!file||file.size>200000)throw Error('Use um JSON de até 200 KB.');
  let data;try{data=JSON.parse(await file.text())}catch{throw Error('Arquivo JSON inválido.')}
  const o=await api('pedidos/importar',data);orderId=o.id;return {message:'OS de teste vinculada.'};
 },'Importar');
}
async function ordersPage(){
 if(!orderId){
   const os=await api('pedidos');
   const label=x=>x.source_ref?'OS '+x.source_ref:String(x.serial).padStart(4,'0');
   const search=el('input',{type:'search',placeholder:'Número do pedido, OS ou cliente',id:'orderSearch'});
   const results=el('div',{id:'orderResults'});
   function renderOrders(){
     const term=search.value.trim().toLocaleLowerCase('pt-BR');
     const matches=os.filter(x=>(label(x)+' '+x.customer).toLocaleLowerCase('pt-BR').includes(term));
     results.replaceChildren(table(['Pedido / OS','Cliente','OS vinculadas','Avisos de produção','Atendente','Abertura','Ação'],matches.map(x=>[
       el('strong',{},label(x)),x.customer,x.count,
       [x.extras?x.extras+' extra(s) em aberto':'',x.cancellations?x.cancellations+' cancelada(s)':''].filter(Boolean).join(' · ')||'—',
       x.actor,fmt(x.created),button(x.source_ref?'Consultar OS':'Abrir pedido',()=>{orderId=x.id;load()})
     ]),term?'Nenhum pedido encontrado para esta busca.':'Nenhum pedido cadastrado nesta loja.'));
   }
   search.addEventListener('input',renderOrders);
   renderOrders();
   return [el('section',{class:'card'},
     el('div',{class:'heading order-tools'},
       el('label',{for:'orderSearch'},'Buscar pedido',search),
       row(me.master?button('Importar OS de teste',importOrder):null,
           me.finance?button('Novo pedido',()=>pricingForm('order','pedidos'),true):null)),
     results)];

 }
 const o=await api('pedidos/'+orderId);
 const serial=o.source_ref||String(o.serial).padStart(4,'0');
 
 if(o.copied){
   return [
     el('div',{class:'heading'},button('Voltar aos pedidos',()=>{orderId=null;load()})),
     o.parts.map(p=>el('section',{class:'card os-sheet'},
       el('header',{class:'os-header'},
         el('div',{},el('small',{},'Ordem de serviço'),el('h2',{},'OS '+serial)),
         el('span',{class:'badge'},p.stage)),
       el('dl',{class:'os-meta'},[
         ['Cliente',o.client_data?.name||o.name],
         ['Data do pedido',fmt((o.created||p.created||'').slice(0,10))],
         ['Data de entrega',fmt(p.due)]
       ].map(([label,value])=>el('div',{},el('dt',{},label),el('dd',{},value)))),
       el('h3',{},'Peças e tamanhos'),
       table(['Peça','Grade de tamanhos','Quantidade'],p.items.map(i=>[
         el('strong',{},i.product),
         el('div',{class:'size-list'},Object.entries(i.sizes).map(([size,count])=>
           el('span',{class:'size-chip'},el('b',{},size),el('span',{},count)))),
         i.quantity
       ])),
       el('footer',{class:'heading os-footer'},
         para('Cópia de consulta · dados comerciais e arte indisponíveis.','muted'),
         a('Imprimir ficha de produção','/documentos/producao/'+o.id+'?os='+p.id))))
   ];
 }
 const overview=heading('Pedido '+serial+' · '+(o.client_data?.name||o.name),button('Voltar',()=>{orderId=null;load()}),
    ...(me.finance?[button('Pedido extra',()=>pricingForm('extra','pedidos/'+o.id+'/extra'),true),a('Impressão interna','/documentos/interno/'+o.id),a('Via do cliente','/documentos/cliente/'+o.id)]:[]));
 const parts=o.parts.map(p=>{
   const st=el('span',{class:'badge'},p.stage);
   const node=section('OS '+serial+'-'+String(p.seq).padStart(2,'0'),row(st,para('Entrega: '+fmt(p.due),'muted')),
    p.artwork?a('Ver arte',p.artwork):para('Arte ainda não anexada.','muted'),
    table(['Peça','Tamanhos','Qtde.'],p.items.map(i=>[i.product,Object.entries(i.sizes).map(([k,v])=>k+': '+v).join(' · '),i.quantity])),
    me.finance?para('Total '+brl(p.total)+' · Recebido '+brl(p.paid)+' · Falta '+brl(p.due_amount)):para('Pagamento: '+p.pct+'%'),
    row(a('Imprimir produção','/documentos/producao/'+o.id+'?os='+p.id),!['Cancelada','Entregue'].includes(p.stage)?nextStage(o,p):null,
         me.finance&&p.stage!=='Cancelada'?button('Receber',()=>paymentModal(o,p),true):null,
         me.finance&&p.paid>0?button('Devolução',()=>paymentModal(o,p,true)):null));
   if(p.stage==='Entregue'||p.stage==='Cancelada')node.classList.add('muted-panel');
   return node;
 });
 return [overview,me.finance?grid(metric('Total',brl(o.total)),metric('Recebido',brl(o.paid)),metric('A receber',brl(o.balance))):null,
   el('div',{class:'stack'},parts),
   me.finance&&o.pending_refunds?.length?section('Devoluções autorizadas, aguardando realização',table(['Valor','Forma','Motivo','Autorização','Ação'],o.pending_refunds.map(r=>[
     brl(r.amount),r.method,r.note,r.approver,button('Confirmar realização',()=>finishRefund(o,r),true)
   ]))):null,
   me.finance?section('Histórico de pagamentos',table(['Nº','Movimentação','Forma','Valor','Destino','Atendente','Data'],o.entries.map(e=>[
     e.id,types[e.kind]||e.kind,e.method,brl(e.amount)+(e.credit>0?' · crédito '+brl(e.credit):''),e.destination_label||'—',e.actor,fmt(e.created)
   ]))):null];
}
async function catalogPage(){
 const [items,configs]=await Promise.all([api('catalogo'),api('catalogo/opcoes')]);
 const fabrics=['PPFlex','Dry Fit','Dry Fit UV','Poliéster','Algodão','Malha PV','Helanca','Suplex','Poliamida','Piquet','Microfibra','Tactel'];
 const groups=[
  ['Adulto',['P','M','G','GG','XG','XGG','EX']],
  ['Infantil',Array.from({length:8},(_,i)=>String((i+1)*2))],
  ['Babylook',['Babylook P','Babylook M','Babylook G','Babylook GG','Babylook XG']],
  ['Numeração',Array.from({length:16},(_,i)=>String(34+i*2))]
 ];
 const products=[...new Set(items.map(x=>x.name))];
 const details=el('div',{class:'stack'});
 const editors=products.map(name=>{
  const cfg=configs.find(x=>x.name===name)||{fabrics:[],sizes:[]};
  const panel=el('details',{class:'card'});
  const body=el('div',{class:'stack'});
  const makeGroup=(title,values,key,chosen)=>{
   const checks=values.map(v=>el('label',{class:'inline'},el('input',{type:'checkbox',name:key,value:v,checked:chosen.includes(v)}),' '+v));
   const group=el('div',{class:'stack'},el('strong',{},title),el('div',{class:'actions'},...checks));
   return group;
  };
  body.append(makeGroup('Tecidos disponíveis',fabrics,'fabric_choice',cfg.fabrics));
  for(const [label,values] of groups)body.append(makeGroup('Tamanhos '+label,values,'size_choice',cfg.sizes));
  const status=el('span',{class:'muted'});
  body.append(row(button('Salvar tecidos e tamanhos',async()=>{
   const selected=key=>[...body.querySelectorAll('input[name="'+key+'"]:checked')].map(x=>x.value);
   const sizes=selected('size_choice');
   if(!sizes.length){status.textContent='Marque pelo menos um tamanho.';return}
   try{await api('catalogo/opcoes',{name,fabrics:selected('fabric_choice'),sizes});status.textContent='Opções salvas neste PDV. Os próximos pedidos usarão estes tamanhos.'}
   catch(e){status.textContent=e.message}
  },true),status));
  panel.append(el('summary',{},name+' · '+(cfg.sizes.length?cfg.sizes.length+' tamanhos cadastrados':'Configurar tamanhos')),body);
  return panel;
 });
 return [
  heading('Cadastro de produtos · tecidos e tamanhos integrados aos pedidos',
   me.master?button('Cadastrar produto / preço atual',()=>question('Faixa de preço',[
    field('name','Produto','text',{required:true,maxlength:120}),
    number('minimum','Quantidade mínima',{required:true,min:1,max:100000,value:1}),
    price('price','Preço por peça (R$)',{required:true,min:'.01'})
   ],d=>api('catalogo',d)),true):null),
  section('Produtos cadastrados',products.length?el('div',{class:'stack'},...editors):para('Cadastre um produto para configurar os tecidos e tamanhos.','muted')),
  section('Preços vigentes (sem alterações)',table(['Produto','A partir de','Preço unitário'],items.map(i=>[i.name,i.minimum,brl(i.price)])))
 ];
}
async function accountsPage(){
 const ac=await api('contas');
 return [heading('Cadastre o destino correto de cada PIX ou pagamento por cartão.',button('Novo destino',()=>question('Cadastrar conta ou maquininha',[
   select('kind','Tipo',['PIX','Maquininha']),field('name','Identificação','text',{required:true,maxlength:100}),
   select('linked','Conta vinculada (obrigatória para maquininha)',[['','Selecione'],...ac.filter(x=>x.kind==='PIX').map(x=>[x.id,x.name])])
 ],d=>api('contas',d)),true)),
 section('Contas e maquininhas da loja',table(['Nome','Tipo','Conta vinculada','Ações'],ac.map(x=>[x.name,x.kind,ac.find(y=>y.id===x.linked)?.name||'—',x.kind==='Maquininha'?button('Transferir',()=>question('Transferir maquininha',[
  para('O destino dos recebimentos anteriores é preservado.','muted'),
  select('target','Loja de destino',Object.entries(places).filter(([id])=>id!==me.store),'',true),
  field('move_account','Transferir também a conta PIX vinculada (somente se for exclusiva desta maquininha)','checkbox',{checked:true}),
  number('linked','Ou número da conta PIX na loja de destino',{min:1})
 ],d=>api('contas/transferir',{...d,terminal:x.id,move_account:d.move_account==='on'}))):'Conta #'+x.id])))];
}
let reportFilter={from:today(),to:today(),operator:''};
async function reportsPage(){
 const d=await api('relatorios?'+new URLSearchParams(reportFilter)),tot=Object.fromEntries(me.methods.map(m=>[m,d.cashes.reduce((v,c)=>v+(c.totals[m]||0),0)])),
 filter=el('form',{class:'actions',submit:(e)=>{e.preventDefault();reportFilter=dataOf(e.target);load()}},
  field('from','De','date',{value:reportFilter.from,required:true}),field('to','Até','date',{value:reportFilter.to,required:true}),
  me.reports?field('operator','Operador (opcional)','text',{value:reportFilter.operator||''}):null,el('button',{type:'submit'},'Filtrar'));
 return [heading('Confira períodos, turnos e diferenças sem misturar os caixas.',a('Imprimir relatório / PDF','/documentos/dia/0?'+new URLSearchParams(reportFilter))),filter,
   grid(metric('Turnos',d.cashes.length),metric('Operadores',d.operators.length),...me.methods.map(m=>metric(m,brl(tot[m])))),
   section('Turnos do período',table(['Operador','Abertura','Fechamento','Esperado','Contado','Diferença','Relatório'],d.cashes.map(x=>[
     x.operator,fmt(x.started),fmt(x.ended),brl(x.expected),brl(x.counted),brl(x.difference),a('Detalhar','/documentos/caixa/'+x.id)
   ])))];
}
async function auditPage(){
 const list=await api('auditoria');
 return [section('Auditoria',table(['Data','Usuário','Ação','Registro','Detalhes'],list.map(x=>[fmt(x.created),x.actor,x.action,x.target,x.details])))];
}
function editUser(u){
 const existing=u?{...u,stores:JSON.parse(u.stores),flags:JSON.parse(u.flags)}:null;
 const flags={financeiro:'Acesso financeiro adicional',relatorios:'Relatórios gerenciais',validade:'Alterar validade de orçamento',autorizar:'Autorizar por código individual',design:'Encaminhar após Design',impressao:'Encaminhar após Impressão',producao:'Encaminhar após Produção'};
 question(existing?'Editar usuário':'Novo usuário',[
   field('name','Usuário','text',{value:existing?.name||'',required:true,readonly:existing?true:undefined,maxlength:40}),
   select('role','Perfil',['Atendente','Produção','Master'],existing?.role||'Atendente',true),
   field('password',existing?'Nova senha (deixe em branco para manter)':'Senha (mínimo 10 caracteres)','password',{required:!existing,minlength:10,autocomplete:'new-password'}),
   Object.entries(places).map(([id,name])=>field('store_'+id,name,'checkbox',{checked:existing?.stores.includes(id)||false})),
   Object.entries(flags).map(([id,label])=>field('flag_'+id,label,'checkbox',{checked:existing?.flags.includes(id)||false})),
   number('limit','Limite próprio de desconto (%)',{min:0,max:100,value:existing?.discount||0}),
   field('new_pin','Definir ou alterar código individual (8 caracteres ou mais)','password',{minlength:8,autocomplete:'new-password'}),
   field('remove_pin','Remover o código individual atual','checkbox'),
   field('active','Usuário ativo','checkbox',{checked:!existing||Boolean(existing.active)})
 ],d=>api('usuarios',{...d,active:d.active==='on',remove_pin:d.remove_pin==='on',stores:Object.keys(places).filter(k=>d['store_'+k]==='on'),flags:Object.keys(flags).filter(k=>d['flag_'+k]==='on')}));
}
async function settingsPage(){
 const us=await api('usuarios');
 return [heading('Controle quem pode acessar cada loja e o que cada pessoa pode fazer.',button('Novo usuário',()=>editUser(),true)),
    section('Usuários',table(['Usuário','Perfil','Lojas','Desconto','Código','Situação','Ações'],us.map(u=>[
      u.name,u.role,JSON.parse(u.stores).map(id=>places[id]).join(', '),(u.discount||0)+'%',u.has_pin?'Configurado':'Não configurado',u.active?'Ativo':'Desativado',button('Editar',()=>editUser(u))
    ]))),
    section('Regras da loja',para('Validade padrão: '+me.settings.validity+' dias. Entrada mínima: '+me.settings.deposit+'%.','muted'),button('Editar regras',()=>question('Regras da loja',[
      number('validity','Validade dos orçamentos (dias)',{required:true,min:1,max:365,value:me.settings.validity}),
      number('deposit','Entrada mínima para iniciar produção (%)',{required:true,min:0,max:100,value:me.settings.deposit})
    ],async d=>{const r=await api('config',d);me=await api('inicio');return r})))];
}
const pages={caixas:['Frente de caixa',cashPage],pedidos:['Pedidos e OS',ordersPage],orcamentos:['Orçamentos',quotesPage],clientes:['Clientes e créditos',clientPage],
 catalogo:['Preços e catálogo',catalogPage],contas:['Contas e maquininhas',accountsPage],relatorios:['Relatórios',reportsPage],auditoria:['Auditoria',auditPage],config:['Administração',settingsPage]};
q('theme').addEventListener('click',()=>{
 const next=document.documentElement.dataset.theme==='light'?'dark':'light';
 document.documentElement.dataset.theme=next;localStorage.setItem('dstak-theme',next);
});
document.documentElement.dataset.theme=localStorage.getItem('dstak-theme')||'dark';
(async()=>{
 try{
 me=await api('inicio');
 const keys=me.finance?['caixas','pedidos','orcamentos','clientes','catalogo','relatorios',...(me.reports?['auditoria']:[]),...(me.master?['contas','config']:[])]:['pedidos'];
 q('nav').append(...keys.map(k=>{const b=button(pages[k][0],()=>navigate(k));b.dataset.view=k;return b}));
 navigate(keys[0]);
 }catch(e){message(e.message,true)}
})();
