// Teste do link pessoal sem Cloudflare: node servico/teste.mjs
// Simula o KV, o cache e o site (catálogo e dois feeds) e confere criar, mudar, sugerir e montar o calendário.
import assert from "node:assert/strict";
import worker from "./worker.js";

const SITE = "https://luisfcblanco.github.io/agenda-do-mundo";
const hoje = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo" }).format(new Date()).replace(/-/g, "");
const amanha = (() => { const d = new Date(Date.UTC(+hoje.slice(0, 4), +hoje.slice(4, 6) - 1, +hoje.slice(6, 8) + 1)); return d.toISOString().slice(0, 10).replace(/-/g, ""); })();
const ev = (uid, titulo, dia, hora) => `BEGIN:VEVENT\r\nUID:${uid}\r\nSUMMARY:${titulo}\r\n` +
  (hora ? `DTSTART:${dia}T${hora}00Z\r\nDTEND:${dia}T${hora}30Z\r\n` : `DTSTART;VALUE=DATE:${dia}\r\nDTEND;VALUE=DATE:${dia}\r\n`) + "END:VEVENT\r\n";
const cal = (evs) => `BEGIN:VCALENDAR\r\nVERSION:2.0\r\n${evs.join("")}END:VCALENDAR\r\n`;
const site = {
  [`${SITE}/catalogo.json`]: JSON.stringify({
    regioes: [{ id: "lorena", nome: "Lorena", macro: "sudeste", tz: "America/Sao_Paulo" }],
    grupos_id: { "Céu, espaço e tempo": "ceu-espaco-e-tempo", "Natureza": "natureza" },
    areas: [{ id: "lua", nome: "Lua", grupo: "Céu, espaço e tempo", escopo: "local", resumo: "fases da Lua" },
            { id: "botanica", nome: "Plantas", grupo: "Natureza", escopo: "regional", resumo: "floradas e plantas da estação" }],
    feeds: { lorena: { lua: {} }, sudeste: { botanica: {} } },
  }),
  [`${SITE}/feeds/lorena/lua.ics`]: cal([ev("l1", "🌙 Lua cheia", amanha, "2300"), ev("l2", "🌙 Lua nascendo", amanha, "2100")]),
  [`${SITE}/feeds/sudeste/botanica.ics`]: cal([ev("b1", "🌸 Ipê floresce", amanha), ev("b2", "🌸 Quaresmeira", amanha), ev("b3", "🌸 Jacarandá", amanha)]),
};
globalThis.fetch = async (url) => (site[url] ? new Response(site[url]) : new Response("", { status: 404 }));
globalThis.caches = { default: { match: async () => undefined, put: async () => {} } };
const kv = new Map(), ttl = new Map(), env = { AGENDA: { get: async (k) => kv.get(k) ?? null, put: async (k, v, o) => { kv.set(k, v); ttl.set(k, o && o.expirationTtl); }, delete: async (k) => { kv.delete(k); } } };
const ctx = { waitUntil() {} };
const pede = (metodo, caminho, corpo, token) => worker.fetch(new Request(`https://x.workers.dev${caminho}`, {
  method: metodo, headers: { "Content-Type": "application/json", ...(token ? { Authorization: token } : {}) }, body: corpo ? JSON.stringify(corpo) : undefined }), env, ctx);

// 1. criar só com áreas (como o site faz hoje)
let r = await pede("POST", "/novo", { cidade: "lorena", areas: ["botanica", "lua"] });
assert.equal(r.status, 200);
const { id, token } = await r.json();
// 2. pôr rotina, hábito, densidade e resumo sem mandar as áreas de novo: as áreas ficam
r = await pede("PUT", `/c/${id}`, { rotina: [{ titulo: "Aula, EEL", dias: [0, 1, 2, 3, 4, 5, 6], hora: "08:00", duracao: 100 }],
  habitos: [{ titulo: "Ler 20 páginas", dias: [0, 1, 2, 3, 4, 5, 6], hora: null }], densidade: "leve", resumo: { hora: "06:30" } }, token);
assert.equal(r.status, 200);
assert.deepEqual(JSON.parse(kv.get(id)).areas, ["botanica", "lua"]);
// 3. sem a senha do link, não muda
assert.equal((await pede("PUT", `/c/${id}`, { areas: [] }, "errado")).status, 403);
// 4. pedido fora do formato é recusado
assert.equal((await pede("PUT", `/c/${id}`, { rotina: [{ titulo: "x", dias: [9], hora: "25:00" }] }, token)).status, 400);
// 5. o calendário junta tudo
let ics = await (await pede("GET", `/c/${id}.ics`)).text();
const resumoAmanha = ics.split("BEGIN:VEVENT").find((b) => b.includes(`UID:resumo-${amanha}`));
assert.ok(resumoAmanha, "resumo da manhã de amanhã");
assert.match(resumoAmanha, /DTSTART:\d{8}T093000Z/, "06:30 em Lorena é 09:30 UTC");
const doDia = (ics.match(new RegExp(`DTSTART(;VALUE=DATE)?:${amanha}`, "g")) || []).length;
assert.ok(ics.includes("Ipê floresce") && ics.includes("Quaresmeira") && ics.includes("Jacarandá"), "prioridade: plantas vêm primeiro");
assert.ok(!ics.includes("Lua cheia") && !ics.includes("Lua nascendo"), "densidade leve corta a partir do 4º evento do mundo");
assert.ok(ics.includes("Aula\\, EEL") && ics.includes("Ler 20 páginas"), "rotina e hábito, com vírgula escapada");
assert.match(resumoAmanha.replace(/\r\n /g, ""), /DESCRIPTION:o dia todo: ✔️ Ler 20 páginas\\no dia todo: 🌸 Ipê/, "no resumo, o que é seu vem antes no empate");
assert.ok(ics.split("\r\n").every((l) => new TextEncoder().encode(l).length <= 75), "linhas dobradas em 75 bytes");
// 6. calendário só da rotina e calendário de um grupo
ics = await (await pede("GET", `/c/${id}/minha-rotina.ics`)).text();
assert.ok(ics.includes("Aula") && !ics.includes("Ipê") && !ics.includes("resumo-"));
ics = await (await pede("GET", `/c/${id}/natureza.ics`)).text();
assert.ok(ics.includes("Ipê") && !ics.includes("Aula"));
// 7. densidade cheia mostra tudo
await pede("PUT", `/c/${id}`, { densidade: "cheia" }, token);
ics = await (await pede("GET", `/c/${id}.ics`)).text();
assert.ok(ics.includes("Lua cheia"));
// 8. sugestão pelas metas
r = await (await pede("POST", "/sugerir", { metas: ["Quero entender as plantas da estação", "olhar a lua"] })).json();
assert.deepEqual(r.areas.slice(0, 2).sort(), ["botanica", "lua"]);
// 9. a leitura pública não mostra a senha do link
assert.equal((await (await pede("GET", `/c/${id}`)).json()).token, undefined);
// 10. todo link gravado tem prazo de validade, e apagar remove na hora
assert.equal(ttl.get(id), 365 * 86400);
assert.equal((await pede("DELETE", `/c/${id}`, null, "errado")).status, 403);
assert.equal((await pede("DELETE", `/c/${id}`, null, token)).status, 200);
assert.equal(kv.has(id), false);
assert.equal((await pede("GET", `/c/${id}.ics`)).status, 404);
console.log(`ok (${doDia} eventos em ${amanha} com densidade leve)`);
