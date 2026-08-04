# Extensão: Anúncios de veículos no Facebook Marketplace

Extensão de navegador (Manifest V3) que busca veículos disponíveis no Gerenciador de Leads,
gera a descrição do anúncio via IA e preenche (opcionalmente publica) o formulário de veículo
no Facebook Marketplace, usando a sua sessão pessoal já logada no Facebook.

## ⚠️ Aviso de risco (leia antes de usar)

- A Meta **não oferece uma API oficial** para publicar no Marketplace de um perfil pessoal.
  Esta extensão automatiza cliques/preenchimento na interface web, o que **viola os Termos de
  Uso do Facebook** para contas pessoais e pode levar a **bloqueio ou suspensão da conta**.
- Use por sua conta e risco. Recomendado: manter "Publicar automaticamente" desligado no início
  e revisar manualmente os primeiros anúncios antes de confiar no fluxo 100% automático.
- O formulário de veículo do Facebook pede campos que **não existem no CRM** hoje
  (quilometragem, cor, tipo de carroceria) — a extensão preenche só o que tem e avisa no log
  quando um campo obrigatório ficou vazio, abortando a publicação automática nesse caso.
- O layout do Marketplace muda com frequência e não é documentado publicamente. Se campos
  pararem de ser preenchidos corretamente, ajuste primeiro `selectors.js` (é o único arquivo
  que deveria precisar de mudança).

## Instalação

1. No back-end, gere um token em **Avaliações > Extensão Marketplace** (`/avaliacoes/extensao/token/`),
   logado com o usuário que vai usar a extensão. Copie o valor — ele só aparece uma vez.
2. No Chrome/Edge, abra `chrome://extensions`, ative o **Modo do desenvolvedor** e clique em
   **Carregar sem compactação**, selecionando esta pasta (`browser_extension/`).
3. Clique no ícone da extensão, cole a **URL do CRM** (ex: `https://seu-crm.exemplo.com.br`,
   sem barra no final) e o **token** gerado no passo 1. Clique em "Salvar configuração".

## Uso

1. Abra o popup da extensão e clique em **"Buscar veículos disponíveis"**.
2. Selecione o veículo no dropdown.
3. Marque/desmarque **"Publicar automaticamente"** conforme o nível de risco que você aceita.
4. Clique em **"Publicar no Marketplace"** — a extensão abre (ou reaproveita) uma aba em
   `facebook.com/marketplace/create/vehicle`, preenche os campos e, se marcado, clica em
   "Publicar" sozinha.
5. Acompanhe o log no popup e a aba do Marketplace para confirmar que os campos foram
   preenchidos corretamente.

## Fonte das fotos

- Se a Avaliação tiver fotos cadastradas no CRM, elas são usadas.
- Se não tiver nenhuma, o back-end tenta achar o mesmo veículo no estoque público
  (`spagimotors.com.br`) por marca+modelo+ano e usa as fotos reais de lá.
- Se não achar com confiança (nenhum ou mais de um resultado), o anúncio fica sem fotos e o
  log avisa para você subir manualmente.

## Segurança

- `host_permissions` no `manifest.json` está amplo (`https://*/*`) para funcionar com qualquer
  domínio de CRM configurado no popup. Se você só usa um domínio fixo, é mais seguro restringir
  esse campo ao seu domínio real antes de distribuir a extensão para a equipe.
- O token fica salvo em `chrome.storage.local` (local à instalação do navegador, não sincroniza
  para a nuvem do Google). Trate-o como senha — se vazar, gere um novo na tela do CRM (revoga o
  antigo automaticamente).
