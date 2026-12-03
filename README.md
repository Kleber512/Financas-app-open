# Finanças Pessoais Abertas

Webapp responsivo, privado e auto-hospedado para controle financeiro pessoal, instalável como aplicativo (PWA). Suporta formas de pagamento configuráveis, compras parceladas, contas fixas com lembretes por e-mail, planejamento de compras futuras, metas financeiras, reserva de emergência e exportação em PDF/XLSX/CSV/JSON.

---

## 📸 Capturas de Tela (Modo Demo)

Todas as imagens abaixo foram geradas a partir do **modo demonstração (`--demo`)** com dados 100% fictícios:

### Planilha Mensal
![Planilha Mensal em Modo Demo](docs/screenshots/demo-planilha.svg)

### Lançamento Rápido (Mobile First)
![Lançamento Rápido em Modo Demo](docs/screenshots/demo-rapido.svg)

### Compras Futuras
![Compras Futuras em Modo Demo](docs/screenshots/demo-compras-futuras.svg)

---

## 🎯 Funcionalidades Principais

1. **⚡ Lançamento Rápido (Mobile First):**
   - Registre despesas do dia a dia em segundos com valor, categoria, forma de pagamento, descrição e parcelamento (quando crédito).
2. **💳 Formas de Pagamento Configuráveis:**
   - Cadastre quantas formas desejar: **Crédito, Débito, Pix, Dinheiro, Vale, Boleto ou Outro**, com nome e cor personalizados.
   - Para **Crédito**: dia de fechamento, dia de vencimento e limite (opcionais), fatura em PDF, lembrete de vencimento e alerta *"Meta Viver no Débito"* (desligável).
3. **📆 Parcelamento Inteligente (2 a 24x):**
   - Disponível no formulário completo, no Lançamento Rápido e ao concluir uma Compra Futura no crédito, informando valor total ou valor de cada parcela.
4. **🛒 Compras Futuras (Planejamento):**
   - Cadastre itens desejados com valor estimado, link (`http://` ou `https://`), mês previsto, prioridade e observação.
   - Exibe o **total pendente** e o **total por mês previsto** no topo, com botão **"Marcar como comprado"** que converte o item em lançamento normal (à vista ou parcelado) e move para o histórico.
5. **🧾 Contas Fixas & Lembretes:**
   - Cadastro genérico com nome, valor, dia de vencimento, dias de aviso personalizados (ex.: `3,0`) e botão **"Marcar como paga"** no mês.
   - Popup ao abrir o app e aviso por e-mail (SMTP ou Resend API).
6. **📊 Planilha, Gráficos, Metas & Reserva:**
   - Categorias padrão editáveis/removíveis (*Mercado, Transporte, Alimentação, Saúde, Lazer, Contas, Outros*).
   - Acompanhamento de dívidas e reserva financeira.
7. **📄 Relatórios & Backups:**
   - Fatura em PDF, relatório completo do mês em PDF, planilha XLSX com fórmulas e backup diário automático em `backups/` (rotação de 14 dias).
8. **🛒 Aba Mercado (Compras, Rascunhos & Comparação de Preços):**
   - Registro de itens no carrinho com teclado numérico (`inputmode="decimal"`), cálculo exato em centavos, normalização de preço (`R$/kg`, `R$/L`), comparação entre mercados, listas reutilizáveis e pagamento dividido.
   - Rascunhos são salvos continuamente no banco local e sobrevivem a fechamento ou reinício do app.

---

## 📱 Aplicativo Android (APK)

O projeto inclui um aplicativo Android empacotado com servidor Python embarcado (`127.0.0.1` + WebView offline), mantendo todos os dados localmente no aparelho.

> **⚠️ AVISO IMPORTANTE ANTES DE ATUALIZAR O APK:**
> **Sempre exporte o backup (`.json` e `.db`) em Ajustes antes de atualizar ou desinstalar o APK** (os arquivos são salvos na pasta **Downloads** do celular com aviso na tela). Para atualizar sem perder dados, instale o novo APK **por cima** do atual, sem desinstalar antes. Veja o guia completo em [docs/BACKUP-E-RESTAURACAO.md](docs/BACKUP-E-RESTAURACAO.md).

---

## 🧪 Testar Rapidamente no Modo Demo (`--demo`)

Quer conhecer o app sem criar banco nem configurar nada? Rode:

```bash
./venv/bin/python3 server.py --demo
# ou sem venv:
python3 server.py --demo
```

O modo `--demo` cria um banco temporário isolado com dados fictícios e exibe no terminal o e-mail e a senha de demonstração. Ao encerrar, nenhum dado real é alterado.

---

## 🚀 Primeiro Acesso e Segurança Inicial

1. Na primeira execução normal (`python3 server.py`), o servidor inicia com o banco **vazio** e imprime no terminal um **código de configuração aleatório** (se estiver rodando como serviço `systemd`, você pode consultá-lo com `journalctl -u financas`):
   ```text
   PRIMEIRO ACESSO - CÓDIGO DE CONFIGURAÇÃO INICIAL:
     A1B2C3D4E5F60718
   Informe este código na tela de configuração do administrador.
   (Válido apenas até concluir o setup inicial.)
   ```
