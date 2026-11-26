# PLANO-ANDROID.md — Fase 1: Prova de Conceito APK

## Versões Escolhidas

| Componente | Versão | Justificativa |
|---|---|---|
| **Chaquopy** | 17.2.0 | Mais recente estável; suporta Python 3.10–3.15 e AGP 7.3–9.5 |
| **Python (dentro do app)** | 3.11 | Estável, amplamente testado no Chaquopy, compatível com todas nossas deps |
| **Android Gradle Plugin (AGP)** | 8.5.2 | Dentro da janela do Chaquopy (7.3–9.5); requer Gradle 8.7 |
| **Gradle Wrapper** | 8.7 | Versão padrão para AGP 8.5; compatível com Java 21 |
| **Java / JDK** | 21 (OpenJDK 21.0.13 — já instalado) | Suportado pelo Gradle 8.5+ |
| **Kotlin** | 1.9.25 | Estável, compatível com AGP 8.5 |
| **minSdk** | 24 (Android 7.0) | Exigência mínima do Chaquopy 17.x |
| **targetSdk / compileSdk** | 34 | Android 14 — LTS seguro |

## Disponibilidade das Bibliotecas no Chaquopy

| Biblioteca | Disponível? | Observação |
|---|---|---|
| **reportlab** | ✅ Sim (via Chaquopy PyPI) | Wheel pré-compilado para Android arm64/x86_64 |
| **openpyxl** | ✅ Sim | Puro-Python; instalado direto do PyPI padrão |
| **pillow** | ✅ Sim (via Chaquopy PyPI) | Wheel pré-compilado nativo; necessário pelo reportlab |

> Nenhuma biblioteca é impossível. Podemos prosseguir.

## Estrutura do Projeto

```
android/
├── build.gradle.kts          # root build — AGP + Chaquopy plugin
├── settings.gradle.kts       # inclui o módulo :app
├── gradle.properties
├── local.properties.example  # SDK path (NÃO versionado)
├── gradle/wrapper/
│   ├── gradle-wrapper.properties   # Gradle 8.7
│   └── gradle-wrapper.jar
└── app/
    ├── build.gradle.kts      # módulo app — Chaquopy config, pip, python src
    ├── src/main/
    │   ├── AndroidManifest.xml
    │   ├── res/xml/network_security_config.xml   # cleartext só para 127.0.0.1
    │   ├── java/com/financas/aberto/
    │   │   └── MainActivity.kt
    │   └── python/           # server.py, reports.py copiados aqui no build
```

## Arquitetura do App

```
┌──────────────────────────────────┐
│          Android App             │
│  ┌────────────┐  ┌────────────┐  │
│  │  WebView   │  │ Python     │  │
│  │ (UI)       │◄─┤ Thread     │  │
│  │            │  │ server.py  │  │
│  └────────────┘  └────────────┘  │
│       127.0.0.1:<porta aleatória>│
│       ?secret=<UUID por sessão>  │
└──────────────────────────────────┘
```

## Segurança

- Segredo UUID gerado a cada `onCreate`, passado ao servidor via env var `APP_SECRET`
- Servidor valida `?secret=` ou header `X-App-Secret` em TODA requisição (retorna 403 se inválido)
- WebView: `allowFileAccess=false`, `allowContentAccess=false`, `allowUniversalAccessFromFileURLs=false`
- Links externos → `Intent.ACTION_VIEW` (navegador do sistema)
- `cleartext` permitido APENAS para `127.0.0.1` (via `network_security_config.xml`)
- Banco e backups ficam em `context.filesDir` (armazenamento privado do app)

## Riscos

| Risco | Probabilidade | Mitigação |
|---|---|---|
| Gradle não baixar sem internet na CI | Baixa | Workflow GitHub Actions com rede; distribuição via URL |
| reportlab falhando no build do Chaquopy | Média | Tratar como opcional (`try/except ImportError`) — igual ao servidor web |
| Tempo de startup do Python (cold start) | Alta | Splash screen / spinner no WebView enquanto servidor não está pronto |
| `local.properties` ausente no CI | Baixa | `ANDROID_HOME` via variável de ambiente no workflow |
| APK muito grande (Python + libs) | Média | `abiFilters` para `arm64-v8a` apenas no debug; release terá splits |

## O que NÃO é testável sem dispositivo físico/emulador

- Renderização da WebView
- Startup real do servidor Python no Android
- Downloads de PDF/XLSX/JSON
- Botão Voltar
- Permissões de armazenamento (Android 10+)

## Comandos para o usuário

```bash
# Pré-requisito: Android SDK instalado e ANDROID_HOME configurado
# O CI (GitHub Actions) constrói automaticamente sem necessidade de SDK local.

# Para construir localmente (após instalar Android SDK):
cd /home/kleberbolsista/financas-aberto/android
./gradlew assembleDebug

# APK gerado em:
# android/app/build/outputs/apk/debug/app-debug.apk
```
