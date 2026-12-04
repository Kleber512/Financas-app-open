<p align="center">
  <img src="static/icons/logo.png" alt="Logo OpenKofre" width="96" height="96">
</p>

<h1 align="center">OpenKofre</h1>

<p align="center">
  Controle financeiro pessoal, open source, privado e offline (PC e Android).
</p>

<p align="center">
  <a href="https://github.com/Kleber512/Financas-app-open/releases/latest">
    <img src="https://img.shields.io/github/v/release/Kleber512/Financas-app-open?label=Release&color=7c3aed" alt="Última Release">
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/github/license/Kleber512/Financas-app-open?label=Licen%C3%A7a&color=5b21b6" alt="Licença MIT">
  </a>
  <a href="https://github.com/Kleber512/Financas-app-open">
    <img src="https://img.shields.io/badge/Plataformas-Android%20%7C%20Web%2FPWA-6d28d9" alt="Plataformas: Android e Web/PWA">
  </a>
  <a href="https://github.com/Kleber512/Financas-app-open">
    <img src="https://img.shields.io/badge/Python-3.9%2B-3776ab?logo=python&logoColor=white" alt="Python 3.9+">
  </a>
</p>

---

## Capturas de tela (modo demonstração, tema Roxo)

Todas as imagens abaixo foram capturadas no modo demonstração (`python3 server.py --demo`) com dados fictícios.

### Resumo do mês

| Desktop | Celular |
| :---: | :---: |
| ![Resumo do mês no desktop](docs/screenshots/resumo-desktop.png) | <img src="docs/screenshots/resumo-mobile.png" alt="Resumo do mês no celular" width="260"> |

### Mercado (carrinho e comparação de preços)

| Carrinho (Desktop) | Carrinho (Celular) |
| :---: | :---: |
| ![Carrinho do Mercado no desktop](docs/screenshots/mercado-carrinho-desktop.png) | <img src="docs/screenshots/mercado-carrinho-mobile.png" alt="Carrinho do Mercado no celular" width="260"> |

| Comparação de preços (Desktop) | Comparação de preços (Celular) |
| :---: | :---: |
| ![Comparação de preços no desktop](docs/screenshots/mercado-comparacao-desktop.png) | <img src="docs/screenshots/mercado-comparacao-mobile.png" alt="Comparação de preços no celular" width="260"> |

### Estatísticas e Ajustes

| Estatísticas (Desktop) | Estatísticas (Celular) |
| :---: | :---: |
| ![Estatísticas no desktop](docs/screenshots/estatisticas-desktop.png) | <img src="docs/screenshots/estatisticas-mobile.png" alt="Estatísticas no celular" width="260"> |

| Ajustes (Desktop) | Ajustes (Celular) |
| :---: | :---: |
| ![Ajustes no desktop](docs/screenshots/ajustes-desktop.png) | <img src="docs/screenshots/ajustes-mobile.png" alt="Ajustes no celular" width="260"> |

---

## Recursos

- **Lançamentos por categoria e forma de pagamento:** registre entradas e gastos em categorias personalizáveis e por diferentes formas de pagamento (crédito, débito, Pix, dinheiro, vale, boleto ou outros), com fechamento, vencimento e limite opcionais para cartões de crédito.
- **Parcelamento:** compras parceladas de 2x a 24x no crédito, informando o valor total ou o valor da parcela.
- **Contas fixas com aviso por e-mail:** cadastro de contas recorrentes com dias de aviso configuráveis, popup no app e envio de lembretes por e-mail (SMTP ou Resend API).
- **Compras futuras:** lista de desejos e compras planejadas com valor estimado, link, mês previsto, prioridade e conversão direta para lançamento quando compradas.
- **Aba Mercado:**
  - rascunhos salvos continuamente no banco local (não se perdem se o app fechar);
  - quantidade, medida e unidade (`kg`, `g`, `L`, `ml`, `un`) com normalização de preço (`R$/kg`, `R$/L`);
  - pagamento dividido entre mais de uma forma de pagamento (com suporte a parcelamento no crédito);
  - comparação de preços entre mercados a partir dos últimos valores registrados;
  - reutilização de uma compra anterior como lista para uma nova compra.
- **Estatísticas:** gráficos de distribuição por categoria, gastos por forma de pagamento, gastos diários e comparativo entre meses, além de tabela de ranking de categorias com ticket médio.
- **Limites por categoria e limite mensal:** acompanhamento visual do orçamento do mês e por categoria.
- **Reserva e dívidas:** controle de reserva de emergência e acompanhamento de quitação de dívidas.
- **Relatórios e planilhas:** exportação da fatura do cartão em PDF, relatório completo do mês em PDF e planilha do mês em XLSX com fórmulas.
- **Backup e restauração:** exportação em JSON ou banco SQLite (`.db`); a restauração pela tela usa o arquivo JSON, e o arquivo `.db` se restaura copiando-o para a pasta do servidor (conforme [docs/BACKUP-E-RESTAURACAO.md](docs/BACKUP-E-RESTAURACAO.md)), além de rotação automática diária em `backups/`.

---

## Baixar para Android

O aplicativo Android embarca o servidor Python localmente (`127.0.0.1`) com WebView offline. Os dados ficam armazenados apenas no próprio aparelho.

