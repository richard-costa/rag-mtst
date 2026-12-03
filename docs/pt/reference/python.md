# API Python

A maioria das funções públicas de funcionalidades é assíncrona e precisa ser
chamada por uma aplicação async. É possível fornecer explicitamente `Settings`
e um handle `Database`; argumentos `storage=` recebem
`app.storage.database.Database`. Configurações omitidas vêm do ambiente.
Chamadas diretas não exigem credenciais HTTP.

## Pontos de entrada das funcionalidades {#feature-entry-points}

| Módulo | Símbolos | Contrato |
| --- | --- | --- |
| `app.config` | `Settings`, `get_settings` | Configuração imutável; `Settings.from_environment()` lê variáveis exportadas |
| `app.collection` | `validate_collection_name` | Síncrona; retorna o nome sem alterações ou gera `ValueError` |
| `app.ingestion` | `enqueue_file`, `enqueue_bytes` | Envia trabalho durável; retorna `IngestionSubmission` |
| `app.ingestion` | `add_file`, `add_bytes` | Executa a indexação diretamente; retorna `IngestionResult` |
| `app.retrieval` | `search` | Valida/seleciona uma estratégia de recuperação; retorna uma lista de `SearchResult` |
| `app.generation` | `answer` | Recupera conteúdo e gera uma resposta; retorna `Answer` |
| `app.worker` | `run_once`, `run_worker` | Executa no máximo um job ou consulta a fila até ser interrompido |
| `app.api.main` | `create_app` | Factory síncrona do FastAPI; valida a chave HTTP na inicialização do lifespan |
| `app.cli` | `main` | Ponto de entrada síncrono do console; retorna um código de saída |

## Ingestão {#ingestion}

