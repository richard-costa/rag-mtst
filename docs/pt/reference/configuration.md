# Configuração

`Settings.from_environment()` lê o ambiente do processo. A **CLI `rag`** carrega
automaticamente o `.env` do checkout sem substituir variáveis exportadas;
outros processos Python no host (incluindo uvicorn e Alembic) devem carregá-lo
com `uv run --env-file .env ...`. O Compose usa `.env` para interpolação. Erros
ao interpretar variáveis de ambiente podem impedir a inicialização.

Cada seção lista variáveis de ambiente, exceto
[padrões definidos no código](#code-defaults), que são campos de `Settings` sem
variável de ambiente correspondente.

## Configuração mínima da OpenAI {#minimum-openai-configuration}

A configuração HTTP padrão exige as três entradas de `.env.example`.
`RAG_API_KEY` é usada somente pela API HTTP; para usar apenas a CLI, são
necessárias `OPENAI_API_KEY` e `RAG_GENERATION_MODEL`, sem precisar de
`RAG_API_KEY`.

| Variável | Finalidade |
| --- | --- |
| `RAG_API_KEY` | Token de acesso da aplicação, exigido para HTTP, mas não para chamadas diretas da CLI |
| `OPENAI_API_KEY` | Credencial da OpenAI para embeddings e respostas |
| `RAG_GENERATION_MODEL` | Modelo de resposta explícito; não há um padrão definido pela aplicação |

As demais configurações de ambiente são detalhes opcionais de conexão, escopo
dos dados ou escolha de modelos. Os limites internos de processamento ficam no
código. Consulte o [início rápido](../get-started/quickstart.md) para os
comandos de inicialização e [configuração de provedores](../guides/providers.md)
para alternativas à OpenAI.

## Configurações principais {#core-settings}

| Variável | Padrão | Contrato |
| --- | --- | --- |
| `DATABASE_URL` | `postgresql://rag:rag@127.0.0.1:5432/rag` | Credenciais de desenvolvimento; PostgreSQL com pgvector |
| `RAG_DATA_DIR` | `.rag-data` | Entradas temporárias compartilhadas em `ingestion/`; mesmo caminho para quem envia e para o worker |
| `RAG_API_KEY` | Nenhum | Obrigatória na inicialização HTTP; ASCII não vazio e sem espaços em branco |
| `RAG_OFFICE_HOST` | `127.0.0.1` | Conversor unoserver opcional; não é usado pelo parsing nativo |
| `RAG_OFFICE_PORT` | `2003` | Porta positiva do conversor |

Clientes HTTP enviam `Authorization: Bearer <token>`. O botão **Authorize** do
Swagger aceita somente o token. Chamadas pela CLI/Python não exigem a
credencial HTTP. A chave concede acesso de leitura e gravação a todas as
coleções, sem perfis por usuário. Para fazer a rotação, substitua a chave,
reinicie a API e atualize todos os clientes; não há período de sobreposição
entre chaves. Consulte [segurança](../concepts/security.md#trust-boundary).

## Embeddings {#embeddings}

| Variável | Padrão | Contrato |
| --- | --- | --- |
| `RAG_EMBEDDING_PROVIDER` | `openai` | `openai` ou `local` |
| `RAG_EMBEDDING_MODEL` | Vazio | Valor vazio seleciona o modelo padrão do provedor |
| `OPENAI_API_KEY` | Nenhum | Obrigatória para embeddings ou geração pela OpenAI |
| `OPENAI_BASE_URL` | Endpoint padrão da OpenAI | Substituição por um endpoint compatível com OpenAI |

O modelo padrão de embeddings da OpenAI é `text-embedding-3-small` (1536
dimensões). O modelo local padrão é
`sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (384 dimensões).
A inferência local exige o extra `local`; os pesos são baixados no primeiro
uso. Na revisão testada, o comprimento máximo de entrada do modelo
(`max_seq_length`) é 128 tokens. A aplicação consulta esse limite no próprio
modelo em vez de impor um limite universal; chunks maiores são divididos para
caber.

A recuperação vetorial filtra pelas tags de provedor/modelo. Uma nova coleção
usa os valores definidos aqui; as consequências de alterá-los depois estão em
[espaços de embeddings](../concepts/data-model.md#embedding-spaces). Limites de
tokens de entrada de provedores hospedados não são aplicados localmente; na
ingestão local, os chunks são ajustados sem perda, e consultas diretas acima do
limite falham antes da inferência.

## Geração de respostas {#answer-generation}

| Variável | Padrão | Contrato |
| --- | --- | --- |
| `RAG_GENERATION_PROVIDER` | `openai` | `openai`, `deepseek`, `ollama` ou `anthropic` |
| `RAG_GENERATION_MODEL` | Nenhum | Modelo de chat explícito obrigatório; não há padrão da aplicação |
| `RAG_GENERATION_BASE_URL` | Vazio | Substituição de endpoint somente para respostas |
| `DEEPSEEK_API_KEY` | Nenhum | Obrigatória para DeepSeek |
| `ANTHROPIC_API_KEY` | Nenhum | Obrigatória para Anthropic |

As configurações de geração são independentes dos embeddings. Elas são
obrigatórias para respostas e interações de conversa, inclusive quando a
recuperação não encontra resultados. Substituições de provedor/modelo por HTTP
afetam somente uma requisição.

| Provedor | Endpoint sem substituição de resposta | Caminho de structured output |
| --- | --- | --- |
| `openai` | `OPENAI_BASE_URL`, depois OpenAI padrão | Responses `responses.parse`, `text_format`, `max_output_tokens`, `store=False` |
| `deepseek` | `https://api.deepseek.com` | Modo JSON do Chat Completions com instruções de schema e validação local; `max_tokens` |
| `ollama` | `http://127.0.0.1:11434/v1` | Chat Completions `chat.completions.parse`, `response_format`, `max_tokens`; não exige uma API key real |
| `anthropic` | Endpoint padrão do SDK Anthropic nativo | `messages.parse`, `output_format`, `max_tokens` |

A aplicação valida cada resposta com o [schema de resposta](../reference/glossary.md#answer-schema)
exigido e rejeita campos extras. Respostas vazias, incompletas, recusadas ou
inválidas falham; a aplicação não troca de provedor automaticamente.
Substituições de endpoint da OpenAI precisam oferecer suporte a `/v1/responses`
e structured outputs. `store=False` desativa o armazenamento do estado da
resposta, mas não toda retenção pelo provedor. O endpoint da Anthropic compatível
com OpenAI não é usado.

## Extração visual {#visual-extraction}

| Variável | Padrão | Contrato |
| --- | --- | --- |
| `RAG_VISUAL_PROVIDER` | `openai` | Os mesmos quatro provedores de geração |
| `RAG_VISUAL_MODEL` | Nenhum | Uso visual exige um modelo explícito com capacidade de visão |
| `RAG_VISUAL_BASE_URL` | Vazio | Substituição somente para extração visual; caso contrário, usa o padrão do provedor, incluindo `OPENAI_BASE_URL` para OpenAI |

A extração visual reutiliza a credencial e o caminho de structured output do
provedor selecionado; os resultados por página usam `{markdown, blank}` em vez
de `{text, citations}`. O modelo e o endpoint precisam oferecer suporte a
imagens; isso não é inferido pelos nomes. O uso exclusivo do parser não exige
configuração visual.

A extração visual no host exige `pdfinfo` e `pdftoppm` do Poppler em `PATH`; as
imagens do backend já os incluem. A extração visual de DOCX/PPTX também exige
unoserver. Os limites internos estão em [formatos e limites](limits.md), não
são configurados por variáveis adicionais.

## Padrões definidos no código {#code-defaults}

Esses campos ficam em `app.config.Settings` e não são lidos de variáveis de
ambiente. A configuração normal não precisa alterá-los; chamadas Python podem
passar valores explícitos quando necessário.

### Recuperação {#retrieval}

| Campo | Padrão | Contrato |
| --- | --- | --- |
| `retrieval_method` | `window` | `cosine`, `window`, `lexical` ou `hybrid` |
| `retrieval_limit` | `10` | Positivo; conta seeds na busca `window` |
| `retrieval_window` | `2` | Não negativo; quantidade de vizinhos de cada lado, somente para `window` |

Requisições HTTP e flags da CLI (`--method`, `--limit`, `--window`) podem
substituí-los em uma operação; consulte [métodos de busca](../concepts/retrieval.md#search-methods)
para ver a semântica. Não há configuração de coleção; cada operação indica a
coleção (UUID no caminho HTTP, `--collection NAME` na CLI, `collection_id=` em
Python).

### Processamento {#processing}

| Campo | Padrão | Significado |
| --- | --- | --- |
| `chunk_size` | `180` | Limite flexível de palavras; ainda se aplica o ajuste de tokens para embeddings locais |
| `chunk_group_adjacent` | `True` | Combina blocos adjacentes da mesma seção quando couberem |
| `generation_input_tokens` | `8000` | Limite estimado de tokens de entrada, incluindo instruções, pergunta, histórico, evidências, schema e margem de formatação |
| `generation_max_tokens` | `4000` | Limite separado para a saída, incluindo o raciocínio do modelo |
| `generation_timeout_seconds` | `180` | Timeout do provedor; sem novas tentativas automáticas de geração |

A estimativa dos tokens de entrada está descrita em
[worker e contexto do modelo](limits.md#worker-and-model-context). Escolha um
modelo cuja janela de contexto comporte os limites de entrada e saída; a
aplicação não deduz a capacidade de contexto pelo nome do modelo.

## Endereços dos contêineres {#container-addresses}

| Recurso | Processo no host | Aplicação Compose |
| --- | --- | --- |
| PostgreSQL | `127.0.0.1:5432` | `db:5432` |
| Conversor Office opcional | `127.0.0.1:2003` | `office:2003` |
| Entradas temporárias | `.rag-data` por padrão | `/app/.rag-data` no volume compartilhado `rag-data` |
| Ollama no host | `http://127.0.0.1:11434/v1` | `http://host.docker.internal:11434/v1`, se acessível |

Dentro de um contêiner, `127.0.0.1` se refere ao próprio contêiner, não ao host.
O Compose fornece um mapeamento do gateway do host. O Ollama precisa escutar em
uma interface acessível e devidamente restrita. Nunca exponha publicamente um
endpoint de modelo sem autenticação.

`RAG_DOCKER_TARGET` é usado somente pelo Compose: `app` por padrão ou
`app-local` para dependências de embeddings locais. Faça rebuild depois de
alterá-lo. A geração com Ollama, por si só, não exige `app-local`.