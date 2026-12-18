document.querySelectorAll('a[href^="#"]').forEach(link=>link.addEventListener('click',()=>document.body.classList.add('has-navigated')));
const observer=new IntersectionObserver(entries=>entries.forEach(entry=>{if(entry.isIntersecting)entry.target.classList.add('is-visible')}),{threshold:.12});
document.querySelectorAll('.method-grid article,.path-row,.study-card,.book-section').forEach(el=>observer.observe(el));

const chart=document.querySelector('#learning-chart');
function drawChart(exams){
  if(!chart)return;
  chart.hidden=!exams.length;
  if(!exams.length)return;
  const points=exams.map((item,i)=>({label:'P'+(i+1),accuracy:item.score/item.total}));
  const w=760,h=250,p=34, usableW=w-p*2, usableH=170;
  const xy=(item,i)=>[p+(points.length===1?usableW/2:i*usableW/(points.length-1)),h-p-(item.accuracy*usableH)];
  const coords=points.map(xy);
  const line=coords.map((v,i)=>(i?'L':'M')+v[0].toFixed(1)+' '+v[1].toFixed(1)).join(' ');
  const target=h-p-(.6*usableH);
  chart.innerHTML='<line x1="'+p+'" y1="'+target+'" x2="'+(w-p)+'" y2="'+target+'" class="chart-target"/><path d="'+line+'" class="chart-line"/>'+coords.map((v,i)=>'<circle cx="'+v[0]+'" cy="'+v[1]+'" r="5" class="chart-point"/><text x="'+v[0]+'" y="'+(h-8)+'" text-anchor="middle">'+(points[i].label||('P'+(i+1)))+'</text>').join('');
  const average=points.reduce((sum,x)=>sum+x.accuracy,0)/points.length;
  document.querySelector('#evolution-score').textContent=Math.round(average*100)+'%';
  document.querySelector('#evolution-status').textContent=exams.length+' correções objetivas salvas neste navegador.';
}
let historyItems=[];
try{
  const saved=JSON.parse(localStorage.getItem('atlas-attempts')||'[]');
  if(Array.isArray(saved))historyItems=saved.filter(x=>Number.isFinite(x?.score)&&x.total===60&&x.score>=0&&x.score<=60);
}catch{}
drawChart(historyItems.slice(-12));

const scanInput=document.querySelector('#scan-upload');
const sendScan=document.querySelector('#send-scan');
const scanStatus=document.querySelector('#scan-status');
const assessmentResult=document.querySelector('#assessment-result');
const assessmentLink=document.querySelector('#assessment-link');
const reviewPanel=document.createElement('section');
reviewPanel.className='scan-review';
reviewPanel.hidden=true;
if(scanInput&&sendScan){
  sendScan.closest('.delivery-grid').after(reviewPanel);
  assessmentResult.setAttribute('aria-live','polite');
  scanInput.addEventListener('change',()=>{
    reviewPanel.hidden=true;
    reviewPanel.replaceChildren();
    assessmentResult.textContent='Aguardando o envio.';
    scanStatus.textContent=scanInput.files[0]?'Arquivo selecionado: '+scanInput.files[0].name:'Aguardando arquivo.';
  });
  sendScan.addEventListener('click',async()=>{
    const file=scanInput.files[0];
    if(!file){scanStatus.textContent='Selecione o PDF ou a foto da prova.';return;}
    sendScan.disabled=scanInput.disabled=true;
    reviewPanel.hidden=true;
    scanStatus.textContent='Lendo a prova…';
    assessmentResult.textContent='Localizando as alternativas.';
    try{
      const form=new FormData();
      form.append('scan',file);
      const result=await requestScan('/api/ocr', {body:form});
      const count=Object.keys(result.answers||{}).length;
      const doubts=result.ambiguous_answers||[];
      const timings=result.timings_ms;
      scanStatus.textContent=count+' de 60 respostas lidas'+(doubts.length?' · '+doubts.length+' para conferir':'');
      if(timings){
        const seconds=ms=>((ms||0)/1000).toLocaleString('pt-BR',{maximumFractionDigits:2})+' s';
        scanStatus.textContent+=' · Total '+seconds(timings.total)+' · Conversão '+seconds(timings.rasterization)
          +' · Texto '+seconds(timings.ocr)+' · Marcações '+seconds(timings.omr);
      }
      assessmentResult.textContent=result.message||'Confira as respostas.';
      if(doubts.length)assessmentResult.textContent+=' Confira '+doubts.join(', ')+'.';
      if(result.protocol)assessmentResult.textContent+=' Protocolo '+result.protocol+'.';
      assessmentLink.href='/apostila';
      if(result.review)showReview(result);
    }catch(error){
      scanStatus.textContent=error.message;
      assessmentResult.textContent='Não foi possível concluir a leitura.';
    }finally{
      sendScan.disabled=scanInput.disabled=false;
    }
  });
}

document.querySelector('#manual-review')?.addEventListener('click',async()=>{
  try{
    const response=await fetch('/api/conferencia');
    if(!response.ok)throw Error('Não foi possível abrir a conferência. Tente novamente em instantes.');
    showReview({review:await response.json()});
    reviewPanel.scrollIntoView({block:'start'});
  }catch(error){assessmentResult.textContent=error.message;}
});

async function requestScan(url,options){
  const response=await fetch(url,{method:'POST',...options});
  const result=await response.json().catch(()=>null);
  const messages={401:'A sessão expirou. Recarregue a página.',413:'O arquivo ultrapassa o limite de envio.',429:'Aguarde um minuto antes de enviar novamente.'};
  if(!response.ok||!result)throw new Error(messages[response.status]||result?.error||'Falha de comunicação. Tente novamente.');
  return result;
}

