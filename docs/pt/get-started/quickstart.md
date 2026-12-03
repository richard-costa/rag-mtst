# Início rápido: indexar, buscar e perguntar

Caminho recomendado para começar: indexe um documento, faça uma busca e gere uma
resposta com citações. Não é necessário usar a API HTTP nem a demo.

## Antes de começar

- Um terminal Linux, macOS ou WSL.
- [uv](https://docs.astral.sh/uv/getting-started/installation/).
  O projeto usa Python 3.14 ou superior; o uv pode instalar uma versão compatível.
- Docker com o plugin Compose instalado e **em execução**.
- Uma chave de API da OpenAI com acesso a um modelo de geração de respostas. Chamadas
  a provedores hospedados podem gerar custos.
- Git, para clonar o repositório na etapa 1.

Não é necessário executar `uv sync`, `pip install`, `uv tool install` nem ativar
um virtualenv separadamente. `uv run` prepara o ambiente do projeto
automaticamente.

## 1. Obter o projeto

```bash
git clone <repository-url>
cd rag-mtst
```

Execute os próximos comandos na raiz do repositório.

## 2. Iniciar o ambiente local

```bash
uv run rag start
```

**Somente na primeira execução:** o comando pode criar um modelo privado de
`.env` e pedir que você preencha as configurações necessárias. Abra `.env` e
defina:

```dotenv
OPENAI_API_KEY=your-private-openai-key
RAG_GENERATION_MODEL=your-available-openai-model
```

Mantenha esses valores privados; não faça commit do `.env`. Escolha um modelo de
respostas disponível para sua conta. `RAG_API_KEY` é usada **somente pelo
servidor HTTP** e não é necessária para usar a CLI diretamente. Você pode deixá-la
sem definição enquanto aprende a usar a CLI.

Execute `uv run rag start` novamente. Ao concluir com sucesso, o comando mostra
mensagens como:

```text
PostgreSQL ready.
Migrations complete.
Ingestion worker ready.
```

`rag start` executa PostgreSQL/pgvector no Docker, aplica as migrations e inicia
o worker no host. A CLI e o worker usam o diretório local de staging.

A primeira compilação ou transferência de arquivos e a primeira chamada ao modelo
podem demorar mais que as execuções seguintes.

## 3. Indexar o documento de exemplo

Crie uma coleção e adicione o documento a ela:

```bash
uv run rag collection create docs
uv run rag add docs/assets/sample.md --collection docs
```

Não existe uma coleção padrão. `add`, `search` e `ask` exigem `--collection`
com o nome, UUID ou prefixo de UUID de uma coleção existente; consulte
[seleção de coleção](../reference/cli.md#commands). O comando `add` prepara a
entrada em staging e enfileira um job durável. Ele aguarda o worker extrair,
dividir em chunks, gerar embeddings e indexar o documento. O andamento passa por
`pending`, `running` e `completed`, seguido por uma mensagem semelhante a:

```text
Added sample.md (1 chunks).
```

Depois que a indexação terminar, adicionar novamente o mesmo arquivo à mesma
coleção, com o mesmo provedor de embeddings, modelo e perfil de extração, vincula
a fonte existente. A CLI informa que ela já foi indexada e não cria outro job. Se
o método ou as configurações de extração forem diferentes, solicite um reindex
explícito. O sistema não mantém um arquivo permanente dos documentos enviados;
guarde o original.

## 4. Buscar no índice

```bash
uv run rag search "support hours" --collection docs
```

Você verá o título `sample.md`, o número do chunk e o texto correspondente. A
recuperação `window`, usada por padrão, emprega embeddings para encontrar chunks
relevantes e inclui chunks vizinhos quando disponíveis.

## 5. Fazer uma pergunta

```bash
uv run rag ask "When is the support desk open?" --collection docs
```

Com base no exemplo, espere uma resposta indicando **segundas e quartas-feiras,
das 09:00 às 12:00**, seguida de uma referência a `sample.md`. A redação exata
gerada pelo modelo pode variar.

As referências identificam as passagens fornecidas ao modelo; não verificam as
conclusões. Consulte [como funciona](../concepts/overview.md).

## 6. Parar, retomar ou verificar

```bash
uv run rag status
uv run rag stop
```

`rag stop` interrompe o worker em segundo plano e o contêiner local do
PostgreSQL. Os dados indexados, as conversas, os arquivos originais, `.env` e os
caches dos modelos continuam disponíveis. Para retomar depois:

```bash
uv run rag start
```

**Somente se quiser iniciar do zero**, `uv run rag reset` exclui o banco de dados
local, o conteúdo indexado e as conversas após confirmação. Consulte
[ciclo de vida local](../reference/cli.md#local-lifecycle) antes de usar esse
comando.

## Se algo der errado

Consulte [solução de problemas](../guides/troubleshoot.md) e [ciclo de vida
local](../reference/cli.md#local-lifecycle) para requisitos do checkout e do
banco de dados. Para serviços de API ou produção, consulte [implantação](../guides/deploy.md).

## Próximas etapas

- [Como funciona](../concepts/overview.md) — entenda o funcionamento do sistema.
- [Experimentos](experiments.md) — explore o comportamento na prática.
- [Ingerir e gerenciar fontes](../guides/ingest.md) — faça reindex, liste e exclua
  documentos, inclusive por HTTP.
- [Referência da CLI](../reference/cli.md) — opções de `add`, `search`, `ask` e
  jobs.
- Demo visual opcional (`demo/README.md`)
  — veja o mesmo fluxo no navegador.
