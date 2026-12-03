# Escolher provedores de modelos

O RAG-MTST pode usar provedores diferentes para embeddings, geração de respostas
e extração visual. A CLI carrega configurações de `.env`; exporte as
configurações antes de iniciar o worker. Outros processos no host, incluindo
chamadas diretas à API e comandos Alembic, não carregam `.env` automaticamente.
Consulte [configuração](../reference/configuration.md) para ver os valores
padrão e a precedência dos endpoints.

## Usar OpenAI {#use-openai}

Defina `OPENAI_API_KEY` em `.env` para usar a CLI ou no ambiente do processo da
API e do worker. Depois:

```bash
export RAG_EMBEDDING_PROVIDER=openai
export RAG_GENERATION_PROVIDER=openai
export RAG_GENERATION_MODEL=gpt-4o-mini
```

O modelo de chat mostrado é apenas um exemplo; use um modelo disponível para
sua conta. O modelo padrão de embeddings é `text-embedding-3-small`. A geração
de respostas usa a Responses API com structured outputs; um endpoint alternativo
precisa oferecer suporte a essa API.

## Usar embeddings locais e respostas com Ollama {#use-local-embeddings-and-ollama-answers}

```bash
uv sync --extra local
export RAG_EMBEDDING_PROVIDER=local
export RAG_GENERATION_PROVIDER=ollama
export RAG_GENERATION_MODEL=qwen2.5:1.5b
export RAG_GENERATION_BASE_URL=http://127.0.0.1:11434/v1
```

Instale e inicie o Ollama separadamente e baixe um modelo adequado, por exemplo:

```bash
ollama pull qwen2.5:1.5b
```

Use `uv run --extra local rag ...` em cada comando da CLI nesta configuração e
reinicie o worker com esse extra depois de trocar os provedores. Embeddings
locais baixam os pesos no primeiro uso; o Ollama gerencia os próprios downloads
de modelos e o uso de CPU/GPU. O modelo de exemplo não garante qualidade nem
compatibilidade com seu hardware. Essa combinação evita inferência em serviços
hospedados, mas os downloads iniciais ainda usam a rede.

O Ollama local oferece o formato de resposta JSON Schema usado pela aplicação
por meio da API Chat Completions compatível com OpenAI. Atualmente, o Ollama
Cloud não oferece suporte a structured outputs e não pode ser usado com este
adapter. Para janelas de contexto limitadas, configure `num_ctx` no modelo ou
servidor Ollama para acomodar prompt, saída, raciocínio e overhead; o backend
não define esse valor.

## Usar respostas com DeepSeek ou Anthropic {#use-deepseek-or-anthropic-answers}

Mantenha o provedor de embeddings atual. Configure `DEEPSEEK_API_KEY` em local
seguro:

```bash
export RAG_GENERATION_PROVIDER=deepseek
export RAG_GENERATION_MODEL=deepseek-flash
```

Ou configure `ANTHROPIC_API_KEY` em local seguro:

```bash
export RAG_GENERATION_PROVIDER=anthropic
export RAG_GENERATION_MODEL=your-supported-model
```

Substitua os identificadores de modelo de exemplo por modelos disponíveis no
endpoint escolhido. DeepSeek usa JSON mode e validação local de schema. Anthropic
usa seu SDK nativo e structured outputs; a integração não usa o endpoint
compatível com OpenAI. Se ocorrer uma falha, o sistema não troca de provedor ou
modelo sem avisar.

## Substituir o provedor em uma requisição de resposta {#override-one-answer-request}

As requisições HTTP `/ask` e as interações de conversa aceitam
`generation_provider` e `generation_model`. Se você substituir somente
`generation_model`, a requisição usa o provedor configurado. Se também escolher
outro `generation_provider`, a requisição usa o endpoint padrão desse provedor,
em vez do endpoint de respostas configurado.

Essas substituições não alteram as configurações do servidor, os embeddings nem
reindexam documentos. As credenciais precisam estar disponíveis no backend. A
CLI não oferece flags para substituir provedor/modelo; configure o ambiente em
vez disso.

## Ativar a extração visual {#enable-visual-extraction}

1. Instale o [Poppler](https://pdf2image.readthedocs.io/en/latest/installation.html#installing-poppler)
   no host (`poppler-utils` no Debian/Ubuntu). As imagens Docker do backend já
   incluem o Poppler.
2. Defina `RAG_VISUAL_PROVIDER` e um `RAG_VISUAL_MODEL` com capacidade de visão;
   opcionalmente, defina `RAG_VISUAL_BASE_URL`. Configure a credencial desse
   provedor.
3. `rag start` inicia primeiro o PostgreSQL e o worker no host. Para extrair
   imagens de DOCX/PPTX, inicie o conversor opcional separadamente com
   `docker compose -p rag-mtst-local up -d office`. O valor de `-p` corresponde
   ao projeto Compose do gerenciador local. Em implantações independentes, use o
   nome do projeto correspondente ou omita `-p` para usar o padrão do Compose.
   Configure host/porta se necessário.
4. Envie o arquivo com `--extraction-method visual` ou use
   `?extraction_method=visual` em HTTP. Faça reindex explicitamente ao alterar
   um perfil existente.

A extração visual envia imagens das páginas ao modelo selecionado. Os limites
de processamento restringem o trabalho por documento, mas não limitam as
cobranças do provedor. Consulte [limites de processamento](../reference/limits.md)
e verifique os preços do provedor escolhido. O parser continua sendo o padrão;
não há fallback automático para OCR nem para outro provedor.

## Trocar modelos de embeddings com segurança {#change-embedding-models-safely}

A coleção fixa o provedor e o modelo de embeddings no momento da criação. Se
qualquer um deles mudar, coleções existentes recusam uploads, vínculos de fontes
e buscas não lexicais com 409 ([espaços de embeddings](../concepts/data-model.md#embedding-spaces)).
Crie uma nova coleção e adicione os arquivos originais; eles se tornarão novas
fontes no novo espaço de embeddings. Se houver mudança de implantação ou revisão
com o mesmo nome de provedor/modelo, faça [reindex](ingest.md#replace-an-existing-index)
explicitamente.

Provedores hospedados recebem texto de documentos, consultas ou imagens de
páginas; antes de usar material privado, consulte o
[fluxo de dados para provedores](../concepts/security.md#provider-data-flow).