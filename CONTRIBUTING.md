# Como Contribuir

Contribuições são muito bem-vindas! Este projeto é open source sob a licença MIT.

## Diretrizes Gerais

1. **Sem dados pessoais**: Nunca envie dados reais, e-mails pessoais, números de cartão, chaves de API ou bancos `.db` com dados reais em commits, testes ou capturas de tela.
2. **Qualidade e Segurança**:
   - Escape todo texto digitado pelo usuário antes de renderizar em HTML (`App.escapeHtml` no frontend e `html.escape` no backend).
   - Valide URLs externas para aceitar apenas `http://` e `https://`.
   - Mantenha a compatibilidade com banco SQLite local sem dependências pesadas desnecessárias.
3. **Testes obrigatórios**: Antes de abrir um Pull Request, rode a bateria de testes de integração usando um banco temporário:
   ```bash
   PORT=8001 ./venv/bin/python3 test_integration.py
   ```
   E teste o modo demonstração para validar a interface sem expor dados reais:
   ```bash
   PORT=8001 ./venv/bin/python3 server.py --demo
   ```

## Fluxo de Contribuição

1. Faça um fork do repositório e crie uma branch descritiva (`feat/minha-melhoria` ou `fix/correcao-x`).
2. Implemente suas alterações com testes automatizados cobrindo o novo comportamento.
3. Verifique se `test_integration.py` passa 100%.
4. Abra um Pull Request explicando o problema resolvido e o que foi testado.

## Documentação Útil

- [Guia de Backup e Restauração](docs/BACKUP-E-RESTAURACAO.md) — recomendado antes de atualizar ou testar em ambiente real.
