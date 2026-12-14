// Daśās do Jyotish (sistema Viṃśottarī), calculadas só no aparelho da pessoa.
// Nada do que ela digita sai do navegador: não vai ao servidor, ao GitHub nem fica guardado.
(function(){
  const NAK=["Ashvini","Bharani","Krittika","Rohini","Mrigashira","Ardra","Punarvasu","Pushya","Ashlesha","Magha","Purva Phalguni","Uttara Phalguni","Hasta","Chitra","Swati","Vishakha","Anuradha","Jyeshtha","Mula","Purva Ashadha","Uttara Ashadha","Shravana","Dhanishta","Shatabhisha","Purva Bhadrapada","Uttara Bhadrapada","Revati"];
  // nome, o que quer dizer, deus que a rege, símbolo, estrela (quando é uma estrela conhecida)
  const NAKTXT=[
    ["Aśvinī","a dos cavalos (aśva, cavalo)","os Aśvins, gêmeos médicos dos deuses","a cabeça de cavalo",""],
    ["Bharaṇī","a que carrega (bhṛ, carregar)","Yama, o senhor da morte","o útero",""],
    ["Kṛttikā","as que cortam (kṛt, cortar)","Agni, o fogo","a navalha e a chama","as Plêiades"],
    ["Rohiṇī","a vermelha, a que cresce (ruh, crescer)","Prajāpati, o criador","o carro de boi","Aldebarã, o olho do Touro"],
    ["Mṛgaśirā","cabeça de cervo","Soma, a Lua","a cabeça de cervo","a cabeça de Órion"],
    ["Ārdrā","a úmida","Rudra, o da tempestade","a lágrima","Betelgeuse"],
    ["Punarvasu","a luz que volta (punar, de novo; vasu, brilho, bem)","Aditi, a mãe dos deuses","a aljava de flechas","Castor e Pólux"],
    ["Puṣya","a que nutre (puṣ, nutrir)","Bṛhaspati, o mestre dos deuses","a flor e o úbere da vaca",""],
    ["Āśleṣā","a que abraça, a que enlaça","os Nāgas, as serpentes","a serpente enrolada",""],
    ["Maghā","a generosa, a poderosa (magha, dádiva)","os Pitṛs, os ancestrais","o trono","Régulo, o coração do Leão"],
    ["Pūrva Phalgunī","a primeira das Phalgunīs","Bhaga, o deus da partilha e da boa sorte","os pés da frente da cama",""],
    ["Uttara Phalgunī","a segunda das Phalgunīs","Aryaman, o deus dos pactos e da hospitalidade","os pés de trás da cama",""],
    ["Hasta","a mão","Savitṛ, o Sol que põe as coisas em movimento","a mão aberta",""],
    ["Citrā","a brilhante, a de muitas cores","Tvaṣṭṛ, o artesão dos deuses","a pérola","Spica"],
    ["Svātī","a que anda por si (sva, próprio)","Vāyu, o vento","o broto ao vento","Arcturo"],
    ["Viśākhā","a de dois ramos","Indra e Agni juntos","o arco enfeitado da vitória",""],
    ["Anurādhā","a que segue Rādhā, o sucesso que vem depois","Mitra, o deus da amizade","a flor de lótus",""],
    ["Jyeṣṭhā","a mais velha","Indra, o rei dos deuses","o amuleto redondo","Antares, o coração do Escorpião"],
    ["Mūla","a raiz","Nirṛti, a deusa da dissolução","o feixe de raízes","a cauda do Escorpião"],
    ["Pūrva Āṣāḍhā","a primeira invencível (aṣāḍhā, que não se vence)","Āpas, as águas","o leque",""],
    ["Uttara Āṣāḍhā","a segunda invencível","os Viśvedevas, todos os deuses","a presa de elefante",""],
    ["Śravaṇa","a que ouve (śru, ouvir)","Viṣṇu","a orelha e os três passos","Altair"],
    ["Dhaniṣṭhā","a mais rica","os oito Vasus, deuses dos elementos","o tambor",""],
    ["Śatabhiṣā","a dos cem médicos","Varuṇa, o senhor das águas e da lei","o círculo vazio",""],
    ["Pūrva Bhādrapadā","a primeira dos pés afortunados (bhadra, bom; pada, pé)","Aja Ekapāda, o bode de um pé só","a frente do leito",""],
    ["Uttara Bhādrapadā","a segunda dos pés afortunados","Ahir Budhnya, a serpente das profundezas","os pés do leito",""],
    ["Revatī","a próspera","Pūṣan, que guia viajantes e rebanhos","o peixe",""]];
  const RASHI=["Mesha (Áries)","Vrishabha (Touro)","Mithuna (Gêmeos)","Karka (Câncer)","Simha (Leão)","Kanya (Virgem)","Tula (Libra)","Vrischika (Escorpião)","Dhanu (Sagitário)","Makara (Capricórnio)","Kumbha (Aquário)","Meena (Peixes)"];
  const SENHOR=[["Ketu",7],["Shukra (Vênus)",20],["Surya (Sol)",6],["Chandra (Lua)",10],["Mangala (Marte)",7],["Rahu",18],["Guru (Júpiter)",16],["Shani (Saturno)",19],["Budha (Mercúrio)",17]];
  // nome curto, o que a tradição conta e lê, e o que o astro é no céu de verdade
  const GRAHA=[
    ["Ketu","Ketu (do sânscrito ketu, 'bandeira, sinal no céu', o mesmo nome dos cometas) é o corpo do asura Svarbhānu. Na agitação do oceano de leite, ele bebeu do amṛta, o néctar da imortalidade, disfarçado entre os deuses. O Sol e a Lua o denunciaram e Viṣṇu o cortou ao meio com o disco. Imortal, o corpo virou Ketu e a cabeça virou Rahu, e os dois perseguem o Sol e a Lua nos eclipses. No Jyotish, Ketu rege o desapego, a intuição, os cortes de repente e a busca de libertação (mokṣa). Uma fase de Ketu costuma ser lida como tempo de soltar o que já não serve, olhar para dentro e fechar ciclos.",
      "Ketu não é um astro: é o nodo lunar descendente, o ponto em que a órbita da Lua cruza o caminho do Sol descendo. Eclipses só acontecem perto dos nodos, e é por isso que o mito os liga aos eclipses. Os nodos andam para trás e dão a volta no zodíaco em 18,6 anos."],
    ["Vênus","Śukra ('claro, brilhante', e também 'semente, essência') é Śukrācārya, filho do sábio Bhṛgu e mestre dos asuras, o único que sabia a sañjīvanī, a ciência de trazer os mortos de volta. Perdeu um olho ao tentar impedir uma doação do rei Bali ao anão Vāmana, que era Viṣṇu disfarçado. No Jyotish, Vênus rege o amor, a beleza, a arte, o prazer, o conforto e os acordos. Uma fase de Vênus costuma ser lida como tempo de relações, de gosto pelo bem viver e de ganho que vem por parceria.",
      "Vênus é o astro mais brilhante depois do Sol e da Lua. A cada 8 anos ela volta quase ao mesmo lugar, depois de 5 passagens entre a Terra e o Sol, e esses 5 pontos desenham no céu uma estrela de cinco pontas."],
    ["Sol","Sūrya (da raiz svar, 'brilhar, céu') é filho de Aditi e anda num carro de sete cavalos guiado por Aruṇa, a aurora. É pai de Yama, o senhor da morte, e de Śani, Saturno. No Jyotish, o Sol rege a alma (ātman), o pai, a autoridade, o governo, a vitalidade e o reconhecimento. Uma fase do Sol costuma ser lida como tempo de aparecer, assumir posição e lidar com chefes e com a própria força.",
      "O Sol muda de signo sideral na metade de cada mês. Quase toda a energia que move a vida na Terra é luz dele guardada pela fotossíntese."],
    ["Lua","Candra ('o que brilha e alegra') também se chama Soma. O mito conta que ele se casou com as 27 filhas de Dakṣa, que são as nakṣatras, mas só tinha olhos para Rohiṇī. As outras se queixaram, Dakṣa o amaldiçoou a definhar e Śiva abrandou a maldição: por isso a Lua mingua e volta a crescer. No Jyotish, a Lua rege a mente (manas), a mãe, as emoções, a casa e o público. Uma fase da Lua costuma ser lida como tempo de casa, família, afeto e contato com as pessoas.",
      "A Lua passa por uma nakṣatra a cada dia, mais ou menos, e volta à mesma estrela em 27,3 dias. São 27 mansões porque a volta leva cerca de 27 noites, e o mito das 27 esposas guarda essa mesma conta."],
    ["Marte","Maṅgala quer dizer 'auspicioso', e o outro nome, Kuja, quer dizer 'nascido da terra' (ku, terra): ele é filho de Bhūmi, a deusa Terra. No Jyotish, Marte rege a coragem, a energia, os irmãos, a terra e os imóveis, a técnica e o conflito. Uma fase de Marte costuma ser lida como tempo de agir, competir, construir e resolver disputas, com o aviso de não confundir força com pressa.",
      "Marte é vermelho por causa do óxido de ferro do chão, o mesmo da hematita. Dá a volta no Sol em 687 dias e, a cada 26 meses, fica do lado oposto ao Sol, brilha forte e parece andar para trás por uns dois meses."],
    ["Rahu","Rahu é a cabeça de Svarbhānu ('o de luz própria'), o asura que bebeu o néctar da imortalidade e foi cortado por Viṣṇu. Sem corpo, ele engole o Sol e a Lua nos eclipses, e eles escapam pela garganta aberta. No Jyotish, Rahu rege o desejo, a ambição, o estrangeiro, o novo, a tecnologia e a ilusão. Uma fase de Rahu costuma ser lida como tempo de fome de mundo, de subir por caminhos fora do comum e de conferir o que é real e o que é miragem.",
      "Rahu é o nodo lunar ascendente, onde a órbita da Lua cruza o caminho do Sol subindo. A grande fase de Rahu dura 18 anos, número que lembra o saros, o ciclo de 18 anos e 11 dias que repete os eclipses; não há registro de que a conta veio daí."],
    ["Júpiter","Guru quer dizer 'pesado, de peso', e daí 'mestre'. O outro nome, Bṛhaspati, é 'senhor da prece' (bṛhas, prece; pati, senhor): ele é o sacerdote e mestre dos devas, rival de Śukra, o mestre dos asuras. No Jyotish, Júpiter rege a sabedoria, os mestres, os filhos, a fé, o dharma e a riqueza bem havida. Uma fase de Júpiter costuma ser lida como tempo de estudar, ensinar, crescer e achar mentores.",
      "Júpiter leva 11,86 anos para dar a volta, quase um signo por ano. É esse ciclo de 12 anos que marca o Kumbh Mela, a maior reunião de gente do mundo."],
    ["Saturno","Śani vem de śanaiścara, 'o que anda devagar' (śanaiḥ, devagar; cara, que anda). É filho do Sol com Chāyā, a Sombra, e a tradição o descreve mancando de uma perna. No Jyotish, Saturno rege o tempo, o trabalho, a disciplina, os limites, a velhice e a colheita do que se plantou (karma). Uma fase de Saturno costuma ser lida como tempo de esforço, atraso e responsabilidade, com frutos lentos e firmes para quem não pula etapas.",
      "Saturno é o mais lento dos astros que se veem a olho nu: leva 29,5 anos para dar a volta. O nome sânscrito é a própria medida desse passo."],
    ["Mercúrio","Budha ('o desperto, o que sabe', da raiz budh, a mesma de Buda) é filho da Lua com Tārā, esposa de Bṛhaspati, e a briga por ele quase levou deuses e asuras à guerra. No Jyotish, Mercúrio rege o intelecto, a fala, a escrita, o comércio, o cálculo e o humor. Uma fase de Mercúrio costuma ser lida como tempo de estudar, escrever, negociar e pôr as contas em ordem.",
      "Mercúrio nunca se afasta mais que 28° do Sol, então só aparece baixo, no começo da noite ou antes do amanhecer. Dá a volta no Sol em 88 dias e parece andar para trás três vezes por ano."]];
  const ORIGEM="De onde vem: o sistema Viṃśottarī ('dos cento e vinte': viṃśati, vinte, mais uttara, além, isto é, cem e mais vinte anos) está no Bṛhat Parāśara Horā Śāstra, texto atribuído ao sábio Parāśara. Historiadores como David Pingree mostraram que ele foi reunido em camadas ao longo de séculos e que as versões impressas de hoje foram bem editadas. A ordem dos nove senhores segue as 27 nakṣatras, três voltas de nove. Testes controlados de astrologia, no Ocidente e na Índia, não acharam acerto acima do acaso. Lido como calendário de temas, ele serve para parar e perguntar o que a fase pede de você.";
  const CONTA="Calculado no seu aparelho: Lua pela Astronomy Engine, ayanamsa de Lahiri aproximado, ano de 365,25 dias. Outros programas podem dar alguns dias de diferença.";
  const ANO=365.25*864e5, DIA=864e5, HORIZONTE=10, ANOS_LUA=3;
  const $=id=>document.getElementById(id);
  const fmt=d=>d.toLocaleDateString('pt-BR',{timeZone:'UTC'});
  const iso=d=>d.toISOString().slice(0,10).replace(/-/g,'');
  const curto=i=>GRAHA[i][0];
  const de=i=>['de Ketu','de Vênus','do Sol','da Lua','de Marte','de Rahu','de Júpiter','de Saturno','de Mercúrio'][i];
  // Lahiri, mesma aproximação linear do gerador do site: 23,853° em 2000 + 50,29" por ano
  const ayanamsa=d=>23.853+(d-Date.UTC(2000,0,1))/ANO*50.29/3600;
  function partes(d,tz){const o={};new Intl.DateTimeFormat('en-US',{timeZone:tz,hourCycle:'h23',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'}).formatToParts(d).forEach(p=>o[p.type]=+p.value);return o;}
  // hora de relógio num fuso (com o horário de verão daquela data) -> instante UTC
  function utc(y,mo,d,h,mi,tz){const alvo=Date.UTC(y,mo-1,d,h,mi);let t=alvo;for(let i=0;i<3;i++){const p=partes(new Date(t),tz);t=alvo-(Date.UTC(p.year,p.month-1,p.day,p.hour,p.minute)-t);}return new Date(t);}
  // dia do calendário no fuso, como data UTC à meia-noite (para evento de dia inteiro)
  const diaLocal=(d,tz)=>{const p=partes(d,tz);return new Date(Date.UTC(p.year,p.month-1,p.day));};
  const horaLocal=(d,tz)=>d.toLocaleString('pt-BR',{timeZone:tz,day:'2-digit',month:'2-digit',hour:'2-digit',minute:'2-digit'});
  let lib=null;
  function carrega(){return lib||(lib=new Promise((ok,erro)=>{const s=document.createElement('script');s.src='js/astronomy.browser.min.js';s.onload=()=>ok(window.Astronomy);s.onerror=erro;document.head.appendChild(s);}));}
  const lonLua=(A,d)=>((A.EclipticGeoMoon(A.MakeTime(d)).lon-ayanamsa(d))%360+360)%360;
  function calcula(nasc,A){
    const lon=lonLua(A,nasc);
    const tam=360/27, nak=Math.floor(lon/tam), frac=(lon%tam)/tam, i0=nak%9;
    let ini=new Date(nasc-frac*SENHOR[i0][1]*ANO);const mahas=[];
    for(let k=0;k<9;k++){const im=(i0+k)%9,anos=SENHOR[im][1];const fim=new Date(ini.getTime()+anos*ANO);const antar=[];let a=ini;
      for(let j=0;j<9;j++){const ia=(im+j)%9,y2=SENHOR[ia][1];const f2=new Date(a.getTime()+anos*y2/120*ANO);const prat=[];let p=a;
        // subfases (pratyantardaśās): cada fase se divide de novo nos nove, na mesma ordem, começando pelo senhor da fase
        for(let l=0;l<9;l++){const ip=(ia+l)%9;const f3=new Date(p.getTime()+anos*y2*SENHOR[ip][1]/14400*ANO);prat.push({i:ip,nome:SENHOR[ip][0],ini:p,fim:f3});p=f3;}
        antar.push({i:ia,nome:SENHOR[ia][0],ini:a,fim:f2,prat});a=f2;}
      mahas.push({i:im,nome:SENHOR[im][0],anos,ini,fim,antar});ini=fim;}
    return {lon,nak,rashi:Math.floor(lon/30),mahas};
  }
  // onde a pessoa está num instante: grande fase, fase e subfase
  function onde(r,t){for(const m of r.mahas)if(m.ini<=t&&t<m.fim)for(const a of m.antar)if(a.ini<=t&&t<a.fim)for(const p of a.prat)if(p.ini<=t&&t<p.fim)return {m,a,p};return null;}
  // próximos dias em que a Lua volta à nakṣatra do nascimento (janma tārā), com entrada e saída
  function diasDaLua(A,nak,de,ate){
    const tam=360/27,em=d=>Math.floor(lonLua(A,d)/tam)===nak,out=[];
    const borda=(a,b,dentro)=>{for(let i=0;i<20;i++){const m=new Date((a.getTime()+b.getTime())/2);if(em(m)===dentro)b=m;else a=m;}return b;};
    let t=new Date(de),antes=em(t),ini=antes?t:null;
    for(t=new Date(t.getTime()+6*36e5);t<=ate;t=new Date(t.getTime()+6*36e5)){
      const agora=em(t);
      if(agora&&!antes)ini=borda(new Date(t.getTime()-6*36e5),t,true);
      if(!agora&&antes&&ini){out.push({ini,fim:borda(new Date(t.getTime()-6*36e5),t,false)});ini=null;}
      antes=agora;}
    return out;
  }
  const escIcs=s=>s.replace(/\\/g,'\\\\').replace(/;/g,'\\;').replace(/,/g,'\\,').replace(/\n/g,'\\n');
  const grahaTxt=i=>GRAHA[i][1]+'\n\nNo céu de verdade: '+GRAHA[i][2];
  function linhaFases(x){return 'Grande fase '+de(x.m.i)+' (de '+fmt(x.m.ini)+' a '+fmt(x.m.fim)+'), o pano de fundo dos anos.\nFase '+de(x.a.i)+' (de '+fmt(x.a.ini)+' a '+fmt(x.a.fim)+'), o tema em primeiro plano.\nSubfase '+de(x.p.i)+' (de '+fmt(x.p.ini)+' a '+fmt(x.p.fim)+'), o tom destas semanas.';}
  function proxima(r,t){for(const m of r.mahas)for(const a of m.antar)for(const p of a.prat)if(p.ini>t)return p;return null;}
  function ics(r,nasc,A,tz,hoje){
    hoje=hoje||new Date();tz=tz||'America/Sao_Paulo';
    const L=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Agenda do Mundo//Dasas//PT','CALSCALE:GREGORIAN','X-WR-CALNAME:Minhas daśās (Jyotish)'];
    const ev=(uid,dia,titulo,desc)=>L.push('BEGIN:VEVENT','UID:'+uid+'@agenda-do-mundo','DTSTAMP:'+hoje.toISOString().replace(/[-:]/g,'').slice(0,15)+'Z',
      'DTSTART;VALUE=DATE:'+iso(dia),'DTEND;VALUE=DATE:'+iso(new Date(dia.getTime()+DIA)),'SUMMARY:'+escIcs(titulo),'DESCRIPTION:'+escIcs(desc),'TRANSP:TRANSPARENT','END:VEVENT');
    const fim=new Date(hoje.getTime()+HORIZONTE*ANO),k3=s=>s.slice(0,4).toLowerCase();
    // 1) hoje: onde você está, para o calendário já mostrar algo assim que importar
    const x=onde(r,hoje);
    if(x){const px=proxima(r,hoje);
      ev('dasa-agora-'+iso(diaLocal(hoje,tz)),diaLocal(hoje,tz),'🪐 Você está aqui: '+curto(x.m.i)+' / '+curto(x.a.i)+' / '+curto(x.p.i),
        linhaFases(x)+(px?'\nA próxima subfase, '+de(px.i)+', começa em '+fmt(px.ini)+'.':'')+'\n\nO tom destas semanas, '+curto(x.p.i)+':\n'+grahaTxt(x.p.i)+
        (x.a.i!==x.p.i?'\n\nO tema da fase, '+curto(x.a.i)+':\n'+GRAHA[x.a.i][1]:'')+'\n\n'+ORIGEM+'\n\n'+CONTA);}
    // 2) cada começo de subfase, fase e grande fase daqui até HORIZONTE anos
    r.mahas.forEach(m=>m.antar.forEach(a=>a.prat.forEach((p,l)=>{
      if(p.ini<=hoje||p.ini>fim)return;const y={m,a,p},dia=diaLocal(p.ini,tz);
      let titulo,uid,corpo;
      if(l===0&&a===m.antar[0]){titulo='🪐 Começa a grande fase '+de(m.i)+' ('+m.anos+' anos)';uid='dasa-'+iso(a.ini)+'-'+k3(m.nome)+'-'+k3(a.nome);corpo=grahaTxt(m.i);}
      else if(l===0){titulo='🪐 Nova fase: '+curto(a.i)+', dentro '+de(m.i);uid='dasa-'+iso(a.ini)+'-'+k3(m.nome)+'-'+k3(a.nome);corpo=grahaTxt(a.i);}
      else{titulo='🪐 Subfase '+de(p.i)+' ('+curto(m.i)+' / '+curto(a.i)+')';uid='dasa-'+iso(p.ini)+'-'+k3(m.nome)+'-'+k3(a.nome)+'-'+k3(p.nome);corpo=grahaTxt(p.i);}
      ev(uid,dia,titulo,linhaFases(y)+'\n\n'+corpo+'\n\nComo se lê: a grande fase dá o pano de fundo, a fase traz o tema e a subfase dá o tom. Os astrólogos leem cada pedaço pelo que aquele graha faz dentro do tema do de cima.\n\n'+ORIGEM+'\n\n'+CONTA);})));
    // 3) os dias em que a Lua volta à sua nakṣatra, a cada 27 dias
    if(A){const n=NAKTXT[r.nak];
      diasDaLua(A,r.nak,hoje,new Date(hoje.getTime()+ANOS_LUA*ANO)).forEach(j=>{const dia=diaLocal(new Date((j.ini.getTime()+j.fim.getTime())/2),tz);
        ev('dasa-lua-'+iso(dia),dia,'🌙 A Lua volta à sua nakṣatra, '+n[0],
          'Das '+horaLocal(j.ini,tz)+' às '+horaLocal(j.fim,tz)+', a Lua passa pela mesma mansão em que estava quando você nasceu.\n\n'+
          n[0]+' quer dizer '+n[1]+'. É regida por '+n[2]+' e tem como símbolo '+n[3]+'.'+(n[4]?' No céu, é a região de '+n[4]+'.':'')+'\n\n'+
          'No Jyotish, este é o seu janma tārā, a primeira das nove "estrelas" contadas a partir da nakṣatra do nascimento. A tradição o trata como dia em que a mente está mais em casa e pede cuidado: bom para cuidar do corpo e rever, não para começar coisa grande.\n\n'+
          'No céu de verdade: a Lua volta ao mesmo ponto entre as estrelas a cada 27,3 dias, o mês sideral. É desse ritmo que nascem as 27 mansões.\n\n'+CONTA);});}
    L.push('END:VCALENDAR');
    // linhas longas dobradas (RFC 5545): no máximo 75 bytes por linha
    const enc=new TextEncoder(),dobra=l=>{const o=[];let cur='',n=0;for(const ch of l.match(/\\.|[\s\S]/gu)||[]){const b=enc.encode(ch).length;if(n+b>72){o.push(cur);cur=' ';n=1;}cur+=ch;n+=b;}o.push(cur);return o.join('\r\n');};
    return L.map(dobra).join('\r\n')+'\r\n';
  }
  const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const par=s=>s.split('\n\n').map(t=>'<p class="r">'+esc(t).replace(/\n/g,'<br>')+'</p>').join('');
  const faltam=d=>{const n=Math.ceil((d-new Date())/DIA);return n<=1?'amanhã':'em '+n+' dias';};
  function monta(){
    const sec=$('secDasha');if(!sec)return;
    const tzs=(Intl.supportedValuesOf?Intl.supportedValuesOf('timeZone'):['America/Sao_Paulo','America/Manaus','America/Belem','America/Fortaleza','America/Recife','America/Cuiaba','America/Porto_Velho','America/Rio_Branco','America/Noronha']);
    const aqui=Intl.DateTimeFormat().resolvedOptions().timeZone||'America/Sao_Paulo';
    const opt=tzs.map(z=>'<option'+(z===aqui?' selected':'')+'>'+z+'</option>').join('');
    sec.querySelector('.rot').innerHTML='<div class="caixa"><p class="r">No Jyotish, a astrologia védica, a vida passa por daśās, fases regidas pelos nove grahas, e a primeira depende da mansão lunar (nakṣatra) em que a Lua estava quando você nasceu. Aqui você vê em que fase está, o que a tradição conta de cada uma, o que aquele astro é no céu de verdade, e leva tudo para o seu calendário. A conta é feita no seu aparelho: data, hora e fuso não vão para servidor nenhum e não ficam guardados.</p>'+
      '<div class="linha"><label>Data <input type="date" id="dsData"></label><label>Hora <input type="time" id="dsHora"></label></div>'+
      '<label>Fuso do lugar onde você nasceu (o horário de verão daquela data já entra na conta)<br><select id="dsFuso">'+opt+'</select></label>'+
      '<div class="linha"><button type="button" class="btn" id="dsCalc">Ver minhas daśās</button></div><div id="dsSaida"></div></div>';
    $('dsCalc').addEventListener('click',async()=>{
      const out=$('dsSaida'),dv=$('dsData').value,hv=$('dsHora').value;out.innerHTML='';
      if(!dv||!hv){out.innerHTML='<p class="note">Preencha a data e a hora. A hora importa: a Lua anda cerca de meio grau por hora, e uma hora de erro muda as datas das fases em meses.</p>';return;}
      out.innerHTML='<p class="r">Calculando a Lua...</p>';
      let A;try{A=await carrega();}catch(e){out.innerHTML='<p class="note">Não consegui carregar a conta da Lua. Recarregue a página e tente de novo.</p>';return;}
      const [y,mo,d]=dv.split('-').map(Number),[h,mi]=hv.split(':').map(Number);
      const nasc=utc(y,mo,d,h,mi,$('dsFuso').value),r=calcula(nasc,A),agora=new Date(),x=onde(r,agora),n=NAKTXT[r.nak];
      const lua=diasDaLua(A,r.nak,agora,new Date(agora.getTime()+40*DIA))[0],px=proxima(r,agora);
      let html='<h3>Sua Lua nasceu em '+esc(n[0])+'</h3><p class="r">'+esc(n[0])+' quer dizer '+esc(n[1])+'. É regida por '+esc(n[2])+' e tem como símbolo '+esc(n[3])+'.'+(n[4]?' No céu, é a região de '+esc(n[4])+'.':'')+' Fica em '+RASHI[r.rashi]+', a '+(r.lon%30).toFixed(1).replace('.',',')+'° do começo do signo.</p>';
      if(lua)html+='<p><b>🌙 A Lua volta à sua nakṣatra '+faltam(lua.ini)+'</b>, das '+horaLocal(lua.ini,aqui)+' às '+horaLocal(lua.fim,aqui)+'. Isso acontece a cada 27 dias, e cada volta vai para o calendário.</p>';
      if(x){html+='<div class="item"></div><h3>Você está em '+curto(x.m.i)+' / '+curto(x.a.i)+' / '+curto(x.p.i)+'</h3>'+par(linhaFases(x));
        if(px)html+='<p><b>A próxima subfase, '+de(px.i)+', começa '+faltam(px.ini)+'</b> ('+fmt(px.ini)+').</p>';
        html+='<details open><summary><b>O tom destas semanas: '+curto(x.p.i)+'</b></summary>'+par(grahaTxt(x.p.i))+'</details>';
        if(x.a.i!==x.p.i)html+='<details><summary><b>O tema da fase: '+curto(x.a.i)+'</b></summary>'+par(grahaTxt(x.a.i))+'</details>';
        if(x.m.i!==x.a.i)html+='<details><summary><b>O pano de fundo: '+curto(x.m.i)+'</b></summary>'+par(grahaTxt(x.m.i))+'</details>';}
      html+='<details><summary><b>Sua linha da vida em grandes fases</b></summary>'+r.mahas.filter(m=>m.fim>nasc).map(m=>'<p'+(x&&m===x.m?' style="font-weight:600"':'')+'>'+curto(m.i)+': '+fmt(m.ini<nasc?nasc:m.ini)+' a '+fmt(m.fim)+(x&&m===x.m?' (agora)':'')+'</p>').join('')+'</details>';
      html+='<details><summary><b>De onde vem e o que se sabe</b></summary>'+par(ORIGEM+'\n\n'+CONTA)+'</details>';
      out.innerHTML=html;
      const b=document.createElement('a');b.className='btn';b.textContent='Baixar para o meu calendário';b.download='minhas-dasas.ics';
      b.href=URL.createObjectURL(new Blob([ics(r,nasc,A,aqui,agora)],{type:'text/calendar'}));
      b.addEventListener('click',()=>{const ok=$('dsOk');if(ok)ok.hidden=false;});
      const w=document.createElement('div');w.className='linha';w.appendChild(b);out.appendChild(w);
      const g=document.createElement('div');g.innerHTML='<p class="note" id="dsOk" hidden>O arquivo minhas-dasas.ics foi para a pasta Downloads. Agora falta importar, como abaixo. Se nada baixou, abra este site no Chrome e toque de novo.</p>'+
        '<p class="r">O arquivo traz um evento hoje ("Você está aqui"), um no começo de cada subfase dos próximos '+HORIZONTE+' anos, mais ou menos a cada um ou dois meses, e os dias em que a Lua volta à sua nakṣatra nos próximos '+ANOS_LUA+' anos. Cada evento conta o mito, o que a tradição lê e o que o astro é no céu.</p>'+
        '<p class="r"><b>No Android, o app do Google Agenda não abre esse arquivo.</b> Importe pelo site, uma vez só:</p>'+
        '<p class="r">1. No Chrome, abra <a href="https://calendar.google.com/calendar/r/settings/createcalendar" target="_blank" rel="noopener">calendar.google.com</a> e, no menu de três pontos do Chrome, marque "Versão para computador".<br>'+
        '2. Crie uma agenda nova chamada "Minhas daśās". Assim, se quiser tirar tudo um dia, é só apagar essa agenda.<br>'+
        '3. Em Configurações, abra <a href="https://calendar.google.com/calendar/r/settings/export" target="_blank" rel="noopener">Importar e exportar</a>, escolha o arquivo minhas-dasas.ics da pasta Downloads, escolha a agenda "Minhas daśās" e toque em Importar.<br>'+
        '4. No app do Google Agenda, os eventos aparecem em poucos minutos. Se não aparecerem, toque no menu e ligue a agenda "Minhas daśās".</p>'+
        '<p class="r">No iPhone e no calendário da Samsung, basta tocar no arquivo baixado. Se você já tinha importado o arquivo antigo, importe este na mesma agenda: os começos de fase são atualizados e o resto entra junto.</p>';
      out.appendChild(g);
    });
  }
  if(typeof module!=='undefined')module.exports={calcula,utc,ics,onde,diasDaLua,GRAHA,NAKTXT};else monta();
})();
