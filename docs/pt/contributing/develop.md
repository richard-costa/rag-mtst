# Desenvolver e testar

Conclua o [início rápido](../get-started/quickstart.md) antes de modificar os
detalhes internos.

## Mapa de responsabilidade do código {#code-ownership-map}

| Responsabilidade | Módulo(s) |
| --- | --- |
| Argumentos e saída da CLI | `app/cli.py` |
| Ciclo de vida local (`start/status/stop/reset`) | `app/local.py` |
| Padrões e leitura do ambiente | `app/config.py` |
| Factory e lifespan do FastAPI | `app/api/main.py` |
| Registro central dos routers HTTP | `app/api/router.py` |
| Autenticação HTTP e recursos da aplicação | `app/api/dependencies.py` |
| Endpoints de coleções, fontes, jobs, busca, respostas e conversas | `app/api/routers/` |
| Orquestração compartilhada de respostas da API e conversão de respostas | `app/api/services.py` |
| Modelos de requisição e resposta HTTP | `app/api/schemas/` |
| Envio de ingestão, staging e deduplicação | `app/ingestion.py` |
| Execução de jobs, supervisão de subprocessos e heartbeats | `app/worker.py` |
| Extração nativa/visual de documentos | `app/extraction/` |
| Chunking por seção e provenance | `app/chunking.py` |
| Embeddings hospedados/locais e ajuste de entrada | `app/embeddings.py` |
| Estratégias de recuperação e janelas | `app/retrieval.py` |
| Limites do prompt, histórico e validação de citações | `app/generation.py` |
| Cliente de modelo e saída específica de cada provedor | `app/llm.py` |
| Handle do banco de dados e registros compartilhados | `app/storage/database.py`, `app/storage/records.py` |
| Nomes e ciclo de vida de coleções; validações de embedding space | `app/collection.py`, `app/storage/collections.py` |
| Catálogo de fontes, vínculos com coleções, limpeza de exclusões pendentes, persistência de chunks e consultas lexicais/vetoriais | `app/storage/documents.py` |
| Reivindicação de jobs, fencing e conclusão atômica | `app/storage/jobs.py` |
| Gerenciamento de conversas, histórico e transações | `app/storage/conversations.py` |
| Schema PostgreSQL e migrations | `migrations/` |
| Interface visual opcional para demonstração | `demo/` |

### Limites do pacote HTTP {#http-package-boundaries}

Cada módulo de funcionalidade em `app/api/routers/` declara um `APIRouter` no
nível do módulo: `collections.py`, `sources.py`, `jobs.py`, `search.py`,
`answers.py` e `conversations.py`. `sources.py` também declara
`collection_router` para rotas de fontes limitadas a uma coleção.
Busca e geração de respostas são responsabilidades distintas da API; `/ask` não
é um endpoint de recuperação. `router.py` registra os routers de coleções,
catálogo de fontes e jobs no nível superior e os routers limitados a coleções
sob o prefixo `/collections/{collection_id}`. `main.py` inclui esse router e
aplica autenticação bearer compartilhada. O ponto de entrada ASGI continua
sendo `app.api.main:app`.

`create_app(settings)` armazena as configurações da aplicação e o handle
`Database` em `application.state`. As rotas os recebem pelos aliases
`SettingsDependency` e `StorageDependency` em `dependencies.py`, usando
`Depends` e `Annotated` do FastAPI. Testes podem substituir `get_api_settings` e
`get_storage` por meio de `application.dependency_overrides`; instâncias
separadas da aplicação não compartilham configurações nem handles de banco de
dados. Rotas limitadas a coleções recebem, por `CollectionDependency`, o
registro `Collection` carregado por `get_collection` a partir do UUID no
caminho (404 se não existir), e usam `collection.id`. Não há uma configuração
de coleção para todo o servidor.