Ingestão, `search` e `answer` exigem a palavra-chave `collection_id`, que deve
ser o `uuid.UUID` de uma coleção existente. Não há coleção padrão e os resultados
nunca abrangem várias coleções. Crie ou consulte coleções por meio de
`app.storage.collections` ([abaixo](#storage-and-conversations)). Uma coleção
desconhecida gera `CollectionNotFound`. Antes da ingestão ou de uma busca não
lexical, o provedor e o modelo de embeddings da coleção precisam corresponder às
configurações fornecidas. Caso contrário, a operação gera
`EmbeddingSpaceMismatch` (um `ValueError` definido em
`app.storage.collections`).

`enqueue_file(path, ...)` e `enqueue_bytes(content, source_name=..., ...)`
aceitam settings, storage, `reindex` e `extraction_method`. Um
`IngestionSubmission` contém `source` e `job`, que pode ser nulo: nesse caso,
uma fonte correspondente já estava indexada e foi apenas vinculada a esta
coleção ([regras de reutilização](../concepts/data-model.md#sources-and-identity)).
Caso contrário, é necessário um worker separado.

`add_file` e `add_bytes` executam extração, geração de embeddings e substituição
do índice com `await`, sem fila ou arquivo permanente do original.
`IngestionResult` contém `source`, `created` e `chunk_count`; uma ingestão direta
sem alterações retorna `created=False` e `chunk_count=0`. Reindex mantém a
identidade da fonte.

## Recuperação e geração {#retrieval-and-generation}

```python
from app.config import Settings
from app.generation import answer
from app.retrieval import search
from app.storage import collections
from app.storage.database import Database

async def inspect_sources():
    settings = Settings.from_environment()
    storage = Database(settings.database_url)
    collection = next(iter(await collections.find_collections(storage, "docs")), None)
    if collection is None:
        collection = await collections.create_collection(
            storage,
            name="docs",
            embedding_provider=settings.embedding_provider,
            embedding_model=settings.embedding_model_name,
        )
    matches = await search(
        "support hours", collection_id=collection.id, method="lexical", limit=3,
        settings=settings, storage=storage,
    )
    result = await answer(
        "When is the support desk open?", collection_id=collection.id,
        method="lexical", settings=settings, storage=storage,
    )
    return matches, result
```

No modo `window`, `search` e `answer` aceitam `assembly="score"` ou
`"document"` (padrão); consulte a [semântica de ordenação](../concepts/retrieval.md#search-methods).

`SearchResult` contém `source_id`, `source_title`, `source_reference`,
`chunk_index`, `content` e `score`, que pode ser nulo. Esses campos têm o mesmo
significado que os [campos HTTP](http.md#search-and-answers).

`Answer` contém `text`, `matches` e `citations`; em HTTP, `text` é chamado de
`answer`. `Citation` registra a passagem fornecida e a identidade da fonte,
referência (`source_reference`), índice do chunk e indicador de truncamento.
`EmbeddingError` e `GenerationError` representam falhas tratadas de provedores.

`answer(..., history=messages)` aceita mensagens ordenadas com `role` e
`content` (por exemplo, registros `Message` armazenados); consulte a
[semântica do histórico](../concepts/retrieval.md#prompt-budget-for-conversation-history).

## Extração e chunking {#extraction-and-chunking}

| Módulo | Símbolos | Contrato |
| --- | --- | --- |
| `app.extraction` | `extract_source`, `get_extraction_profile` | Seleção explícita de `parser`/`visual` e identidade do perfil usado para deduplicação |
| `app.extraction.parser` | `ExtractedContent`, `ExtractedPage` | Texto/perfil extraído e registros ordenados opcionais de páginas/slides |
| `app.chunking` | `chunk_markdown` | Chunks estruturais de Markdown; limite flexível de palavras definido explicitamente |
| `app.embeddings` | `prepare_chunks_for_embedding`, `embed_texts` | Ajusta chunks locais antes de gerar embeddings; rejeita entradas locais diretas que excedam o limite |

`ExtractedContent.from_pages` valida registros de páginas/slides contíguos,
ordenados e numerados a partir de um, incluindo páginas em branco. Enviar os
registros de páginas para o chunking preserva a provenance conhecida do corpo.
O parsing nativo deixa sem valor os números de página desconhecidos. Fatias de
tokens locais herdam os intervalos do corpo do chunk de origem, sem afirmar
quais páginas correspondem exatamente a cada fatia.

## Armazenamento e conversas {#storage-and-conversations}

`Database(database_url)`, de `app.storage.database`, gerencia conexões com o
banco de dados.

| Módulo | Responsabilidade |
| --- | --- |
| `app.storage.records` | Dataclasses de coleção, fonte, chunk, job, conversa, mensagem e interação |
| `app.storage.collections` | Criação, consulta, renomeação e exclusão de coleções; exceções de coleção |
| `app.storage.documents` | Catálogo de fontes, vínculos com coleções, limpeza de exclusões pendentes, persistência de chunks, busca lexical/vetorial e janelas de chunks |
| `app.storage.jobs` | Envio durável de jobs, reivindicações, progresso, falhas e conclusão atômica |
| `app.storage.conversations` | Gerenciamento de conversas, histórico, interações com lock e exceções de conversa |

Para indexação, busca e geração comuns, use as funções de funcionalidades em vez
de reimplementar os fluxos SQL. Todas as funções abaixo recebem primeiro o
handle do banco de dados; os IDs são `uuid.UUID`:

| Função | Contrato |
| --- | --- |
| `collections.create_collection(..., name=, embedding_provider=, embedding_model=)` | Nova `Collection`; nomes podem se repetir. Valide o nome primeiro com `validate_collection_name` |
| `collections.get_collection(..., collection_id)` | `Collection` ou `None` |
| `collections.find_collections(..., reference, limit=10)` | Coleções cujo nome exato, UUID completo ou prefixo de UUID (com pelo menos 4 caracteres) corresponde, da mais antiga para a mais recente |
| `collections.list_collections(..., name=None, limit=50, offset=0)` | Registros `Collection` ordenados pelo nome |
| `collections.rename_collection(..., collection_id, name)` | `Collection` renomeada; gera `CollectionNotFound` |
| `collections.delete_collection(..., collection_id)` | Exclui conversas e vínculos de fontes; gera `CollectionNotFound` ou `CollectionBusy` |
| `documents.list_sources(..., pending_deletion=False, limit=50, offset=0)` | Todos os registros `SourceSummary`, do mais recente para o mais antigo, com `chunk_count` |
| `documents.list_collection_sources(..., collection_id, limit=50, offset=0)` | Fontes da coleção, da adicionada mais recentemente para a mais antiga |
| `documents.get_source(..., source_id)` | `SourceSummary` ou `None` |
| `documents.add_collection_source(..., collection_id, source_id)` | Vincula uma fonte existente e limpa `delete_after`; gera `CollectionNotFound`, `SourceNotFound` ou `EmbeddingSpaceMismatch` |
| `documents.remove_collection_source(..., collection_id, source_id)` | Remove o vínculo da fonte; gera `SourceNotFound` se ela não pertencer à coleção |
| `documents.delete_source(..., source_id)` | Exclui a fonte, seus chunks e jobs de todas as coleções; gera `SourceNotFound` ou `SourceBusy` |
| `conversations.create_conversation(..., collection_id)` | Nova `Conversation` |
| `conversations.list_conversations(..., collection_id, limit=50, offset=0)` | Registros `Conversation`, da atualização mais recente para a mais antiga |
| `conversations.get_conversation(..., collection_id, conversation_id)` | `Conversation` ou `None` |
| `conversations.delete_conversation(..., collection_id, conversation_id)` | Exclui a conversa e suas mensagens; gera `ConversationNotFound` ou `ConversationBusy` |
| `conversations.list_messages(..., collection_id, conversation_id, limit=50, before=None)` | Histórico da página selecionada em ordem crescente de `sequence` |
| `conversations.conversation_turn(..., collection_id, conversation_id, question)` | Gerenciador de contexto async para uma interação com lock; veja abaixo |

Use `conversation_turn` como gerenciador de contexto async. Ele aplica lock na
conversa e fornece o `history` recente. Gere a resposta dentro do contexto e
atribua os valores a `turn.answer` e `turn.citations`. Ao sair normalmente, as
duas mensagens são salvas em uma transação; uma exceção ou cancelamento não salva
nenhuma delas. `ConversationBusy` indica interações simultâneas;
`ConversationNotFound` representa conversas inexistentes ou pertencentes a outra
coleção. `delete_source` não remove arquivos em staging; primeiro chame
`app.ingestion.cleanup_ingestion_inputs`, como faz o endpoint HTTP.

A transação e a conexão com o banco permanecem abertas durante a recuperação e a
geração. Não há pool de conexões. Consulte
[arquitetura interna](../contributing/internals.md#transactions-and-locking) e as
definições no código-fonte para ver as assinaturas completas e os campos
internos dos registros.