// Agenda do Mundo: link pessoal. Guarda o que cada pessoa escolheu e entrega um calendário só dela.
// Roda no Cloudflare Workers (plano gratuito) com um KV chamado AGENDA. Não guarda nome, e-mail nem nada que
// identifique a pessoa: só a cidade, as áreas, a rotina e os hábitos que ela mesma escreveu, sob um código aleatório. A pessoa apaga tudo
// quando quiser (DELETE com a senha do link), e um link parado por um ano é apagado sozinho.
//
// O que o link pessoal junta, num calendário só:
// - as áreas marcadas, cortadas pela densidade escolhida (leve, média ou cheia), na ordem de prioridade da pessoa;
// - a rotina (compromissos que se repetem por dia da semana) e os hábitos;
// - o resumo da manhã: um evento por dia, na hora escolhida, listando o que vem naquele dia.
const SITE = "https://luisfcblanco.github.io/agenda-do-mundo";
const CORS = { "Access-Control-Allow-Origin": "https://luisfcblanco.github.io", "Access-Control-Allow-Methods": "GET,POST,PUT,DELETE,OPTIONS", "Access-Control-Allow-Headers": "Content-Type,Authorization" };
const ID = /^[a-z0-9-]{1,40}$/;
const HORA = /^([01]\d|2[0-3]):[0-5]\d$/;
const DENSIDADE = { leve: 3, media: 6, cheia: Infinity }; // máximo de eventos das áreas por dia
const JANELA = { passado: 7, futuro: 60, resumo: 21 };   // dias
// Um link que ninguém abre por um ano some sozinho (o KV apaga). Cada uso renova o prazo, no máximo uma vez por mês,
// para não gastar a cota de gravação do plano gratuito a cada vez que o Google relê o calendário.
const VALIDADE = 365 * 86400, RENOVA = 30 * 86400 * 1000;
const grava = (env, id, dados) => env.AGENDA.put(id, JSON.stringify({ ...dados, renovado: Date.now() }), { expirationTtl: VALIDADE });
// Contador anônimo: só números somados, numa chave à parte que nunca expira. Não guarda código de link,
// cidade, área nem nada de quem criou. Serve para saber se alguém usa o link pessoal.
// "em uso" conta, por mês, os links que o calendário de alguém ainda relê depois de um mês (a renovação acima).
// Duas gravações no mesmo instante podem perder uma unidade: é uma medida aproximada, de propósito barata.
const CONTADOR = "_contador";
// Soma 1 numa chave de um grupo, com teto de chaves para ninguém encher o contador com nomes inventados.
function soma(g, k, teto) {
  if (!(k in g) && Object.keys(g).length >= teto) k = "outras";
  g[k] = (g[k] || 0) + 1;
}
// extra (só ao criar): áreas marcadas e de qual post a pessoa veio. Nada liga esses números a um link.
async function conta(env, campo, extra) {
  const c = JSON.parse((await env.AGENDA.get(CONTADOR)) || "{}"), mes = new Date().toISOString().slice(0, 7);
  c[campo] = (c[campo] || 0) + 1;
  c.por_mes = c.por_mes || {};
  c.por_mes[mes] = c.por_mes[mes] || {};
  c.por_mes[mes][campo] = (c.por_mes[mes][campo] || 0) + 1;
  if (extra) {
    c.areas = c.areas || {};
    c.origens = c.origens || {};
    for (const a of extra.areas || []) soma(c.areas, a, 300);
    soma(c.origens, extra.origem || "direto", 100);
  }
  await env.AGENDA.put(CONTADOR, JSON.stringify(c));
}
const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { "Content-Type": "application/json", ...CORS } });
const aleatorio = (n) => [...crypto.getRandomValues(new Uint8Array(n))].map((b) => b.toString(16).padStart(2, "0")).join("");
const texto = (s, max) => String(s ?? "").replace(/[\u0000-\u001f\u007f]/g, " ").trim().slice(0, max);

