import { listarVeiculos, extrairVeiculo } from "./estoque.js";
import { INTERVALO_SEGUNDOS, LIMITE_POR_DIA } from "./config.js";
import { exigirLogin } from "./acessos.js";

const URL_FORM = "https://www.facebook.com/marketplace/create/vehicle";
const sl = (ms) => new Promise((r) => setTimeout(r, ms));

// estado salvo: { veiculos: {id: v}, status: {id: {estado, data}}, config: {...}, log: "" }
const ler = async () => {
  const s = await chrome.storage.local.get(["veiculos", "status", "config"]);
  return { veiculos: s.veiculos || {}, status: s.status || {},
    config: { condicao: "Muito bom", sequencial: true, modo: "semi", ...(s.config || {}) } };
};
const log = (msg) => chrome.storage.local.set({ log: msg });

// ---------------------------------------------------------------- estoque
async function atualizarEstoque() {
  log("Lendo lista de veículos do site…");
  const links = await listarVeiculos(log);
  const veiculos = {};
  for (const [i, l] of links.entries()) {
    log(`Lendo ${i + 1}/${links.length}…`);
    try {
      const v = await extrairVeiculo(l);
      veiculos[v.id] = v;
    } catch (e) {
      console.warn("falhou", l, e);
    }
  }
  const { status } = await ler();
  // veículo que saiu do site (vendido) fica marcado
  for (const id of Object.keys(status)) if (!veiculos[id] && status[id].estado !== "vendido")
    status[id] = { ...status[id], estado: "saiu do site" };
  await chrome.storage.local.set({ veiculos, status, atualizado: new Date().toLocaleString("pt-BR") });
  log(`Estoque atualizado: ${Object.keys(veiculos).length} veículos.`);
}

// ---------------------------------------------------------------- fotos -> data URLs
async function fotosBase64(urls) {
  const out = [];
  for (const u of urls) {
    try {
      const b = await (await fetch(u)).blob();
      const buf = new Uint8Array(await b.arrayBuffer());
      let bin = "";
      for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
      out.push(`data:${b.type || "image/jpeg"};base64,${btoa(bin)}`);
    } catch (e) { console.warn("foto falhou", u, e); }
  }
  return out;
}

// ---------------------------------------------------------------- preencher
// Abre `url` numa aba existente (de preferência `tabIdPreferido`) e espera carregar.
// O listener é registrado ANTES de navegar e há limite de tempo: senão, se a página
// carregasse rápido, o evento "complete" passava antes e a extensão travava esperando.
async function abrirEm(url, padraoBusca, tabIdPreferido) {
  let aba = null;
  if (tabIdPreferido) aba = await chrome.tabs.get(tabIdPreferido).catch(() => null);
  if (!aba) aba = (await chrome.tabs.query({ url: padraoBusca }))[0] || null;
  let carregou;
  const pronto = new Promise((res) => (carregou = res));
  let alvoId = aba?.id;
  const f = (id, info) => { if (id === alvoId && info.status === "complete") carregou(); };
  chrome.tabs.onUpdated.addListener(f);
  try {
    if (aba) await chrome.tabs.update(aba.id, { url, active: true });
    else { aba = await chrome.tabs.create({ url, active: true }); alvoId = aba.id; }
    await Promise.race([pronto, sl(25000)]);
  } finally {
    chrome.tabs.onUpdated.removeListener(f);
  }
  await sl(2500);
  return aba;
}

async function abaFormulario() {
  const { ultimaAba } = await chrome.storage.local.get("ultimaAba");
  const aba = await abrirEm(URL_FORM, "https://www.facebook.com/marketplace/*", ultimaAba);
  await chrome.storage.local.set({ ultimaAba: aba.id });
  return aba;
}

