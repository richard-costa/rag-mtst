# Ingerir e gerenciar fontes

Comece pelo [início rápido](../get-started/quickstart.md). A CLI, a API e o
worker precisam usar o mesmo banco de dados e diretório de staging. Um único
worker processa jobs de todas as coleções. Os arquivos de entrada em staging
são temporários; mantenha os originais.

Para usar embeddings locais, execute cada comando da CLI com
`uv run --extra local rag ...`. Antes de usar os exemplos HTTP, exporte
`RAG_API_KEY`; os valores de `.env` não ficam disponíveis automaticamente no
shell. As relações entre coleções, fontes e exclusões estão definidas no
[modelo de dados](../concepts/data-model.md).

## Criar uma coleção {#create-a-collection}

O início rápido criou a coleção `docs`; crie outras da mesma forma. Ao criar
uma coleção, o sistema registra o provedor e o modelo de embeddings configurados
no servidor. Alterar as configurações do servidor depois não muda o
[embedding space](../reference/glossary.md#embedding-space) da coleção.

=== "CLI"

    ```bash
    uv run rag collection create team-a
    uv run rag collection list
    ```

=== "HTTP"

    O `id` da resposta 201 é o UUID da coleção; use-o como `COLLECTION_ID`
    abaixo. Nomes podem se repetir, então `GET /collections?name=` pode retornar
    várias coleções.

    ```bash
    curl --fail-with-body http://127.0.0.1:8000/collections \
      -H "Authorization: Bearer $RAG_API_KEY" \
      -H 'Content-Type: application/json' \
      -d '{"name":"team-a"}'
    curl --fail-with-body 'http://127.0.0.1:8000/collections?name=team-a' \
      -H "Authorization: Bearer $RAG_API_KEY"
    ```

=== "Python"

    ```python
    from app.collection import validate_collection_name
    from app.config import Settings
    from app.storage import collections
    from app.storage.database import Database

    settings = Settings.from_environment()
    storage = Database(settings.database_url)
    collection = await collections.create_collection(
        storage,
        name=validate_collection_name("team-a"),
        embedding_provider=settings.embedding_provider,
        embedding_model=settings.embedding_model_name,
    )
    ```

## Renomear ou excluir uma coleção {#rename-or-delete-a-collection}

Somente HTTP. Renomear mantém o UUID; os efeitos da exclusão estão descritos em
[exclusão](../concepts/data-model.md#deletion).

```bash
curl --fail-with-body -X PATCH http://127.0.0.1:8000/collections/COLLECTION_ID \
  -H "Authorization: Bearer $RAG_API_KEY" \
  -H 'Content-Type: application/json' \
  -d '{"name":"team-b"}'
curl --fail-with-body -X DELETE http://127.0.0.1:8000/collections/COLLECTION_ID \
  -H "Authorization: Bearer $RAG_API_KEY"
```

## Enviar um documento {#submit-a-document}

=== "CLI"

    ```bash
    uv run rag add docs/assets/sample.md --collection docs
    ```

    O comando enfileira um job durável e aguarda sua conclusão. Para retornar
    imediatamente, adicione `--no-wait` e consulte o UUID do job retornado:

    ```bash
    uv run rag add docs/assets/sample.md --collection docs --no-wait
    uv run rag job JOB_ID
    ```

    Ctrl+C interrompe a espera, não o job enfileirado.

=== "HTTP"

    ```bash
    curl --fail-with-body http://127.0.0.1:8000/collections/COLLECTION_ID/sources/file \
      -H "Authorization: Bearer $RAG_API_KEY" \
      -F 'file=@docs/assets/sample.md'
    ```

    Um job novo ou ativo correspondente retorna 202 com `job_id` e `status_url`.
    Consulte essa URL com o mesmo bearer token até o status ser `completed` ou
    `failed`:

    ```bash
    curl --fail-with-body http://127.0.0.1:8000/jobs/JOB_ID \
      -H "Authorization: Bearer $RAG_API_KEY"
    ```

=== "Python"

    ```python
    from app.ingestion import enqueue_file

    submission = await enqueue_file(
        "docs/assets/sample.md", collection_id=collection.id,
        settings=settings, storage=storage,
    )
    ```

    `submission.job` é `None` quando a fonte já foi indexada; caso contrário, o
    worker processa o job.

Se os mesmos bytes já estiverem indexados com o mesmo provedor e modelo de
embeddings e o mesmo perfil de extração, adicionar o arquivo a outra coleção
não cria um job; apenas vincula a fonte existente. Se o perfil de extração for
diferente, solicite um reindex explicitamente: use `--reindex` na CLI,
`reindex=true` em HTTP ou `reindex=True` em Python. Consulte
[fontes e identidade](../concepts/data-model.md#sources-and-identity).

Em um upload, `409` significa que o provedor ou modelo de embeddings do servidor
é diferente do embedding space fixo da coleção. Consulte
[como trocar modelos de embeddings](providers.md#change-embedding-models-safely).

## Substituir um índice existente {#replace-an-existing-index}

=== "CLI"

    ```bash
    uv run rag add docs/assets/sample.md --collection docs --reindex
    ```

=== "HTTP"

    ```bash
    curl --fail-with-body 'http://127.0.0.1:8000/collections/COLLECTION_ID/sources/file?reindex=true' \
      -H "Authorization: Bearer $RAG_API_KEY" \
      -F 'file=@docs/assets/sample.md'
    ```

=== "Python"

    ```python
    submission = await enqueue_file(
        "docs/assets/sample.md", collection_id=collection.id, reindex=True,
        settings=settings, storage=storage,
    )
    ```

O reindex pode repetir chamadas pagas de embedding. Quando fazer reindex e o que
ele substitui estão descritos em [reindex](../concepts/data-model.md#reindexing).
Envios ativos conflitantes para a mesma fonte são rejeitados; o sistema não
executa dois jobs incompatíveis.

## Processar digitalizações ou layouts de página {#process-scans-or-page-layouts}

Depois de [configurar um provedor visual](providers.md#enable-visual-extraction):

=== "CLI"

    ```bash
    uv run rag add document.pdf --collection docs --extraction-method visual
    ```

=== "HTTP"

    ```bash
    curl --fail-with-body 'http://127.0.0.1:8000/collections/COLLECTION_ID/sources/file?extraction_method=visual' \
      -H "Authorization: Bearer $RAG_API_KEY" \
      -F 'file=@document.pdf'
    ```

Para substituir deliberadamente uma fonte já indexada pelo parser, também faça
[reindex](#replace-an-existing-index). A extração visual aceita PDF, DOCX e
PPTX; arquivos de texto e Markdown usam o parser. Erros do parser nativo nunca
acionam extração visual automaticamente. Consulte [formatos e limites](../reference/limits.md).

## Listar e inspecionar fontes {#list-and-inspect-sources}

=== "CLI"

    A CLI lista todas as fontes, estejam elas em uma coleção ou não:

    ```bash
    uv run rag sources list
    uv run rag sources list --pending-deletion
    ```

=== "HTTP"

    ```bash
    curl --fail-with-body 'http://127.0.0.1:8000/collections/COLLECTION_ID/sources?limit=20' \
      -H "Authorization: Bearer $RAG_API_KEY"
    curl --fail-with-body 'http://127.0.0.1:8000/sources?pending_deletion=true' \
      -H "Authorization: Bearer $RAG_API_KEY"
    curl --fail-with-body http://127.0.0.1:8000/sources/SOURCE_ID \
      -H "Authorization: Bearer $RAG_API_KEY"
    ```

A listagem das fontes de uma coleção está disponível somente por HTTP.

## Adicionar ou remover uma fonte de uma coleção {#add-or-remove-a-source-in-a-collection}

Somente HTTP. Adicionar uma fonte cria o vínculo com a fonte indexada, sem
enviá-la ou processá-la novamente, e a restaura da exclusão pendente. Remover
uma fonte exclui somente o vínculo com esta coleção:

```bash
curl --fail-with-body -X PUT http://127.0.0.1:8000/collections/COLLECTION_ID/sources/SOURCE_ID \
  -H "Authorization: Bearer $RAG_API_KEY"
curl --fail-with-body -X DELETE http://127.0.0.1:8000/collections/COLLECTION_ID/sources/SOURCE_ID \
  -H "Authorization: Bearer $RAG_API_KEY"
```

Uma fonte que não pertence a nenhuma coleção informa uma data `delete_after`;
consulte [exclusão pendente](../concepts/data-model.md#pending-deletion).

## Excluir uma fonte {#delete-a-source}

Somente HTTP. A exclusão é imediata e remove a fonte de todas as coleções:

```bash
curl --fail-with-body -X DELETE http://127.0.0.1:8000/sources/SOURCE_ID \
  -H "Authorization: Bearer $RAG_API_KEY"
```

Se receber `409`, aguarde a conclusão da ingestão. Não é possível desfazer a
exclusão; envie o original novamente.

## Recuperar jobs com falha ou interrompidos {#recover-failed-or-interrupted-jobs}

Consulte `rag job JOB_ID`, `GET /jobs/JOB_ID` autenticado e os logs seguros do
worker. Corrija o problema informado na entrada, configuração, provedor ou
infraestrutura e envie o original novamente de forma explícita. O worker não
repete automaticamente trabalhos interrompidos nem tenta gerar a resposta de
novo. Se um worker parar de atualizar seu [heartbeat](../reference/glossary.md#heartbeat),
outro worker marcará o job como `failed` na próxima verificação. Se nenhum
worker estiver em execução, os jobs pendentes permanecem na fila.