// ---------------------------------------------------------------- validação
function dias(v) {
  return Array.isArray(v) && v.length && v.length <= 7 && v.every((d) => Number.isInteger(d) && d >= 0 && d <= 6) ? [...new Set(v)].sort() : null;
}
function item(x, comDuracao) {
  if (!x || typeof x !== "object") return null;
  const titulo = texto(x.titulo, 80), d = dias(x.dias), hora = x.hora == null || x.hora === "" ? null : String(x.hora);
  if (!titulo || !d || (hora !== null && !HORA.test(hora))) return null;
  const out = { titulo, dias: d, hora };
  if (comDuracao) {
    const dur = Number(x.duracao ?? 60);
    if (!Number.isInteger(dur) || dur < 5 || dur > 720) return null;
    out.duracao = dur;
  }
  return out;
}
function lista(v, max, f) {
  if (v === undefined) return undefined;
  if (!Array.isArray(v) || v.length > max) return null;
  const out = v.map(f);
  return out.every(Boolean) ? out : null;
}
// Devolve o pedido limpo, ou null se algo vier fora do formato. Campo ausente = não mexer (no PUT).
function valida(b, completo) {
  if (!b || typeof b !== "object") return null;
  const sel = {};
  if (b.cidade !== undefined || completo) { if (!ID.test(b.cidade || "")) return null; sel.cidade = b.cidade; }
  if (b.cidades !== undefined) { // outras cidades somadas à principal, no mesmo calendário
    if (!Array.isArray(b.cidades) || b.cidades.length > 3 || !b.cidades.every((c) => ID.test(c))) return null;
    sel.cidades = [...new Set(b.cidades)];
  }
  if (b.areas !== undefined || completo) {
    if (!Array.isArray(b.areas) || b.areas.length > 80 || !b.areas.every((a) => ID.test(a))) return null;
    sel.areas = [...new Set(b.areas)]; // a ordem é a prioridade
  }
  for (const [campo, max, f] of [["rotina", 30, (x) => item(x, true)], ["habitos", 20, (x) => item(x, false)], ["metas", 10, (x) => texto(x, 120) || null]]) {
    const v = lista(b[campo], max, f);
    if (v === null) return null;
    if (v !== undefined) sel[campo] = v;
  }
  if (b.densidade !== undefined) { if (!(b.densidade in DENSIDADE)) return null; sel.densidade = b.densidade; }
  if (b.resumo !== undefined) {
    if (b.resumo !== null && !(b.resumo && HORA.test(b.resumo.hora || ""))) return null;
    sel.resumo = b.resumo && { hora: b.resumo.hora };
  }
  return sel;
}

