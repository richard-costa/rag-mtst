# Experimentos: altere uma coisa por vez e observe o resultado

Conclua primeiro o [início rápido](quickstart.md); estes experimentos usam a
coleção `docs` criada nele e os arquivos sintéticos em
`docs/assets/experiments/`. Os arquivos estão versionados no repositório, e os
comandos os indexam sem modificá-los. Os experimentos podem chamar provedores e
gerar custos; os resultados dependem do modelo.

## Experimento 1: comparar estratégias de recuperação {#experiment-1-compare-retrieval-strategies}

**Objetivo:** diferenciar correspondências por palavras-chave, correspondências
semânticas e contexto dos chunks vizinhos. Inicie o ambiente local se ainda não
estiver em execução:

```bash
uv run rag start
uv run rag add docs/assets/experiments/support-policy.md --collection docs
uv run rag add docs/assets/experiments/renewals.md --collection docs
```

Busque o mesmo tema usando quatro métodos:

```bash
uv run rag search "refund eligibility" --collection docs --method lexical --limit 3
uv run rag search "Can I get my money back?" --collection docs --method cosine --limit 3
uv run rag search "refund eligibility" --collection docs --method window --limit 3 --window 1
uv run rag search "refund eligibility" --collection docs --method hybrid --limit 3
```

**Observe:** compare as passagens retornadas por cada método e suas posições.
`lexical` encontra correspondências exatas de termos. A consulta com outra
redação em `cosine` testa a similaridade semântica. `window` adiciona chunks
próximos, enquanto `hybrid` combina as classificações de `lexical` e `cosine`.
Como os métodos e a redação das consultas diferem, compare a relevância e a
ordem das passagens em vez de esperar listas idênticas.

Experimente alterar **uma opção por vez**, especialmente `--window 0` e
`--window 2`, e compare os títulos, índices dos chunks e passagens exibidos.

**Leia a implementação:** `app/retrieval.py` seleciona as estratégias e
`app/storage/documents.py` executa as correspondências e consultas a vizinhos no
PostgreSQL. Para a semântica exata das estratégias, incluindo como `--limit`
conta os seeds do modo `window`, consulte os
[detalhes internos da recuperação](../concepts/retrieval.md#search-methods).

## Experimento 2: alterar o chunking {#experiment-2-change-chunking}

**Objetivo:** observar como as opções de indexação afetam as evidências
disponíveis para recuperação.

1. Abra `app/config.py`. O padrão de `Settings.chunk_size` é um **alvo flexível
   de palavras**, atualmente 180; não é um limite rígido de tokens.
2. Abra `app/chunking.py` para ver o agrupamento por seções de títulos e blocos.
3. *Para este experimento*, altere o padrão para um valor menor, como `60`.
4. Reinicie o worker no host para carregar o código Python alterado e faça reindex:

```bash
uv run rag stop
uv run rag start
uv run rag add docs/assets/experiments/support-policy.md --collection docs --reindex
uv run rag search "refund eligibility" --collection docs --method window --limit 3
```

Compare os índices dos chunks e os limites das passagens com o experimento 1.
Blocos estruturais, especialmente tabelas, código e itens de lista, podem
ultrapassar o alvo. Os limites dos chunks podem alterar as representações
vetoriais, a classificação dos resultados e as janelas de contexto.

**Importante:** alterar o código não atualiza os vetores existentes. O reindex
é deliberado e pode gerar novas chamadas de embedding. Ao terminar, restaure o
`chunk_size` original, reinicie o worker e **faça reindex novamente**. Não
invente a variável de ambiente `RAG_CHUNK_SIZE`; ela não existe.

## Experimento 3: alterar as instruções de geração {#experiment-3-modify-the-generation-instructions}

**Objetivo:** diferenciar o comportamento da busca do comportamento da resposta.

1. Primeiro faça uma busca e anote as passagens recuperadas:
   `uv run rag search "refund eligibility" --collection docs --method lexical`.
2. Abra `app/generation.py`. Localize a montagem do prompt e as instruções de sistema.
3. Faça uma alteração pequena e reversível na redação, por exemplo, peça uma
   **resposta breve**, mantendo a exigência de IDs de citação das fontes fornecidas.
4. Compare as respostas de `rag ask`:

```bash
uv run rag ask "Who qualifies for a refund?" --collection docs --method lexical --limit 3
```

Execuções da CLI carregam o código-fonte atual no host; uma alteração somente
na geração não exige reiniciar o PostgreSQL nem o worker. As passagens
recuperadas devem ser iguais se a consulta, a estratégia e o índice não
mudarem, embora a redação gerada possa variar.

Não contorne o structured output nem a validação dos IDs de citação. O modelo
retorna uma resposta e IDs de citação. O sistema verifica se cada ID corresponde
a uma passagem fornecida ao modelo; essa verificação não prova que a resposta é
fundamentada na passagem.

**Leia:** `app/generation.py` e depois `app/llm.py`.

## Experimento 4: trocar provedores de modelos {#experiment-4-switch-model-providers}

Conclua a configuração de [embeddings locais e respostas com Ollama](../guides/providers.md#use-local-embeddings-and-ollama-answers)
e use o extra `local` em todos os comandos da CLI:

```bash
uv run rag stop
uv run --extra local rag start
uv run --extra local rag collection create docs-local
uv run --extra local rag add docs/assets/sample.md --collection docs-local
uv run --extra local rag ask "When is the support desk open?" --collection docs-local
```

Uma coleção mantém o modelo de embeddings definido na criação; um novo modelo
ou espaço de embeddings exige **uma nova coleção**. Com embeddings locais, a
coleção `docs` recusa buscas não lexicais ([espaços de embeddings](../concepts/data-model.md#embedding-spaces)).
Alterar somente o modelo de geração não muda o embedding space da coleção e não
exige criar outra. Compare a resposta e as passagens recuperadas com os
resultados da OpenAI.

**Leia:** [configuração](../reference/configuration.md) e o
[guia de provedores](../guides/providers.md) para outras combinações aceitas.

## Experimento 5: acompanhar um job de ingestão {#experiment-5-follow-an-ingestion-job}

Envie um trabalho sem aguardar sua conclusão:

```bash
uv run rag add docs/assets/experiments/renewals.md --collection docs --reindex --no-wait
```

Use o UUID retornado:

```bash
uv run rag job JOB_ID
```

O status pode ser `pending`, `running` com etapas de extração/chunking/embedding
ou `completed`; arquivos pequenos podem terminar antes da primeira consulta.
Quem executa o job é o worker em segundo plano, não o comando que enviou o
arquivo. `--no-wait` não cancela o job.

**Leia:** `app/ingestion.py`, `app/worker.py` e `app/storage/jobs.py`.
Um worker interrompido não repete automaticamente trabalhos que podem gerar custos.

## Próximas etapas {#next}

Entenda [como os componentes se conectam](../concepts/overview.md) e depois
consulte o [mapa de código e guia de testes](../contributing/develop.md).
`uv run rag stop` encerra a stack local sem remover os dados indexados.