Routers convertem erros da aplicação em respostas HTTP e não importam outros
routers. `/ask` e as interações de conversa chamam `services.generate_answer`
com configurações, storage e histórico opcional explícitos. Esse helper
específico da API seleciona configurações de geração por requisição e constrói
os modelos de resposta; ele não substitui `app.generation.answer`. Endpoints
simples chamam diretamente funções de funcionalidades ou de storage. Módulos
de domínio não dependem do FastAPI nem de schemas HTTP.

## Fluxo de desenvolvimento local {#local-development-workflow}

Use o [início rápido](../get-started/quickstart.md) para configurar a stack
local. Execute `uv sync` se o editor precisar das dependências previamente.
Reinicie o worker (`rag stop` e depois `rag start`) após alterações no worker,
chunking, extração ou embeddings. Documentos existentes não são reindexados
automaticamente.

Para chamadas diretas às funcionalidades em Python, consulte a
[referência da API Python](../reference/python.md). Para conectar outra
aplicação por HTTP, consulte as [convenções HTTP](../reference/http.md).

## Executar a API junto ao gerenciador local {#run-the-api-alongside-the-local-manager}

Primeiro, execute `uv run rag start`. Além das credenciais dos modelos, defina
uma `RAG_API_KEY` forte em `.env`. Em outro shell, na raiz do repositório:

```bash
uv run --env-file .env uvicorn app.api.main:app --host 127.0.0.1 --port 8000
```

Agora a API e o worker no host compartilham o mesmo PostgreSQL local e diretório
de staging. `/docs` e `/openapi.json` da API disponibilizam o schema OpenAPI.

Para usar a interface educacional opcional no navegador no lugar do processo
simples da API, consulte as
instruções da demo (`demo/README.md`).
Não inicie dois servidores simultaneamente na porta 8000. Interrompa o servidor
com Ctrl+C; pare o worker/banco separadamente com `uv run rag stop`.

