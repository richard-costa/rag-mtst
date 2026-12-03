# Recuperação e respostas

## Métodos de busca {#search-methods}

A busca consulta somente as fontes da coleção selecionada. `cosine`, `window` e
`hybrid` exigem que o provedor e o modelo de embeddings do servidor sejam iguais
os da coleção; a busca `lexical` não exige essa correspondência. Consulte
[espaços de embeddings](data-model.md#embedding-spaces). O método padrão é
`window`: ele começa com dez resultados [seed](../reference/glossary.md#seed) e
adiciona dois chunks vizinhos de cada lado. Opções inválidas e falhas do
provedor retornam erros; falhas de embedding nunca fazem o sistema mudar para
busca lexical.

| Método | Comportamento | Score | Indicado para |
| --- | --- | --- | --- |
| `cosine` | Distância exata do pgvector (sem índice aproximado de vizinhos mais próximos), com tags de provedor/modelo correspondentes; exclui vetores nulos ou zero | `1 - cosine_distance`; sem limite mínimo | Paráfrases e conceitos relacionados |
| `window` | Seeds de cosine e chunks vizinhos da mesma fonte, ordenados pelo índice do chunk | Mantém o score do seed; vizinhos adicionados têm score nulo | Recuperar contexto dividido entre chunks |
| `lexical` | Busca full-text do PostgreSQL com `simple` e GIN; sem chamada de embedding | `ts_rank_cd(..., 2)`; não é BM25 | Termos, nomes e expressões exatos |
| `hybrid` | Combina resultados de `cosine` e `lexical` com [Reciprocal Rank Fusion](../reference/glossary.md#reciprocal-rank-fusion) | Cada lista contribui conforme a posição do resultado; sem janelas | Combinar termos exatos com correspondências semânticas |

Os resultados de `window` permanecem dentro de uma fonte. Janelas sobrepostas
são combinadas por ID da fonte e índice do chunk; assim, um chunk incluído em
mais de uma janela aparece uma única vez. A configuração `assembly` determina a
ordem dos chunks retornados:

- `document` (padrão): janelas sobrepostas da mesma fonte são combinadas; os
	grupos são ordenados pelo melhor seed e, dentro de cada grupo, os chunks
	aparecem na ordem do documento.
- `score` (opcional): percorre os seeds de cosine por similaridade decrescente,
	colocando cada seed antes de seus vizinhos sem score, na ordem do documento.
	Outros seeds com score são processados na própria vez, e o contexto
	sobreposto é deduplicado.

Use `--assembly score` com `--method window` nos comandos `search` ou `ask` da
CLI (ou `assembly: "score"` em HTTP/Python). Os outros métodos ignoram
`assembly`. `window=0` não adiciona vizinhos e retorna os mesmos resultados de
`cosine`. Com `window=2`, cada seed pode adicionar até dois chunks antes e depois
dele. Isso pode retornar até cinco chunks por seed antes da combinação de
janelas sobrepostas. Cada seed exige uma consulta separada aos vizinhos.

Os termos de `lexical` são colocados entre aspas com segurança e combinados com
OR. A configuração neutra em relação ao idioma `simple` normaliza maiúsculas e
minúsculas, mas não faz stemming, não remove stopwords, não normaliza acentos,
não detecta o idioma nem traduz. Por isso, formas flexionadas e versões com ou
sem acento podem produzir resultados diferentes. A recuperação lexical também
encontra chunks sem vetores compatíveis.

`hybrid` gera o embedding da consulta uma única vez e seleciona
`max(20, 4 * limit)` candidatos por ramo. As posições começam em um; empates
são resolvidos de forma estável por ID da fonte e índice do chunk. O método
retorna os melhores `limit`, sem somar scores brutos de escalas incompatíveis.
Um ramo vazio é permitido; uma falha na chamada ao provedor não é. A semântica
multilíngue vem dos embeddings, não da fusão. Nenhum score é uma probabilidade,
e scores de métodos diferentes não são comparáveis. Não há reranking; os stubs
de MMR e multi-query não são estratégias selecionáveis.

## Montagem do prompt e geração {#prompt-construction-and-generation}

```mermaid
---
config:
  flowchart:
    useMaxWidth: false
---
flowchart TB
	question[Pergunta atual] --> config[Validar configuração de geração]
	config --> search[Recuperação limitada à coleção]
	search --> found{Há resultados?}
	found -->|Não| empty[Resposta fixa sem fontes; sem chamada de geração]
	found -->|Sim| context[Ajustar passagens de fontes ao limite do prompt]
	history[Mensagens completas recentes da conversa] -.->|Contexto, não evidência| context
	context --> model[Gerar resposta estruturada]
	model --> validate[Validar texto da resposta e IDs de citação fornecidos]
	validate --> response[Resposta, resultados e citações]
	empty --> response
	found -.->|All original matches retained| response
```

Após validar a configuração e fazer a recuperação, `ask` organiza as passagens
na mesma ordem exibida por `search`. O limite padrão de entrada é de 8.000
tokens estimados localmente; o limite de saída, separado, é de 4.000. Consulte
[worker e contexto do modelo](../reference/limits.md#worker-and-model-context)
para ver os critérios de contagem e a margem adicional. Passagens posteriores
podem ser encurtadas ou omitidas; a resposta mantém todos os resultados da
recuperação.

Sem resultados, depois de validar a configuração, a aplicação retorna uma
mensagem fixa em inglês indicando que não há fontes, sem chamar o modelo de
geração. Não há modo de excertos, streaming, novas tentativas automáticas de
geração nem fallback de provedor ou modelo.

## Semântica e limitações das citações {#citation-semantics-and-limitations}

O modelo deve retornar um objeto com `text` e `citations`. Cada ID numérico de
citação precisa corresponder a uma passagem fornecida ao modelo; um ID
desconhecido ou uma resposta vazia gera um erro. A lista `citations` determina
quais passagens são citadas. Referências no texto, como `[1]`, são opcionais e
não são verificadas. Uma lista `citations` vazia é válida, mas deixa a resposta
sem citações.

As citações exibem a passagem exata fornecida, `source_reference`, o índice do
chunk e a indicação de truncamento. `source_reference` é
[metadado descritivo de origem](../reference/http.md#citations-and-references),
não um arquivo original armazenado nem um link para download. As citações
permitem inspecionar o material disponível, mas não provam que a resposta decorre
dele. A codificação JSON e as instruções sobre limites entre fontes também não
garantem proteção contra prompt injection.

## Limite do prompt para o histórico da conversa {#prompt-budget-for-conversation-history}

Mensagens recentes, armazenadas em uma conversa ou fornecidas em uma requisição
`/ask`, podem ajudar o modelo de geração a interpretar uma pergunta de
continuação. A recuperação, porém, considera apenas a consulta atual. Referências
ambíguas podem levar a resultados inadequados. O histórico não é resumido e a
consulta não é reescrita.

No máximo dez interações recentes completas cabem em um terço do limite atual do
prompt; interações completas mais antigas são omitidas. Esse espaço faz parte do
limite existente, não é uma cota adicional. O histórico é contexto não confiável,
nunca evidência, e os IDs de citação se referem somente às passagens fornecidas
na consulta atual. Mensagens de assistant concluídas salvam snapshots de citação,
para que o reindex de uma fonte não altere as evidências de respostas anteriores.

Consulte as [convenções HTTP](../reference/http.md) e o
[fluxo de conversas](../guides/conversations.md) para detalhes sobre as
requisições.