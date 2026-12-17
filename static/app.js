document.querySelectorAll('a[href^="#"]').forEach(link=>link.addEventListener('click',()=>document.body.classList.add('has-navigated')));
const observer=new IntersectionObserver(entries=>entries.forEach(entry=>{if(entry.isIntersecting)entry.target.classList.add('is-visible')}),{threshold:.12});
document.querySelectorAll('.method-grid article,.path-row,.study-card,.book-section').forEach(el=>observer.observe(el));

const chart=document.querySelector('#learning-chart');
function drawChart(exams){
  if(!chart)return;
  const points=exams.length?exams:[{label:'P1',accuracy:.35},{label:'P2',accuracy:.48},{label:'P3',accuracy:.62},{label:'P4',accuracy:.71}];
  const w=760,h=250,p=34, usableW=w-p*2, usableH=170;
  const xy=(item,i)=>[p+(points.length===1?usableW/2:i*usableW/(points.length-1)),h-p-(item.accuracy*usableH)];
  const coords=points.map(xy);
  const line=coords.map((v,i)=>(i?'L':'M')+v[0].toFixed(1)+' '+v[1].toFixed(1)).join(' ');
  const target=h-p-(.6*usableH);
  chart.innerHTML='<line x1="'+p+'" y1="'+target+'" x2="'+(w-p)+'" y2="'+target+'" class="chart-target"/><path d="'+line+'" class="chart-line"/>'+coords.map((v,i)=>'<circle cx="'+v[0]+'" cy="'+v[1]+'" r="5" class="chart-point"/><text x="'+v[0]+'" y="'+(h-8)+'" text-anchor="middle">'+(points[i].label||('P'+(i+1)))+'</text>').join('');
  const average=points.reduce((sum,x)=>sum+x.accuracy,0)/points.length;
  document.querySelector('#evolution-score').textContent=Math.round(average*100)+'%';
  document.querySelector('#evolution-status').textContent=exams.length?'Dados reais sincronizados com suas provas.':'Exemplo visual — sincronize seu aluno para ver seus resultados.';
}
drawChart([]);

const scanInput=document.querySelector('#scan-upload');
const sendScan=document.querySelector('#send-scan');
const scanStatus=document.querySelector('#scan-status');
const assessmentResult=document.querySelector('#assessment-result');
const assessmentLink=document.querySelector('#assessment-link');
if(scanInput&&sendScan){
  scanInput.addEventListener('change',()=>{scanStatus.textContent=scanInput.files[0]?`Arquivo selecionado: ${scanInput.files[0].name}`:'Aguardando arquivo.';});
  sendScan.addEventListener('click',async()=>{
    const file=scanInput.files[0];
    if(!file){scanStatus.textContent='Selecione o scan ou a foto da prova.';return;}
    sendScan.disabled=true; scanStatus.textContent='Lendo a prova…';
    try{
      const form=new FormData(); form.append('scan',file);
      const response=await fetch('/api/ocr',{method:'POST',body:form});
      const result=await response.json();
      if(!response.ok){
        const messages={unauthorized:'A sessão expirou. Recarregue a página e tente novamente.',too_many_requests:'Muitas tentativas em pouco tempo. Aguarde um minuto.','Arquivo de scan vazio':'Selecione um arquivo antes de enviar.'};
        throw new Error(messages[result.error]||result.error||'Não foi possível enviar o arquivo.');
      }
      const count=Object.keys(result.answers||{}).length;
      assessmentResult.textContent=result.message|| (result.review_required?`Leitura preliminar: ${count} resposta(s). Revise os itens indicados antes da nota final.`:`Leitura concluída: ${count} resposta(s) reconhecida(s).`);
      if((result.ambiguous_answers||[]).length){
        assessmentResult.textContent+=` Itens ambíguos: ${result.ambiguous_answers.join(', ')}.`;
      }
      scanStatus.textContent=`Status: ${result.status||'recebido'} · confiança ${Math.round((result.confidence||0)*100)}%`;
      if(result.protocol) assessmentResult.textContent+=` Protocolo: ${result.protocol}.`;
      assessmentLink.href=result.study_url||'/apostila';
    }catch(error){
      scanStatus.textContent=error.message;
      assessmentResult.textContent=error.message.includes('nítida')||error.message.includes('legível')
        ? error.message
        : 'O envio não foi concluído. '+error.message;
    }
    finally{sendScan.disabled=false;}
  });
}

