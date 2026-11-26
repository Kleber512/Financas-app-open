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

- Licença: [MIT License](LICENSE)
- Política de Segurança: [SECURITY.md](SECURITY.md)
- Guia de Contribuição: [CONTRIBUTING.md](CONTRIBUTING.md)
