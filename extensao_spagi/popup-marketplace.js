const $ = (s) => document.querySelector(s);
const LIMITE = 15; // mantenha igual a LIMITE_POR_DIA em config.js
const enviar = (msg) => chrome.runtime.sendMessage(msg);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const preco = (v) => (v ? "R$ " + Number(v).toLocaleString("pt-BR") : "Consulte");

async function render() {
  const s = await chrome.storage.local.get(["veiculos", "status", "config", "log", "atualizado"]);
  const veiculos = Object.values(s.veiculos || {}).sort((a, b) => a.titulo.localeCompare(b.titulo));
  const status = s.status || {};
  const config = { condicao: "Muito bom", sequencial: true, modo: "semi", ...(s.config || {}) };
  $("#sequencial").checked = config.sequencial;
  document.querySelector(`input[name="modo"][value="${config.modo}"]`).checked = true;
  const auto = config.modo === "automatico";
  $("#avisoAuto").classList.toggle("oculto", !auto);
  $("#sequencial").closest("label").classList.toggle("oculto", auto); // no automático é sempre sequencial
  const { hoje } = await chrome.storage.local.get("hoje");
  $("#hoje").textContent = hoje?.dia === new Date().toLocaleDateString("pt-BR") ? hoje.n : 0;
  $("#limite").textContent = LIMITE;
  $("#condicao").value = config.condicao;
  $("#log").textContent = s.log || (veiculos.length ? `Estoque lido em ${s.atualizado}` : "Clique em “Ler estoque do site” para começar.");

  const filtro = document.querySelector('input[name="f"]:checked').value;
  const pub = veiculos.filter((v) => status[v.id]?.estado === "publicado").length;
  $("#contagem").textContent = `${pub}/${veiculos.length} publicados`;
  const lista = veiculos.filter((v) => filtro === "todos" || !["publicado", "pulado"].includes(status[v.id]?.estado));

  $("#lista").innerHTML = lista.map((v) => {
    const st = status[v.id]?.estado || (v.fotos.length ? "pendente" : "sem fotos");
    return `<div class="v">
      <img src="${esc(v.fotos[0] || "")}" alt="">
      <div><div class="t">${esc(v.titulo)}</div>
        <div class="s">${preco(v.preco)} · ${v.fotos.length} fotos · <span class="${esc(st)}">${esc(st)}</span>
        ${status[v.id]?.motivo ? " (" + esc(status[v.id].motivo) + ")" : ""}
        ${status[v.id]?.data ? " · " + esc(status[v.id].data) : ""}</div></div>
      <div class="acoes">
        <button data-a="preencher" data-id="${v.id}" ${v.fotos.length ? "" : "disabled"}>Preencher</button>
        <button data-a="copiar" data-id="${v.id}">Copiar texto</button>
        ${st === "publicado"
          ? `<button data-a="pendente" data-id="${v.id}">Desmarcar</button>`
          : `<button data-a="publicado" data-id="${v.id}">✓ Publicado</button>
             <button data-a="pulado" data-id="${v.id}">Pular</button>`}
      </div></div>`;
  }).join("") || `<div class="v" style="display:block;color:var(--mudo)">Nada aqui.</div>`;
}

$("#atualizar").onclick = () => { $("#log").textContent = "Lendo estoque…"; enviar({ tipo: "lerEstoque" }); };
$("#proximo").onclick = () => enviar({ tipo: "proximo" });
$("#sequencial").onchange = async (e) => {
  const { config } = await chrome.storage.local.get("config");
  await chrome.storage.local.set({ config: { ...(config || {}), sequencial: e.target.checked } });
  if (!e.target.checked) enviar({ tipo: "parar" });
};
document.querySelectorAll('input[name="modo"]').forEach((r) => (r.onchange = async (e) => {
  const novo = e.target.value;
  if (novo === "automatico" && !confirm("Modo 100% automático: a extensão vai clicar em Postar sozinha em cada anúncio.\n\n" +
    "O Facebook pode limitar ou bloquear contas que postam por automação. Continuar?")) { render(); return; }
  const { config } = await chrome.storage.local.get("config");
  await chrome.storage.local.set({ config: { ...(config || {}), modo: novo } });
  if (novo !== "automatico") enviar({ tipo: "parar" });
}));
$("#pararAuto").onclick = async () => {
  const { config } = await chrome.storage.local.get("config");
  await chrome.storage.local.set({ config: { ...(config || {}), modo: "semi" } });
  enviar({ tipo: "parar" });
};
$("#condicao").onchange = async (e) => {
  const { config } = await chrome.storage.local.get("config");
  await chrome.storage.local.set({ config: { ...(config || {}), condicao: e.target.value } });
};
document.querySelectorAll('input[name="f"]').forEach((r) => (r.onchange = render));

$("#lista").onclick = async (e) => {
  const b = e.target.closest("button[data-a]");
  if (!b) return;
  const { a, id } = b.dataset;
  if (a === "preencher") enviar({ tipo: "preencher", id });
  else if (a === "copiar") {
    const { veiculos } = await chrome.storage.local.get("veiculos");
    await navigator.clipboard.writeText(`${veiculos[id].titulo}\n\n${veiculos[id].anuncio}`);
    b.textContent = "Copiado ✓";
  } else enviar({ tipo: "marcar", id, estado: a });
};

