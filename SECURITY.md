# Política de Segurança

## Modelo de Segurança do Projeto

O **Finanças Pessoais Abertas** foi projetado para uso pessoal e auto-hospedado:

- **Escuta local por padrão (`127.0.0.1`)**: O servidor só aceita conexões da própria máquina por padrão. Para expor na rede local, configure explicitamente `HOST=0.0.0.0` (recomenda-se uso em rede confiável ou atrás de proxy reverso com HTTPS).
- **Primeiro acesso protegido por código aleatório**: Na primeira execução, um código único aleatório é exibido no terminal e exigido no formulário de criação do administrador. Após a conclusão do setup inicial, o código é invalidado e a rota `/api/setup/init` é bloqueada permanentemente.
- **Armazenamento de senha**: PBKDF2-HMAC-SHA256 com 600.000 iterações e salt aleatório por instância (mínimo de 12 caracteres).
- **Proteção contra força bruta**: Bloqueio temporário por IP após tentativas consecutivas inválidas de login.
- **Proteção contra XSS e links maliciosos**:
  - Todo texto digitado pelo usuário exibido na interface passa por escape HTML (`escapeHtml`).
  - Links externos (como em *Compras futuras*) aceitam apenas os protocolos `http://` e `https://` e são abertos com `rel="noopener noreferrer"`.
- **Backups seguros**: Exportações em JSON não incluem `admin_password_hash`, `admin_salt` nem tokens de sessão, e a restauração preserva as credenciais locais.

## Como Reportar Vulnerabilidades

Se você encontrar alguma falha de segurança:

1. **Não** abra uma issue pública com detalhes exploráveis.
2. Envie um relato privado aos mantenedores do repositório descrevendo os passos para reprodução e o impacto estimado.
3. Evite incluir dados reais ou credenciais pessoais em relatórios ou capturas de tela.
