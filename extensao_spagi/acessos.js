// Spagi — parte "Financeiras" (login nos portais com PIN) e trava de login do CRM usada pela extensão toda.
// Guarda a URL do CRM + token (chrome.storage.local) e a lista de portais (sem senhas).
// Só funciona com o usuário LOGADO no CRM neste navegador: toda chamada leva o cookie de sessão
// e o servidor recusa (motivo "sem_sessao") se não houver login do mesmo usuário.
// A senha só vem do CRM quando o usuário digita o PIN, e fica no máximo 90 s em
// chrome.storage.session (memória, inacessível às páginas) para terminar logins em 2 etapas.

const CRM_PADRAO = "https://leads-spagi.spagisistemas.com.br";
const VALIDADE_PENDENTE_MS = 90 * 1000;

async function ler() {
  const d = await chrome.storage.local.get(["crm", "token", "usuario", "portais", "listaEm", "temPin"]);
  return { crm: d.crm || CRM_PADRAO, token: d.token || "", usuario: d.usuario || "", portais: d.portais || [],
           listaEm: d.listaEm || 0, temPin: !!d.temPin };
}

function hostConfere(url, dominio) {
  let host = "";
  try { host = new URL(url).hostname.toLowerCase(); } catch (e) { return false; }
  return !!dominio && (host === dominio || host.endsWith("." + dominio));
}

async function api(caminho, opcoes = {}) {
  const st = await ler();
  if (!st.token) throw new Error("Extensão não conectada ao CRM. Abra o ícone da extensão e clique em Conectar.");
  let resp;
  try {
    resp = await fetch(st.crm + caminho, {
      ...opcoes,
      headers: { "Authorization": "Bearer " + st.token, "Content-Type": "application/json", ...(opcoes.headers || {}) },
      credentials: "include", // cookie de sessão do CRM: sem login, o servidor trava
      cache: "no-store",
    });
  } catch (e) {
    throw new Error("Não consegui falar com o CRM (" + st.crm + ").");
  }
  let dados = {};
  try { dados = await resp.json(); } catch (e) { /* resposta sem JSON */ }
  if (resp.status === 401) {
    await chrome.storage.local.set({ token: "" });
    throw Object.assign(new Error("Token do CRM inválido ou revogado. Conecte a extensão de novo."), { motivo: "token" });
  }
  if (!resp.ok) throw Object.assign(new Error(dados.error || ("Erro " + resp.status + " no CRM.")), { motivo: dados.motivo || "" });
  return dados;
}

async function atualizarPortais() {
  try {
    const d = await api("/acessos/api/portais/");
    await chrome.storage.local.set({ portais: d.portais, usuario: d.usuario, temPin: d.tem_pin, listaEm: Date.now(), logado: true });
    return d;
  } catch (e) {
    if (e.motivo === "sem_sessao") await chrome.storage.local.set({ logado: false });
    throw e;
  }
}

// Confere o login no CRM a cada uso (e atualiza a lista). Devolve { portais, travado }.
export async function conferirLogin() {
  const st = await ler();
  try {
    return { portais: (await atualizarPortais()).portais, travado: null };
  } catch (e) {
    return { portais: st.portais, travado: e.motivo === "sem_sessao" ? "sem_sessao" : (e.motivo === "token" ? "token" : "offline"), erro: e.message };
  }
}

// Usado pela parte do Marketplace: lança erro se a extensão não estiver liberada pelo login do CRM.
export async function exigirLogin() {
  const st = await ler();
  if (!st.token) throw new Error("Extensão não conectada ao Spagi CRM. Abra o ícone e clique em Conectar.");
  const { travado, erro } = await conferirLogin();
  if (travado === "sem_sessao") throw new Error("Entre no Spagi CRM neste navegador para usar a extensão.");
  if (travado) throw new Error(erro || "Não consegui falar com o Spagi CRM.");
}

function acharPortal(portais, url) {
  // o domínio mais específico vence (ex.: wwwsn.bradescofinanciamentos.com.br antes de bradescofinanciamentos.com.br)
  const achados = (portais || []).filter((p) => hostConfere(url, p.dominio)).sort((a, b) => b.dominio.length - a.dominio.length);
  return achados[0] || null;
}

// ------------------------------------------------ simulações de CPF (relatório gerencial no CRM)
// Só o token é usado (identifica o vendedor): registra mesmo sem login no CRM.
// Sem internet / CRM fora do ar: guarda numa fila e reenvia depois.
async function enviarSimulacao(item) {
  const { filaSimulacoes = [] } = await chrome.storage.local.get("filaSimulacoes");
  const fila = [...filaSimulacoes, item].slice(-200);
  const restantes = [];
  for (const it of fila) {
    try {
      await api("/acessos/api/simulacoes/", { method: "POST", body: JSON.stringify(it) });
    } catch (e) {
      // 400 = CPF inválido ou página que não é financeira: descarta. Outros erros: tenta de novo depois.
      if (!/inválido|não é de uma financeira/i.test(e.message)) restantes.push(it);
    }
  }
  await chrome.storage.local.set({ filaSimulacoes: restantes });
}