// ---------------------------------------------------------------- tempo
// Diferença (ms) entre o relógio local de tz e o UTC num instante: o que o Intl sabe do horário de verão.
function desvio(tz, t) {
  const p = Object.fromEntries(new Intl.DateTimeFormat("en-US", { timeZone: tz, hourCycle: "h23", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" })
    .formatToParts(t).filter((x) => x.type !== "literal").map((x) => [x.type, Number(x.value)]));
  return Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second) - Math.floor(t / 1000) * 1000;
}
function localParaUtc(tz, y, m, d, hh, mm) {
  const ingenuo = Date.UTC(y, m - 1, d, hh, mm);
  let t = ingenuo - desvio(tz, ingenuo);
  const d2 = desvio(tz, t);
  if (ingenuo - d2 !== t) t = ingenuo - d2; // perto da troca de horário
  return new Date(t);
}
const ymd = (t, tz) => new Intl.DateTimeFormat("en-CA", { timeZone: tz }).format(t); // AAAA-MM-DD no fuso
const hhmm = (t, tz) => new Intl.DateTimeFormat("pt-BR", { timeZone: tz, hour: "2-digit", minute: "2-digit", hourCycle: "h23" }).format(t);
const utcIcs = (t) => t.toISOString().replace(/[-:]/g, "").replace(/\.\d{3}/, "");
function diasDaJanela(tz, antes, depois) {
  const hoje = ymd(new Date(), tz), [y, m, d] = hoje.split("-").map(Number), out = [];
  for (let i = -antes; i <= depois; i++) {
    const dt = new Date(Date.UTC(y, m - 1, d + i));
    out.push({ y: dt.getUTCFullYear(), m: dt.getUTCMonth() + 1, d: dt.getUTCDate(), semana: dt.getUTCDay(), iso: dt.toISOString().slice(0, 10) });
  }
  return out;
}

// ---------------------------------------------------------------- ICS
const esc = (s) => String(s).replace(/\\/g, "\\\\").replace(/;/g, "\\;").replace(/,/g, "\\,").replace(/\r?\n/g, "\\n");
function dobra(linha) { // linhas de até 75 bytes, como pede a RFC 5545
  const enc = new TextEncoder(), out = [];
  let atual = "", n = 0;
  for (const ch of linha) {
    const b = enc.encode(ch).length;
    if (n + b > (out.length ? 74 : 75)) { out.push(atual); atual = ""; n = 0; }
    atual += ch; n += b;
  }
  out.push(atual);
  return out.join("\r\n ");
}
function vevent(uid, titulo, inicio, fim, descricao, diaTodo) {
  const l = ["BEGIN:VEVENT", `UID:${uid}@agenda-do-mundo-pessoal`, "DTSTAMP:20260101T000000Z", `SUMMARY:${esc(titulo)}`];
  if (diaTodo) l.push(`DTSTART;VALUE=DATE:${inicio}`, `DTEND;VALUE=DATE:${fim}`);
  else l.push(`DTSTART:${utcIcs(inicio)}`, `DTEND:${utcIcs(fim)}`);
  if (descricao) l.push(`DESCRIPTION:${esc(descricao)}`);
  l.push("TRANSP:TRANSPARENT", "END:VEVENT");
  return l.map(dobra).join("\r\n") + "\r\n";
}
const desdobra = (s) => s.replace(/\r?\n[ \t]/g, "");
// Lê de um VEVENT publicado o início (para saber o dia e a hora locais) e o título.
function leEvento(bloco, tz) {
  const plano = desdobra(bloco), ini = plano.match(/^DTSTART(;VALUE=DATE)?:(\d{8})(T(\d{6})Z)?/m);
  if (!ini) return null;
  const titulo = ((plano.match(/^SUMMARY:(.*)$/m) || [])[1] || "").replace(/\\([,;\\])/g, "$1").replace(/\\n/g, " ");
  if (!ini[3]) return { bloco, titulo, dia: `${ini[2].slice(0, 4)}-${ini[2].slice(4, 6)}-${ini[2].slice(6, 8)}`, hora: null, ordem: "" };
  const s = ini[2] + ini[4], t = new Date(Date.UTC(+s.slice(0, 4), +s.slice(4, 6) - 1, +s.slice(6, 8), +s.slice(8, 10), +s.slice(10, 12)));
  return { bloco, titulo, dia: ymd(t, tz), hora: hhmm(t, tz), ordem: hhmm(t, tz) };
}

// Põe o nome da cidade no título e, se pedido, muda o UID, para o mesmo evento de duas cidades não colidir na agenda.
function daCidade(e, nome, sufixoUid) {
  const linhas = desdobra(e.bloco).split(/\r?\n/).filter(Boolean).map((l) => {
    if (l.startsWith("SUMMARY:")) return `SUMMARY:${esc(nome)}: ${l.slice(8)}`;
    if (sufixoUid && l.startsWith("UID:")) return l.replace(/^UID:([^@]*)/, `UID:$1-${sufixoUid}`);
    return l;
  });
  return { ...e, titulo: `${nome}: ${e.titulo}`, bloco: linhas.map(dobra).join("\r\n") + "\r\n" };
}
const uidDe = (b) => (desdobra(b).match(/^UID:(.*)$/m) || [])[1];
const inicioDe = (b) => (desdobra(b).match(/^DTSTART[^:]*:(.*)$/m) || [])[1];

// Junta uma área de várias cidades num evento só por acontecimento. Se for igual em todas, entra como está.
// Se mudar de uma para outra (nascer do Sol, tempo), vira um evento que começa no horário mais cedo e termina no mais
// tarde, com o título mostrando cada cidade. O que só existe numa cidade entra com o nome dela na frente.
const linhaDe = (b, campo) => (desdobra(b).match(new RegExp(`^${campo}[:;].*$`, "m")) || [])[0];
const valorDe = (b, campo) => { const l = linhaDe(b, campo); return l ? l.slice(l.indexOf(":") + 1) : ""; };
function titulosJuntos(itens) { // itens: [{nome, titulo}] com o texto já escapado do ICS
  const ts = itens.map((x) => x.titulo);
  let n = 0;
  while (ts.every((t) => t[n] !== undefined && t[n] === ts[0][n])) n++;
  let base = ts[0].slice(0, n);
  base = /\s/.test(ts[0][n] || " ") ? base : base.replace(/\S*$/, ""); // corta numa palavra inteira
  base = base.replace(/[\s:,·(-]+$/, "");
  base = base.replace(/\s+(às|as|de|da|do|em|no|na|a|o|e)$/i, ""); // não termina em preposição solta
  if ([...base].length >= 6) return `${base}: ` + itens.map((x) => `${x.nome} ${x.titulo.slice(base.length).replace(/^[\s:,·(-]+/, "")}`.trim()).join(" · ");
  return itens.map((x) => `${x.nome}: ${x.titulo}`).join(" · ");
}
function juntaEvento(lista, tz) {
  const b = lista.map((x) => x.e.bloco), tipo = (x) => /VALUE=DATE/.test(linhaDe(x, "DTSTART") || "");
  if (!b.every((x) => tipo(x) === tipo(b[0]))) return lista.map((x) => daCidade(x.e, x.v.nome, x.v.lugar));
  const ini = b.map((x) => valorDe(x, "DTSTART")).sort()[0];
  const fins = b.map((x) => valorDe(x, "DTEND")).filter(Boolean).sort(), fim = fins[fins.length - 1];
  const tits = lista.map((x) => ({ nome: x.v.nome, titulo: valorDe(x.e.bloco, "SUMMARY") }));
  const titulo = tits.every((t) => t.titulo === tits[0].titulo) ? tits[0].titulo : titulosJuntos(tits);
  const descs = lista.map((x) => ({ nome: x.v.nome, d: valorDe(x.e.bloco, "DESCRIPTION") }));
  const desc = descs.every((d) => d.d === descs[0].d) ? descs[0].d : descs.filter((d) => d.d).map((d) => `${esc(d.nome)}: ${d.d}`).join("\\n\\n");
  const linhas = desdobra(b[0]).split(/\r?\n/).filter(Boolean).map((l) => {
    if (l.startsWith("SUMMARY:")) return `SUMMARY:${titulo}`;
    if (l.startsWith("DTSTART")) return l.slice(0, l.indexOf(":") + 1) + ini;
    if (l.startsWith("DTEND") && fim) return l.slice(0, l.indexOf(":") + 1) + fim;
    if (l.startsWith("DESCRIPTION")) return `DESCRIPTION:${desc}`;
    return l;
  });
  return [leEvento(linhas.map(dobra).join("\r\n") + "\r\n", tz)];
}
function juntaCidades(versoes, tz) {
  if (versoes.length === 1) return versoes[0].evs;
  const porUid = new Map();
  versoes.forEach((v, i) => v.evs.forEach((e) => {
    const k = uidDe(e.bloco) || `sem-uid-${i}-${porUid.size}`;
    if (!porUid.has(k)) porUid.set(k, []);
    porUid.get(k).push({ e, v });
  }));
  const out = [];
  for (const lista of porUid.values()) {
    if (lista.length === 1) out.push(versoes.length > 1 ? daCidade(lista[0].e, lista[0].v.nome, "") : lista[0].e);
    else if (lista.every((x) => desdobra(x.e.bloco) === desdobra(lista[0].e.bloco))) out.push(lista[0].e);
    else out.push(...juntaEvento(lista, tz));
  }
  return out.filter(Boolean).sort((a, b) => (a.dia + a.ordem).localeCompare(b.dia + b.ordem));
}

// Junta o mesmo fenômeno marcado por várias áreas (a Lua cheia na Lua e no Uposatha; o solstício nas Estações, na Roda
// do Ano, nos termos chineses, nas micro-estações e no Inti Raymi) num evento só. A chave X-AGENDA-FENOMENO vem do
// gerador, pelo instante astronômico. O evento fica no lugar da área que a pessoa pôs primeiro, com todos os títulos
// e o texto de cada área; o horário vai do mais cedo ao mais tarde, e um evento com hora vence um de dia inteiro.
function juntaFenomenos(porArea, areas, tz) {
  const grupos = new Map();
  porArea.forEach((evs, ai) => evs.forEach((e, ei) => {
    const f = valorDe(e.bloco, "X-AGENDA-FENOMENO");
    if (!f) return;
    if (!grupos.has(f)) grupos.set(f, []);
    grupos.get(f).push({ e, ai, ei });
  }));
  const tirar = new Set(), troca = new Map();
  for (const lista of grupos.values()) {
    if (new Set(lista.map((x) => x.ai)).size < 2) continue;
    const comHora = lista.filter((x) => !/VALUE=DATE/.test(linhaDe(x.e.bloco, "DTSTART") || ""));
    const base = comHora.length ? comHora : lista;
    const ini = base.map((x) => valorDe(x.e.bloco, "DTSTART")).sort()[0];
    const fins = base.map((x) => valorDe(x.e.bloco, "DTEND")).filter(Boolean).sort(), fim = fins[fins.length - 1];
    const titulos = [...new Set(lista.map((x) => valorDe(x.e.bloco, "SUMMARY")))];
    // Texto igual (um eco da tradição numa área de tema) entra uma vez, com o nome das áreas que o trazem.
    const porTexto = new Map();
    for (const x of lista) {
      const d = valorDe(x.e.bloco, "DESCRIPTION"), a = areas[x.ai];
      if (!porTexto.has(d)) porTexto.set(d, []);
      const nome = `${a.emoji || ""} ${a.nome}`.trim();
      if (!porTexto.get(d).includes(nome)) porTexto.get(d).push(nome);
    }
    const desc = porTexto.size === 1 ? [...porTexto.keys()][0]
      : [...porTexto].map(([d, nomes]) => `${esc(nomes.join(" e "))}\\n${d}`).join("\\n\\n");
    const molde = base[0].e.bloco, primeiro = lista[0];
    const linhas = desdobra(molde).split(/\r?\n/).filter(Boolean).map((l) => {
      if (l.startsWith("UID:")) return linhaDe(primeiro.e.bloco, "UID");
      if (l.startsWith("SUMMARY:")) return `SUMMARY:${titulos.join(" · ")}`;
      if (l.startsWith("DTSTART")) return l.slice(0, l.indexOf(":") + 1) + ini;
      if (l.startsWith("DTEND") && fim) return l.slice(0, l.indexOf(":") + 1) + fim;
      if (l.startsWith("DESCRIPTION")) return `DESCRIPTION:${desc}`;
      return l;
    });
    troca.set(`${primeiro.ai}-${primeiro.ei}`, leEvento(linhas.map(dobra).join("\r\n") + "\r\n", tz));
    lista.slice(1).forEach((x) => tirar.add(`${x.ai}-${x.ei}`));
  }
  return porArea.map((evs, ai) => evs.map((e, ei) => troca.get(`${ai}-${ei}`) || (tirar.has(`${ai}-${ei}`) ? null : e)).filter(Boolean));
}

// ---------------------------------------------------------------- montagem
async function busca(url, ctx) {
  const cache = caches.default;
  let r = await cache.match(url);
  if (!r) {
    r = await fetch(url, { cf: { cacheTtl: 1800 } });
    if (r.ok) { r = new Response(r.body, r); r.headers.set("Cache-Control", "max-age=1800"); ctx.waitUntil(cache.put(url, r.clone())); }
  }
  return r;
}

function rotinaEHabitos(sel, tz) {
  const out = [];
  for (const [tipo, itens] of [["rotina", sel.rotina || []], ["habito", sel.habitos || []]]) {
    itens.forEach((x, i) => {
      const chave = `${tipo}-${i}-${aleatorioEstavel(x.titulo)}`;
      for (const d of diasDaJanela(tz, JANELA.passado, JANELA.futuro)) {
        if (!x.dias.includes(d.semana)) continue;
        const titulo = (tipo === "habito" ? "✔️ " : "🗓️ ") + x.titulo, uid = `${chave}-${d.iso.replace(/-/g, "")}`;
        if (x.hora) {
          const [hh, mm] = x.hora.split(":").map(Number), ini = localParaUtc(tz, d.y, d.m, d.d, hh, mm);
          const fim = new Date(ini.getTime() + (x.duracao || 15) * 60000);
          out.push({ bloco: vevent(uid, titulo, ini, fim, tipo === "habito" ? "Hábito que você escolheu." : "Da sua rotina.", false), titulo, dia: d.iso, hora: x.hora, ordem: x.hora, seu: true });
        } else {
          const prox = new Date(Date.UTC(d.y, d.m - 1, d.d + 1)).toISOString().slice(0, 10).replace(/-/g, "");
          out.push({ bloco: vevent(uid, titulo, d.iso.replace(/-/g, ""), prox, "Hábito que você escolheu.", true), titulo, dia: d.iso, hora: null, ordem: "", seu: true });
        }
      }
    });
  }
  return out;
}
function aleatorioEstavel(s) { // código curto e fixo para o mesmo título: o UID não muda de um dia para o outro
  let h = 2166136261;
  for (const c of s) h = Math.imul(h ^ c.codePointAt(0), 16777619);
  return (h >>> 0).toString(36);
}

// Corta as áreas pela densidade: em cada dia ficam os primeiros eventos na ordem de prioridade da pessoa.
// Evento com homilia nunca é cortado: é o texto principal da Agenda naquele dia, e não conta no limite.
function corta(porArea, densidade) {
  const max = DENSIDADE[densidade || "cheia"], usados = {}, out = [];
  for (const evs of porArea) for (const e of evs) {
    if (/Homilia/.test(valorDe(e.bloco, "DESCRIPTION"))) { out.push(e); continue; }
    usados[e.dia] = (usados[e.dia] || 0) + 1;
    if (usados[e.dia] <= max) out.push(e);
  }
  return out;
}

function resumos(todos, sel, tz) {
  if (!sel.resumo) return [];
  const [hh, mm] = sel.resumo.hora.split(":").map(Number), porDia = {}, out = [];
  for (const e of todos) (porDia[e.dia] = porDia[e.dia] || []).push(e);
  for (const d of diasDaJanela(tz, 1, JANELA.resumo)) {
    const evs = (porDia[d.iso] || []).sort((a, b) => a.ordem.localeCompare(b.ordem) || (b.seu ? 1 : 0) - (a.seu ? 1 : 0)); // pela hora; no empate, o seu primeiro
    if (!evs.length) continue;
    const ini = localParaUtc(tz, d.y, d.m, d.d, hh, mm), seus = evs.filter((e) => e.seu).length;
    const linhas = evs.map((e) => `${e.hora || "o dia todo"}: ${e.titulo}`);
    const titulo = `☀️ Seu dia: ${seus ? `${seus} da sua rotina, ` : ""}${evs.length - seus} do mundo`;
    out.push({ bloco: vevent(`resumo-${d.iso.replace(/-/g, "")}`, titulo, ini, new Date(ini.getTime() + 10 * 60000), linhas.join("\n"), false) });
  }
  return out;
}

async function calendario(sel, grupo, ctx) {
  const cat = await (await busca(`${SITE}/catalogo.json`, ctx)).json();
  const cidade = cat.regioes.find((r) => r.id === sel.cidade);
  if (!cidade) return new Response("cidade desconhecida", { status: 404 });
  const cidades = [cidade, ...(sel.cidades || []).map((id) => cat.regioes.find((r) => r.id === id)).filter((r) => r && r.id !== cidade.id)];
  const tz = cidade.tz || "America/Sao_Paulo", soRotina = grupo === "minha-rotina";
  const ordem = new Map(sel.areas.map((a, i) => [a, i]));
  const areas = soRotina ? [] : cat.areas.filter((a) => ordem.has(a.id) && (!grupo || cat.grupos_id[a.grupo] === grupo)).sort((a, b) => ordem.get(a.id) - ordem.get(b.id));
  const porArea = await Promise.all(areas.map(async (a) => {
    // Cada cidade aponta para um lugar publicado; duas cidades no mesmo lugar (o Brasil, a mesma macrorregião) leem um arquivo só.
    const lugares = new Map();
    for (const c of cidades) {
      const lugar = a.escopo === "local" ? c.id : a.escopo === "regional" ? c.macro : "brasil";
      if (!lugar || !(cat.feeds[lugar] || {})[a.id]) continue;
      if (!lugares.has(lugar)) lugares.set(lugar, []);
      lugares.get(lugar).push(c.nome);
    }
    const versoes = await Promise.all([...lugares].map(async ([lugar, nomes]) => {
      const r = await busca(`${SITE}/feeds/${lugar}/${a.id}.ics`, ctx);
      if (!r.ok) return null;
      const evs = ((await r.text()).match(/BEGIN:VEVENT[\s\S]*?END:VEVENT\r?\n/g) || []).map((b) => leEvento(b, tz)).filter(Boolean);
      return { lugar, nome: nomes.join(" e "), evs };
    }));
    const ok = versoes.filter(Boolean);
    return ok.length ? juntaCidades(ok, tz) : [];
  }));
  const doMundo = corta(juntaFenomenos(porArea, areas, tz), sel.densidade);
  const seus = grupo && !soRotina ? [] : rotinaEHabitos(sel, tz);
  const todos = [...doMundo, ...seus];
  const resumo = grupo ? [] : resumos(todos, sel, tz);
  const nome = soRotina ? "Minha rotina" : grupo ? Object.keys(cat.grupos_id).find((g) => cat.grupos_id[g] === grupo) : "Agenda do Mundo";
  const corpo = "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//Agenda do Mundo//PT-BR\r\nCALSCALE:GREGORIAN\r\n" +
    dobra(`X-WR-CALNAME:${esc(nome)} · ${esc(cidades.map((c) => c.nome).join(", "))}`) + "\r\nX-PUBLISHED-TTL:PT12H\r\n" +
    [...todos, ...resumo].map((e) => e.bloco).join("") + "END:VCALENDAR\r\n";
  return new Response(corpo, { headers: { "Content-Type": "text/calendar; charset=utf-8", "Cache-Control": "max-age=3600" } });
}

// ---------------------------------------------------------------- sugestão de áreas a partir das metas
// Sem IA paga: compara as palavras das metas com o nome, o resumo e o grupo de cada área, mais alguns sinônimos.
// Devolve áreas em ordem de quantas palavras bateram; a pessoa confirma no site antes de salvar.
const SINONIMOS = {
  dinheiro: ["economia", "investidor"], investir: ["investidor", "economia"], investimento: ["investidor"], financas: ["economia", "investidor"],
  saude: ["saude", "ayurveda"], corpo: ["ayurveda", "saude"], meditar: ["vedico", "ayurveda"], yoga: ["vedico", "ayurveda"],
  astrologia: ["jyotish", "vedico"], horoscopo: ["jyotish"], signos: ["jyotish"], budismo: ["budista"], buda: ["budista"],
  japao: ["japones"], maias: ["maia"], persia: ["persa"], ira: ["persa"], celta: ["rodadoano"], wicca: ["rodadoano"], paganismo: ["rodadoano"],
  etiopia: ["etiope"], africa: ["etiope", "egito"], bahai: ["bahai"], andes: ["andina"], incas: ["andina"], inca: ["andina"], peru: ["andina"], bolivia: ["andina"],
  egito: ["egito"], egipcio: ["egito"], copta: ["egito", "etiope"], ortodoxo: ["etiope"],
  culturas: ["vedico", "chines", "maia", "persa", "japones", "budista", "rodadoano", "etiope", "bahai", "andina", "egito"], estacoes: ["japones", "chines", "rodadoano"],
  estrelas: ["ceu", "lua"], astronomia: ["ceu", "lua", "lancamentos"], espaco: ["lancamentos", "ceu"],
  plantas: ["botanica", "campo"], jardim: ["botanica"], horta: ["campo", "botanica"], agricultura: ["agro", "campo"], agronomia: ["agro", "campo", "botanica"],
  passaros: ["aves", "avifauna"], insetos: ["entomologia"], natureza: ["avifauna", "botanica", "entomologia"],
  ciencia: ["ciencia", "biologia", "geociencias", "materiais"], engenharia: ["materiais", "tecnologia", "energia"], materiais: ["materiais"],
  livros: ["letras"], ler: ["letras"], musica: ["musica"], filmes: ["telas"], series: ["telas"], cozinhar: ["gastronomia"], comida: ["gastronomia"],
  historia: ["historia", "nestedia"], video: ["historia", "nestedia", "ciencia"], videos: ["historia", "nestedia", "ciencia"], roteiro: ["nestedia", "historia"],
  viajar: ["feriados", "clima"], futebol: ["esporte"], esporte: ["esporte"], religiao: ["liturgia", "judaico", "islamico", "hindu"],
};
const VAZIAS = new Set("que uma uns umas para com sem dos das nos nas por mais meu minha meus minhas seu sua quero ser ter estar fazer cada todo toda tudo ano dia vez como sobre entre ate pelo pela".split(" "));
const norm = (s) => String(s).normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
async function sugerir(metas, ctx) {
  const cat = await (await busca(`${SITE}/catalogo.json`, ctx)).json(), pontos = {};
  const palavras = metas.flatMap((m) => norm(m).split(/[^a-z0-9]+/)).filter((p) => p.length >= 3 && !VAZIAS.has(p));
  for (const p of palavras) {
    for (const a of SINONIMOS[p] || []) pontos[a] = (pontos[a] || 0) + 2;
    for (const a of cat.areas) if (norm(`${a.nome} ${a.resumo} ${a.grupo}`).includes(p)) pontos[a.id] = (pontos[a.id] || 0) + 1;
  }
  const validas = new Set(cat.areas.map((a) => a.id));
  return Object.entries(pontos).filter(([a]) => validas.has(a)).sort((x, y) => y[1] - x[1]).slice(0, 12).map(([a]) => a);
}

// ---------------------------------------------------------------- rotas
// Corpo grande demais não entra: o pedido legítimo tem poucos KB.
async function corpoJson(req) {
  const bruto = await req.text();
  if (bruto.length > 32768) return null;
  try { return JSON.parse(bruto); } catch { return null; }
}

export default {
  async fetch(req, env, ctx) {
    const u = new URL(req.url), p = u.pathname;
    if (req.method === "OPTIONS") return new Response(null, { headers: CORS });
    if (req.method === "POST" && p === "/novo") {
      const b = await corpoJson(req), sel = valida(b, true);
      if (!sel) return json({ erro: "pedido inválido" }, 400);
      // A origem só entra na contagem, nunca no link guardado.
      const origem = b && typeof b.origem === "string" && ID.test(b.origem) ? b.origem : "direto";
      const id = aleatorio(10), token = aleatorio(16);
      await grava(env, id, { ...sel, token });
      ctx.waitUntil(conta(env, "criados", { areas: sel.areas, origem }));
      return json({ id, token });
    }
    if (req.method === "POST" && p === "/sugerir") {
      const b = await corpoJson(req), metas = lista(b && b.metas, 10, (x) => texto(x, 120) || null);
      if (!metas) return json({ erro: "pedido inválido" }, 400);
      return json({ areas: await sugerir(metas, ctx) });
    }
    if (req.method === "GET" && p === "/contador") {
      const { criados = 0, apagados = 0, em_uso = 0, por_mes = {}, areas = {}, origens = {} } = JSON.parse((await env.AGENDA.get(CONTADOR)) || "{}");
      const ordena = (g) => Object.fromEntries(Object.entries(g).sort((x, y) => y[1] - x[1]));
      return json({ criados, apagados, existem: criados - apagados, em_uso, origens: ordena(origens), areas: ordena(areas), por_mes });
    }
    const m = p.match(/^\/c\/([a-f0-9]{20})(?:\/([a-z0-9-]+))?(\.ics)?$/);
    if (!m) return new Response("não encontrado", { status: 404 });
    const salvo = JSON.parse((await env.AGENDA.get(m[1])) || "null");
    if (!salvo) return new Response("não encontrado", { status: 404 });
    if (req.method === "PUT" && !m[3]) {
      if (req.headers.get("Authorization") !== salvo.token) return json({ erro: "sem permissão" }, 403);
      const sel = valida(await corpoJson(req), false);
      if (!sel) return json({ erro: "pedido inválido" }, 400);
      await grava(env, m[1], { ...salvo, ...sel, token: salvo.token }); // o que não veio fica como estava
      return json({ ok: true });
    }
    if (req.method === "DELETE" && !m[3]) { // apagar o link e tudo o que ele guarda, na hora
      if (req.headers.get("Authorization") !== salvo.token) return json({ erro: "sem permissão" }, 403);
      await env.AGENDA.delete(m[1]);
      ctx.waitUntil(conta(env, "apagados"));
      return json({ ok: true });
    }
    if (req.method === "GET" && Date.now() - (salvo.renovado || 0) > RENOVA) ctx.waitUntil(grava(env, m[1], salvo).then(() => conta(env, "em_uso")));
    if (req.method === "GET" && m[3]) return calendario(salvo, m[2], ctx);
    if (req.method === "GET") { const { token, renovado, ...publico } = salvo; return json(publico); }
    return new Response("método não aceito", { status: 405 });
  },
};
