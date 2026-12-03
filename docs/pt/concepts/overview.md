# Como o RAG-MTST funciona

O RAG (retrieval-augmented generation, ou geração aumentada por recuperação)
permite que um modelo responda a perguntas usando passagens relevantes
recuperadas de uma coleção de documentos. O RAG-MTST oferece esse fluxo por uma
API Python, uma API HTTP e uma interface de linha de comando (CLI).

## Fluxos de ingestão e perguntas e respostas {#ingestion-and-question-answering-flows}

```mermaid
flowchart TB
    F[Arquivo local ou upload HTTP] --> S[Preparar entrada temporária + enfileirar job]
    S --> J[(Jobs de ingestão no PostgreSQL)]
    J --> W[Worker]
    W --> X[Extrair texto]
    X --> C[Chunks estruturais]
    C --> E[Gerar embeddings]
    E --> DB[(PostgreSQL: texto + vetores + índice de busca)]
    Q[Pergunta] --> R[Recuperar passagens]
    DB --> R
    R --> P[Contexto limitado do modelo]
    P --> G[Modelo de geração]
    G --> A[Resposta + registros de citação]
```

A API e a CLI compartilham os módulos de funcionalidades. Um worker separado
continua a ingestão depois que o processo que enviou o arquivo termina. Detalhes
de processos e transações estão em [arquitetura interna](../contributing/internals.md).

## Pipeline de ingestão {#ingestion-pipeline}

O worker extrai o conteúdo dos arquivos enviados e o divide em chunks que
seguem a estrutura do Markdown. Em seguida, gera embeddings para os chunks e
armazena o texto e os vetores no PostgreSQL. Consulte o [modelo de dados](data-model.md)
para saber sobre identidade e retenção de fontes, e [extração e indexação](indexing.md)
para detalhes de parsing e provenance.

O parsing nativo é o padrão; a extração visual precisa ser solicitada e não há
fallback automático para OCR. Consulte [extração e indexação](indexing.md).

## Recuperação de evidências {#evidence-retrieval}

Todas as estratégias buscam somente nas fontes de uma coleção: `lexical`
(correspondência de palavras, sem chamada de embedding), `cosine` (similaridade
vetorial), `window` (padrão; cosine mais chunks vizinhos) e `hybrid` (combinação
das classificações dos dois métodos). Os scores de recuperação **não são
probabilidades**. Consulte os [métodos de busca](retrieval.md#search-methods) e
experimente-os na [comparação de estratégias de recuperação](../get-started/experiments.md#experiment-1-compare-retrieval-strategies).

## Geração de respostas e validação de citações {#answer-generation-and-citation-validation}

`rag ask` envia as passagens recuperadas e a pergunta dentro de um limite de
tokens do prompt. O modelo retorna o texto da resposta e IDs de citação; a
aplicação aceita somente IDs que correspondem às passagens fornecidas. Quando
não há resultados, nenhuma chamada de geração é feita. Consulte
[semântica e limitações das citações](retrieval.md#citation-semantics-and-limitations).

## Conversas {#conversations}

Mensagens recentes ajudam na geração da resposta; a recuperação usa somente a
pergunta atual. Consulte o [guia de conversas](../guides/conversations.md) sobre
histórico armazenado ou gerenciado externamente, e os [detalhes do limite do
prompt](retrieval.md#prompt-budget-for-conversation-history) para entender como
as mensagens afetam as respostas.

## Próximas etapas {#next-steps}

Comece pelos [experimentos](../get-started/experiments.md) e use o
[mapa de código para desenvolvimento](../contributing/develop.md#code-ownership-map)
para localizar os módulos responsáveis por cada parte do pipeline.