2. Acesse `http://127.0.0.1:8000` no navegador.
3. Na tela de **Configuração Inicial**, informe o **código exibido no terminal**, seu **e-mail**, **senha** (mínimo de 12 caracteres), **moeda**, e opcionalmente **renda mensal** e **limite mensal**.
4. Após concluir, o código é invalidado permanentemente e a tela de setup nunca mais aparece.

---

## 🖥️ Como Instalar e Rodar no Servidor Próprio (Linux / Ubuntu)

### 1. Clonar o projeto

```bash
git clone https://github.com/seu-usuario/financas-pessoais-abertas.git ~/meu-app-financas
cd ~/meu-app-financas
```

### 2. Configurar variáveis de ambiente (`.env`)

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

Variáveis disponíveis no `.env`:

- `PORT`: Porta do servidor (padrão `8000`).
- `HOST`: Endereço de escuta. **Por padrão é `127.0.0.1` (apenas acesso local)**.
  > **Acesso pela rede:** Se quiser acessar de outros dispositivos na sua rede local (ex.: celular no Wi-Fi), defina `HOST=0.0.0.0` no `.env` ou ao iniciar o comando (`HOST=0.0.0.0 python3 server.py`). Só exponha na rede em redes confiáveis ou atrás de VPN/HTTPS.
- `EMAIL_PROVIDER`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASS`, `SMTP_SSL`, `RESEND_API_KEY`: opcionais para envio de lembretes por e-mail.

### 3. Criar o ambiente virtual (`venv`) e instalar dependências

```bash
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
```

> As dependências (`reportlab`, `openpyxl`) habilitam a geração de PDF e XLSX.

### 4. Iniciar o servidor

```bash
./venv/bin/python3 server.py
```

---

## ✉️ Como conectar seu e-mail (Lembretes de Vencimento)

Na aba **Ajustes → Lembretes de Vencimento por E-mail**, você pode configurar o envio automático de avisos antes do vencimento das contas fixas e faturas de crédito:

### a) Gmail (recomendado)
1. Ative a **verificação em duas etapas** na sua [conta Google](https://myaccount.google.com/security).
2. Crie uma **Senha de App** em [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords).
3. Preencha (ou use os botões **Modelo Gmail (587)** / **Modelo Gmail (465 com SSL)**):
   - **Servidor SMTP:** `smtp.gmail.com`
   - **Porta:** `587` (com *Usar SSL direto* desligado)
   - **Usuário SMTP:** seu e-mail completo (ex.: `seu-email@example.com`)
   - **Senha / Senha de App:** os 16 caracteres da senha de app, sem espaços
4. Clique em **Salvar Configurações** e depois em **Testar Envio de E-mail**.

### b) Outro provedor (Outlook, Yahoo, domínio próprio)
- Consulte no painel do seu provedor o endereço do servidor SMTP, a porta (`587` STARTTLS ou `465` SSL) e se ele exige senha de app.
- Alguns provedores (como Outlook/Hotmail) podem bloquear autenticação com senha simples — confira as regras de segurança da sua conta.

### c) Resend (alternativa por chave de API)
- Crie uma conta em [resend.com](https://resend.com), gere uma chave de API (`re_...`), escolha **Resend API** em *Serviço de Envio* e cole a chave no campo indicado. Confira o limite gratuito atualizado diretamente no site deles.

### d) Problemas comuns
- **"Usuário e senha não aceitos":** normalmente indica que foi usada a senha normal da conta em vez da Senha de App.
- **Tempo esgotado (timeout):** a porta `587` pode estar bloqueada na sua rede — tente a porta `465` com **Usar SSL direto** ativado.
- **Não chegou na caixa de entrada:** verifique a pasta de **Spam / Lixo eletrônico**.

### e) Segurança
- Use sempre uma **Senha de App**, nunca a senha principal da sua conta.
- O aplicativo salva essa credencial no arquivo `.env` e na tabela `config` do banco SQLite (`financas.db`), portanto o arquivo `.db` também a contém e **não deve ser compartilhado**.
- Para revogar o acesso a qualquer momento, basta excluir a senha de app nas configurações de segurança da sua conta Google.

---

## ⚠️ Aviso sobre Hospedagem em Plano Grátis (Render, Heroku etc.)

Este aplicativo armazena seus dados em um arquivo **SQLite local (`financas.db`)**. Serviços com sistema de arquivos efêmero — como o **plano gratuito do Render** — **apagam o banco de dados** toda vez que o container reinicia ou entra em hibernação. Por esse motivo, arquivos de deploy efêmero (`render.yaml`, `Procfile`) foram removidos do repositório.

Para uso contínuo sem perda de dados, rode em:
- Seu próprio computador/servidor Linux (com `systemd`, usando [financas.service](financas.service)); ou
- Uma VPS com disco persistente; ou
- Acesso remoto seguro via **Tailscale** ou **Cloudflare Tunnel** (sem abrir portas no roteador).

---

## 🧪 Executar Testes

Os testes sempre usam um **banco temporário** isolado:

```bash
PORT=8001 ./venv/bin/python3 test_integration.py
```

---

## 📄 Documentação, Segurança e Licença

- Guia de Backup e Restauração: [docs/BACKUP-E-RESTAURACAO.md](docs/BACKUP-E-RESTAURACAO.md)
- Licença: [MIT License](LICENSE)
- Política de Segurança: [SECURITY.md](SECURITY.md)
- Guia de Contribuição: [CONTRIBUTING.md](CONTRIBUTING.md)
