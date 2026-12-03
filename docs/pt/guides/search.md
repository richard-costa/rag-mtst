# Buscar e perguntar

Primeiro, indexe um documento; consulte [ingerir e gerenciar fontes](ingest.md).
`search` retorna as passagens correspondentes na coleção selecionada. `ask`
recupera passagens e usa um modelo de geração configurado para produzir uma
resposta. Os dois retornam os resultados; `ask` também retorna a resposta e
suas citações.
Cada requisição indica uma coleção: `--collection` na CLI recebe um nome, UUID
ou prefixo de UUID ([referência da CLI](../reference/cli.md#commands)); caminhos
HTTP recebem o UUID ([criar uma coleção](ingest.md#create-a-collection)). As
diferenças entre os métodos estão em
[recuperação e respostas](../concepts/retrieval.md#search-methods); os valores
padrão estão em [configuração](../reference/configuration.md#retrieval).

## Buscar {#search}

=== "CLI"

    ```bash
    uv run rag search "support hours" --collection docs --method lexical --limit 3
    uv run rag search "When can I visit?" --collection docs --method hybrid --limit 3
    ```

=== "HTTP"

    ```bash
    curl --fail-with-body http://127.0.0.1:8000/collections/COLLECTION_ID/search \
      -H "Authorization: Bearer $RAG_API_KEY" \
      -H 'Content-Type: application/json' \
      -d '{"query":"support hours","method":"lexical","limit":3}'
    ```

=== "Python"

    ```python
    from app.retrieval import search

    matches = await search(
        "support hours", collection_id=collection.id, method="lexical", limit=3,
    )
    ```

A busca lexical não faz chamadas de embedding.

## Perguntar {#ask}

=== "CLI"

    ```bash
    uv run rag ask "When is the support desk open?" --collection docs --method lexical --limit 3
    uv run rag ask "When is the support desk open?" --collection docs --method window --assembly score
    ```

=== "HTTP"

    ```bash
    curl --fail-with-body http://127.0.0.1:8000/collections/COLLECTION_ID/ask \
      -H "Authorization: Bearer $RAG_API_KEY" \
      -H 'Content-Type: application/json' \
      -d '{"query":"When is the support desk open?","method":"lexical","limit":3}'
    ```

=== "Python"

    ```python
    from app.generation import answer

    result = await answer(
        "When is the support desk open?", collection_id=collection.id,
        method="lexical", limit=3,
    )
    ```

As configurações de geração precisam ser válidas mesmo quando `ask` não encontra
passagens. É necessário configurar um modelo de geração e as credenciais
exigidas pelo provedor. Uma requisição HTTP que seleciona `generation_provider`
também precisa informar `generation_model`; consulte
[como substituir o modelo de resposta em uma requisição](providers.md#override-one-answer-request).
A CLI recebe as configurações de provedor e modelo pelo ambiente, não por flags.

Depois de validar as configurações, se nenhuma passagem for encontrada, `ask`
retorna uma resposta fixa indicando que não há fontes, sem chamar o modelo de
geração.

Para manter o histórico de perguntas e respostas, use
[conversas](conversations.md) em vez de `/ask`, ou armazene o histórico no seu
serviço e [envie-o em cada requisição `/ask`](conversations.md#supplying-externally-managed-conversation-history).
