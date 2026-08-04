const MARKETPLACE_CREATE_URL = 'https://www.facebook.com/marketplace/create/vehicle';

async function obterConfig() {
  const cfg = await chrome.storage.local.get(['crm_url', 'token']);
  if (!cfg.crm_url || !cfg.token) {
    throw new Error('Configure a URL do CRM e o token antes de usar.');
  }
  return cfg;
}

async function chamarApiCrm(caminho, cfg) {
  const resp = await fetch(`${cfg.crm_url}${caminho}`, {
    headers: { Authorization: `Bearer ${cfg.token}` },
  });
  if (!resp.ok) {
    const corpo = await resp.text().catch(() => '');
    throw new Error(`CRM respondeu ${resp.status}: ${corpo.slice(0, 200)}`);
  }
  return resp.json();
}

async function registrarStatus(texto) {
  await chrome.storage.local.set({ ultimo_log: texto });
  chrome.runtime.sendMessage({ tipo: 'STATUS_UPDATE', texto }).catch(() => {
    // popup pode estar fechado, sem problema
  });
}

async function encontrarOuAbrirAbaMarketplace() {
  const abas = await chrome.tabs.query({ url: 'https://www.facebook.com/marketplace/create/vehicle*' });
  if (abas.length > 0) {
    await chrome.tabs.update(abas[0].id, { active: true });
    return abas[0].id;
  }
  const novaAba = await chrome.tabs.create({ url: MARKETPLACE_CREATE_URL });
  return novaAba.id;
}

function aguardarAbaCarregada(tabId) {
  return new Promise((resolve) => {
    function listener(idAtualizado, info) {
      if (idAtualizado === tabId && info.status === 'complete') {
        chrome.tabs.onUpdated.removeListener(listener);
        resolve();
      }
    }
    chrome.tabs.onUpdated.addListener(listener);
    // fallback: se a aba já estava carregada, o evento 'complete' pode não disparar de novo.
    chrome.tabs.get(tabId).then((aba) => {
      if (aba.status === 'complete') {
        chrome.tabs.onUpdated.removeListener(listener);
        resolve();
      }
    });
  });
}

chrome.runtime.onMessage.addListener((mensagem, remetente, sendResponse) => {
  if (mensagem.tipo === 'BUSCAR_VEICULOS') {
    (async () => {
      try {
        const cfg = await obterConfig();
        const dados = await chamarApiCrm('/avaliacoes/api/extensao/veiculos/', cfg);
        sendResponse({ ok: true, veiculos: dados.veiculos });
      } catch (erro) {
        sendResponse({ ok: false, error: erro.message });
      }
    })();
    return true;
  }

  if (mensagem.tipo === 'PUBLICAR') {
    (async () => {
      try {
        const cfg = await obterConfig();
        const anuncio = await chamarApiCrm(
          `/avaliacoes/api/extensao/veiculos/${mensagem.veiculoId}/anuncio/`,
          cfg
        );

        await registrarStatus('Abrindo aba do Marketplace...');
        const tabId = await encontrarOuAbrirAbaMarketplace();
        await aguardarAbaCarregada(tabId);

        await chrome.tabs.sendMessage(tabId, {
          tipo: 'PREENCHER_VEICULO',
          anuncio,
          autoPublicar: mensagem.autoPublicar,
        });

        await registrarStatus(`Dados de "${anuncio.titulo_sugerido}" enviados para a aba (fotos: ${anuncio.fotos_fonte || 'nenhuma'}).`);
        sendResponse({ ok: true });
      } catch (erro) {
        await registrarStatus(`Erro: ${erro.message}`);
        sendResponse({ ok: false, error: erro.message });
      }
    })();
    return true;
  }

  if (mensagem.tipo === 'STATUS_UPDATE') {
    // repassado pelo content script para o popup (se estiver aberto) e persistido.
    registrarStatus(mensagem.texto);
  }

  return false;
});
