# Extensão Spagi (única)

Tudo do Spagi CRM no navegador, numa extensão só:

| Aba | O que faz |
|---|---|
| **Financeiras** | Lista dos portais cadastrados no CRM. Clique → o portal abre → digite seu PIN → preenche e entra. |
| **Postar estoque** | Lê o estoque do site e preenche/posta os anúncios no Facebook Marketplace (semi ou 100% automático). |
| **Meus anúncios** | Lê seus classificados, exclui vendidos/fora do estoque e renova todos (na hora ou automático). |

**Tudo só funciona com você logado no Spagi CRM neste navegador.** Sem login, o popup mostra
"Entre no Spagi CRM" e nada é feito (nem preenchimento, nem postagem, nem renovação automática).
O servidor confere: o token da extensão e o login do CRM têm que ser do mesmo usuário.

## Instalação (cada computador)
1. Se tiver as extensões antigas (**Spagi Acessos** e **SPAGI → Marketplace**), remova as duas em `chrome://extensions`.
2. **Modo do desenvolvedor** → **Carregar sem compactação** → pasta `extensao_spagi`.
3. No CRM, **Senhas e Credenciais** → **Criar meu PIN** → **Conectar extensão** → **Conectar este navegador**.
4. Na aba **Meus anúncios**, clique uma vez em **Ler meus classificados**: os veículos que já estão anunciados
   no Facebook são marcados como publicados (a extensão nova começa sem o histórico da antiga).

## Simulações de CPF (relatório gerencial)
- Nas páginas das financeiras cadastradas, quando um **CPF válido** é digitado num campo, a extensão registra
  no CRM: vendedor, financeira, CPF e horário. Campos de senha são ignorados e o CPF usado como login do
  portal é descartado. O mesmo CPF na mesma financeira em até 30 min conta uma vez.
- Registra mesmo sem login no CRM (o token identifica o vendedor). Sem internet, guarda e envia depois.
- Relatório: **Senhas e Credenciais → Simulações de CPF** (`/acessos/simulacoes/`), para quem tem
  **Relatórios** ou **editar Senhas e Credenciais**. Mostra por vendedor (simulações, CPFs, fichas criadas e
  conversão), por financeira, CPFs que rodaram em mais de uma financeira, lista detalhada e exportação CSV.
- **LGPD:** informe a equipe (por escrito) que o uso dos portais pela extensão é monitorado e para quê.
  CPF é dado pessoal: o relatório só abre para gestores.

## Financeiras mapeadas
BV, Bradesco Financiamentos, Bradesco Auto (Turbo), C6 Auto, Pan, Creditas, Daycoval e Viacredi (Ailos) em
`portais.js`. Itaú, Omni e Santander usam detecção genérica; se não preencher, edite o acesso no CRM →
**Autopreenchimento** → domínio real da tela de login e seletores.

## Arquivos
- `background.js` junta `acessos.js` (CRM, trava de login, financeiras, simulações) e `marketplace.js` (Facebook).
- `content.js` + `portais.js`: caixa do PIN, preenchimento e detecção de CPF nas financeiras.
- `preencher.js` / `apagar.js`: injetados no Facebook. `estoque.js` / `config.js`: leitura do site e limites.
- `popup.html` / `popup.js` (financeiras, abas, trava) / `popup-marketplace.js` (postar e meus anúncios).

## Deploy do CRM
1. Defina `CREDENCIAIS_CHAVE` no ambiente (veja `.env.example`).
2. `python manage.py migrate` (cifra as senhas existentes e cria as tabelas de PIN, uso e simulações).
