// Injetado na página facebook.com/marketplace/create/vehicle.
// Preenche o formulário e mostra um aviso. NÃO clica em Avançar/Publicar.
(() => {
  const sl = (ms) => new Promise((r) => setTimeout(r, ms));
  const norm = (s) => String(s).normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase()
    .replace(/[^a-z0-9]+/g, " ").trim();
  const visivel = (e) => e && e.getBoundingClientRect().width > 0;

  const nomeCombo = (l) => (document.getElementById(l.getAttribute("aria-labelledby")) || {}).textContent || "";
  const acharCombo = (nome) => [...document.querySelectorAll('label[role="combobox"]')]
    .find((l) => visivel(l) && norm(nomeCombo(l)) === norm(nome));
  const acharTexto = (nome) => [...document.querySelectorAll("input:not([type=file]):not([type=search]), textarea")]
    .find((e) => {
      if (!visivel(e)) return false;
      const lab = e.closest("label");
      const rot = e.getAttribute("aria-label") || (lab ? lab.innerText.split("\n")[0] : "");
      return norm(rot) === norm(nome);
    });

  async function esperar(fn, ms = 4000) {
    const fim = Date.now() + ms;
    while (Date.now() < fim) { const r = fn(); if (r) return r; await sl(150); }
    return null;
  }

  function digitar(el, valor) {
    el.focus();
    const proto = el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, "value").set.call(el, valor);
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    el.blur();
  }

  async function escolher(nome, valor, rel) {
    const l = await esperar(() => acharCombo(nome), 2500);
    if (!l) return false; // campo não existe neste tipo de veículo
    l.scrollIntoView({ block: "center" });
    l.click();
    const box = await esperar(() => {
      const b = document.getElementById(l.getAttribute("aria-controls") || "");
      return b && b.querySelector('[role="option"]') ? b : null;
    });
    if (!box) { rel.push(["✗", nome, `lista não abriu → escolha "${valor}"`]); return true; }
    const ops = [...box.querySelectorAll('[role="option"]')];
    const alvo = norm(valor);
    const op = ops.find((o) => norm(o.innerText) === alvo) || ops.find((o) => norm(o.innerText).startsWith(alvo))
      || ops.find((o) => alvo.startsWith(norm(o.innerText)) && norm(o.innerText).length > 2);
    if (op) { op.scrollIntoView({ block: "nearest" }); op.click(); rel.push(["✓", nome, op.innerText]); }
    else { l.click(); rel.push(["✗", nome, `"${valor}" não existe na lista → escolha manualmente`]); }
    await sl(500);
    return true;
  }

  async function escrever(nome, valor, rel) {
    const el = await esperar(() => acharTexto(nome), 2500);
    if (!el) { if (valor) rel.push(["✗", nome, "campo não encontrado"]); return; }
    if (!valor) { rel.push(["✗", nome, "sem dado no site → preencha"]); return; }
    digitar(el, valor);
    rel.push(["✓", nome, valor.length > 40 ? valor.slice(0, 40) + "…" : valor]);
    await sl(300);
  }

  function dataUrlParaBlob(u) {
    const [cab, b64] = u.split(",");
    const bin = atob(b64);
    const arr = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) arr[i] = bin.charCodeAt(i);
    return new Blob([arr], { type: (cab.match(/data:([^;]+)/) || [])[1] || "image/jpeg" });
  }

  async function enviarFotos(fotos, rel) {
    if (!fotos.length) { rel.push(["✗", "Fotos", "nenhuma foto"]); return; }
    const inp = await esperar(() => [...document.querySelectorAll('input[type="file"]')]
      .find((i) => (i.accept || "").includes("image")) || document.querySelector('input[type="file"]'), 8000);
    if (!inp) { rel.push(["✗", "Fotos", "campo de fotos não encontrado"]); return; }
    const dt = new DataTransfer();
    for (const [i, f] of fotos.entries()) {
      const blob = dataUrlParaBlob(f); // fetch(data:) é bloqueado pelo CSP do Facebook
      dt.items.add(new File([blob], `foto-${String(i + 1).padStart(2, "0")}.jpg`, { type: blob.type || "image/jpeg" }));
    }
    inp.files = dt.files;
    inp.dispatchEvent(new Event("change", { bubbles: true }));
    rel.push(["✓", "Fotos", `${fotos.length} enviadas`]);
    await sl(1500);
  }

  function aviso(v, rel, final) {
    document.getElementById("spagi-aviso")?.remove();
    const d = document.createElement("div");
    d.id = "spagi-aviso";
    d.style.cssText = "position:fixed;right:16px;bottom:16px;z-index:2147483647;width:340px;max-height:60vh;overflow:auto;" +
      "background:#fff;color:#1c1e21;border-radius:10px;box-shadow:0 6px 24px rgba(0,0,0,.25);font:13px system-ui;padding:14px";
    const linhas = rel.map(([s, n, t]) =>
      `<div style="color:${s === "✓" ? "#1a7f37" : "#c62828"}">${s} <b>${n}</b>: ${t.replace(/</g, "&lt;")}</div>`).join("");
    const falhas = rel.filter((r) => r[0] === "✗").length;
    d.innerHTML = `<div style="font-weight:700;font-size:14px;margin-bottom:6px">SPAGI → Marketplace</div>
      <div style="margin-bottom:8px">${v.titulo.replace(/</g, "&lt;")}</div>${linhas}
      <div style="margin-top:10px;padding:8px;border-radius:6px;background:${final ? (falhas ? "#fff4e5" : "#e7f3ff") : "#f0f2f5"}">
      ${final ? (falhas ? `⚠️ Complete os ${falhas} campo(s) em vermelho, ` : "✅ Tudo preenchido. ") +
        "confira a <b>Localização</b> e clique em <b>Avançar → Postar</b>." : "⏳ Preenchendo…"}</div>
      <button id="spagi-fechar" style="margin-top:8px;border:0;background:#e4e6eb;border-radius:6px;padding:6px 10px;cursor:pointer">fechar</button>`;
    document.body.appendChild(d);
    d.querySelector("#spagi-fechar").onclick = () => d.remove();
  }

  // Detecta o clique em "Publicar" para marcar o veículo como postado
  // Detecta o clique no botão final ("Postar" — em algumas contas "Publicar") da etapa
  // "Anunciar em mais locais" e avisa a extensão. O background também confirma pela URL.
  function vigiarPublicar(v) {
    if (window.__spagiVigia) {
      for (const ev of ["click", "pointerup", "keydown"]) document.removeEventListener(ev, window.__spagiVigia, true);
    }
    let enviado = false;
    window.__spagiVigia = (e) => {
      if (enviado || window.__spagiAuto) return; // no modo automático quem confirma é __spagiPostarAuto
      if (e.type === "keydown" && e.key !== "Enter" && e.key !== " ") return;
      const b = e.target.closest?.('[role="button"], button');
      if (!b || b.getAttribute("aria-disabled") === "true") return;
      const rot = (b.getAttribute("aria-label") || b.innerText || "").trim();
      if (/^(postar|publicar)$/i.test(rot)) {
        enviado = true;
        // tenta algumas vezes: o service worker pode estar "dormindo" e demorar a acordar
        (async () => {
          for (let i = 0; i < 4; i++) {
            try { await chrome.runtime.sendMessage({ tipo: "cliquePostar", id: v.id }); return; }
            catch (_) { await sl(700); }
          }
        })();
        const av = document.getElementById("spagi-aviso");
        if (av) av.lastElementChild.previousElementSibling.innerHTML = "📤 Postando… vou marcar como publicado.";
      }
    };
    for (const ev of ["click", "pointerup", "keydown"]) document.addEventListener(ev, window.__spagiVigia, true);
  }

  window.__spagiPreencher = async (v, fotos) => {
    const rel = [];
    const mp = v.marketplace;
    aviso(v, rel, false);
    await esperar(() => acharCombo("Tipo de veículo"), 15000);
    await escolher("Tipo de veículo", mp["Tipo de veículo"], rel);
    await sl(1500); // o formulário muda conforme o tipo
    await enviarFotos(fotos, rel);
    aviso(v, rel, false);
    await escolher("Ano", mp["Ano"], rel);
    if (!(await escolher("Fabricante", mp["Fabricante"], rel))) await escrever("Fabricante", mp["Fabricante"], rel);
    await escrever("Modelo", mp["Modelo"], rel);
    await escrever("Quilometragem", mp["Quilometragem"], rel);
    await escrever("Preço", mp["Preço"], rel);
    for (const c of ["Estilo da carroceria", "Cor externa", "Condição do veículo", "Tipo de combustível", "Câmbio"])
      if (mp[c]) await escolher(c, mp[c], rel);
    await escrever("Descrição", mp["Descrição"], rel);
    vigiarPublicar(v);
    aviso(v, rel, true);
    return rel;
  };

  // ---------------------------------------------------------------- modo 100% automático
  const acharBotao = (rotulo) => [...document.querySelectorAll('[role="button"], button')].find((b) =>
    visivel(b) && b.getAttribute("aria-disabled") !== "true" &&
    new RegExp(`^(${rotulo})$`, "i").test((b.getAttribute("aria-label") || b.innerText || "").trim()));
  const pausaHumana = (min, max) => sl(min + Math.random() * (max - min));
  const statusAviso = (html) => {
    const av = document.getElementById("spagi-aviso");
    if (av) av.lastElementChild.previousElementSibling.innerHTML = html;
  };

  // Clica Avançar → Postar e espera o Facebook sair do formulário. Não marca grupos.
  // soAvancar = true: só testa até a tela do botão Postar (não posta).
  window.__spagiPostarAuto = async (soAvancar = false) => {
    window.__spagiAuto = true;
    statusAviso("🤖 Modo automático: revisando…");
    await pausaHumana(4000, 8000);
    const avancar = await esperar(() => acharBotao("avançar"), 10000);
    if (!avancar) return { ok: false, erro: "botão Avançar não ficou disponível (campo obrigatório vazio?)" };
    avancar.click();
    statusAviso("🤖 Avançando…");
    const postar = await esperar(() => location.search.includes("step=audience") && acharBotao("postar|publicar"), 20000);
    if (!postar) return { ok: false, erro: "não chegou na tela do botão Postar" };
    if (soAvancar) return { ok: true, teste: true };
    await pausaHumana(3000, 6000);
    statusAviso("🤖 Postando…");
    postar.click();
    const saiu = await esperar(() => !location.pathname.startsWith("/marketplace/create"), 60000);
    if (saiu) return { ok: true };
    const dlg = [...document.querySelectorAll('[role="dialog"], [role="alertdialog"]')].filter(visivel)
      .map((d) => d.innerText.trim().slice(0, 200)).join(" | ");
    return { ok: false, erro: "o Facebook não concluiu a postagem em 60s" + (dlg ? `: ${dlg}` : "") };
  };
})();