async function preencher(id) {
  const { veiculos, status, config } = await ler();
  const v = veiculos[id];
  if (!v) throw new Error("Veículo não encontrado. Atualize o estoque.");
  v.marketplace["Condição do veículo"] = config.condicao;
  log(`Baixando ${v.fotos.length} fotos de ${v.titulo}…`);
  const fotos = await fotosBase64(v.fotos);
  log(`Abrindo o formulário do Marketplace…`);
  const aba = await abaFormulario();
  await chrome.scripting.executeScript({ target: { tabId: aba.id }, files: ["preencher.js"] });
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId: aba.id },
    func: (v, f) => window.__spagiPreencher(v, f),
    args: [v, fotos],
  });
  const falhas = (result || []).filter((r) => r[0] === "✗");
  status[id] = { ...status[id], estado: "preenchido", data: new Date().toLocaleString("pt-BR") };
  await chrome.storage.local.set({ status, atual: id, formAba: { tabId: aba.id, id, audiencia: false } });

  if (config.modo !== "automatico") {
    log(`${v.titulo}: preenchido${falhas.length ? ` (${falhas.length} campo(s) para completar)` : ""}. Revise e clique em Postar.`);
    return;
  }

  // ---------- modo 100% automático
  if (falhas.length) {
    // não posta anúncio incompleto: separa para revisão e segue para o próximo
    status[id] = { estado: "revisar", data: new Date().toLocaleString("pt-BR"),
      motivo: falhas.map((f) => f[1]).join(", ") };
    await chrome.storage.local.set({ status, formAba: null });
    log(`⚠️ ${v.titulo}: ${falhas.length} campo(s) com problema (${status[id].motivo}). Separado para revisão.`);
    return agendarProximo(`⚠️ ${v.titulo} separado para revisão.`);
  }
  if (await limiteAtingido()) {
    log(`⏸️ Limite de ${LIMITE_POR_DIA} anúncios hoje atingido. ${v.titulo} ficou preenchido: poste à mão ou continue amanhã.`);
    return;
  }
  log(`🤖 ${v.titulo}: postando automaticamente…`);
  await chrome.storage.local.set({ formAba: null }); // quem confirma aqui é o próprio fluxo automático
  let r;
  try {
    [{ result: r }] = await chrome.scripting.executeScript({
      target: { tabId: aba.id }, func: () => window.__spagiPostarAuto() });
  } catch (e) {
    // a página pode ter recarregado ao postar: confere pela URL
    const t = await chrome.tabs.get(aba.id).catch(() => null);
    r = t && !t.url.includes("/marketplace/create") ? { ok: true } : { ok: false, erro: e.message };
  }
  if (r?.ok) return marcarPublicado(id);
  status[id] = { estado: "revisar", data: new Date().toLocaleString("pt-BR"), motivo: r?.erro };
  await chrome.storage.local.set({ status, formAba: null });
  // falha no Facebook: PARA tudo (pode ser bloqueio/limite do próprio Facebook)
  chrome.alarms.clear("proximo");
  log(`✗ Parei o modo automático em ${v.titulo}: ${r?.erro}`);
}

// limite diário de postagens (conta as publicações de hoje)
async function limiteAtingido() {
  const { hoje } = await chrome.storage.local.get("hoje");
  const dia = new Date().toLocaleDateString("pt-BR");
  return hoje?.dia === dia && hoje.n >= LIMITE_POR_DIA;
}
async function contarPostagem() {
  const { hoje } = await chrome.storage.local.get("hoje");
  const dia = new Date().toLocaleDateString("pt-BR");
  await chrome.storage.local.set({ hoje: { dia, n: (hoje?.dia === dia ? hoje.n : 0) + 1 } });
}

async function agendarProximo(prefixo) {
  const { veiculos, status, config } = await ler();
  const resta = Object.values(veiculos).filter((v) => v.fotos.length &&
    !["publicado", "pulado", "revisar"].includes(status[v.id]?.estado)).length;
  if ((config.sequencial || config.modo === "automatico") && resta) {
    // no automático o intervalo varia um pouco (ritmo humano)
    const seg = config.modo === "automatico" ? INTERVALO_SEGUNDOS + Math.round(Math.random() * 60) : INTERVALO_SEGUNDOS;
    log(`${prefixo} Próximo em ${seg}s (${resta} restantes)…`);
    chrome.action.setBadgeBackgroundColor({ color: "#1a7f37" });
    chrome.action.setBadgeText({ text: "⏳" });
    chrome.alarms.create("proximo", { delayInMinutes: seg / 60 });
  } else {
    log(`${prefixo}` + (resta ? ` ${resta} restantes — clique em ▶ Preencher próximo.` : " Fila concluída! 🎉"));
  }
}

function proximoPendente(veiculos, status) {
  return Object.values(veiculos)
    .filter((v) => v.fotos.length && !["publicado", "pulado", "revisar"].includes(status[v.id]?.estado))
    .sort((a, b) => a.titulo.localeCompare(b.titulo))[0];
}

