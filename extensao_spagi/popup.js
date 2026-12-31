const $ = (id) => document.getElementById(id);
const enviar = (msg) => new Promise((ok) => chrome.runtime.sendMessage(msg, (r) => ok(r || {})));
let estado = {};

// Cor e sigla de cada financeira (pelo nome ou domínio). Sem combinação = azul Spagi.
const MARCAS = [
  { re: /bradesco/i, cor: "#cc092f", sigla: "BR" },
  { re: /\bbv\b|bv\.com/i, cor: "#1c3faa", sigla: "BV" },
  { re: /c6/i, cor: "#1f1f1f", sigla: "C6" },
  { re: /ita[uú]|credline/i, cor: "#ec7000", sigla: "IT" },
  { re: /omni/i, cor: "#e2001a", sigla: "OM" },
  { re: /\bpan\b|bancopan/i, cor: "#00a0df", sigla: "PA" },
  { re: /santander/i, cor: "#ec0000", sigla: "SA" },
  { re: /creditas/i, cor: "#0f9d6b", sigla: "CR" },
  { re: /daycoval|financeiraveiculos/i, cor: "#0b3a74", sigla: "DY" },
  { re: /viacredi|ailos/i, cor: "#00a651", sigla: "VC" },
  { re: /sicredi/i, cor: "#3fa110", sigla: "SI" },
  { re: /safra/i, cor: "#00205b", sigla: "SF" },
];
function marca(p) {
  const alvo = `${p.nome} ${p.dominio}`;
  const m = MARCAS.find((x) => x.re.test(alvo));
  const sigla = m?.sigla || p.nome.replace(/^banco\s+/i, "").replace(/[^A-Za-zÀ-ú0-9 ]/g, "").split(/\s+/).map((w) => w[0]).join("").slice(0, 2).toUpperCase();
  return { cor: m?.cor || "#0d6efd", sigla: sigla || "?" };
}
const favicon = (url) => {
  const u = new URL(chrome.runtime.getURL("/_favicon/"));
  u.searchParams.set("pageUrl", url);
  u.searchParams.set("size", "32");
  return u.toString();
};
// "Banco Bradesco" → "Bradesco", "BRADESCO NOVO" → "Bradesco Novo", "viacredi" → "Viacredi"
const nomeCurto = (n) => {
  const t = n.replace(/^banco\s+/i, "").trim() || n;
  const tudoIgual = t === t.toUpperCase() || t === t.toLowerCase();
  return tudoIgual && t.length > 3 ? t.toLowerCase().replace(/(^|\s)\S/g, (c) => c.toUpperCase()) : t;
};
const abrir = (url) => { chrome.tabs.create({ url }); window.close(); };

// Telas: bloqueio/config ou o app (abas). Sem login no CRM, as abas nem aparecem.
function mostrar(tela) {
  for (const t of ["telaDesconectado", "telaSemLogin", "telaConfig", "app"]) $(t).hidden = t !== tela;
  $("abas").hidden = tela !== "app";
}

function trocarAba(aba) {
  document.querySelectorAll("#abas button").forEach((b) => b.classList.toggle("on", b.dataset.aba === aba));
  for (const a of ["financeiras", "postar", "apagar"]) $("aba-" + a).classList.toggle("oculto", a !== aba);
  $("atualizarLista").hidden = aba !== "financeiras";
  $("meuPin").hidden = aba !== "financeiras";
  localStorage.setItem("abaSpagi", aba);
  if (aba === "financeiras") setTimeout(() => $("busca").focus(), 50);
}
document.querySelectorAll("#abas button").forEach((b) => (b.onclick = () => trocarAba(b.dataset.aba)));

function status(texto, classe = "") {
  $("status").className = "status " + classe;
  $("status").querySelector("em").textContent = texto;
}

