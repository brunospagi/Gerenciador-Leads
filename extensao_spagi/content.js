// Spagi — roda nas páginas. Só age em: (1) página "Conectar extensão" do CRM e
// (2) portais cadastrados no CRM. Em qualquer outro site não faz nada.
(() => {
  if (window.__spagiAcessos) return;
  window.__spagiAcessos = true;

  const enviar = (msg) => new Promise((ok) => {
    try { chrome.runtime.sendMessage(msg, (r) => ok(r || { erro: chrome.runtime.lastError?.message || "sem resposta" })); }
    catch (e) { ok({ erro: String(e) }); }
  });

  // ------------------------------------------------------------ simulações de CPF
  // Em qualquer quadro de uma página de financeira cadastrada: quando um CPF válido é digitado
  // num campo, avisa o CRM (vendedor + financeira + CPF) para o relatório gerencial.
  // Campos de senha são ignorados; o CPF usado como login do portal é descartado pelo CRM.
  function cpfValido(c) {
    if (!/^\d{11}$/.test(c) || /^(\d)\1{10}$/.test(c)) return false;
    for (const n of [9, 10]) {
      let soma = 0;
      for (let i = 0; i < n; i++) soma += +c[i] * (n + 1 - i);
      if (((soma * 10) % 11) % 10 !== +c[n]) return false;
    }
    return true;
  }
  async function monitorarSimulacoes() {
    const r = await enviar({ tipo: "ehPortal" });
    if (!r || !r.portal) return;
    const avisados = new Set();
    const conferir = (el) => {
      if (!el || el.tagName !== "INPUT" || (el.type || "").toLowerCase() === "password") return;
      const cpf = String(el.value || "").replace(/\D/g, "");
      if (cpf.length !== 11 || avisados.has(cpf) || !cpfValido(cpf)) return;
      avisados.add(cpf);
      enviar({ tipo: "simulacao", cpf });
    };
    let espera;
    document.addEventListener("input", (e) => {
      const el = e.composedPath()[0];
      clearTimeout(espera);
      espera = setTimeout(() => conferir(el), 900);
    }, true);
    for (const ev of ["change", "blur"]) document.addEventListener(ev, (e) => conferir(e.composedPath()[0]), true);
  }
  monitorarSimulacoes();

  if (window.top !== window) return; // o resto (PIN, preenchimento, conectar) só no quadro principal
  const esperar = (ms) => new Promise((r) => setTimeout(r, ms));

  // ------------------------------------------------------------ conectar ao CRM
  if (location.pathname.startsWith("/acessos/conectar-extensao")) {
    const el = document.getElementById("spagi-token-extensao");
    if (el && el.dataset.token) {
      enviar({ tipo: "conectar", token: el.dataset.token, usuario: el.dataset.usuario }).then((r) => {
        if (r && r.ok) {
          el.remove();
          window.dispatchEvent(new CustomEvent("spagi-extensao-conectada"));
        }
      });
    }
    return;
  }

  // ------------------------------------------------------------ utilidades de DOM
  const visivel = (e) => {
    if (!e || !e.isConnected) return false;
    const r = e.getBoundingClientRect();
    const cs = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && cs.display !== "none";
  };
  const q = (sel) => {
    if (!sel) return null;
    try { return [...document.querySelectorAll(sel)].find(visivel) || null; } catch (e) { return null; }
  };
  const camposTexto = () => [...document.querySelectorAll("input")].filter((i) =>
    visivel(i) && !i.disabled && !i.readOnly &&
    ["text", "email", "tel", "search", "number", ""].includes((i.getAttribute("type") || "").toLowerCase()));
  const RE_SENHA = /senha|password|pass\b|^pass|pwd/i;
  const RE_USUARIO = /login|user|usu[aá]rio|cpf|email|matr[ií]cula|c[oó]digo/i;
  const atributos = (i) => [i.name, i.id, i.getAttribute("formcontrolname"), i.placeholder, i.getAttribute("aria-label"), i.autocomplete].join(" ");

  function acharSenha(cfg) {
    return q(cfg.seletor_senha) || q(cfg.mapa?.senha) ||
      [...document.querySelectorAll("input[type=password]")].find(visivel) ||
      camposTexto().find((i) => RE_SENHA.test(atributos(i))) || null;
  }

  function acharUsuario(cfg, campoSenha) {
    const porSeletor = q(cfg.seletor_usuario) || q(cfg.mapa?.usuario);
    if (porSeletor) return porSeletor;
    const textos = camposTexto().filter((i) => i !== campoSenha && !RE_SENHA.test(atributos(i)));
    if (campoSenha) {
      // o último campo de texto que vem antes da senha no documento
      const antes = textos.filter((i) => i.compareDocumentPosition(campoSenha) & Node.DOCUMENT_POSITION_FOLLOWING);
      if (antes.length) return antes[antes.length - 1];
    }
    return textos.find((i) => RE_USUARIO.test(atributos(i))) || (textos.length === 1 ? textos[0] : null);
  }

  function acharEntrar(cfg, campo) {
    const porSeletor = q(cfg.seletor_entrar) || q(cfg.mapa?.entrar);
    if (porSeletor) return porSeletor;
    const form = campo?.closest("form");
    const candidatos = [...(form || document).querySelectorAll("button, input[type=submit], [role=button]")].filter(visivel);
    return candidatos.find((b) => (b.type || "").toLowerCase() === "submit") ||
      candidatos.find((b) => /^(entrar|acessar|login|logar|continuar|avan[cç]ar|pr[oó]ximo)$/i.test((b.innerText || b.value || "").trim())) || null;
  }

  function preencher(campo, valor) {
    campo.focus();
    const proto = campo instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, "value").set.call(campo, valor);
    for (const ev of ["input", "change"]) campo.dispatchEvent(new Event(ev, { bubbles: true }));
    campo.dispatchEvent(new KeyboardEvent("keyup", { bubbles: true, key: "Unidentified" }));
    campo.dispatchEvent(new Event("blur", { bubbles: true }));
  }

  async function clicarQuandoHabilitado(botao) {
    for (let i = 0; i < 30 && (botao.disabled || botao.getAttribute("aria-disabled") === "true"); i++) await esperar(100);
    if (botao.disabled) return false;
    botao.click();
    return true;
  }

  async function esperarAlgo(fn, ms = 15000) {
    const fim = Date.now() + ms;
    while (Date.now() < fim) {
      const r = fn();
      if (r) return r;
      await esperar(250);
    }
    return null;
  }

  // ------------------------------------------------------------ painel (shadow DOM)
  let raiz = null, ui = null;
  function painel() {
    if (ui) return ui;
    raiz = document.createElement("div");
    raiz.style.cssText = "all:initial;position:fixed;z-index:2147483647;right:18px;bottom:18px;";
    const sh = raiz.attachShadow({ mode: "closed" });
    const logo = chrome.runtime.getURL("logo.png");
    sh.innerHTML = `
      <style>
        /* cores do Spagi CRM */
        *{box-sizing:border-box;font-family:"Poppins","Segoe UI",Arial,sans-serif}
        .caixa{width:290px;background:#fff;border:1px solid #d6deea;border-top:3px solid #295ea7;border-radius:12px;
          box-shadow:0 6px 16px rgba(15,23,42,.12),0 2px 6px rgba(15,23,42,.06);color:#1f2a37}
        .topo{display:flex;align-items:center;gap:10px;padding:10px 10px 10px 12px;border-bottom:1px solid #eef3fa}
        .topo img{height:24px;width:auto}
        .tit{flex:1;border-left:1px solid #d6deea;padding-left:9px;line-height:1.2;min-width:0}
        .titulo{font-weight:600;font-size:12.5px;color:#0f172a}
        .portal{font-size:11px;color:#5b6674;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
        .x{border:1px solid #d6deea;background:#fff;color:#5b6674;width:24px;height:24px;border-radius:6px;font-size:15px;cursor:pointer;line-height:1}
        .x:hover{background:#eef3fa}
        .corpo{padding:12px}
        p{margin:0 0 8px;font-size:12px;color:#5b6674}
        input{width:100%;font-size:20px;letter-spacing:8px;text-align:center;padding:8px;border:1px solid #d6deea;border-radius:10px;
          outline:none;color:#1f2a37;background:#fff}
        input:focus{border-color:#295ea7}
        input::placeholder{letter-spacing:1px;font-size:13px;color:#9aa5b4}
        button.ok{margin-top:8px;width:100%;padding:9px;border:0;border-radius:10px;background:#295ea7;color:#fff;font-weight:500;font-size:13px;cursor:pointer}
        button.ok:hover{background:#1f4677}
        button.ok:disabled{opacity:.6;cursor:default}
        .msg{font-size:12px;margin-top:8px;min-height:16px;text-align:center}
        .erro{color:#c53b40}.ok-t{color:#1f8f57}
        .trava p{margin:0 0 10px;font-size:12px;color:#1f2a37}
        .trava .lin{display:flex;gap:6px}
        .trava button{flex:1;padding:8px;border-radius:10px;font-size:12px;font-weight:500;cursor:pointer}
        .trava .abrirCrm{border:0;background:#295ea7;color:#fff}
        .trava .abrirCrm:hover{background:#1f4677}
        .trava .tentar{border:1px solid #d6deea;background:#fff;color:#1f2a37}
        .trava .tentar:hover{background:#eef3fa}
        [hidden]{display:none!important}
        .pilula{display:none;align-items:center;gap:8px;padding:6px 12px 6px 8px;border-radius:10px;cursor:pointer;
          background:#fff;border:1px solid #d6deea;border-left:3px solid #295ea7;color:#0f172a;font-weight:500;font-size:12px;
          box-shadow:0 6px 16px rgba(15,23,42,.12)}
        .pilula img{height:18px;width:auto}
      </style>
      <button class="pilula"><img src="${logo}" alt="">Entrar com PIN</button>
      <div class="caixa">
        <div class="topo">
          <img src="${logo}" alt="Spagi Sistemas">
          <div class="tit"><div class="titulo">Acessos</div><div class="portal"></div></div>
          <button class="x" title="Minimizar">×</button>
        </div>
        <div class="corpo">
          <div class="trava" hidden>
            <p class="tmsg"></p>
            <div class="lin"><button class="abrirCrm" type="button">Entrar no CRM</button><button class="tentar" type="button">Já entrei</button></div>
          </div>
          <p class="sub"></p>
          <form><input type="password" inputmode="numeric" autocomplete="off" maxlength="8" placeholder="PIN">
          <button class="ok" type="submit">Entrar</button></form>
          <div class="msg"></div>
        </div>
      </div>`;
    ui = {
      caixa: sh.querySelector(".caixa"), pilula: sh.querySelector(".pilula"), sub: sh.querySelector(".sub"),
      portal: sh.querySelector(".portal"), form: sh.querySelector("form"), pin: sh.querySelector("input"), ok: sh.querySelector("button.ok"),
      msg: sh.querySelector(".msg"), x: sh.querySelector(".x"),
      trava: sh.querySelector(".trava"), tmsg: sh.querySelector(".tmsg"),
      abrirCrm: sh.querySelector(".abrirCrm"), tentar: sh.querySelector(".tentar"),
    };
    ui.x.onclick = () => minimizar();
    ui.abrirCrm.onclick = () => enviar({ tipo: "abrirCrm" });
    ui.tentar.onclick = async () => { status("Conferindo login…"); await iniciar(true); };
    ui.pilula.onclick = () => abrir();
    ui.pin.addEventListener("keydown", (e) => { if (e.key === "Escape") minimizar(); e.stopPropagation(); }, true);
    document.documentElement.appendChild(raiz);
    return ui;
  }
  function status(texto, classe = "") { const u = painel(); u.msg.textContent = texto; u.msg.className = "msg " + classe; }
  function minimizar() { const u = painel(); u.caixa.style.display = "none"; u.pilula.style.display = "inline-block"; }
  function abrir() { const u = painel(); u.caixa.style.display = "block"; u.pilula.style.display = "none"; setTimeout(() => u.pin.focus(), 50); }
  function fechar() { raiz?.remove(); raiz = null; ui = null; formLigado = false; }

  const TEXTO_TRAVA = {
    sem_sessao: "A extensão só funciona com você logado no Spagi CRM. Entre no CRM e volte aqui.",
    token: "Esta extensão ainda não está conectada ao Spagi CRM. Entre no CRM e clique em Conectar extensão.",
    offline: "Não consegui falar com o Spagi CRM. Confira a internet e tente de novo.",
  };
  function mostrarTrava(motivo) {
    const u = painel();
    u.trava.hidden = false;
    u.form.hidden = true;
    u.sub.hidden = true;
    u.tmsg.textContent = TEXTO_TRAVA[motivo] || TEXTO_TRAVA.sem_sessao;
    status("");
    abrir();
  }
  function mostrarPin() {
    const u = painel();
    u.trava.hidden = true;
    u.form.hidden = false;
    u.sub.hidden = false;
  }

  // ------------------------------------------------------------ fluxo de login
  let portal = null, mapa = null, executando = false;

  function mapaDoHost() {
    const host = location.hostname.toLowerCase();
    return (self.SPAGI_PORTAIS || []).find((m) => m.dominios.some((d) => host === d || host.endsWith("." + d))) || null;
  }

  function telaDeLogin(cfg) {
    return !!(acharSenha(cfg) || q(cfg.mapa?.antes) || (q(cfg.seletor_usuario) || q(cfg.mapa?.usuario)));
  }

  // Executa o login com a credencial já liberada. Devolve true quando terminou (senha enviada).
  async function executar(cred) {
    if (executando) return false;
    executando = true;
    try {
      const cfg = { ...cred, mapa };
      const senha = await esperarAlgo(() => acharSenha(cfg), 4000);
      const usuario = acharUsuario(cfg, senha);

      if (!senha && !usuario) {
        const antes = q(mapa?.antes);
        if (antes) { status("Abrindo a tela de login…"); antes.click(); return false; } // continua na próxima página
        status("Não achei os campos de login nesta tela.", "erro");
        return false;
      }
      if (usuario) preencher(usuario, cred.usuario);
      if (!senha) {
        // login em 2 etapas (usuário → Continuar → senha)
        const botao = acharEntrar(cfg, usuario);
        if (botao) { status("Usuário preenchido, avançando…"); await clicarQuandoHabilitado(botao); }
        const s2 = await esperarAlgo(() => acharSenha(cfg), 15000);
        if (!s2) { status("Usuário preenchido. Digite a senha manualmente.", "erro"); return false; }
        preencher(s2, cred.senha);
        return await finalizar(cfg, s2);
      }
      await esperar(150);
      preencher(senha, cred.senha);
      return await finalizar(cfg, senha);
    } finally {
      executando = false;
    }
  }

  async function finalizar(cfg, campoSenha) {
    await enviar({ tipo: "concluido" });
    if (cfg.entrar_automatico === false) { status("Preenchido. Clique em Entrar.", "ok-t"); return true; }
    await esperar(350);
    const botao = acharEntrar(cfg, campoSenha);
    if (botao) {
      status("Entrando…", "ok-t");
      if (!(await clicarQuandoHabilitado(botao))) status("Preenchido, mas o botão Entrar está bloqueado (captcha?).", "erro");
    } else {
      const form = campoSenha.closest("form");
      if (form) { status("Entrando…", "ok-t"); form.requestSubmit ? form.requestSubmit() : form.submit(); }
      else status("Preenchido. Clique em Entrar.", "ok-t");
    }
    setTimeout(() => { if (ui) fechar(); }, 4000);
    return true;
  }

  async function aoEnviarPin(ev) {
    ev.preventDefault();
    const u = painel();
    const pin = u.pin.value.trim();
    if (!/^\d{4,8}$/.test(pin)) { status("Digite o PIN (4 a 8 números).", "erro"); return; }
    u.ok.disabled = true;
    status("Conferindo PIN…");
    const r = await enviar({ tipo: "login", id: portal.id, pin });
    u.pin.value = "";
    u.ok.disabled = false;
    if (r.erro) {
      if (r.motivo === "sem_sessao") { mostrarTrava("sem_sessao"); return; }
      status(r.erro, "erro");
      if (r.motivo === "sem_pin" || r.motivo === "token") u.ok.disabled = true;
      u.pin.focus();
      return;
    }
    status("Preenchendo…", "ok-t");
    await executar(r.pendente);
  }

  let formLigado = false;
  async function iniciar(manual = false) {
    const r = await enviar({ tipo: "portalDaPagina" });
    if (!r || !r.portal) { if (manual) status("Esta página não é de um portal cadastrado.", "erro"); return; }
    portal = r.portal;
    mapa = mapaDoHost();

    // Sem login no CRM (ou sem conexão): trava e mostra como liberar.
    if (r.travado) {
      painel().portal.textContent = portal.nome;
      mostrarTrava(r.travado);
      return;
    }

    // Continuação de um login em 2 telas (ex.: C6) — já tem a credencial liberada pelo PIN.
    if (r.pendente) {
      painel(); abrir(); painel().portal.textContent = portal.nome; painel().sub.textContent = "Entrando com o seu acesso…";
      status("Continuando o login…", "ok-t");
      const cfg = { ...r.pendente, mapa };
      if (await esperarAlgo(() => telaDeLogin(cfg), 15000)) await executar(r.pendente);
      return;
    }

    const cfgBase = { mapa };
    const achou = await esperarAlgo(() => telaDeLogin(cfgBase), 20000);
    if (!achou) return; // não é a tela de login (já está logado, por exemplo)

    const u = painel();
    u.portal.textContent = portal.nome;
    u.sub.textContent = "Digite seu PIN para preencher e entrar.";
    if (!formLigado) { u.form.addEventListener("submit", aoEnviarPin); formLigado = true; }
    mostrarPin();
    status("");
    abrir();
  }

  iniciar();
  // SPAs (Angular) trocam de rota sem recarregar: tenta de novo quando a URL muda.
  let ultimaUrl = location.href;
  setInterval(() => {
    if (location.href !== ultimaUrl) {
      ultimaUrl = location.href;
      if (!ui && !executando) iniciar();
    }
  }, 1000);
})();
