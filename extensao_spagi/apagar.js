// Injetado em facebook.com/marketplace/you/selling.
// __spagiListar(): lê todos os seus classificados.
// __spagiApagar(titulo, soTestar): exclui UM classificado pelo título.
//   soTestar = true para na janela de confirmação e cancela (não exclui).
(() => {
  const sl = (ms) => new Promise((r) => setTimeout(r, ms));
  const visivel = (e) => e && e.getBoundingClientRect().width > 0;
  async function esperar(fn, ms = 6000) {
    const fim = Date.now() + ms;
    while (Date.now() < fim) { const r = fn(); if (r) return r; await sl(150); }
    return null;
  }
  const textoDe = (e) => (e.getAttribute("aria-label") || e.innerText || "").trim();

  // linha do anúncio: role=button com aria-label "Título, R$xx, Status, Anunciado em dd/mm, ..."
  function linhas() {
    return [...document.querySelectorAll('[role="button"][aria-label*=", R$"], [role="button"][aria-label*=", GRÁTIS"]')]
      .map((b) => {
        const partes = b.getAttribute("aria-label").split(", ");
        const iPreco = partes.findIndex((p) => /^R\$|^GRÁTIS/.test(p));
        return {
          titulo: partes.slice(0, iPreco).join(", "),
          preco: +(partes[iPreco] || "").replace(/\D/g, "") || 0,
          status: partes[iPreco + 1] || "",
          data: (partes.find((p) => p.startsWith("Anunciado em")) || "").replace("Anunciado em ", ""),
        };
      });
  }

  window.__spagiListar = async () => {
    await esperar(() => document.querySelector('[role="button"][aria-label^="Mais opções para"]'), 15000);
    let antes = -1;
    for (let i = 0; i < 40; i++) { // rola até carregar todos
      const n = linhas().length;
      if (n === antes) break;
      antes = n;
      window.scrollTo(0, document.body.scrollHeight);
      await sl(1500);
    }
    window.scrollTo(0, 0);
    return linhas();
  };

  function fecharTudo() {
    const alvo = document.activeElement || document.body;
    alvo.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape", keyCode: 27, bubbles: true }));
  }

  const dialogos = () => [...document.querySelectorAll('[role="dialog"], [role="alertdialog"]')].filter(visivel);
  const botoesDe = (raiz) => [...raiz.querySelectorAll('[role="button"], button')]
    .filter((b) => visivel(b) && b.getAttribute("aria-disabled") !== "true");

  // Renova UM classificado: "Mais opções para <titulo>" → "Renovar" (→ confirma, se o Facebook perguntar).
  // O Facebook só mostra "Renovar" para anúncios elegíveis (em geral com 7+ dias): sem a opção = indisponível.
  // indice: qual dos anúncios com esse mesmo título (0 = primeiro visível).
  window.__spagiRenovar = async (titulo, indice = 0) => {
    const todosMais = () => [...document.querySelectorAll('[role="button"][aria-label^="Mais opções para"]')]
      .filter((b) => visivel(b) && b.getAttribute("aria-label") === `Mais opções para ${titulo}`);
    let mais = todosMais()[indice];
    for (let i = 0; !mais && i < 30; i++) { window.scrollBy(0, 1200); await sl(1200); mais = todosMais()[indice]; }
    if (!mais) return { ok: false, erro: "anúncio não encontrado na lista" };

    mais.scrollIntoView({ block: "center" });
    mais.click();
    const menu = await esperar(() => [...document.querySelectorAll('[role="menuitem"]')].filter(visivel), 6000);
    if (!menu || !menu.length) { fecharTudo(); return { ok: false, erro: "o menu do anúncio não abriu" }; }
    await sl(300);
    const item = [...document.querySelectorAll('[role="menuitem"]')]
      .find((m) => visivel(m) && /^renovar( classificado| anúncio)?$/i.test(textoDe(m)));
    if (!item) { fecharTudo(); return { ok: false, indisponivel: true, erro: "renovação ainda não liberada pelo Facebook" }; }
    if (item.getAttribute("aria-disabled") === "true") { fecharTudo(); return { ok: false, indisponivel: true, erro: "opção Renovar desativada" }; }
    item.click();

    // se aparecer confirmação, clica no botão de renovar dela
    const ehRenovar = (b) => /^renovar( classificado| anúncio)?$/i.test(textoDe(b));
    const dlg = await esperar(() => dialogos().find((d) => botoesDe(d).some(ehRenovar)), 3500);
    if (dlg) { await sl(400); botoesDe(dlg).find(ehRenovar).click(); }
    await sl(1500);
    // fecha avisos pós-renovação ("Seu classificado foi renovado", etc.)
    for (let i = 0; i < 2; i++) {
      const extra = dialogos().find((d) => botoesDe(d).some((b) => /^(ok|fechar|concluir|entendi)$/i.test(textoDe(b))));
      if (!extra) break;
      botoesDe(extra).find((b) => /^(ok|fechar|concluir|entendi)$/i.test(textoDe(b))).click();
      await sl(800);
    }
    if (document.querySelector('[role="menuitem"]')) fecharTudo();
    return { ok: true, confirmou: !!dlg };
  };

  window.__spagiApagar = async (titulo, soTestar = false) => {
    // acha o botão "Mais opções para <titulo>" (rolando se preciso)
    // cada anúncio tem DOIS botões "Mais opções" (um escondido, 0x0): usa só o visível
    const acharMais = () => [...document.querySelectorAll('[role="button"][aria-label^="Mais opções para"]')]
      .find((b) => visivel(b) && b.getAttribute("aria-label") === `Mais opções para ${titulo}`);
    let mais = acharMais();
    for (let i = 0; !mais && i < 30; i++) { window.scrollBy(0, 1200); await sl(1200); mais = acharMais(); }
    if (!mais) return { ok: false, erro: "anúncio não encontrado na lista" };
    const contar = () => [...document.querySelectorAll('[role="button"][aria-label^="Mais opções para"]')]
      .filter((b) => visivel(b) && b.getAttribute("aria-label") === `Mais opções para ${titulo}`).length;
    const qtdAntes = contar();

    mais.scrollIntoView({ block: "center" });
    mais.click();
    const item = await esperar(() => [...document.querySelectorAll('[role="menuitem"]')]
      .find((m) => visivel(m) && /^excluir classificado$/i.test(textoDe(m))));
    if (!item) { fecharTudo(); return { ok: false, erro: "opção 'Excluir classificado' não apareceu" }; }
    item.click();

    // janela de confirmação: "Excluir classificado — Tem certeza…? [Cancelar] [Excluir]".
    // Ela abre primeiro só com "Fechar" e os outros botões chegam depois: espera o "Excluir".
    const ehConfirmar = (b) => /^(excluir|apagar)$/i.test(textoDe(b));
    const dlg = await esperar(() => dialogos().find((d) => botoesDe(d).some(ehConfirmar)), 10000);
    if (!dlg) {
      const vistos = dialogos().map((d) => d.innerText.trim().slice(0, 80)).filter(Boolean).join(" | ");
      fecharTudo();
      return { ok: false, erro: "janela de confirmação não apareceu" + (vistos ? ` (vi: ${vistos})` : "") };
    }
    await sl(400);
    const botoes = botoesDe(dlg);
    const nomes = [...new Set(botoes.map(textoDe))];
    const confirmar = botoes.find(ehConfirmar);
    if (soTestar || !confirmar) {
      const cancelar = botoes.find((b) => /^(cancelar|fechar)$/i.test(textoDe(b)));
      if (cancelar) cancelar.click(); else fecharTudo();
      return { ok: !!confirmar, teste: true, botoes: nomes,
        erro: confirmar ? undefined : "botão de confirmar não reconhecido" };
    }
    confirmar.click();

    // às vezes o Facebook pergunta "onde você vendeu?" — pula sem responder
    await sl(1500);
    for (let i = 0; i < 3; i++) {
      const extra = dialogos().find((d) => botoesDe(d).some((b) => /^(pular|agora não|fechar|ok|concluir)$/i.test(textoDe(b))));
      if (!extra) break;
      botoesDe(extra).find((b) => /^(pular|agora não|fechar|ok|concluir)$/i.test(textoDe(b))).click();
      await sl(1200);
    }

    // anúncios com o mesmo título: conta em vez de só checar se sumiu
    const sumiu = await esperar(() => contar() < qtdAntes, 12000);
    return sumiu ? { ok: true } : { ok: false, erro: "cliquei em excluir mas o anúncio continua na lista", botoes: nomes };
  };
})();