async function preencherProximo() {
  const { veiculos, status } = await ler();
  const v = proximoPendente(veiculos, status);
  if (!v) { log("Nenhum veículo pendente. 🎉"); return; }
  await preencher(v.id);
}

// ---------------------------------------------------------------- apagar anúncios do Facebook
const URL_VENDAS = "https://www.facebook.com/marketplace/you/selling";
const norm = (s) => String(s).normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase()
  .replace(/[^a-z0-9]+/g, " ").trim();
// O Facebook monta o título como "Ano Fabricante Modelo"
const tituloFB = (v) => norm(`${v.anoModelo} ${v.marketplace.Fabricante} ${v.marketplace.Modelo}`);

async function abaVendas() {
  const aba = await abrirEm(URL_VENDAS, "https://www.facebook.com/marketplace/you/selling*");
  await chrome.scripting.executeScript({ target: { tabId: aba.id }, files: ["apagar.js"] });
  return aba;
}

async function listarFB() {
  log("Lendo seus classificados no Facebook…");
  const aba = await abaVendas();
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId: aba.id }, func: () => window.__spagiListar() });
  const { veiculos, status } = await ler();
  const lista = Object.values(veiculos);
  // 1º título exato; senão ano + marca + modelo base (o site às vezes muda a versão, ex. "Elegance" → "Elite")
  const palavra = (txt, p) => p && new RegExp(`(^| )${p}( |$)`).test(txt);
  const casar = (titulo) => {
    const t = norm(titulo);
    return lista.find((v) => tituloFB(v) === t) ||
      lista.find((v) => t.startsWith(`${v.anoModelo} `) && palavra(t, norm(v.marca)) && palavra(t, norm(v.modelo)));
  };
  const anuncios = (result || []).map((a, i) => {
    const v = casar(a.titulo);
    return { ...a, chave: `${i}|${a.titulo}`, idVeiculo: v?.id || null,
      noEstoque: !!v && status[v.id]?.estado !== "saiu do site" };
  });
  // sincroniza: veículo do estoque que já tem anúncio ativo no Facebook conta como publicado
  // (evita postar de novo, por exemplo depois de reinstalar a extensão)
  let sincronizados = 0;
  for (const a of anuncios) {
    if (a.idVeiculo && a.noEstoque && !/vendido/i.test(a.status) && !status[a.idVeiculo]) {
      status[a.idVeiculo] = { estado: "publicado", data: a.data || new Date().toLocaleString("pt-BR"), motivo: "já estava no Facebook" };
      sincronizados++;
    }
  }
  await chrome.storage.local.set({ anunciosFB: anuncios, apagando: null, status });
  log(`${anuncios.length} classificados no Facebook.` + (sincronizados ? ` ${sincronizados} veículo(s) marcados como publicados.` : ""));
}

async function apagarFB(titulos, teste) {
  await chrome.storage.local.set({ pararApagar: false });
  const aba = await abaVendas();
  const resultado = [];
  for (const [i, titulo] of titulos.entries()) {
    if ((await chrome.storage.local.get("pararApagar")).pararApagar) { log("Exclusão interrompida."); break; }
    log(`${teste ? "Testando" : "Excluindo"} ${i + 1}/${titulos.length}: ${titulo}`);
    await chrome.storage.local.set({ apagando: { atual: i + 1, total: titulos.length, titulo } });
    let r;
    try {
      [{ result: r }] = await chrome.scripting.executeScript({
        target: { tabId: aba.id }, func: (t, s) => window.__spagiApagar(t, s), args: [titulo, teste] });
    } catch (e) { r = { ok: false, erro: e.message }; }
    resultado.push({ titulo, ...r });
    if (teste) {
      log(r.ok ? `✅ Teste OK: a confirmação tem os botões ${r.botoes.join(" / ")}. Nada foi excluído.`
        : `✗ Teste falhou: ${r.erro}${r.botoes ? " (botões: " + r.botoes.join(" / ") + ")" : ""}`);
      break;
    }
    if (!r.ok) { log(`✗ Parei em "${titulo}": ${r.erro}`); break; }
    // anúncio apagado de veículo que ainda está no site → volta para a fila de postagem
    const { anunciosFB = [], status, veiculos } = { ...(await chrome.storage.local.get("anunciosFB")), ...(await ler()) };
    const idx = anunciosFB.findIndex((a) => a.titulo === titulo);
    if (idx >= 0) {
      const idV = anunciosFB[idx].idVeiculo;
      if (idV && veiculos[idV] && status[idV]?.estado === "publicado") delete status[idV];
      anunciosFB.splice(idx, 1);
      await chrome.storage.local.set({ anunciosFB, status });
    }
    if (i < titulos.length - 1) await sl(4000 + Math.random() * 4000); // ritmo humano
  }
  const ok = resultado.filter((r) => r.ok && !r.teste).length;
  if (!teste) log(`Exclusão concluída: ${ok} de ${titulos.length} excluídos.` +
    (ok < titulos.length ? " Veja o motivo acima." : ""));
  await chrome.storage.local.set({ apagando: null });
}