**Importante:** a API usa um único token compartilhado entre todas as coleções.
Ela é destinada a clientes confiáveis, não a um aplicativo público
multiusuário. Vincule o servidor de desenvolvimento ao loopback. Consulte o
[limite de confiança](../concepts/security.md#trust-boundary).

## Testes unitários e de integração {#unit-and-integration-tests}

```bash
uv run pytest tests/unit -q
uv run pytest tests/integration -q
```

Testes unitários simulam os limites dos modelos e não precisam de banco de
dados. Testes de integração usam Testcontainers para criar uma instância
**descartável** de pgvector/PostgreSQL e aplicar migrations reais; Docker
precisa estar disponível. Os testes comuns não fazem chamadas pagas a modelos
nem reinicializam o banco de dados local da aplicação.

Exemplos de testes focados:

```bash
uv run pytest tests/unit/test_chunking.py -q
uv run pytest tests/integration/test_retrieval.py -q
uv run pytest tests/unit/test_local.py -q
```

As suítes de integração cobrem ingestão, supervisão do worker, extração,
recuperação, storage, HTTP, conversas e comportamento da CLI. Testes smoke
opcionais com modelos reais ficam em `tests/integration/test_live_models.py`;
verifique as flags de ambiente e os custos antes de executá-los. Não adicione
testes com cobrança à CI padrão.

## Restrições de arquitetura {#architecture-constraints}

Mantenha as garantias descritas em [arquitetura interna](internals.md): fencing de
propriedade do worker, reindex atômico, escopo explícito de coleção e limites
transacionais das conversas. Antes de alterar esses fluxos, consulte o
[modelo de dados](../concepts/data-model.md), [extração e indexação](../concepts/indexing.md)
e [recuperação](../concepts/retrieval.md).

## Integração contínua e verificações de commit {#continuous-integration-and-commit-checks}

As regras do Ruff ficam em `pyproject.toml`, incluindo a ordem dos imports. A
cada push para `main` e a cada pull request, a CI no GitHub e no Gitea executa
`.github/workflows/tests.yml`: instalação travada pelo lockfile, `ruff check`,
`ruff format --check` e os testes unitários e de integração. A CI usa a versão
do Python definida em `.python-version` e nunca altera arquivos.

O hook local de commit é opcional. Clonar o repositório ou executar `uv sync`
não o ativa. Para ativá-lo no checkout:

```bash
uv run pre-commit install
```

Antes de cada commit, o hook aplica as correções seguras de lint do Ruff,
incluindo a ordem dos imports, e formata os arquivos Python preparados para o
commit com a versão do Ruff travada em `uv.lock`. Correções inseguras ficam
desativadas, e arquivos Markdown não passam pelas verificações ou formatação do
Ruff.

Se o hook alterar arquivos, o commit é interrompido: revise e adicione as
alterações ao stage, depois faça o commit novamente. Problemas de lint que o Ruff
não consegue corrigir também interrompem o commit. O hook nunca cria nem altera
commits. Pular o hook com `git commit --no-verify` não pula a CI.

Para desativar o hook no checkout:

```bash
uv run pre-commit uninstall
```

## Documentação {#documentation}

Edite os arquivos Markdown em `docs/`; a navegação está definida em
`mkdocs.yml`. As páginas estão agrupadas em `get-started/` (tutoriais),
`concepts/` (comportamento do sistema; `concepts/data-model.md` é a referência
para registros e ciclo de vida), `guides/` (tarefas, com abas de conteúdo para
CLI/HTTP/Python), `reference/` (contratos exatos) e `contributing/`
(desenvolvimento e arquitetura interna). Mantenha cada informação na página responsável
por ela e crie links para consultá-la em outros lugares. Alinhe o README e o
início rápido com **comandos verificados**, sem copiar páginas de referência
para o conteúdo introdutório.

A [referência de endpoints](../reference/endpoints.md) renderiza
`docs/reference/openapi.json`. As descrições dos endpoints vêm das docstrings
dos handlers; depois de alterar rotas, schemas ou docstrings, regenere o arquivo:

```bash
.venv/bin/python scripts/export_openapi.py
```

O teste unitário `test_published_openapi_reference_matches_the_api` falha se o
arquivo OpenAPI versionado estiver desatualizado.

Os testes não leem as páginas Markdown. Ao alterar a documentação, execute
manualmente os builds estritos do Zensical; eles detectam links, anchors e
itens de navegação inválidos, especialmente importantes após reorganizações.
Não há job de CI nem hook de push para documentação.

```bash
uv run --group docs zensical serve --dev-addr 127.0.0.1:8002
uv run --group docs zensical build --strict
uv run --group docs zensical build --config-file mkdocs.pt.yml --strict
```

Os builds estritos não executam Mermaid nem Swagger UI; visualize os diagramas
e a página de endpoints no navegador. Os builds geram `site/en` e `site/pt`;
publique o diretório `site/` completo para incluir os dois idiomas. Mantenha
exemplos sintéticos e não adicione documentos privados ou credenciais ao Git.

### Convenções de docstrings {#docstring-conventions}

Use docstrings concisas no estilo Google em funções, classes e helpers da
aplicação, inclusive no código da demo e das migrations. Documente parâmetros
com `Args:`, resultados com `Returns:` ou `Yields:` e contratos importantes de
falha com `Raises:` quando aplicável. Descreva valores reais, padrões, escopo
da coleção e efeitos colaterais em vez de repetir anotações de tipo. Para uma
função simples, sem argumentos nem contratos adicionais, basta uma linha de
resumo.

Handlers de endpoints FastAPI usam docstrings Markdown: explique entradas,
respostas e comportamentos importantes com títulos e listas. Defina um
`summary` conciso para a rota no Swagger UI. Use a docstring como descrição
OpenAPI; o campo `description` explícito no decorator a substitui. Preserve os
detalhes da ordem de recuperação e da semântica dos scores; não documente
comportamentos de runtime que não existam.