chrome.storage.onChanged.addListener(render);
render();

// ---------------------------------------------------------------- aba Meus anúncios
// (troca de abas fica em popup.js)

const marcados = new Set();
async function renderFB() {
  const { anunciosFB = [], apagando, renovando, log } = await chrome.storage.local.get(["anunciosFB", "apagando", "renovando", "log"]);
  $("#logFB").textContent = log || "Clique em “Ler meus classificados”.";
  $("#pararFB").classList.toggle("oculto", !apagando && !renovando);
  for (const k of [...marcados]) if (!anunciosFB.some((a) => a.chave === k)) marcados.delete(k);
  $("#apagarFB").disabled = !marcados.size || !!apagando;
  $("#apagarFB").textContent = `Excluir selecionados (${marcados.size})`;
  $("#listaFB").innerHTML = anunciosFB.map((a) => `<label class="fb">
      <input type="checkbox" data-k="${esc(a.chave)}" ${marcados.has(a.chave) ? "checked" : ""}>
      <div><div class="t">${esc(a.titulo)}</div>
      <div class="s">${a.preco ? preco(a.preco) : "Grátis"} · ${esc(a.status)} · ${esc(a.data)}
        ${a.noEstoque ? '<span class="tag">no estoque</span>' : '<span class="tag">fora do estoque</span>'}</div></div>
    </label>`).join("") || `<div class="fb" style="display:block;color:var(--mudo)">Nenhum classificado lido ainda.</div>`;
}

$("#listaFB").onchange = (e) => {
  const k = e.target.dataset.k;
  if (!k) return;
  e.target.checked ? marcados.add(k) : marcados.delete(k);
  renderFB();
};
document.querySelectorAll("[data-sel]").forEach((a) => (a.onclick = async (e) => {
  e.preventDefault();
  const { anunciosFB = [] } = await chrome.storage.local.get("anunciosFB");
  marcados.clear();
  for (const x of anunciosFB) {
    const s = a.dataset.sel;
    if (s === "todos" || (s === "vendido" && /vendido/i.test(x.status)) || (s === "fora" && !x.noEstoque)) marcados.add(x.chave);
  }
  renderFB();
}));

const titulosMarcados = async () => {
  const { anunciosFB = [] } = await chrome.storage.local.get("anunciosFB");
  return anunciosFB.filter((a) => marcados.has(a.chave)).map((a) => a.titulo);
};
$("#carregarFB").onclick = () => { $("#logFB").textContent = "Lendo…"; enviar({ tipo: "listarFB" }); };
$("#testarFB").onclick = async () => {
  const t = (await titulosMarcados())[0];
  if (!t) { $("#logFB").textContent = "Marque um anúncio para testar."; return; }
  enviar({ tipo: "apagarFB", titulos: [t], teste: true });
};
$("#apagarFB").onclick = async () => {
  const titulos = await titulosMarcados();
  const lista = titulos.slice(0, 15).map((t) => "• " + t).join("\n") + (titulos.length > 15 ? `\n… e mais ${titulos.length - 15}` : "");
  if (!confirm(`Excluir ${titulos.length} anúncio(s) do Facebook, um por um?\n\n${lista}\n\nIsso NÃO pode ser desfeito.`)) return;
  marcados.clear();
  enviar({ tipo: "apagarFB", titulos });
};
$("#pararFB").onclick = () => enviar({ tipo: "pararApagar" });

// ---------------------------------------------------------------- renovar
async function renderRenovar() {
  const { renovarAuto = { ativo: false, horas: 24 }, renovando, ultimaRenovacao } =
    await chrome.storage.local.get(["renovarAuto", "renovando", "ultimaRenovacao"]);
  $("#renovarAuto").checked = !!renovarAuto.ativo;
  $("#renovarHoras").value = String(renovarAuto.horas || 24);
  $("#renovarTodos").disabled = !!renovando;
  if (renovando) $("#pararFB").classList.remove("oculto");
  let info = renovando ? `Renovando ${renovando.atual || 0}/${renovando.total || "?"}…` : "";
  if (!renovando && ultimaRenovacao) info = `Última renovação: ${ultimaRenovacao.quando} — ${ultimaRenovacao.ok} renovado(s), ${ultimaRenovacao.indisp} ainda não liberado(s).`;
  if (renovarAuto.ativo) info += ` Automático ligado (a cada ${renovarAuto.horas} h, com o Chrome aberto).`;
  $("#infoRenovar").textContent = info;
}
$("#renovarTodos").onclick = () => {
  if (!confirm("Renovar agora todos os anúncios ativos?\n\nA extensão abre “Meus classificados” e clica em Renovar em cada um que o Facebook liberar.")) return;
  enviar({ tipo: "renovarTodos" });
};
const salvarRenovar = () => enviar({ tipo: "renovarAuto", ativo: $("#renovarAuto").checked, horas: +$("#renovarHoras").value });
$("#renovarAuto").onchange = salvarRenovar;
$("#renovarHoras").onchange = () => { if ($("#renovarAuto").checked) salvarRenovar(); };
chrome.storage.onChanged.addListener(renderRenovar);
renderRenovar();

chrome.storage.onChanged.addListener(renderFB);
renderFB();
