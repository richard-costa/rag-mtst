# Glossário

Definições dos termos usados na documentação do RAG-MTST.

## Answer schema {#answer-schema}

Formato exigido para uma resposta gerada: um objeto com o texto da resposta e
uma lista de IDs de citação. A aplicação também verifica se cada ID corresponde
a uma passagem fornecida ao modelo.

## Chunk {#chunk}

Segmento do texto extraído de um documento durante a indexação. A busca retorna
chunks como passagens e, às vezes, inclui chunks vizinhos para dar contexto.

## Citation snapshot {#citation-snapshot}

Dados de citação salvos junto a uma mensagem do assistant. Preservam a passagem
e os detalhes da fonte disponíveis quando a resposta foi criada, mesmo que a
fonte seja reindexada ou excluída depois.

## Embedding {#embedding}

Representação numérica de um texto, usada para encontrar passagens com
significado semelhante.

## Embedding space {#embedding-space}

Combinação do provedor e do modelo de embeddings usados para criar vetores. Uma
coleção usa o provedor e o modelo definidos quando foi criada.

## Extraction profile {#extraction-profile}

Informações sobre o processamento de uma fonte, incluindo método de extração,
formato do arquivo, parser ou mecanismo de conversão e sua versão (ou política
de decodificação) e, quando aplicável, as configurações de extração visual.

## Heartbeat {#heartbeat}

Sinal periódico que indica que um worker continua em execução e pode avançar no
processamento.

## Provenance {#provenance}

Informações sobre a origem do texto extraído, como arquivo, título, página ou
intervalo de linhas.

## Prompt injection {#prompt-injection}

Instruções inseridas em um texto fornecido ao modelo com a intenção de
influenciar seu comportamento. Elas podem aparecer em documentos ou no histórico
da conversa.

## Reciprocal-rank fusion {#reciprocal-rank-fusion}

Método para combinar listas de resultados ordenadas. Para cada resultado, o
sistema soma `1 / (60 + rank)` de cada lista em que ele aparece; resultados
mais bem posicionados contribuem mais.

## Seed {#seed}

Resultado selecionado por similaridade de cosseno antes de adicionar chunks
vizinhos na recuperação `window`.

## Token {#token}

Unidade de texto processada por um modelo de linguagem. Um token pode ser uma
palavra, parte de uma palavra ou um sinal de pontuação; por isso, a quantidade
de tokens não corresponde à quantidade de palavras.