const chavePendente = (tabId) => "pendente_" + tabId;

async function lerPendente(tabId, url) {
  const k = chavePendente(tabId);
  const p = (await chrome.storage.session.get(k))[k];
  if (!p) return null;
  if (Date.now() > p.ate || !hostConfere(url, p.dominio)) {
    if (Date.now() > p.ate) await chrome.storage.session.remove(k);
    return null;
  }
  return p;
}

chrome.tabs?.onRemoved?.addListener((tabId) => chrome.storage.session.remove(chavePendente(tabId)));

const TIPOS_ACESSOS = new Set(["estado", "abrirCrm", "salvarCrm", "atualizarPortais", "desconectar", "conectar",
  "portalDaPagina", "login", "concluido", "ehPortal", "simulacao"]);

chrome.runtime.onMessage.addListener((msg, sender, responder) => {
  if (!TIPOS_ACESSOS.has(msg?.tipo)) return false; // mensagens do Marketplace são tratadas em marketplace.js
  (async () => {
    const tabId = sender.tab?.id;
    const url = sender.url || sender.tab?.url || "";
    switch (msg.tipo) {
      case "estado": {
        let st = await ler();
        let travado = null, erro = "";
        if (st.token) ({ travado, erro } = await conferirLogin());
        st = await ler();
        return { crm: st.crm, conectado: !!st.token, logado: !!st.token && !travado, travado, erro,
                 usuario: st.usuario, temPin: st.temPin, portais: st.portais };
      }
      case "abrirCrm": {
        const st = await ler();
        await chrome.tabs.create({ url: st.crm + "/acessos/" });
        return { ok: true };
      }
      case "salvarCrm": {
        const crm = String(msg.crm || "").trim().replace(/\/+$/, "");
        if (!/^https:\/\/[^/]+$|^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(crm)) throw new Error("URL do CRM inválida (use https://dominio, sem caminho).");
        const st = await ler();
        if (crm !== st.crm) await chrome.storage.local.set({ crm, token: "", usuario: "", portais: [], listaEm: 0 });
        return { ok: true };
      }
      case "atualizarPortais":
        return await atualizarPortais();
      case "desconectar":
        await chrome.storage.local.set({ token: "", usuario: "", portais: [], listaEm: 0, temPin: false });
        return { ok: true };
      case "conectar": {
        // Só aceita o token vindo da página do PRÓPRIO CRM configurado.
        const st = await ler();
        if (!url.startsWith(st.crm + "/acessos/conectar-extensao")) throw new Error("Origem não autorizada.");
        if (!msg.token) throw new Error("Token vazio.");
        await chrome.storage.local.set({ token: msg.token, usuario: msg.usuario || "", listaEm: 0 });
        const d = await atualizarPortais();
        return { ok: true, portais: d.portais.length };
      }
      case "portalDaPagina": {
        const st = await ler();
        // sem token: só age se a página for de um portal já conhecido (para avisar que precisa conectar)
        if (!st.token) {
          const p = acharPortal(st.portais, url);
          return p ? { portal: p, travado: "token" } : { portal: null };
        }
        // 1º pela lista em cache (sem chamar o CRM em todo site que você abre);
        // só confere o login quando a página é de uma financeira cadastrada.
        let portal = acharPortal(st.portais, url);
        if (!portal && Date.now() - st.listaEm < 30 * 60 * 1000) return { portal: null };
        const { portais, travado } = await conferirLogin();
        portal = acharPortal(portais, url);
        if (!portal) return { portal: null };
        if (travado) return { portal, travado };
        const pendente = tabId != null ? await lerPendente(tabId, url) : null;
        return { portal, pendente: pendente && pendente.id === portal.id ? pendente : null };
      }
      case "login": {
        const portal = acharPortal((await ler()).portais, url);
        if (!portal || portal.id !== msg.id) throw new Error("Esta página não é do portal cadastrado.");
        const d = await api(`/acessos/api/portais/${portal.id}/login/`, {
          method: "POST",
          body: JSON.stringify({ pin: String(msg.pin || ""), pagina: url.split("?")[0].split("#")[0] }),
        });
        const pendente = { id: portal.id, dominio: portal.dominio, ate: Date.now() + VALIDADE_PENDENTE_MS, ...d };
        if (tabId != null) await chrome.storage.session.set({ [chavePendente(tabId)]: pendente });
        return { pendente };
      }
      case "ehPortal": {
        const st = await ler();
        return { portal: st.token ? acharPortal(st.portais, url) : null };
      }
      case "simulacao": {
        const st = await ler();
        if (!st.token || !acharPortal(st.portais, url)) return { ok: false };
        await enviarSimulacao({ cpf: String(msg.cpf || "").replace(/\D/g, ""), pagina: url.split("?")[0].split("#")[0] });
        return { ok: true };
      }
      case "concluido":
        if (tabId != null) await chrome.storage.session.remove(chavePendente(tabId));
        return { ok: true };
    }
  })().then(
    (r) => responder(r),
    (e) => responder({ erro: e.message || String(e), motivo: e.motivo || "" })
  );
  return true;
});
