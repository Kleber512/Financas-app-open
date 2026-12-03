# Salvar (Backup) antes de Atualizar e Restaurar

Este guia explica, passo a passo e sem termos técnicos complicados, como guardar uma cópia segura dos seus dados financeiros antes de atualizar o sistema ou o aplicativo Android, e como recuperar tudo caso precise trocar de computador, celular ou corrigir algum problema.

---

## 1. Por que salvar antes de atualizar?

Seus lançamentos, cartões, contas fixas, metas e dívidas ficam guardados no banco de dados do próprio aparelho ou servidor.
Atualizações de código normalmente mantêm seus dados, **mas** imprevistos acontecem (queda de energia, arquivo corrompido, reinstalação acidental ou troca de aparelho). Ter uma cópia recente garante que você nunca perca meses de controle financeiro.

> **⚠️ AVISO IMPORTANTE PARA ANDROID (APK):**
> No aplicativo Android, **desinstalar o app apaga todos os dados guardados no celular**.
> **Sempre exporte o backup ANTES de atualizar ou desinstalar o aplicativo**, e salve o arquivo fora do celular (nuvem privada ou outro dispositivo).

---

## 2. O que o backup salva e o que NÃO salva?

O sistema oferece **dois tipos de cópia de segurança**:

1. **Backup em JSON (`financas_backup_....json`)** — usado para restaurar **pela própria tela do app**:
   - **O que recupera:** meses, lançamentos (à vista, crédito e parcelas), categorias, limites por categoria, formas de pagamento/cartões, contas fixas e status de pagamento, rendas extras, dívidas e pagamentos de dívidas, movimentações da reserva de emergência, dados da aba **Mercado** (mercados, categorias de item, catálogo de produtos, compras, itens e pagamentos vinculados) e configurações gerais (moeda, meta, tema, lembretes).
   - **O que NÃO recupera:** por segurança, o arquivo JSON **não inclui** sua senha de administrador, seu e-mail de login, a senha de e-mail (SMTP), a chave da API Resend nem a lista de compras futuras. Ao restaurar o JSON, você continua usando o login e a senha da instalação atual e, se usar envio de e-mail, basta preencher a senha SMTP novamente em **Ajustes**.

2. **Cópia do banco de dados (`.db`, ex.: `financas_backup_....db`)** — cópia completa do arquivo SQLite:
   - **O que recupera:** **tudo** o que estava no sistema naquele momento (todos os dados financeiros, compras futuras e configurações salvas no banco).

---

## 3. Como salvar seu backup (passo a passo)

1. Abra o aplicativo e entre na aba **Ajustes**.
2. Role até a seção **📦 Cópia de Segurança do Sistema (Backup)**.
3. Clique em **💾 Baixar backup agora** (ou **💾 Baixar Backup (JSON)**) para salvar o arquivo `.json`.
4. Clique também em **🗄️ Baixar Banco (.db)** para salvar uma cópia completa do banco de dados.
   > 📱 **No Android (APK):** ambos os arquivos (`.json` e `.db`) são salvos na pasta **Downloads** do aparelho e um aviso confirma o local do arquivo salvo.
5. **Onde guardar:** não deixe os arquivos apenas na pasta de Downloads do computador ou do celular.
   - Copie para um **pen drive**, **HD externo** ou uma **pasta privada na nuvem** (Google Drive, Nextcloud, Proton Drive, etc.).
   - **Dica de ouro:** mantenha **mais de uma cópia** (por exemplo, uma na nuvem privada e outra no pen drive).

> 💡 Se você roda o sistema em servidor/PC, o servidor também cria uma cópia automática diária na pasta `backups/` (mantendo os últimos 14 dias). Mesmo assim, faça o download manual antes de qualquer atualização.

---

## 4. Como atualizar com segurança

1. **Antes de tudo:** faça os backups do passo 3 (`.json` e `.db`) e confirme que os arquivos foram salvos.
2. **Atualize o sistema:**
   - **No computador / servidor (via Git):**
     ```bash
     git pull
     ```
   - **Se baixou a versão nova manualmente (ZIP):** extraia os arquivos novos sem apagar o seu arquivo `financas.db` nem o `.env`.
   - **No Android (APK):** instale o novo APK **por cima** do atual (sem desinstalar antes).
3. Abra o aplicativo novamente e confira os números do mês atual e dos meses anteriores.

---

## 5. Como restaurar seus dados

### Opção A — Pela tela do aplicativo (arquivo JSON)

Ideal para restaurar na mesma instalação ou após uma atualização simples:

1. Abra o aplicativo e faça login.
2. Vá em **Ajustes > 📦 Cópia de Segurança do Sistema (Backup)**.
3. Clique em **📥 Restaurar Backup** e selecione o arquivo `.json` que você salvou (no Android, o seletor de arquivos do sistema será aberto para escolher o `.json`).
4. Confirme a substituição dos dados.
5. Aguarde a mensagem de sucesso e recarregue a página se necessário.

### Opção B — Copiando o arquivo `.db` (servidor / computador)

Ideal quando você quer restaurar exatamente tudo (inclusive compras futuras e configurações do banco):

1. **Pare o servidor** que está rodando o aplicativo.
2. Faça uma cópia de segurança do arquivo `financas.db` atual (por exemplo, renomeando para `financas.db.antigo`), caso queira voltar atrás.
3. Copie o seu arquivo de backup `.db` para a pasta do projeto e renomeie para `financas.db`.
4. **Ligue o servidor novamente** e faça login.

### Opção C — Em uma instalação nova (computador ou celular novo)

1. Instale e abra o sistema novo pela primeira vez.
2. **Complete a configuração inicial** (crie seu e-mail e senha de administrador usando o código de setup exibido no terminal/tela).
3. Entre no app com o novo login, vá em **Ajustes > Backup**, clique em **📥 Restaurar Backup** e escolha o arquivo `.json` salvo anteriormente.
4. Se você usava envio de lembretes por e-mail, vá em **Ajustes > Lembretes por E-mail** e informe novamente a senha do SMTP ou chave da API.

---

## 6. Checklist final após atualizar ou restaurar

Antes de considerar tudo concluído, confira rapidamente:

- [ ] Os **meses anteriores** e o **mês atual** aparecem no seletor de meses?
- [ ] Os **totais de gastos, renda e saldo** de pelo menos dois meses conferem com o esperado?
- [ ] As **contas fixas** e **parcelamentos** dos próximos meses estão lá?
- [ ] As **formas de pagamento / cartões** e **categorias** estão corretas?
- [ ] Na aba **Mercado**, os rascunhos em andamento, compras finalizadas, catálogo de produtos e mercados estão preservados?

---

## 7. Se algo der errado

- **Os dados não apareceram após restaurar o JSON:** recarregue a página (ou feche e abra o app). Se persistir, verifique se você selecionou o arquivo `.json` mais recente e não um `.csv` ou `.db`.
- **Erro ao enviar o arquivo JSON:** confira se o arquivo termina em `.json` e não foi alterado manualmente. Tente restaurar uma cópia anterior ou use a **Opção B** com o arquivo `.db`.
- **Esqueci a senha após instalar do zero:** lembre que o backup JSON não traz a senha antiga — você entra com a senha criada na **configuração inicial** da nova instalação.
- **Desinstalei o app Android sem fazer backup:** infelizmente, o Android apaga o armazenamento interno do aplicativo na desinstalação. Procure se você salvou alguma cópia anterior na nuvem, no computador ou no cartão/pen drive.