1. Baixe o APK mais recente na página de Releases:
   [Última Release do OpenKofre](https://github.com/Kleber512/Financas-app-open/releases/latest)
2. No celular, abra o arquivo `.apk` baixado e autorize a instalação de fontes desconhecidas para o navegador/gerenciador de arquivos, se solicitado.
3. Conclua a configuração inicial na primeira abertura.

### Como atualizar sem perder dados

> **AVISO IMPORTANTE:**
> **Exporte o backup (`.json` e `.db`) em Ajustes antes de atualizar ou desinstalar o aplicativo.** Os arquivos são salvos na pasta **Downloads** do celular.
> Desinstalar o app apaga o banco de dados local do aparelho.

Para atualizar mantendo seus dados:

1. Exporte o backup em **Ajustes** e confira os arquivos na pasta **Downloads**.
2. Baixe o novo APK da última Release.
3. Instale o novo APK **por cima** do aplicativo já instalado, **sem desinstalar a versão anterior**.

Mais detalhes em [docs/BACKUP-E-RESTAURACAO.md](docs/BACKUP-E-RESTAURACAO.md).

---

## Rodar no computador

### Requisitos

- Python 3.9 ou superior (`python3`, `venv`, `pip`)
- Git (para clonar o repositório)

### Instalação

```bash
git clone https://github.com/Kleber512/Financas-app-open.git openkofre
cd openkofre
python3 -m venv venv
./venv/bin/pip install -r requirements.txt
cp .env.example .env
```

### Modo demonstração (`--demo`)

Para testar a interface com dados fictícios sem criar banco definitivo nem configurar senha:

```bash
./venv/bin/python3 server.py --demo
```

O terminal exibe o e-mail e a senha temporários de demonstração. Nenhum dado real é gravado.

### Primeira execução (código de configuração)

1. Inicie o servidor:
   ```bash
   ./venv/bin/python3 server.py
   ```
2. O terminal exibirá um **código de configuração inicial** de uso único.
3. Acesse `http://127.0.0.1:8000` no navegador.
4. Preencha o código exibido no terminal, seu e-mail, uma senha (mínimo de 12 caracteres), moeda e valores opcionais de renda/limite.
5. Após finalizar, o código é invalidado permanentemente.

### Não consigo entrar

Se aparecer *"E-mail ou senha incorretos"* mesmo com os dados certos, confira as causas mais comuns:

- **`ADMIN_EMAIL` no `.env` diferente do e-mail do cadastro:** quando `ADMIN_EMAIL` está ativa no `.env` (ou no ambiente), ela tem prioridade sobre o e-mail salvo no banco. Comente ou remova a linha `ADMIN_EMAIL` no `.env` (ou ajuste para o mesmo e-mail usado no cadastro) e reinicie o servidor.
- **Bloqueio de 15 minutos após 5 tentativas:** após 5 tentativas consecutivas inválidas, o login é bloqueado temporariamente por 15 minutos para o IP. Aguarde o prazo expirar antes de tentar novamente.
- **Navegador com senha ou cache antigos:** o preenchimento automático ou o cache do navegador pode estar enviando uma credencial antiga. Teste em uma **janela anônima** ou limpe os dados do site.

### Liberar acesso na rede de casa (`HOST`)

Por padrão, o servidor escuta apenas em `127.0.0.1` (somente o próprio computador). Para acessar pelo celular ou outro computador no Wi-Fi de casa, defina `HOST=0.0.0.0` no arquivo `.env` ou ao iniciar:

```bash
HOST=0.0.0.0 ./venv/bin/python3 server.py
```

Use apenas em redes confiáveis ou com acesso remoto seguro (como Tailscale ou túnel HTTPS).

### Rodar como serviço (`systemd` no Linux)

O repositório inclui o modelo [financas.service](financas.service). Ajuste o usuário e os caminhos (`WorkingDirectory`, `ExecStart`, `EnvironmentFile`), copie para `/etc/systemd/system/financas.service` e ative com `systemctl enable --now financas`. Na primeira execução como serviço, consulte o código de configuração inicial com `journalctl -u financas`.

> **Sobre hospedagem gratuita (Render, Heroku etc.):** serviços com disco efêmero apagam o arquivo `financas.db` quando o container reinicia ou hiberna. Rode em máquina própria, VPS com disco persistente ou acesso local.

---

## Privacidade e segurança

- **Dados locais:** tudo fica armazenado em um banco SQLite local (`financas.db`), sem envio para nuvem ou serviços de terceiros.
- **Senha protegida:** hash com PBKDF2-HMAC-SHA256 (600.000 iterações) e salt aleatório por instância.
- **Bloqueio de tentativas:** proteção contra força bruta com bloqueio temporário por IP após tentativas consecutivas inválidas de login.
- **Backup sem segredos:** exportações em JSON não incluem `admin_password_hash`, `admin_salt` nem tokens de sessão.

Veja a política completa em [SECURITY.md](SECURITY.md).

---

## Backup e restauração

O guia completo de exportação, guarda segura e restauração (tanto no PC quanto no Android) está em [docs/BACKUP-E-RESTAURACAO.md](docs/BACKUP-E-RESTAURACAO.md).

---

## Roadmap

- **Windows (`.exe`):** planejado, para facilitar o uso no Windows sem precisar configurar Python manualmente.
- **iPhone (iOS) via PWA:** é possível usar instalando como atalho/app pelo Safari a partir de um servidor próprio rodando na rede local ou via túnel seguro.
- **App nativo para iPhone:** não planejado no momento.

---

## Contribuir e licença

- Contribuições são bem-vindas. Leia as diretrizes e instruções de teste em [CONTRIBUTING.md](CONTRIBUTING.md).
- Este projeto é distribuído sob a licença MIT. Veja o arquivo [LICENSE](LICENSE).