function showReview(result){
  const {versions,expires,ticket}=result.review;
  reviewPanel.hidden=false;
  reviewPanel.innerHTML=`
    <h3>Confira seu caderno</h3>
    <p>Digite o protocolo V4, V3 ou V2 impresso na prova. Só para provas antigas, compare a alternativa A das questões 1 e 59.</p>
    <label>Versão impressa <select required><option value="v4">Prova com protocolo V4</option><option value="v3">Prova com protocolo V3</option><option value="v2">Prova com protocolo V2</option></select></label>
    <label class="protocol-field">Protocolo <input type="text" maxlength="40" required placeholder="ATLAS-TJPB-V4-…" autocomplete="off" style="padding:10px;max-width:100%;font-size:16px"></label>
    <p class="page-guide"></p>
    <p>Confira todas as letras. Escolha “Branco” apenas se deixou a questão sem resposta.</p>
    <div class="review-grid"></div>
    <label><input type="checkbox"> Conferi a versão, a ordem das páginas e as 60 respostas.</label>
    <button type="button" class="button button-dark">Calcular resultado</button>
    <div role="status"></div><div class="review-errors"></div>`;
  const version=reviewPanel.querySelector('select');
  const protocol=reviewPanel.querySelector('[type=text]');
  protocol.addEventListener('input',()=>{
    const id=protocol.value.trim().match(/^ATLAS-TJPB-(V[234])-/i);
    if(id)version.value=id[1].toLowerCase();
  });
  if(result.protocol?.startsWith('ATLAS-TJPB-V4-'))protocol.value=result.protocol;
  if(result.protocol?.startsWith('ATLAS-TJPB-V2-')){version.value='v2';protocol.value=result.protocol;}
  if(result.protocol?.startsWith('ATLAS-TJPB-V3-')){version.value='v3';protocol.value=result.protocol;}
  for(const [id,label] of Object.entries(versions))version.add(new Option('Antiga · '+label,id));
  let first=1;
  if(result.source==='booklet'){
    reviewPanel.querySelector('.page-guide').textContent=result.pages.map(p=>{
      const start=first;
      first+=p.blocks;
      return 'Pág. '+p.page+' · '+start+'–'+(first-1);
    }).join('   /   ');
  }
  const grid=reviewPanel.querySelector('.review-grid');
  const confirm=reviewPanel.querySelector('[type=checkbox]');
  const button=reviewPanel.querySelector('button');
  const output=reviewPanel.querySelector('[role=status]');
  const errors=reviewPanel.querySelector('.review-errors');
  const fields=Array.from({length:60},(_,index)=>{
    const key=String(index+1).padStart(2,'0');
    const label=document.createElement('label');
    label.textContent=key+' ';
    const select=document.createElement('select');
    select.required=true;
    select.add(new Option(result.ambiguous_answers?.includes(key)?'Conferir':'Sem leitura',''));
    for(const letter of 'ABCDE')select.add(new Option(letter,letter));
    select.add(new Option('Branco','-'));
    select.value=result.answers?.[key]||'';
    label.append(select);
    grid.append(label);
    return select;
  });
  reviewPanel.oninput=event=>{
    protocol.parentElement.hidden=!['v2','v3','v4'].includes(version.value);
    if(event.target!==confirm)confirm.checked=false;
    errors.replaceChildren();
    output.textContent='';
  };
  button.onclick=async()=>{
    const pending=[version,...(['v2','v3','v4'].includes(version.value)?[protocol]:[]),...fields].find(field=>!field.value);
    if(pending){pending.reportValidity();return;}
    if(!confirm.checked){output.textContent='Confirme a conferência antes de calcular.';return;}
    const controls=[version,protocol,...fields,button,confirm];
    controls.forEach(field=>field.disabled=true);
    try{
      const payload={version:version.value,protocol:protocol.value,marks:fields.map(f=>f.value).join(''),confirmed:true,expires,ticket};
      const grade=await requestScan('/api/ocr/preview',{headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
      output.textContent='Resultado conferido · '+grade.score+' de '+grade.total+' acertos ('+
        (100*grade.score/grade.total).toFixed(1).replace('.',',')+'%) na objetiva.';
      if(grade.excluded.length)output.textContent+=' Questão '+grade.excluded.join(', ')+' fora da prévia. Faltou a alternativa “arrecadação” (art. 35, I, da Lei 4.320/1964).';
      errors.replaceChildren();
      if(version.value==='v4'){
        const code=protocol.value.trim().toUpperCase();
        historyItems=historyItems.filter(item=>item.code!==code);
        historyItems.push({code,score:grade.score,total:grade.total});
        try{localStorage.setItem('atlas-attempts',JSON.stringify(historyItems));drawChart(historyItems.slice(-12));}catch{}
        const link=document.createElement('a');
        link.href='/espelho.pdf?protocolo='+encodeURIComponent(code);
        link.textContent='Baixar resoluções e espelho da discursiva (40 pontos, revisão humana)';
        errors.append(link);
      }
      for(const item of grade.mistakes){
        const p=document.createElement('p');
        p.textContent='Questão '+item.number+' · Resposta correta '+item.answer+'. '+item.explanation;
        errors.append(p);
      }
    }catch(error){output.textContent=error.message;}
    finally{controls.forEach(field=>field.disabled=false);}
  };
}
