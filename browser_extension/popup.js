const crmUrlInput = document.getElementById('crm_url');
const tokenInput = document.getElementById('token');
const veiculoSelect = document.getElementById('veiculo_select');
const autoPublicarCheckbox = document.getElementById('auto_publicar');
const statusDiv = document.getElementById('status');

function log(msg) {
  const linha = `[${new Date().toLocaleTimeString()}] ${msg}`;
  statusDiv.textContent = statusDiv.textContent ? `${statusDiv.textContent}\n${linha}` : linha;
  statusDiv.scrollTop = statusDiv.scrollHeight;
}

async function carregarConfig() {
  const cfg = await chrome.storage.local.get(['crm_url', 'token', 'auto_publicar', 'ultimo_log']);
  crmUrlInput.value = cfg.crm_url || '';
  tokenInput.value = cfg.token || '';
  autoPublicarCheckbox.checked = cfg.auto_publicar !== false;
  if (cfg.ultimo_log) {
    statusDiv.textContent = cfg.ultimo_log;
  }
}

document.getElementById('salvar_config').addEventListener('click', async () => {
  await chrome.storage.local.set({
    crm_url: crmUrlInput.value.trim().replace(/\/+$/, ''),
    token: tokenInput.value.trim(),
  });
  log('Configuração salva.');
});

autoPublicarCheckbox.addEventListener('change', () => {
  chrome.storage.local.set({ auto_publicar: autoPublicarCheckbox.checked });
});

document.getElementById('buscar_veiculos').addEventListener('click', async () => {
  veiculoSelect.innerHTML = '<option>Buscando...</option>';
  log('Buscando veículos disponíveis...');
  const resposta = await chrome.runtime.sendMessage({ tipo: 'BUSCAR_VEICULOS' });

  if (!resposta || !resposta.ok) {
    veiculoSelect.innerHTML = '<option>Erro na busca</option>';
    log(`Erro ao buscar veículos: ${resposta ? resposta.error : 'sem resposta do background'}`);
    return;
  }

  veiculoSelect.innerHTML = '';
  if (resposta.veiculos.length === 0) {
    veiculoSelect.innerHTML = '<option value="">Nenhum veículo disponível</option>';
  }
  for (const v of resposta.veiculos) {
    const option = document.createElement('option');
    option.value = v.id;
    option.textContent = `${v.marca} ${v.modelo} ${v.ano} - ${v.placa} (R$ ${v.valor_pretendido})`;
    veiculoSelect.appendChild(option);
  }
  log(`${resposta.veiculos.length} veículo(s) encontrado(s).`);
});

document.getElementById('publicar').addEventListener('click', async () => {
  const veiculoId = veiculoSelect.value;
  if (!veiculoId) {
    log('Selecione um veículo antes de publicar.');
    return;
  }

  log('Solicitando dados do anúncio ao CRM...');
  const resposta = await chrome.runtime.sendMessage({
    tipo: 'PUBLICAR',
    veiculoId,
    autoPublicar: autoPublicarCheckbox.checked,
  });

  if (!resposta || !resposta.ok) {
    log(`Erro: ${resposta ? resposta.error : 'sem resposta do background'}`);
    return;
  }

  log('Dados enviados para a aba do Marketplace. Acompanhe o preenchimento por lá.');
});

chrome.runtime.onMessage.addListener((mensagem) => {
  if (mensagem && mensagem.tipo === 'STATUS_UPDATE') {
    log(mensagem.texto);
  }
});

carregarConfig();
