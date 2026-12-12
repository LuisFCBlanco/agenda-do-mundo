// Daśās do Jyotish (sistema Viṃśottarī), calculadas só no aparelho da pessoa.
// Nada do que ela digita sai do navegador: não vai ao servidor, ao GitHub nem fica guardado.
(function(){
  const NAK=["Ashvini","Bharani","Krittika","Rohini","Mrigashira","Ardra","Punarvasu","Pushya","Ashlesha","Magha","Purva Phalguni","Uttara Phalguni","Hasta","Chitra","Swati","Vishakha","Anuradha","Jyeshtha","Mula","Purva Ashadha","Uttara Ashadha","Shravana","Dhanishta","Shatabhisha","Purva Bhadrapada","Uttara Bhadrapada","Revati"];
  const RASHI=["Mesha (Áries)","Vrishabha (Touro)","Mithuna (Gêmeos)","Karka (Câncer)","Simha (Leão)","Kanya (Virgem)","Tula (Libra)","Vrischika (Escorpião)","Dhanu (Sagitário)","Makara (Capricórnio)","Kumbha (Aquário)","Meena (Peixes)"];
  const SENHOR=[["Ketu",7],["Shukra (Vênus)",20],["Surya (Sol)",6],["Chandra (Lua)",10],["Mangala (Marte)",7],["Rahu",18],["Guru (Júpiter)",16],["Shani (Saturno)",19],["Budha (Mercúrio)",17]];
  const ANO=365.25*864e5, DIA=864e5;
  const $=id=>document.getElementById(id);
  const fmt=d=>d.toLocaleDateString('pt-BR',{timeZone:'UTC'});
  const iso=d=>d.toISOString().slice(0,10).replace(/-/g,'');
  // Lahiri, mesma aproximação linear do gerador do site: 23,853° em 2000 + 50,29" por ano
  const ayanamsa=d=>23.853+(d-Date.UTC(2000,0,1))/ANO*50.29/3600;
  function partes(d,tz){const o={};new Intl.DateTimeFormat('en-US',{timeZone:tz,hourCycle:'h23',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}).formatToParts(d).forEach(p=>o[p.type]=+p.value);return o;}
  // hora de relógio num fuso (com o horário de verão daquela data) -> instante UTC
  function utc(y,mo,d,h,mi,tz){const alvo=Date.UTC(y,mo-1,d,h,mi);let t=alvo;for(let i=0;i<3;i++){const p=partes(new Date(t),tz);t=alvo-(Date.UTC(p.year,p.month-1,p.day,p.hour,p.minute)-t);}return new Date(t);}
  let lib=null;
  function carrega(){return lib||(lib=new Promise((ok,erro)=>{const s=document.createElement('script');s.src='js/astronomy.browser.min.js';s.onload=()=>ok(window.Astronomy);s.onerror=erro;document.head.appendChild(s);}));}
  function calcula(nasc,A){
    const lon=((A.EclipticGeoMoon(A.MakeTime(nasc)).lon-ayanamsa(nasc))%360+360)%360;
    const tam=360/27, nak=Math.floor(lon/tam), frac=(lon%tam)/tam, i0=nak%9;
    let ini=new Date(nasc-frac*SENHOR[i0][1]*ANO);const mahas=[];
    for(let k=0;k<9;k++){const [nome,anos]=SENHOR[(i0+k)%9];const fim=new Date(ini.getTime()+anos*ANO);const antar=[];let a=ini;
      for(let j=0;j<9;j++){const [n2,y2]=SENHOR[(i0+k+j)%9];const f2=new Date(a.getTime()+anos*y2/120*ANO);antar.push({nome:n2,ini:a,fim:f2});a=f2;}
      mahas.push({nome,anos,ini,fim,antar});ini=fim;}
    return {lon,nak,rashi:Math.floor(lon/30),mahas};
  }
  const escIcs=s=>s.replace(/\\/g,'\\\\').replace(/;/g,'\;').replace(/,/g,'\\,').replace(/\n/g,'\\n');
  function ics(r,nasc){
    const L=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Agenda do Mundo//Dasas//PT','CALSCALE:GREGORIAN','X-WR-CALNAME:Minhas daśās (Jyotish)'];
    r.mahas.forEach(m=>m.antar.forEach(a=>{if(a.fim<=nasc)return;const ini=a.ini<nasc?nasc:a.ini;
      const desc=`Mahādaśā de ${m.nome} (${fmt(m.ini)} a ${fmt(m.fim)}), antardaśā de ${a.nome}: de ${fmt(a.ini)} a ${fmt(a.fim)}.\n\n`+
        'No sistema Viṃśottarī (120 anos), a vida passa por períodos regidos por nove grahas, na ordem fixa Ketu, Vênus, Sol, Lua, Marte, Rahu, Júpiter, Saturno e Mercúrio. '+
        'Cada mahādaśā (grande período) se divide em nove antardaśās (subperíodos), e os astrólogos leem cada fase pelo que os dois grahas representam no mapa da pessoa.\n\n'+
        'Calculado no seu aparelho: Lua pela Astronomy Engine, ayanamsa de Lahiri aproximado, ano de 365,25 dias. Outros programas podem dar alguns dias de diferença.';
      L.push('BEGIN:VEVENT','UID:dasa-'+iso(a.ini)+'-'+m.nome.slice(0,4).toLowerCase()+'-'+a.nome.slice(0,4).toLowerCase()+'@agenda-do-mundo','DTSTAMP:20260101T000000Z',
        'DTSTART;VALUE=DATE:'+iso(ini),'DTEND;VALUE=DATE:'+iso(new Date(ini.getTime()+DIA)),'SUMMARY:'+escIcs('🪐 Daśā: '+m.nome+' / '+a.nome),'DESCRIPTION:'+escIcs(desc),'END:VEVENT');}));
    L.push('END:VCALENDAR');
    // linhas longas dobradas (RFC 5545): no máximo 75 bytes por linha
    const enc=new TextEncoder(),dobra=l=>{const o=[];let cur='',n=0;for(const ch of l){const b=enc.encode(ch).length;if(n+b>72){o.push(cur);cur=' ';n=1;}cur+=ch;n+=b;}o.push(cur);return o.join('\r\n');};
    return L.map(dobra).join('\r\n')+'\r\n';
  }
  function monta(){
    const sec=$('secDasha');if(!sec)return;
    const tzs=(Intl.supportedValuesOf?Intl.supportedValuesOf('timeZone'):['America/Sao_Paulo','America/Manaus','America/Belem','America/Fortaleza','America/Recife','America/Cuiaba','America/Porto_Velho','America/Rio_Branco','America/Noronha']);
    const aqui=Intl.DateTimeFormat().resolvedOptions().timeZone||'America/Sao_Paulo';
    const opt=tzs.map(z=>'<option'+(z===aqui?' selected':'')+'>'+z+'</option>').join('');
    sec.querySelector('.rot').innerHTML='<div class="caixa"><p class="r">No Jyotish, a astrologia védica, a vida passa por daśās (fases) regidas pelos grahas, e a primeira depende da mansão lunar (nakṣatra) em que a Lua estava quando você nasceu. A conta é feita aqui no seu aparelho: data, hora e fuso não vão para servidor nenhum e não ficam guardados. Para conferir, compare com a tabela de outro programa, como o AstroSage.</p>'+
      '<div class="linha"><label>Data <input type="date" id="dsData"></label><label>Hora <input type="time" id="dsHora"></label></div>'+
      '<label>Fuso do lugar onde você nasceu (o horário de verão daquela data já entra na conta)<br><select id="dsFuso">'+opt+'</select></label>'+
      '<div class="linha"><button type="button" class="btn" id="dsCalc">Calcular minhas daśās</button></div><div id="dsSaida"></div></div>';
    $('dsCalc').addEventListener('click',async()=>{
      const out=$('dsSaida'),dv=$('dsData').value,hv=$('dsHora').value;out.innerHTML='';
      if(!dv||!hv){out.innerHTML='<p class="note">Preencha a data e a hora. A hora importa: a Lua anda cerca de meio grau por hora, e uma hora de erro muda as datas das fases em meses.</p>';return;}
      let A;try{A=await carrega();}catch(e){out.innerHTML='<p class="note">Não consegui carregar a conta da Lua. Recarregue a página e tente de novo.</p>';return;}
      const [y,mo,d]=dv.split('-').map(Number),[h,mi]=hv.split(':').map(Number);
      const nasc=utc(y,mo,d,h,mi,$('dsFuso').value),r=calcula(nasc,A),agora=new Date();
      const cur=r.mahas.find(m=>m.ini<=agora&&agora<m.fim);
      let html='<p><b>Sua Lua:</b> '+NAK[r.nak]+', em '+RASHI[r.rashi]+' ('+(r.lon%30).toFixed(2).replace('.',',')+'°).</p><div class="item"></div>';
      html+=r.mahas.filter(m=>m.fim>nasc).map(m=>'<p'+(m===cur?' style="font-weight:600"':'')+'>'+m.nome+': '+fmt(m.ini<nasc?nasc:m.ini)+' a '+fmt(m.fim)+(m===cur?' (agora)':'')+'</p>').join('');
      if(cur){const ca=cur.antar.find(a=>a.ini<=agora&&agora<a.fim);html+='<div class="item"></div><p class="r">Dentro de '+cur.nome+':</p>'+cur.antar.map(a=>'<p'+(a===ca?' style="font-weight:600"':'')+'>'+a.nome+': '+fmt(a.ini)+' a '+fmt(a.fim)+(a===ca?' (agora)':'')+'</p>').join('');}
      out.innerHTML=html;
      const b=document.createElement('a');b.className='btn';b.textContent='Baixar para o meu calendário';b.download='minhas-dasas.ics';
      b.href=URL.createObjectURL(new Blob([ics(r,nasc)],{type:'text/calendar'}));
      const p=document.createElement('p');p.className='r';p.textContent='O arquivo traz um evento no começo de cada subperíodo. É só importar uma vez: as daśās ficam definidas no nascimento e não mudam.';
      const w=document.createElement('div');w.className='linha';w.appendChild(b);out.appendChild(w);out.appendChild(p);
    });
  }
  if(typeof module!=='undefined')module.exports={calcula,utc,ics};else monta();
})();