// ---------------------------------------------------------------- renovar anúncios do Facebook
// Renova todos os classificados ativos (não vendidos), um a um, em ritmo humano.
// Anúncios ainda não elegíveis (o Facebook não mostra "Renovar") são só contados, sem erro.
async function renovarTodosFB(origem = "manual") {
  const { renovando } = await chrome.storage.local.get("renovando");
  if (renovando && Date.now() - (renovando.inicio || 0) < 60 * 60 * 1000) { log("Já estou renovando os anúncios."); return; }
  await chrome.storage.local.set({ pararApagar: false, renovando: { inicio: Date.now(), atual: 0, total: 0 } });
  try {
    log(origem === "auto" ? "🔄 Renovação automática: lendo seus classificados…" : "🔄 Lendo seus classificados para renovar…");
    const aba = await abaVendas();
    const [{ result: lista }] = await chrome.scripting.executeScript({
      target: { tabId: aba.id }, func: () => window.__spagiListar() });
    const ativos = (lista || []).filter((a) => !/vendido|pendente|esgotado|inativo|expirad/i.test(a.status));
    const vistos = {};
    let ok = 0, indisp = 0, falhas = 0;
    for (const [i, a] of ativos.entries()) {
      if ((await chrome.storage.local.get("pararApagar")).pararApagar) { log("Renovação interrompida."); break; }
      const indice = vistos[a.titulo] = (vistos[a.titulo] ?? -1) + 1;
      await chrome.storage.local.set({ renovando: { inicio: Date.now(), atual: i + 1, total: ativos.length, titulo: a.titulo } });
      log(`🔄 Renovando ${i + 1}/${ativos.length}: ${a.titulo}`);
      let r;
      try {
        [{ result: r }] = await chrome.scripting.executeScript({
          target: { tabId: aba.id }, func: (t, n) => window.__spagiRenovar(t, n), args: [a.titulo, indice] });
      } catch (e) { r = { ok: false, erro: e.message }; }
      if (r?.ok) ok++;
      else if (r?.indisponivel) indisp++;
      else { falhas++; log(`✗ ${a.titulo}: ${r?.erro || "erro desconhecido"}`); if (falhas >= 3) { log("Muitas falhas seguidas, parei."); break; } }
      if (r?.ok && i < ativos.length - 1) await sl(5000 + Math.random() * 5000); // ritmo humano
      else await sl(1200);
    }
    const quando = new Date().toLocaleString("pt-BR");
    await chrome.storage.local.set({ ultimaRenovacao: { quando, ok, indisp, falhas } });
    log(`✅ Renovação concluída (${quando}): ${ok} renovado(s), ${indisp} ainda sem renovação liberada` +
      (falhas ? `, ${falhas} com erro.` : "."));
  } finally {
    await chrome.storage.local.set({ renovando: null });
  }
}

async function agendarRenovacao(ativo, horas) {
  await chrome.alarms.clear("renovar");
  if (ativo) {
    const h = Math.max(6, Number(horas) || 24);
    chrome.alarms.create("renovar", { delayInMinutes: 1, periodInMinutes: h * 60 });
  }
  await chrome.storage.local.set({ renovarAuto: { ativo: !!ativo, horas: Math.max(6, Number(horas) || 24) } });
}

// ---------------------------------------------------------------- mensagens
const TIPOS_MKT = new Set(["lerEstoque", "preencher", "proximo", "listarFB", "apagarFB", "pararApagar", "renovarTodos",
  "renovarAuto", "marcar", "cliquePostar", "publicado", "parar"]);
// ações que mexem no Facebook só com login ativo no Spagi CRM
const EXIGEM_LOGIN = new Set(["lerEstoque", "preencher", "proximo", "listarFB", "apagarFB", "renovarTodos", "renovarAuto"]);