function renderGrade() {
  const termo = $("busca").value.trim().toLowerCase();
  const lista = (estado.portais || []).filter((p) => !termo || `${p.nome} ${p.dominio}`.toLowerCase().includes(termo));
  const grade = $("grade");
  grade.innerHTML = "";
  if (!lista.length) {
    grade.innerHTML = `<div class="nada">${estado.portais?.length ? "Nenhuma financeira encontrada." : "Nenhuma financeira cadastrada no CRM."}</div>`;
    return;
  }
  for (const p of lista) {
    const { cor, sigla } = marca(p);
    const b = document.createElement("button");
    b.className = "tile";
    b.title = `Abrir ${p.nome} e entrar com PIN`;
    b.innerHTML = `<span class="selo"></span><span class="info"><b></b><small></small></span><span class="seta">›</span>`;
    const selo = b.querySelector(".selo");
    selo.style.background = cor;
    selo.textContent = sigla;
    const img = document.createElement("img");
    img.alt = "";
    img.src = favicon(p.link);
    // ícone genérico do Chrome (globo) tem 16px de conteúdo; mantém a sigla quando não carregar
    img.onerror = () => img.remove();
    selo.append(img);
    b.querySelector("b").textContent = nomeCurto(p.nome);
    b.querySelector("small").textContent = p.dominio;
    b.onclick = () => abrir(p.link);
    grade.append(b);
  }
}

function render() {
  $("crm").value = estado.crm || "";
  $("conta").textContent = estado.conectado ? `Conectado como ${estado.usuario || "?"}` : "Não conectado";
  if (!estado.conectado) {
    status("Não conectado", "erro");
    $("sub").textContent = "";
    mostrar("telaDesconectado");
    return;
  }
  if (!estado.logado) {
    const offline = estado.travado === "offline";
    status(offline ? "CRM fora do ar" : "Sem login no CRM", "erro");
    $("msgSemLogin").textContent = offline
      ? "Não consegui falar com o Spagi CRM. Confira a internet e tente de novo."
      : "A extensão só libera as financeiras e o Marketplace com você logado no CRM neste navegador.";
    mostrar("telaSemLogin");
    return;
  }
  status(`${estado.usuario || "?"} · ${estado.portais.length} financeira(s)`, "ok");
  $("sub").textContent = estado.usuario ? `Usuário: ${estado.usuario}` : "";
  $("avisoPin").hidden = estado.temPin;
  mostrar("app");
  renderGrade();
  trocarAba(localStorage.getItem("abaSpagi") || "financeiras");
}

async function carregar() { estado = await enviar({ tipo: "estado" }); render(); }

$("entrarCrm").onclick = () => abrir(estado.crm + "/acessos/");
$("jaEntrei").onclick = async () => { status("Conferindo login…"); await carregar(); };
$("busca").oninput = renderGrade;
$("busca").onkeydown = (e) => { // Enter abre a primeira da lista
  if (e.key === "Enter") $("grade").querySelector(".tile")?.click();
};
const conectar = () => abrir(estado.crm + "/acessos/conectar-extensao/");
$("conectar").onclick = conectar;
$("reconectar").onclick = conectar;
$("linkPin").onclick = (e) => { e.preventDefault(); abrir(estado.crm + "/acessos/meu-pin/"); };
$("meuPin").onclick = (e) => { e.preventDefault(); abrir(estado.crm + "/acessos/meu-pin/"); };
$("abrirCrm").onclick = (e) => { e.preventDefault(); abrir(estado.crm + "/acessos/"); };
$("atualizarLista").onclick = async (e) => {
  e.preventDefault();
  status("Atualizando…");
  const r = await enviar({ tipo: "atualizarPortais" });
  if (r.erro) { status(r.erro, "erro"); return; }
  await carregar();
};
$("btnConfig").onclick = () => ($("telaConfig").hidden ? mostrar("telaConfig") : render());
$("voltar").onclick = render;
$("salvarCrm").onclick = async () => {
  const r = await enviar({ tipo: "salvarCrm", crm: $("crm").value });
  if (r.erro) { status(r.erro, "erro"); return; }
  await carregar();
};
$("desconectar").onclick = async () => {
  if (!confirm("Desconectar este navegador do CRM?")) return;
  await enviar({ tipo: "desconectar" });
  await carregar();
};

carregar();