chrome.runtime.onMessage.addListener((msg, _sender, responder) => {
  if (!TIPOS_MKT.has(msg?.tipo)) return false; // mensagens das Financeiras são tratadas em acessos.js
  (async () => {
    try {
      if (EXIGEM_LOGIN.has(msg.tipo) && !(msg.tipo === "renovarAuto" && !msg.ativo)) await exigirLogin();
      if (msg.tipo === "lerEstoque") await atualizarEstoque();
      else if (msg.tipo === "preencher") await preencher(msg.id);
      else if (msg.tipo === "proximo") await preencherProximo();
      else if (msg.tipo === "listarFB") await listarFB();
      else if (msg.tipo === "apagarFB") apagarFB(msg.titulos, !!msg.teste).catch((e) => log("Erro: " + e.message));
      else if (msg.tipo === "pararApagar") await chrome.storage.local.set({ pararApagar: true });
      else if (msg.tipo === "renovarTodos") renovarTodosFB("manual").catch((e) => log("Erro: " + e.message));
      else if (msg.tipo === "renovarAuto") await agendarRenovacao(msg.ativo, msg.horas);
      else if (msg.tipo === "marcar") {
        const { status } = await ler();
        status[msg.id] = { estado: msg.estado, data: new Date().toLocaleString("pt-BR") };
        await chrome.storage.local.set({ status });
      } else if (msg.tipo === "cliquePostar" || msg.tipo === "publicado") {
        await marcarPublicado(msg.id);
      } else if (msg.tipo === "parar") {
        chrome.alarms.clear("proximo");
        log("Modo sequencial pausado.");
      }
      responder({ ok: true });
    } catch (e) {
      log("Erro: " + e.message);
      responder({ ok: false, erro: e.message });
    }
  })();
  return true;
});

const marcando = new Set(); // evita marcar 2x (clique + URL ao mesmo tempo)
async function marcarPublicado(id) {
  if (marcando.has(id)) return;
  marcando.add(id);
  try {
    const { veiculos, status } = await ler();
    if (status[id]?.estado === "publicado") return;
    status[id] = { estado: "publicado", data: new Date().toLocaleString("pt-BR") };
    await chrome.storage.local.set({ status, formAba: null });
    await contarPostagem();
    await agendarProximo(`✅ Publicado: ${veiculos[id]?.titulo || id}.`);
  } finally {
    marcando.delete(id);
  }
}

// Plano B: se o clique não for capturado, confirma pela URL.
// Fluxo do Facebook: /create/vehicle → ?step=audience (botão Postar) → sai de /marketplace/create.
chrome.tabs.onUpdated.addListener(async (tabId, info) => {
  if (!info.url) return;
  const { formAba } = await chrome.storage.local.get("formAba");
  if (!formAba || formAba.tabId !== tabId) return;
  if (info.url.includes("/marketplace/create/") && info.url.includes("step=audience")) {
    await chrome.storage.local.set({ formAba: { ...formAba, audiencia: true } });
  } else if (!info.url.includes("/marketplace/create/") && formAba.audiencia) {
    await marcarPublicado(formAba.id);
  }
});

chrome.tabs.onRemoved.addListener(async (tabId) => {
  const { formAba } = await chrome.storage.local.get("formAba");
  if (formAba?.tabId === tabId) await chrome.storage.local.set({ formAba: null });
});

chrome.alarms.onAlarm.addListener(async (a) => {
  if (a.name === "renovar" || a.name === "renovarAdiado") {
    // não disputa o Facebook com uma postagem em andamento: adia 15 min
    const { formAba } = await chrome.storage.local.get("formAba");
    if (formAba) { chrome.alarms.create("renovarAdiado", { delayInMinutes: 15 }); return; }
    try { await exigirLogin(); }
    catch (e) { log("Renovação automática pulada: " + e.message); return; }
    renovarTodosFB("auto").catch((e) => log("Erro na renovação: " + e.message));
    return;
  }
  if (a.name !== "proximo") return;
  chrome.action.setBadgeText({ text: "" });
  try { await exigirLogin(); }
  catch (e) { log("Postagem automática pausada: " + e.message); return; }
  const { config } = await ler();
  if (config.sequencial) preencherProximo().catch((e) => log("Erro: " + e.message));
});
